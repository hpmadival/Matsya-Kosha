"""Pydantic v2 schemas for the Coastal Karnataka Trilingual Seafood Database."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import ClassVar

from pydantic import BaseModel, Field, field_validator


class SeafoodCategory(str, Enum):
    FINFISH = "finfish"
    PRAWNS = "prawns"
    CRABS = "crabs"
    CLAMS_MUSSELS = "clams_mussels"
    SQUID_CUTTLEFISH = "squid_cuttlefish"
    INTERTIDAL_ESTUARINE = "intertidal_estuarine"


class FamiliarityTier(str, Enum):
    HYPER_LOCAL_NICHE = "hyper_local_niche"
    REGIONAL_STAPLE = "regional_staple"
    WIDELY_KNOWN_ICON = "widely_known_icon"


class HabitatType(str, Enum):
    MARINE_PELAGIC = "marine_pelagic"
    MARINE_DEMERSAL = "marine_demersal"
    ESTUARINE = "estuarine"
    INTERTIDAL_ROCKY = "intertidal_rocky"
    MUDFLAT_MANGROVE = "mudflat_mangrove"
    BRACKISH_RIVER_MOUTH = "brackish_river_mouth"
    REEF_COASTAL = "reef_coastal"


class ProcessingForm(str, Enum):
    FRESH = "fresh"
    DRIED = "dried"
    SALTED = "salted"


class District(str, Enum):
    DK = "DK"
    UDUPI = "Udupi"
    UK = "UK"


class PhotoStage(str, Enum):
    RAW_CATCH = "raw_catch"
    MARKET = "market"
    DISH = "dish"


class LicenseStatus(str, Enum):
    CC0 = "cc0"
    CC_BY = "cc_by"
    CC_BY_SA = "cc_by_sa"
    PUBLIC_DOMAIN = "public_domain"
    PERMISSION_GRANTED = "permission_granted"
    UNCLEAR_NEEDS_REVIEW = "unclear_needs_review"
    ALL_RIGHTS_RESERVED_DO_NOT_USE = "all_rights_reserved_do_not_use"


class ReviewStatus(str, Enum):
    PENDING_REVIEW = "pending_review"
    NEEDS_SPEAKER_CHECK = "needs_speaker_check"
    NEEDS_MEDIA_REPLACEMENT = "needs_media_replacement"
    VERIFIED = "verified"
    REJECTED = "rejected"


VERIFIED_LICENSES: frozenset[LicenseStatus] = frozenset(
    {
        LicenseStatus.CC0,
        LicenseStatus.CC_BY,
        LicenseStatus.CC_BY_SA,
        LicenseStatus.PUBLIC_DOMAIN,
        LicenseStatus.PERMISSION_GRANTED,
    }
)

_CATEGORY_PREFIX: dict[SeafoodCategory, str] = {
    SeafoodCategory.FINFISH: "fin",
    SeafoodCategory.PRAWNS: "prw",
    SeafoodCategory.CRABS: "crb",
    SeafoodCategory.CLAMS_MUSSELS: "clm",
    SeafoodCategory.SQUID_CUTTLEFISH: "sqd",
    SeafoodCategory.INTERTIDAL_ESTUARINE: "int",
}


def slugify_name(text: str) -> str:
    """Convert a species or local name into an ASCII lowercase slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned or "unknown"


def make_canonical_id(category: SeafoodCategory, scientific_name: str, fallback_hint: str = "") -> str:
    """Build a deterministic canonical ID for a seafood taxon."""
    prefix = _CATEGORY_PREFIX.get(category, "sea")
    base = scientific_name.strip() or fallback_hint.strip() or "unknown"
    return f"ck-{prefix}-{slugify_name(base)}"


def _split_pipe(value: str) -> list[str]:
    if not value or not value.strip():
        return []
    return [part.strip() for part in value.split("|") if part.strip()]


