"""CSV storage, media directory initialization, duplicate checks, and promotion."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from ck_seafood.schemas import (
    PhotoStage,
    ReviewStatus,
    SeafoodRecord,
    SeedSpeciesInput,
    VERIFIED_LICENSES,
)


def normalize_key(value: str) -> str:
    """Normalize scientific or common names for conservative duplicate matching."""
    return " ".join(value.strip().lower().split())


@dataclass
class PromotionResult:
    """Summary of promoting verified rows from staging to verified CSV."""

    promoted_ids: list[str]
    skipped_unapproved_ids: list[str]
    skipped_blocked_ids: list[tuple[str, str]]
    already_verified_ids: list[str]


class SeafoodStorage:
    """Manages data/staging_seafood.csv, data/verified_seafood.csv, and media/ folders."""

    def __init__(self, root_dir: Path | str) -> None:
        self.root_dir = Path(root_dir)
        self.data_dir = self.root_dir / "data"
        self.media_dir = self.root_dir / "media"
        self.staging_csv = self.data_dir / "staging_seafood.csv"
        self.verified_csv = self.data_dir / "verified_seafood.csv"
        self.seed_csv = self.data_dir / "seed_species.csv"

    def initialize(self) -> None:
        """Create required directories and empty CSV headers if missing."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        for stage in PhotoStage:
            (self.media_dir / stage.value).mkdir(parents=True, exist_ok=True)
        for csv_path in (self.staging_csv, self.verified_csv):
            if not csv_path.exists():
                self._write_records(csv_path, [])

    def load_staging(self) -> list[SeafoodRecord]:
        return self._read_records(self.staging_csv)

    def load_verified(self) -> list[SeafoodRecord]:
        return self._read_records(self.verified_csv)

    def save_staging(self, records: list[SeafoodRecord]) -> None:
        self.initialize()
        self._write_records(self.staging_csv, records)

    def save_verified(self, records: list[SeafoodRecord]) -> None:
        self.initialize()
        self._write_records(self.verified_csv, records)

    def find_duplicate(self, candidate: SeafoodRecord) -> str | None:
        """Return existing canonical_id if candidate duplicates staging or verified rows."""
        cand_id = normalize_key(candidate.canonical_id)
        cand_sci = normalize_key(candidate.scientific_name)
        cand_eng = normalize_key(candidate.english_name)

        for existing in [*self.load_verified(), *self.load_staging()]:
            if normalize_key(existing.canonical_id) == cand_id:
                return existing.canonical_id
            if cand_sci and not cand_sci.endswith("sp.") and normalize_key(existing.scientific_name) == cand_sci:
                return existing.canonical_id
            if cand_sci and cand_eng and normalize_key(existing.english_name) == cand_eng and normalize_key(existing.scientific_name) == cand_sci:
                return existing.canonical_id
        return None

    def append_to_staging(self, record: SeafoodRecord) -> None:
        """Append a pending_review record to staging_seafood.csv."""
        if record.review_status == ReviewStatus.VERIFIED:
            raise ValueError("Gatekeeper violation: AI drafts cannot enter staging as 'verified'.")
        records = self.load_staging()
        records.append(record)
        self.save_staging(records)

    def promote_verified_rows(self) -> PromotionResult:
        """Move human-approved rows from staging_seafood.csv to verified_seafood.csv."""
        staging_rows = self.load_staging()
        verified_rows = self.load_verified()
        verified_ids = {r.canonical_id for r in verified_rows}

        promoted: list[str] = []
        skipped_unapproved: list[str] = []
        skipped_blocked: list[tuple[str, str]] = []
        already_verified: list[str] = []
        remaining_staging: list[SeafoodRecord] = []

        for row in staging_rows:
            if row.review_status != ReviewStatus.VERIFIED:
                skipped_unapproved.append(row.canonical_id)
                remaining_staging.append(row)
                continue

            if row.canonical_id in verified_ids:
                already_verified.append(row.canonical_id)
                remaining_staging.append(row)
                continue

            if row.license_status not in VERIFIED_LICENSES:
                skipped_blocked.append(
                    (row.canonical_id, f"unverified_license:{row.license_status.value}")
                )
                remaining_staging.append(row)
                continue

            if not (row.image_path or row.image_url):
                skipped_blocked.append((row.canonical_id, "missing_media_path_or_url"))
                remaining_staging.append(row)
                continue

            if row.image_path and not (self.root_dir / row.image_path).exists():
                skipped_blocked.append((row.canonical_id, f"missing_local_file:{row.image_path}"))
                remaining_staging.append(row)
                continue

            verified_rows.append(row)
            verified_ids.add(row.canonical_id)
            promoted.append(row.canonical_id)

        self.save_verified(verified_rows)
        self.save_staging(remaining_staging)
        return PromotionResult(
            promoted_ids=promoted,
            skipped_unapproved_ids=skipped_unapproved,
            skipped_blocked_ids=skipped_blocked,
            already_verified_ids=already_verified,
        )

    def load_seed_species(self, path: Path | str | None = None) -> list[SeedSpeciesInput]:
        """Load seed species CSV ordered as listed (least -> most known)."""
        target = Path(path) if path else self.seed_csv
        if not target.exists():
            return []
        seeds: list[SeedSpeciesInput] = []
        with target.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                if not row.get("seed_name", "").strip():
                    continue
                raw_districts = [d.strip() for d in row.get("target_districts", "DK|Udupi|UK").split("|") if d.strip()]
                seeds.append(
                    SeedSpeciesInput(
                        seed_name=row["seed_name"].strip(),
                        category=row["category"].strip(),
                        familiarity_tier=row["familiarity_tier"].strip(),
                        known_scientific_name=row.get("known_scientific_name", "").strip(),
                        target_districts=raw_districts or ["DK", "Udupi", "UK"],
                        notes=row.get("notes", "").strip(),
                    )
                )
        return seeds

    @staticmethod
    def _read_records(csv_path: Path) -> list[SeafoodRecord]:
        if not csv_path.exists():
            return []
        records: list[SeafoodRecord] = []
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                if not row.get("canonical_id", "").strip():
                    continue
                records.append(SeafoodRecord.from_csv_row(row))
        return records

    @staticmethod
    def _write_records(csv_path: Path, records: list[SeafoodRecord]) -> None:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(SeafoodRecord.CSV_COLUMNS))
            writer.writeheader()
            for record in records:
                writer.writerow(record.to_csv_row())
