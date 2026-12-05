"""Phase 4 tools: staging audit, URL check, speaker review sheets, and media manifest."""

from __future__ import annotations

import csv
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ck_seafood.agents.auditor_agent import audit_existing_record
from ck_seafood.schemas import (
    LicenseStatus,
    PhotoStage,
    ReviewStatus,
    SeafoodRecord,
    VERIFIED_LICENSES,
)
from ck_seafood.storage import SeafoodStorage

SPEAKER_REVIEW_COLUMNS: tuple[str, ...] = (
    "canonical_id",
    "familiarity_tier",
    "category",
    "scientific_name",
    "english_name",
    "districts",
    "ai_kannada_latin",
    "ai_kannada_script",
    "verified_kannada",
    "ai_konkani_latin",
    "ai_konkani_script",
    "verified_konkani",
    "ai_tulu_latin",
    "ai_tulu_script",
    "verified_tulu",
    "ai_dialect_notes",
    "dialect_corrections",
    "ai_culinary_uses",
    "culinary_corrections",
    "review_flags",
    "image_path",
    "image_url",
    "license_status",
    "informant_name_district",
    "photo_consent_notes",
    "reviewer_decision",
)

MEDIA_MANIFEST_COLUMNS: tuple[str, ...] = (
    "canonical_id",
    "scientific_name",
    "photo_stage",
    "image_path",
    "license_status",
    "attribution",
    "consent_notes",
    "recorded_at",
)


@dataclass
class AuditSummary:
    total_records: int
    records_with_flags: int
    cleared_fake_paths: int
    broken_urls: list[str]


def check_image_urls(urls: list[str], timeout: float = 8.0) -> tuple[set[str], set[str]]:
    """Verify HTTP reachability of candidate image URLs."""
    import requests

    verified: set[str] = set()
    broken: set[str] = set()
    headers = {"User-Agent": "CoastalKarnatakaSeafoodStudy/0.1 (research-audit)"}

    for url in dict.fromkeys(u.strip() for u in urls if u.strip()):
        try:
            resp = requests.head(url, allow_redirects=True, timeout=timeout, headers=headers)
            if resp.status_code == 405:
                resp = requests.get(url, stream=True, timeout=timeout, headers=headers)
            if 200 <= resp.status_code < 400:
                verified.add(url)
            else:
                broken.add(url)
        except Exception:
            broken.add(url)
    return verified, broken


def audit_staging_records(storage: SeafoodStorage, *, verify_urls: bool = False) -> AuditSummary:
    """Run deterministic quality checks across all rows in staging_seafood.csv."""
    records = storage.load_staging()
    verified_urls: set[str] = set()
    broken_urls: set[str] = set()
    if verify_urls:
        candidate_urls = [r.image_url for r in records if r.image_url]
        verified_urls, broken_urls = check_image_urls(candidate_urls)

    cleared_paths = 0
    audited: list[SeafoodRecord] = []
    for rec in records:
        had_path = bool(rec.image_path)
        updated = audit_existing_record(
            rec,
            storage.root_dir,
            verified_image_urls=verified_urls if verify_urls else None,
            broken_image_urls=broken_urls if verify_urls else None,
        )
        if had_path and not updated.image_path:
            cleared_paths += 1
        audited.append(updated)

    storage.save_staging(audited)
    return AuditSummary(
        total_records=len(audited),
        records_with_flags=sum(1 for r in audited if r.review_flags),
        cleared_fake_paths=cleared_paths,
        broken_urls=sorted(broken_urls),
    )