def _join_pipe(values: list[str]) -> str:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in values:
        cleaned = item.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return " | ".join(ordered)


class SeedSpeciesInput(BaseModel):
    """Input seed row to start the 4-agent research pipeline."""

    seed_name: str = Field(..., description="Local, English, or scientific starting hint.")
    category: SeafoodCategory
    familiarity_tier: FamiliarityTier
    known_scientific_name: str = Field(default="", description="Optional known scientific name.")
    target_districts: list[District] = Field(
        default_factory=lambda: [District.DK, District.UDUPI, District.UK]
    )
    notes: str = Field(default="", description="Optional collector or dialect context.")


class TaxonomyHabitatOutput(BaseModel):
    """Structured output from Agent 1: Taxonomy & Habitat Agent."""

    scientific_name: str = Field(..., description="Accepted binomial scientific name (or 'sp.' if unresolved).")
    english_name: str = Field(..., description="Standard English common name.")
    category: SeafoodCategory
    habitat_type: HabitatType
    processing_forms: list[ProcessingForm] = Field(
        default_factory=lambda: [ProcessingForm.FRESH]
    )
    districts: list[District] = Field(
        default_factory=lambda: [District.DK, District.UDUPI, District.UK]
    )
    seasonality: str = Field(
        default="",
        description="Peak catch months / monsoon vs post-monsoon availability in Coastal Karnataka.",
    )
    taxonomy_ambiguity_flag: bool = Field(
        default=False,
        description="True if multiple closely related species share local names or ID is uncertain.",
    )
    taxonomy_notes: str = Field(
        default="",
        description="Reference notes, synonyms, or disambiguation details.",
    )
    source_urls: list[str] = Field(
        default_factory=list,
        description="Authoritative fisheries/taxonomy URLs (FishBase, WoRMS, CMFRI, SeaLifeBase).",
    )


class LanguageNameBlock(BaseModel):
    """Attested names in one coastal language. Leave empty rather than inventing."""

    latin_names: list[str] = Field(
        default_factory=list,
        description="Romanized/Latin transliterations actually attested in sources.",
    )
    native_script_names: list[str] = Field(
        default_factory=list,
        description="Names in native script (Kannada/Devanagari) only if attested.",
    )
    attested: bool = Field(
        default=False,
        description="False if no reliable attested name was found for this language.",
    )


class TrilingualCulinaryOutput(BaseModel):
    """Structured output from Agent 2: Trilingual & Culinary Agent."""

    kannada: LanguageNameBlock = Field(default_factory=LanguageNameBlock)
    konkani: LanguageNameBlock = Field(default_factory=LanguageNameBlock)
    tulu: LanguageNameBlock = Field(default_factory=LanguageNameBlock)
    dialect_notes: str = Field(
        default="",
        description="District-level variations (e.g. Karwar/UK vs Kundapura/Udupi vs Mangaluru/DK).",
    )
    culinary_uses: list[str] = Field(
        default_factory=list,
        description="Traditional coastal preparations (e.g. pulimunchi, gassi, sukka, fry, dried/masala).",
    )
    source_urls: list[str] = Field(
        default_factory=list,
        description="URLs supporting the linguistic and culinary entries.",
    )
    missing_language_notes: str = Field(
        default="",
        description="Explicitly note any language/dialect gaps where translations were not invented.",
    )


class MediaCandidate(BaseModel):
    """Candidate image metadata collected by Agent 3."""

    image_url: str = Field(default="", description="Direct or page URL of candidate image.")
    photo_stage: PhotoStage = Field(default=PhotoStage.RAW_CATCH)
    license_status: LicenseStatus = Field(default=LicenseStatus.UNCLEAR_NEEDS_REVIEW)
    attribution: str = Field(default="", description="Author/source attribution string.")
    species_match_uncertain: bool = Field(
        default=True,
        description="True if visual species identity needs expert verification.",
    )
    notes: str = Field(default="")


