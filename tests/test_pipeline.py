"""Unit and integration tests for Coastal Karnataka Trilingual Seafood pipeline."""

from __future__ import annotations

from pathlib import Path

from ck_seafood.cli import main as cli_main
from ck_seafood.client import MockStructuredClient
from ck_seafood.pipeline import CoastalSeafoodPipeline
from ck_seafood.review_tools import (
    attach_local_media,
    audit_staging_records,
    export_speaker_review_sheet,
)
from ck_seafood.schemas import (
    District,
    FamiliarityTier,
    HabitatType,
    LicenseStatus,
    PhotoStage,
    ProcessingForm,
    ReviewStatus,
    SeafoodCategory,
    SeafoodRecord,
    SeedSpeciesInput,
)
from ck_seafood.site_builder import build_pages_data, export_study_dataset
from ck_seafood.storage import SeafoodStorage


def test_seafood_record_csv_roundtrip_preserves_scripts(tmp_path: Path) -> None:
    storage = SeafoodStorage(tmp_path)
    storage.initialize()

    record = SeafoodRecord(
        canonical_id="ck-fin-rastrelliger-kanagurta",
        category=SeafoodCategory.FINFISH,
        familiarity_tier=FamiliarityTier.WIDELY_KNOWN_ICON,
        habitat_type=HabitatType.MARINE_PELAGIC,
        processing_forms=[ProcessingForm.FRESH, ProcessingForm.DRIED],
        scientific_name="Rastrelliger kanagurta",
        english_name="Indian Mackerel",
        districts=[District.DK, District.UDUPI, District.UK],
        seasonality="August-December",
        kannada_name_latin=["Bangude"],
        kannada_name_script=["ಬಂಗುಡೆ"],
        konkani_name_latin=["Bangdo"],
        konkani_name_script=["बांगडो"],
        tulu_name_latin=["Bangude"],
        tulu_name_script=["ಬಂಗುಡೆ"],
        culinary_uses=["Bangude Pulimunchi", "Bangude Fry"],
        source_urls=["https://www.fishbase.se/summary/Rastrelliger-kanagurta.html"],
        photo_stage=PhotoStage.RAW_CATCH,
        image_url="https://commons.wikimedia.org/wiki/File:Rastrelliger_kanagurta_JEG.jpg",
        license_status=LicenseStatus.CC_BY_SA,
        confidence_score=0.95,
        review_flags=[],
        review_status=ReviewStatus.PENDING_REVIEW,
    )
    storage.append_to_staging(record)

    loaded = storage.load_staging()
    assert len(loaded) == 1
    assert loaded[0].kannada_name_script == ["ಬಂಗುಡೆ"]
    assert loaded[0].konkani_name_script == ["बांगडो"]
    assert loaded[0].processing_forms == [ProcessingForm.FRESH, ProcessingForm.DRIED]
    assert loaded[0].districts == [District.DK, District.UDUPI, District.UK]


def test_pipeline_stages_records_and_skips_duplicates(tmp_path: Path) -> None:
    storage = SeafoodStorage(tmp_path)
    pipeline = CoastalSeafoodPipeline(
        client=MockStructuredClient(),
        storage=storage,
        use_search=False,
    )

    seeds = [
        SeedSpeciesInput(
            seed_name="Bangude / Indian Mackerel",
            category=SeafoodCategory.FINFISH,
            familiarity_tier=FamiliarityTier.WIDELY_KNOWN_ICON,
        ),
        SeedSpeciesInput(
            seed_name="Maruvai / Backwater Hard Clam",
            category=SeafoodCategory.CLAMS_MUSSELS,
            familiarity_tier=FamiliarityTier.REGIONAL_STAPLE,
        ),
        SeedSpeciesInput(
            seed_name="Kane / Silver Sillago",
            category=SeafoodCategory.INTERTIDAL_ESTUARINE,
            familiarity_tier=FamiliarityTier.HYPER_LOCAL_NICHE,
        ),
    ]

    first_run = pipeline.run_batch(seeds)
    assert first_run.staged_count == 3
    assert first_run.duplicate_count == 0
    assert not first_run.errors

    staged = storage.load_staging()
    assert len(staged) == 3
    assert all(r.review_status == ReviewStatus.PENDING_REVIEW for r in staged)

    # Kane mock omits Tulu and image rights; verify Agent 4 lowers confidence and flags gaps
    kane = next(r for r in staged if r.scientific_name == "Sillago sihama")
    bangude = next(r for r in staged if r.scientific_name == "Rastrelliger kanagurta")
    assert kane.confidence_score < bangude.confidence_score
    assert "missing_tulu_name" in kane.review_flags
    assert "unclear_image_rights" in kane.review_flags
    assert "taxonomy_ambiguity" in kane.review_flags

    # Re-running same seed list must catch duplicates and not append extra staging rows
    second_run = pipeline.run_batch(seeds)
    assert second_run.staged_count == 0
    assert second_run.duplicate_count == 3
    assert len(storage.load_staging()) == 3