def export_speaker_review_sheet(storage: SeafoodStorage) -> tuple[Path, Path]:
    """Export editable CSV and readable Markdown review sheets for Phase 4 speakers."""
    storage.initialize()
    records = storage.load_staging()
    csv_out = storage.data_dir / "speaker_review_sheet.csv"
    md_out = storage.data_dir / "speaker_review_sheet.md"

    with csv_out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SPEAKER_REVIEW_COLUMNS))
        writer.writeheader()
        for rec in records:
            writer.writerow(
                {
                    "canonical_id": rec.canonical_id,
                    "familiarity_tier": rec.familiarity_tier.value,
                    "category": rec.category.value,
                    "scientific_name": rec.scientific_name,
                    "english_name": rec.english_name,
                    "districts": " | ".join(d.value for d in rec.districts),
                    "ai_kannada_latin": " | ".join(rec.kannada_name_latin),
                    "ai_kannada_script": " | ".join(rec.kannada_name_script),
                    "verified_kannada": "",
                    "ai_konkani_latin": " | ".join(rec.konkani_name_latin),
                    "ai_konkani_script": " | ".join(rec.konkani_name_script),
                    "verified_konkani": "",
                    "ai_tulu_latin": " | ".join(rec.tulu_name_latin),
                    "ai_tulu_script": " | ".join(rec.tulu_name_script),
                    "verified_tulu": "",
                    "ai_dialect_notes": rec.dialect_notes,
                    "dialect_corrections": "",
                    "ai_culinary_uses": " | ".join(rec.culinary_uses),
                    "culinary_corrections": "",
                    "review_flags": " | ".join(rec.review_flags),
                    "image_path": rec.image_path,
                    "image_url": rec.image_url,
                    "license_status": rec.license_status.value,
                    "informant_name_district": "",
                    "photo_consent_notes": "",
                    "reviewer_decision": rec.review_status.value,
                }
            )

    lines = [
        "# Phase 4 Native-Speaker & Market Informant Review Sheet",
        "",
        f"Total staged records: **{len(records)}**",
        "",
        "For each entry, please confirm or correct Kannada, Konkani, and Tulu names/scripts, "
        "district dialect differences (DK / Udupi / UK), and replace flagged images with field/market photos.",
        "",
    ]
    for idx, rec in enumerate(records, start=1):
        flags_str = ", ".join(f"`{f}`" for f in rec.review_flags) or "None"
        lines.extend(
            [
                f"## {idx}. {rec.english_name} (*{rec.scientific_name}*) — `{rec.canonical_id}`",
                f"- **Tier / Category:** `{rec.familiarity_tier.value}` / `{rec.category.value}`",
                f"- **Confidence:** `{rec.confidence_score:.3f}` | **Flags:** {flags_str}",
                f"- **Kannada:** {' / '.join(rec.kannada_name_latin) or '*(missing)*'} | {' / '.join(rec.kannada_name_script) or '*(missing script)*'}",
                f"- **Konkani:** {' / '.join(rec.konkani_name_latin) or '*(missing)*'} | {' / '.join(rec.konkani_name_script) or '*(missing script)*'}",
                f"- **Tulu:** {' / '.join(rec.tulu_name_latin) or '*(missing)*'} | {' / '.join(rec.tulu_name_script) or '*(missing script)*'}",
                f"- **Dialect Notes:** {rec.dialect_notes or '*(none)*'}",
                f"- **Culinary Uses:** {', '.join(rec.culinary_uses) or '*(none)*'}",
                f"- **Media:** `license={rec.license_status.value}` | `path={rec.image_path or '(none)'}` | `url={rec.image_url or '(none)'}`",
                "",
            ]
        )

    md_out.write_text("\n".join(lines), encoding="utf-8")
    return csv_out, md_out


def attach_local_media(
    storage: SeafoodStorage,
    *,
    canonical_id: str,
    source_file: Path | str,
    photo_stage: PhotoStage,
    license_status: LicenseStatus,
    attribution: str,
    consent_notes: str = "",
) -> SeafoodRecord:
    """Copy a field/market/dish photo into media/<stage>/ and log it in media_manifest.csv."""
    storage.initialize()
    src = Path(source_file)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Source media file not found: {src}")
    if license_status not in VERIFIED_LICENSES:
        raise ValueError(
            f"Media license '{license_status.value}' is not a cleared license for Phase 4 attachment."
        )

    records = storage.load_staging()
    target_index = next((i for i, r in enumerate(records) if r.canonical_id == canonical_id), None)
    if target_index is None:
        raise KeyError(f"canonical_id '{canonical_id}' not found in staging_seafood.csv")

    dest_filename = f"{canonical_id}{src.suffix.lower() or '.jpg'}"
    rel_path = f"media/{photo_stage.value}/{dest_filename}"
    dest_path = storage.root_dir / rel_path
    shutil.copy2(src, dest_path)

    rec = records[target_index]
    remaining_flags = [
        f
        for f in rec.review_flags
        if f
        not in {
            "missing_image",
            "missing_local_image",
            "unclear_image_rights",
            "unverified_image_url",
            "broken_image_url",
            "species_mismatch_risk",
        }
    ]
    updated = rec.model_copy(
        update={
            "photo_stage": photo_stage,
            "image_path": rel_path,
            "license_status": license_status,
            "attribution": attribution.strip(),
            "review_flags": remaining_flags,
        }
    )
    records[target_index] = updated
    storage.save_staging(records)

    manifest_path = storage.data_dir / "media_manifest.csv"
    write_header = not manifest_path.exists()
    with manifest_path.open("a", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(MEDIA_MANIFEST_COLUMNS))
        if write_header:
            writer.writeheader()
        writer.writerow(
            {
                "canonical_id": updated.canonical_id,
                "scientific_name": updated.scientific_name,
                "photo_stage": photo_stage.value,
                "image_path": rel_path,
                "license_status": license_status.value,
                "attribution": attribution.strip(),
                "consent_notes": consent_notes.strip(),
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
    return updated