class MediaRightsOutput(BaseModel):
    """Structured output from Agent 3: Media & Rights Agent."""

    primary_image_url: str = Field(default="")
    primary_image_path: str = Field(
        default="",
        description="Local relative path under media/raw_catch/, media/market/, or media/dish/ once downloaded.",
    )
    photo_stage: PhotoStage = Field(default=PhotoStage.RAW_CATCH)
    license_status: LicenseStatus = Field(default=LicenseStatus.UNCLEAR_NEEDS_REVIEW)
    attribution: str = Field(default="")
    species_mismatch_flag: bool = Field(default=False)
    rights_notes: str = Field(default="")
    candidates: list[MediaCandidate] = Field(default_factory=list)


class SeafoodRecord(BaseModel):
    """Canonical record persisted to staging_seafood.csv and verified_seafood.csv."""

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "canonical_id",
        "category",
        "familiarity_tier",
        "habitat_type",
        "processing_forms",
        "scientific_name",
        "english_name",
        "districts",
        "seasonality",
        "taxonomy_ambiguity_flag",
        "taxonomy_notes",
        "kannada_name_latin",
        "kannada_name_script",
        "konkani_name_latin",
        "konkani_name_script",
        "tulu_name_latin",
        "tulu_name_script",
        "dialect_notes",
        "culinary_uses",
        "source_urls",
        "photo_stage",
        "image_path",
        "image_url",
        "license_status",
        "attribution",
        "confidence_score",
        "review_flags",
        "review_status",
        "audit_notes",
        "updated_at",
    )

    canonical_id: str
    category: SeafoodCategory
    familiarity_tier: FamiliarityTier
    habitat_type: HabitatType
    processing_forms: list[ProcessingForm] = Field(default_factory=lambda: [ProcessingForm.FRESH])
    scientific_name: str
    english_name: str
    districts: list[District] = Field(default_factory=list)
    seasonality: str = ""
    taxonomy_ambiguity_flag: bool = False
    taxonomy_notes: str = ""
    kannada_name_latin: list[str] = Field(default_factory=list)
    kannada_name_script: list[str] = Field(default_factory=list)
    konkani_name_latin: list[str] = Field(default_factory=list)
    konkani_name_script: list[str] = Field(default_factory=list)
    tulu_name_latin: list[str] = Field(default_factory=list)
    tulu_name_script: list[str] = Field(default_factory=list)
    dialect_notes: str = ""
    culinary_uses: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    photo_stage: PhotoStage = PhotoStage.RAW_CATCH
    image_path: str = ""
    image_url: str = ""
    license_status: LicenseStatus = LicenseStatus.UNCLEAR_NEEDS_REVIEW
    attribution: str = ""
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    review_flags: list[str] = Field(default_factory=list)
    review_status: ReviewStatus = ReviewStatus.PENDING_REVIEW
    audit_notes: str = ""
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    @field_validator("confidence_score")
    @classmethod
    def _round_confidence(cls, value: float) -> float:
        return round(float(value), 3)

    def to_csv_row(self) -> dict[str, str]:
        """Serialize this record into a flat CSV dict matching CSV_COLUMNS."""
        return {
            "canonical_id": self.canonical_id,
            "category": self.category.value,
            "familiarity_tier": self.familiarity_tier.value,
            "habitat_type": self.habitat_type.value,
            "processing_forms": _join_pipe([p.value for p in self.processing_forms]),
            "scientific_name": self.scientific_name,
            "english_name": self.english_name,
            "districts": _join_pipe([d.value for d in self.districts]),
            "seasonality": self.seasonality,
            "taxonomy_ambiguity_flag": str(self.taxonomy_ambiguity_flag).lower(),
            "taxonomy_notes": self.taxonomy_notes,
            "kannada_name_latin": _join_pipe(self.kannada_name_latin),
            "kannada_name_script": _join_pipe(self.kannada_name_script),
            "konkani_name_latin": _join_pipe(self.konkani_name_latin),
            "konkani_name_script": _join_pipe(self.konkani_name_script),
            "tulu_name_latin": _join_pipe(self.tulu_name_latin),
            "tulu_name_script": _join_pipe(self.tulu_name_script),
            "dialect_notes": self.dialect_notes,
            "culinary_uses": _join_pipe(self.culinary_uses),
            "source_urls": _join_pipe(self.source_urls),
            "photo_stage": self.photo_stage.value,
            "image_path": self.image_path,
            "image_url": self.image_url,
            "license_status": self.license_status.value,
            "attribution": self.attribution,
            "confidence_score": f"{self.confidence_score:.3f}",
            "review_flags": _join_pipe(self.review_flags),
            "review_status": self.review_status.value,
            "audit_notes": self.audit_notes,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_csv_row(cls, row: dict[str, str]) -> SeafoodRecord:
        """Parse and validate a CSV row back into a SeafoodRecord."""
        raw_forms = _split_pipe(row.get("processing_forms", ""))
        raw_districts = _split_pipe(row.get("districts", ""))
        return cls(
            canonical_id=row["canonical_id"].strip(),
            category=SeafoodCategory(row["category"].strip()),
            familiarity_tier=FamiliarityTier(row["familiarity_tier"].strip()),
            habitat_type=HabitatType(row["habitat_type"].strip()),
            processing_forms=[ProcessingForm(x) for x in raw_forms] or [ProcessingForm.FRESH],
            scientific_name=row["scientific_name"].strip(),
            english_name=row["english_name"].strip(),
            districts=[District(x) for x in raw_districts],
            seasonality=row.get("seasonality", "").strip(),
            taxonomy_ambiguity_flag=row.get("taxonomy_ambiguity_flag", "").strip().lower() == "true",
            taxonomy_notes=row.get("taxonomy_notes", "").strip(),
            kannada_name_latin=_split_pipe(row.get("kannada_name_latin", "")),
            kannada_name_script=_split_pipe(row.get("kannada_name_script", "")),
            konkani_name_latin=_split_pipe(row.get("konkani_name_latin", "")),
            konkani_name_script=_split_pipe(row.get("konkani_name_script", "")),
            tulu_name_latin=_split_pipe(row.get("tulu_name_latin", "")),
            tulu_name_script=_split_pipe(row.get("tulu_name_script", "")),
            dialect_notes=row.get("dialect_notes", "").strip(),
            culinary_uses=_split_pipe(row.get("culinary_uses", "")),
            source_urls=_split_pipe(row.get("source_urls", "")),
            photo_stage=PhotoStage(row.get("photo_stage", PhotoStage.RAW_CATCH.value).strip() or PhotoStage.RAW_CATCH.value),
            image_path=row.get("image_path", "").strip(),
            image_url=row.get("image_url", "").strip(),
            license_status=LicenseStatus(
                row.get("license_status", LicenseStatus.UNCLEAR_NEEDS_REVIEW.value).strip()
                or LicenseStatus.UNCLEAR_NEEDS_REVIEW.value
            ),
            attribution=row.get("attribution", "").strip(),
            confidence_score=float(row.get("confidence_score", "0.0") or 0.0),
            review_flags=_split_pipe(row.get("review_flags", "")),
            review_status=ReviewStatus(
                row.get("review_status", ReviewStatus.PENDING_REVIEW.value).strip()
                or ReviewStatus.PENDING_REVIEW.value
            ),
            audit_notes=row.get("audit_notes", "").strip(),
            updated_at=row.get("updated_at", "").strip()
            or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )


class AuditorGatekeeperOutput(BaseModel):
    """Structured output from Agent 4: Auditor & Gatekeeper Agent."""

    record: SeafoodRecord
    is_duplicate: bool = False
    duplicate_of_id: str = ""
    saved_to_staging: bool = False
    audit_summary: str = ""
