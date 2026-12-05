"""Agent 4: Auditor & Gatekeeper Agent."""

from __future__ import annotations

import re
from pathlib import Path

from ck_seafood.schemas import (
    AuditorGatekeeperOutput,
    LicenseStatus,
    MediaRightsOutput,
    ReviewStatus,
    SeafoodRecord,
    SeedSpeciesInput,
    TaxonomyHabitatOutput,
    TrilingualCulinaryOutput,
    VERIFIED_LICENSES,
    make_canonical_id,
)
from ck_seafood.storage import SeafoodStorage

_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")
_PLACEHOLDER_URL_RE = re.compile(r"(1234567|example\.com|placeholder)", re.IGNORECASE)


def has_mixed_latin_in_scripts(scripts: list[str]) -> bool:
    """Detect accidental Latin characters inside native Kannada/Devanagari strings."""
    return any(bool(_ASCII_LETTER_RE.search(item)) for item in scripts)


def compute_confidence_score(
    taxonomy: TaxonomyHabitatOutput,
    trilingual: TrilingualCulinaryOutput,
    media: MediaRightsOutput,
    review_flags: list[str],
) -> float:
    """Compute a conservative confidence score in [0.0, 1.0]."""
    score = 0.20  # Base validated schema

    # Taxonomy & references (up to +0.30)
    if taxonomy.scientific_name and not taxonomy.scientific_name.lower().endswith("sp."):
        score += 0.15
    if taxonomy.source_urls:
        score += 0.10
    if not taxonomy.taxonomy_ambiguity_flag:
        score += 0.05

    # Trilingual coverage (up to +0.35)
    for block in (trilingual.kannada, trilingual.konkani, trilingual.tulu):
        if block.attested and block.latin_names:
            score += 0.06
        if block.attested and block.native_script_names and not has_mixed_latin_in_scripts(block.native_script_names):
            score += 0.03
    if trilingual.culinary_uses:
        score += 0.04
    if trilingual.source_urls:
        score += 0.04

    # Media & rights (up to +0.15)
    if media.primary_image_url or media.primary_image_path:
        score += 0.05
    if media.license_status in VERIFIED_LICENSES and not media.species_mismatch_flag:
        score += 0.10

    # Conservative penalties for unresolved flags
    if "duplicate_record" in review_flags:
        score = min(score, 0.25)
    if "script_needs_speaker_fix" in review_flags:
        score -= 0.08
    if "unverified_image_url" in review_flags:
        score = min(score, 0.85)
    if media.license_status == LicenseStatus.ALL_RIGHTS_RESERVED_DO_NOT_USE:
        score -= 0.10

    return round(max(0.0, min(1.0, score)), 3)


def collect_review_flags(
    taxonomy: TaxonomyHabitatOutput,
    trilingual: TrilingualCulinaryOutput,
    media: MediaRightsOutput,
    *,
    local_image_exists: bool = False,
    image_url_verified: bool = False,
) -> list[str]:
    """Generate deterministic review flags for Phase 4 human/speaker review."""
    flags: list[str] = []

    if taxonomy.taxonomy_ambiguity_flag or taxonomy.scientific_name.lower().endswith("sp."):
        flags.append("taxonomy_ambiguity")
    if not taxonomy.source_urls:
        flags.append("missing_taxonomy_sources")
    elif any(_PLACEHOLDER_URL_RE.search(url) for url in taxonomy.source_urls):
        flags.append("suspicious_source_url")

    for lang_label, block in (
        ("kannada", trilingual.kannada),
        ("konkani", trilingual.konkani),
        ("tulu", trilingual.tulu),
    ):
        if not block.attested or not block.latin_names:
            flags.append(f"missing_{lang_label}_name")
        elif not block.native_script_names:
            flags.append(f"missing_{lang_label}_script")
        elif has_mixed_latin_in_scripts(block.native_script_names):
            flags.append("script_needs_speaker_fix")

    if not trilingual.culinary_uses:
        flags.append("missing_culinary_uses")
    if not trilingual.source_urls:
        flags.append("missing_linguistic_sources")
    elif any(_PLACEHOLDER_URL_RE.search(url) for url in trilingual.source_urls):
        flags.append("suspicious_source_url")

    if not (media.primary_image_url or local_image_exists):
        flags.append("missing_image")
    if media.primary_image_url and not image_url_verified:
        flags.append("unverified_image_url")
    if media.license_status not in VERIFIED_LICENSES:
        flags.append("unclear_image_rights")
    if media.species_mismatch_flag:
        flags.append("species_mismatch_risk")

    # Deduplicate preserving order
    return list(dict.fromkeys(flags))