def test_gatekeeper_promotion_enforces_verified_status_and_rights(tmp_path: Path) -> None:
    storage = SeafoodStorage(tmp_path)
    pipeline = CoastalSeafoodPipeline(
        client=MockStructuredClient(),
        storage=storage,
        use_search=False,
    )
    pipeline.run_batch(
        [
            SeedSpeciesInput(
                seed_name="Bangude",
                category=SeafoodCategory.FINFISH,
                familiarity_tier=FamiliarityTier.WIDELY_KNOWN_ICON,
            ),
            SeedSpeciesInput(
                seed_name="Maruvai",
                category=SeafoodCategory.CLAMS_MUSSELS,
                familiarity_tier=FamiliarityTier.REGIONAL_STAPLE,
            ),
        ]
    )

    # Mark both as verified, but Maruvai still has unclear_needs_review license
    rows = storage.load_staging()
    updated = [r.model_copy(update={"review_status": ReviewStatus.VERIFIED}) for r in rows]
    storage.save_staging(updated)

    promo = storage.promote_verified_rows()
    assert promo.promoted_ids == ["ck-fin-rastrelliger-kanagurta"]
    assert len(promo.skipped_blocked_ids) == 1
    assert promo.skipped_blocked_ids[0][0] == "ck-clm-meretrix-casta"

    assert len(storage.load_verified()) == 1
    assert len(storage.load_staging()) == 1


def test_cli_init_run_status_and_promote(tmp_path: Path) -> None:
    storage = SeafoodStorage(tmp_path)
    storage.initialize()
    seed_file = tmp_path / "custom_seed.csv"
    seed_file.write_text(
        "seed_name,category,familiarity_tier,known_scientific_name,target_districts,notes\n"
        "Bangude,finfish,widely_known_icon,Rastrelliger kanagurta,DK|Udupi|UK,Smoke test\n",
        encoding="utf-8",
    )

    assert cli_main(["--root", str(tmp_path), "init"]) == 0
    assert (
        cli_main(
            [
                "--root",
                str(tmp_path),
                "run",
                "--seed-file",
                str(seed_file),
                "--mock",
            ]
        )
        == 0
    )
    assert cli_main(["--root", str(tmp_path), "status"]) == 0
    assert cli_main(["--root", str(tmp_path), "promote"]) == 0
    assert len(storage.load_staging()) == 1
    assert len(storage.load_verified()) == 0


def test_phase4_audit_review_export_and_attach_media(tmp_path: Path) -> None:
    storage = SeafoodStorage(tmp_path)
    storage.initialize()
    bad_record = SeafoodRecord(
        canonical_id="ck-int-solen-brevis",
        category=SeafoodCategory.INTERTIDAL_ESTUARINE,
        familiarity_tier=FamiliarityTier.HYPER_LOCAL_NICHE,
        habitat_type=HabitatType.MUDFLAT_MANGROVE,
        scientific_name="Solen brevis",
        english_name="Short Razor Clam",
        kannada_name_latin=["Maruvai"],
        kannada_name_script=["ಮರುwai"],
        image_path="media/raw_catch/does_not_exist.jpg",
        image_url="https://example.com/missing.jpg",
        license_status=LicenseStatus.CC_BY_SA,
        confidence_score=0.98,
    )
    storage.append_to_staging(bad_record)

    summary = audit_staging_records(storage, verify_urls=False)
    assert summary.cleared_fake_paths == 1
    audited = storage.load_staging()[0]
    assert audited.image_path == ""
    assert "script_needs_speaker_fix" in audited.review_flags
    assert "missing_local_image" in audited.review_flags
    assert audited.confidence_score <= 0.85

    csv_sheet, md_sheet = export_speaker_review_sheet(storage)
    assert csv_sheet.exists()
    assert md_sheet.exists()
    assert "ck-int-solen-brevis" in md_sheet.read_text(encoding="utf-8")

    photo_src = tmp_path / "field_photo.jpg"
    photo_src.write_bytes(b"fake-jpeg-bytes")
    updated = attach_local_media(
        storage,
        canonical_id="ck-int-solen-brevis",
        source_file=photo_src,
        photo_stage=PhotoStage.MARKET,
        license_status=LicenseStatus.PERMISSION_GRANTED,
        attribution="Field collector (Mangaluru)",
        consent_notes="Verbal consent at Bunder market",
    )
    assert updated.image_path == "media/market/ck-int-solen-brevis.jpg"
    assert (tmp_path / updated.image_path).exists()
    assert (storage.data_dir / "media_manifest.csv").exists()


def test_build_site_and_phase5_exports(tmp_path: Path) -> None:
    storage = SeafoodStorage(tmp_path)
    storage.initialize()
    record = SeafoodRecord(
        canonical_id="ck-fin-rastrelliger-kanagurta",
        category=SeafoodCategory.FINFISH,
        familiarity_tier=FamiliarityTier.WIDELY_KNOWN_ICON,
        habitat_type=HabitatType.MARINE_PELAGIC,
        scientific_name="Rastrelliger kanagurta",
        english_name="Indian Mackerel",
        konkani_name_latin=["Bangdo"],
        konkani_name_script=["बांगडो"],
        image_url="https://commons.wikimedia.org/wiki/File:Rastrelliger_kanagurta_JEG.jpg",
        license_status=LicenseStatus.CC_BY_SA,
        review_status=ReviewStatus.VERIFIED,
    )
    storage.save_verified([record])

    site_json = build_pages_data(storage)
    assert site_json.exists()
    content = site_json.read_text(encoding="utf-8")
    assert "Rastrelliger kanagurta" in content
    assert "बांगडो" in content

    json_path, sqlite_path = export_study_dataset(storage)
    assert json_path.exists()
    assert sqlite_path.exists()
