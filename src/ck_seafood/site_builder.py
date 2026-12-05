"""Static GitHub Pages site data builder and Phase 5 study dataset exporter."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ck_seafood.schemas import ReviewStatus, SeafoodRecord
from ck_seafood.storage import SeafoodStorage


class CommunityRecipe(BaseModel):
    """Schema for visitor-contributed or curated coastal seafood recipes."""

    recipe_id: str
    canonical_id: str
    title: str
    language_region: str = Field(
        default="Coastal Karnataka",
        description="e.g., Karwar Konkani, Mangaluru Tulu, Kundapura Kannada",
    )
    processing_form: str = Field(default="fresh")
    prep_time_minutes: int | None = None
    ingredients: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    contributor_name: str = Field(default="Community Contributor")
    district: str = Field(default="")
    status: str = Field(default="verified")


def load_community_recipes(storage: SeafoodStorage) -> list[CommunityRecipe]:
    """Load community recipes from data/community_recipes.json if present."""
    recipes_path = storage.data_dir / "community_recipes.json"
    if not recipes_path.exists():
        return []
    raw = json.loads(recipes_path.read_text(encoding="utf-8"))
    return [CommunityRecipe.model_validate(item) for item in raw]


def _merged_records(storage: SeafoodStorage, include_staging: bool = True) -> list[SeafoodRecord]:
    verified = storage.load_verified()
    by_id: dict[str, SeafoodRecord] = {r.canonical_id: r for r in verified}
    if include_staging:
        for rec in storage.load_staging():
            if rec.canonical_id not in by_id:
                by_id[rec.canonical_id] = rec
    return list(by_id.values())


def _record_to_public_dict(record: SeafoodRecord) -> dict[str, Any]:
    return {
        "canonical_id": record.canonical_id,
        "category": record.category.value,
        "familiarity_tier": record.familiarity_tier.value,
        "habitat_type": record.habitat_type.value,
        "processing_forms": [p.value for p in record.processing_forms],
        "scientific_name": record.scientific_name,
        "english_name": record.english_name,
        "districts": [d.value for d in record.districts],
        "seasonality": record.seasonality,
        "taxonomy_ambiguity_flag": record.taxonomy_ambiguity_flag,
        "taxonomy_notes": record.taxonomy_notes,
        "kannada_name_latin": record.kannada_name_latin,
        "kannada_name_script": record.kannada_name_script,
        "konkani_name_latin": record.konkani_name_latin,
        "konkani_name_script": record.konkani_name_script,
        "tulu_name_latin": record.tulu_name_latin,
        "tulu_name_script": record.tulu_name_script,
        "dialect_notes": record.dialect_notes,
        "culinary_uses": record.culinary_uses,
        "source_urls": record.source_urls,
        "photo_stage": record.photo_stage.value,
        "image_path": record.image_path,
        "image_url": record.image_url,
        "license_status": record.license_status.value,
        "attribution": record.attribution,
        "confidence_score": record.confidence_score,
        "review_flags": record.review_flags,
        "review_status": record.review_status.value,
        "audit_notes": record.audit_notes,
        "updated_at": record.updated_at,
        "is_verified": record.review_status == ReviewStatus.VERIFIED,
    }


def build_pages_data(storage: SeafoodStorage, *, include_staging: bool = True) -> Path:
    """Export docs/data/seafood.json and sync local media files to docs/media/."""
    docs_dir = storage.root_dir / "docs"
    docs_data_dir = docs_dir / "data"
    docs_data_dir.mkdir(parents=True, exist_ok=True)

    records = _merged_records(storage, include_staging=include_staging)
    recipes = load_community_recipes(storage)

    # Copy any verified local media files into docs/media/ so GitHub Pages serves them
    for rec in records:
        if rec.image_path:
            src_media = storage.root_dir / rec.image_path
            if src_media.exists() and src_media.is_file():
                dest_media = docs_dir / rec.image_path
                dest_media.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_media, dest_media)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "verified_count": sum(1 for r in records if r.review_status == ReviewStatus.VERIFIED),
        "staging_count": sum(1 for r in records if r.review_status != ReviewStatus.VERIFIED),
        "recipe_count": len(recipes),
        "species": [_record_to_public_dict(r) for r in records],
        "recipes": [r.model_dump() for r in recipes],
    }
    out_path = docs_data_dir / "seafood.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def export_study_dataset(
    storage: SeafoodStorage,
    *,
    include_staging: bool = False,
) -> tuple[Path, Path]:
    """Export Phase 5 JSON and SQLite database artifacts under exports/."""
    exports_dir = storage.root_dir / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    records = _merged_records(storage, include_staging=include_staging)
    recipes = load_community_recipes(storage)

    json_path = exports_dir / "coastal_karnataka_seafood.json"
    json_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "include_staging": include_staging,
        "species_count": len(records),
        "recipe_count": len(recipes),
        "species": [_record_to_public_dict(r) for r in records],
        "recipes": [r.model_dump() for r in recipes],
    }
    json_path.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    sqlite_path = exports_dir / "coastal_karnataka_seafood.sqlite"
    if sqlite_path.exists():
        sqlite_path.unlink()

    conn = sqlite3.connect(sqlite_path)
    try:
        cols_def = ", ".join(f"{col} TEXT" for col in SeafoodRecord.CSV_COLUMNS)
        conn.execute(f"CREATE TABLE seafood ({cols_def})")
        placeholders = ", ".join("?" for _ in SeafoodRecord.CSV_COLUMNS)
        for rec in records:
            row = rec.to_csv_row()
            conn.execute(
                f"INSERT INTO seafood VALUES ({placeholders})",
                [row[col] for col in SeafoodRecord.CSV_COLUMNS],
            )
        conn.execute(
            """
            CREATE TABLE recipes (
                recipe_id TEXT PRIMARY KEY,
                canonical_id TEXT,
                title TEXT,
                language_region TEXT,
                processing_form TEXT,
                prep_time_minutes INTEGER,
                ingredients_json TEXT,
                steps_json TEXT,
                contributor_name TEXT,
                district TEXT,
                status TEXT
            )
            """
        )
        for recipe in recipes:
            conn.execute(
                "INSERT INTO recipes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    recipe.recipe_id,
                    recipe.canonical_id,
                    recipe.title,
                    recipe.language_region,
                    recipe.processing_form,
                    recipe.prep_time_minutes,
                    json.dumps(recipe.ingredients, ensure_ascii=False),
                    json.dumps(recipe.steps, ensure_ascii=False),
                    recipe.contributor_name,
                    recipe.district,
                    recipe.status,
                ],
            )
        conn.commit()
    finally:
        conn.close()

    return json_path, sqlite_path