def audit_existing_record(
    record: SeafoodRecord,
    root_dir: Path,
    *,
    verified_image_urls: set[str] | None = None,
    broken_image_urls: set[str] | None = None,
) -> SeafoodRecord:
    """Re-run deterministic quality checks on an existing staged record."""
    flags = [
        f
        for f in record.review_flags
        if f
        not in {
            "script_needs_speaker_fix",
            "missing_local_image",
            "unverified_image_url",
            "broken_image_url",
            "suspicious_source_url",
        }
    ]

    if any(
        has_mixed_latin_in_scripts(scripts)
        for scripts in (
            record.kannada_name_script,
            record.konkani_name_script,
            record.tulu_name_script,
        )
    ):
        flags.append("script_needs_speaker_fix")

    if any(_PLACEHOLDER_URL_RE.search(url) for url in record.source_urls):
        flags.append("suspicious_source_url")

    clean_image_path = record.image_path
    if clean_image_path:
        resolved = root_dir / clean_image_path
        if not resolved.exists():
            clean_image_path = ""
            flags.append("missing_local_image")

    license_status = record.license_status
    if record.image_url:
        if broken_image_urls and record.image_url in broken_image_urls:
            flags.append("broken_image_url")
            license_status = LicenseStatus.UNCLEAR_NEEDS_REVIEW
        elif not verified_image_urls or record.image_url not in verified_image_urls:
            flags.append("unverified_image_url")

    deduped_flags = list(dict.fromkeys(flags))
    new_conf = record.confidence_score
    if "script_needs_speaker_fix" in deduped_flags:
        new_conf = min(new_conf, 0.85)
    if "broken_image_url" in deduped_flags:
        new_conf = min(new_conf, 0.70)
    elif "unverified_image_url" in deduped_flags:
        new_conf = min(new_conf, 0.85)
    if not clean_image_path and not record.image_url and "missing_image" not in deduped_flags:
        deduped_flags.append("missing_image")

    return record.model_copy(
        update={
            "image_path": clean_image_path,
            "license_status": license_status,
            "review_flags": deduped_flags,
            "confidence_score": round(max(0.0, min(1.0, new_conf)), 3),
        }
    )


class AuditorGatekeeperAgent:
    """Validates fields, checks duplicates, scores confidence, and writes to staging CSV."""

    def __init__(self, storage: SeafoodStorage) -> None:
        self.storage = storage

    def run(
        self,
        seed: SeedSpeciesInput,
        taxonomy: TaxonomyHabitatOutput,
        trilingual: TrilingualCulinaryOutput,
        media: MediaRightsOutput,
    ) -> AuditorGatekeeperOutput:
        canonical_id = make_canonical_id(
            category=taxonomy.category,
            scientific_name=taxonomy.scientific_name,
            fallback_hint=seed.seed_name,
        )

        # Only keep image_path if the file actually exists on disk
        verified_local_path = ""
        if media.primary_image_path:
            candidate_path = self.storage.root_dir / media.primary_image_path
            if candidate_path.exists():
                verified_local_path = media.primary_image_path

        review_flags = collect_review_flags(
            taxonomy,
            trilingual,
            media,
            local_image_exists=bool(verified_local_path),
            image_url_verified=False,
        )
        combined_sources = [*taxonomy.source_urls, *trilingual.source_urls]
        notes_parts = [
            part
            for part in (
                trilingual.missing_language_notes.strip(),
                media.rights_notes.strip(),
                seed.notes.strip(),
            )
            if part
        ]

        draft_record = SeafoodRecord(
            canonical_id=canonical_id,
            category=taxonomy.category,
            familiarity_tier=seed.familiarity_tier,
            habitat_type=taxonomy.habitat_type,
            processing_forms=taxonomy.processing_forms,
            scientific_name=taxonomy.scientific_name,
            english_name=taxonomy.english_name,
            districts=taxonomy.districts,
            seasonality=taxonomy.seasonality,
            taxonomy_ambiguity_flag=taxonomy.taxonomy_ambiguity_flag,
            taxonomy_notes=taxonomy.taxonomy_notes,
            kannada_name_latin=trilingual.kannada.latin_names,
            kannada_name_script=trilingual.kannada.native_script_names,
            konkani_name_latin=trilingual.konkani.latin_names,
            konkani_name_script=trilingual.konkani.native_script_names,
            tulu_name_latin=trilingual.tulu.latin_names,
            tulu_name_script=trilingual.tulu.native_script_names,
            dialect_notes=trilingual.dialect_notes,
            culinary_uses=trilingual.culinary_uses,
            source_urls=combined_sources,
            photo_stage=media.photo_stage,
            image_path=verified_local_path,
            image_url=media.primary_image_url,
            license_status=media.license_status,
            attribution=media.attribution,
            confidence_score=0.0,
            review_flags=review_flags,
            review_status=ReviewStatus.PENDING_REVIEW,
            audit_notes=" | ".join(notes_parts),
        )

        duplicate_id = self.storage.find_duplicate(draft_record)
        is_duplicate = duplicate_id is not None
        if is_duplicate:
            review_flags.append("duplicate_record")

        confidence = compute_confidence_score(taxonomy, trilingual, media, review_flags)
        final_record = draft_record.model_copy(
            update={
                "review_flags": review_flags,
                "confidence_score": confidence,
                "review_status": ReviewStatus.PENDING_REVIEW,
            }
        )

        if is_duplicate:
            return AuditorGatekeeperOutput(
                record=final_record,
                is_duplicate=True,
                duplicate_of_id=duplicate_id or "",
                saved_to_staging=False,
                audit_summary=f"Skipped duplicate of existing record '{duplicate_id}'.",
            )

        self.storage.append_to_staging(final_record)
        return AuditorGatekeeperOutput(
            record=final_record,
            is_duplicate=False,
            duplicate_of_id="",
            saved_to_staging=True,
            audit_summary=(
                f"Staged '{final_record.canonical_id}' "
                f"(confidence={final_record.confidence_score:.3f}, "
                f"flags={len(final_record.review_flags)})."
            ),
        )
