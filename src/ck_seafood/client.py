"""Google GenAI structured output client and deterministic mock client."""

from __future__ import annotations

import os
import time
from typing import Protocol, TypeVar

from pydantic import BaseModel

from ck_seafood.schemas import (
    District,
    HabitatType,
    LanguageNameBlock,
    LicenseStatus,
    MediaCandidate,
    MediaRightsOutput,
    PhotoStage,
    ProcessingForm,
    SeafoodCategory,
    TaxonomyHabitatOutput,
    TrilingualCulinaryOutput,
)

TModel = TypeVar("TModel", bound=BaseModel)


class StructuredLLMClient(Protocol):
    """Protocol implemented by live Gemini and offline mock clients."""

    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        schema: type[TModel],
        use_search: bool = False,
    ) -> TModel:
        """Generate a validated Pydantic model instance."""


class GeminiStructuredClient:
    """Wrapper around google-genai for Pydantic structured outputs and optional search."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        temperature: float = 0.1,
        max_retries: int = 4,
    ) -> None:
        from google import genai  # Lazy import so offline/test imports stay lightweight

        resolved_key = api_key or os.getenv("GEMINI_API_KEY")
        if not resolved_key:
            raise ValueError(
                "GEMINI_API_KEY is required for live runs. Set it in .env or environment."
            )
        self._client = genai.Client(api_key=resolved_key)
        self.model = model or os.getenv("CK_SEAFOOD_MODEL", "gemini-3.5-flash-lite")
        self.temperature = temperature
        self.max_retries = max_retries

    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        schema: type[TModel],
        use_search: bool = False,
    ) -> TModel:
        from google.genai import types
        from google.genai.errors import APIError

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                if use_search:
                    try:
                        response = self._client.models.generate_content(
                            model=self.model,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                system_instruction=system_instruction,
                                temperature=self.temperature,
                                tools=[types.Tool(google_search=types.GoogleSearch())],
                                response_mime_type="application/json",
                                response_schema=schema,
                            ),
                        )
                        return self._parse_response(response, schema)
                    except APIError as err:
                        if getattr(err, "code", None) == 429:
                            raise
                        # Fall back to grounded research pass followed by strict structured extraction.
                        grounded = self._client.models.generate_content(
                            model=self.model,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                system_instruction=(
                                    f"{system_instruction}\n"
                                    "Include exact source URLs in your factual notes."
                                ),
                                temperature=self.temperature,
                                tools=[types.Tool(google_search=types.GoogleSearch())],
                            ),
                        )
                        grounded_text = grounded.text or ""
                        extraction_prompt = (
                            "Convert the following grounded research notes into the required schema. "
                            "Do NOT invent any facts, names, or URLs not present in the notes.\n\n"
                            f"ORIGINAL TASK:\n{prompt}\n\nRESEARCH NOTES:\n{grounded_text}"
                        )
                        response = self._client.models.generate_content(
                            model=self.model,
                            contents=extraction_prompt,
                            config=types.GenerateContentConfig(
                                system_instruction=system_instruction,
                                temperature=0.0,
                                response_mime_type="application/json",
                                response_schema=schema,
                            ),
                        )
                        return self._parse_response(response, schema)

                response = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=self.temperature,
                        response_mime_type="application/json",
                        response_schema=schema,
                    ),
                )
                return self._parse_response(response, schema)
            except APIError as err:
                last_error = err
                code = getattr(err, "code", None)
                if code in {429, 500, 503, 504} and attempt < self.max_retries:
                    time.sleep(min(30.0, 2.0 * (2**attempt)))
                    continue
                raise
        assert last_error is not None
        raise last_error

    @staticmethod
    def _parse_response(response: object, schema: type[TModel]) -> TModel:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema):
            return parsed
        text = getattr(response, "text", None)
        if text:
            return schema.model_validate_json(text)
        raise ValueError(f"Model returned empty structured output for {schema.__name__}.")


class MockStructuredClient:
    """Offline deterministic client for dry-runs and automated tests."""

    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        schema: type[TModel],
        use_search: bool = False,
    ) -> TModel:
        lowered = prompt.lower()

        if schema is TaxonomyHabitatOutput:
            return self._mock_taxonomy(lowered)  # type: ignore[return-value]
        if schema is TrilingualCulinaryOutput:
            return self._mock_trilingual(lowered)  # type: ignore[return-value]
        if schema is MediaRightsOutput:
            return self._mock_media(lowered)  # type: ignore[return-value]
        raise ValueError(f"Unsupported schema in MockStructuredClient: {schema.__name__}")

    @staticmethod
    def _mock_taxonomy(prompt: str) -> TaxonomyHabitatOutput:
        if "bangude" in prompt or "rastrelliger" in prompt:
            return TaxonomyHabitatOutput(
                scientific_name="Rastrelliger kanagurta",
                english_name="Indian Mackerel",
                category=SeafoodCategory.FINFISH,
                habitat_type=HabitatType.MARINE_PELAGIC,
                processing_forms=[ProcessingForm.FRESH, ProcessingForm.DRIED, ProcessingForm.SALTED],
                districts=[District.DK, District.UDUPI, District.UK],
                seasonality="Peak post-monsoon (August-December; also March-May).",
                taxonomy_ambiguity_flag=False,
                taxonomy_notes="Well-established coastal pelagic species across Karnataka.",
                source_urls=["https://www.fishbase.se/summary/Rastrelliger-kanagurta.html"],
            )
        if "maruvai" in prompt or "meretrix" in prompt:
            return TaxonomyHabitatOutput(
                scientific_name="Meretrix casta",
                english_name="Backwater Hard Clam",
                category=SeafoodCategory.CLAMS_MUSSELS,
                habitat_type=HabitatType.ESTUARINE,
                processing_forms=[ProcessingForm.FRESH],
                districts=[District.DK, District.UDUPI, District.UK],
                seasonality="Post-monsoon and pre-monsoon low tides (October-May).",
                taxonomy_ambiguity_flag=True,
                taxonomy_notes="Local 'maruvai'/'tisre' often covers Meretrix casta, Meretrix meretrix, and Paphia malabarica.",
                source_urls=["https://www.sealifebase.ca/summary/Meretrix-casta.html"],
            )
        return TaxonomyHabitatOutput(
            scientific_name="Sillago sihama",
            english_name="Silver Sillago / Lady Fish",
            category=SeafoodCategory.INTERTIDAL_ESTUARINE,
            habitat_type=HabitatType.BRACKISH_RIVER_MOUTH,
            processing_forms=[ProcessingForm.FRESH],
            districts=[District.DK, District.UDUPI, District.UK],
            seasonality="Year-round in estuaries; peak November-April.",
            taxonomy_ambiguity_flag=True,
            taxonomy_notes="Estuarine sillaginids require morphometric check against Sillago vincenti.",
            source_urls=["https://www.fishbase.se/summary/Sillago-sihama.html"],
        )

    @staticmethod
    def _mock_trilingual(prompt: str) -> TrilingualCulinaryOutput:
        if "rastrelliger" in prompt or "bangude" in prompt:
            return TrilingualCulinaryOutput(
                kannada=LanguageNameBlock(
                    latin_names=["Bangude"],
                    native_script_names=["ಬಂಗುಡೆ"],
                    attested=True,
                ),
                konkani=LanguageNameBlock(
                    latin_names=["Bangdo", "Bangude"],
                    native_script_names=["बांगडो", "ಬಾಂಗುಡೊ"],
                    attested=True,
                ),
                tulu=LanguageNameBlock(
                    latin_names=["Bangude"],
                    native_script_names=["ಬಂಗುಡೆ"],
                    attested=True,
                ),
                dialect_notes="Widely known as Bangude in DK/Udupi and Bangdo in Karwar (UK) Konkani.",
                culinary_uses=[
                    "Bangude Pulimunchi",
                    "Bangude Masala Fry / Rava Fry",
                    "Bangude Gassi",
                    "Salted/dried Bangude curry",
                ],
                source_urls=["https://en.wikipedia.org/wiki/Indian_mackerel"],
                missing_language_notes="",
            )
        if "meretrix" in prompt or "maruvai" in prompt:
            return TrilingualCulinaryOutput(
                kannada=LanguageNameBlock(
                    latin_names=["Maruvai", "Kube"],
                    native_script_names=["ಮರುವಾಯಿ"],
                    attested=True,
                ),
                konkani=LanguageNameBlock(
                    latin_names=["Tisre", "Khube"],
                    native_script_names=["तिसरे"],
                    attested=True,
                ),
                tulu=LanguageNameBlock(
                    latin_names=["Maruvai"],
                    native_script_names=["ಮರುವಾಯಿ"],
                    attested=True,
                ),
                dialect_notes="Tisre/Khube common in UK/Karwar Konkani; Maruvai in DK & Udupi.",
                culinary_uses=["Maruvai Sukka", "Maruvai Pundi", "Tisre Sukka"],
                source_urls=["https://en.wikipedia.org/wiki/Mangalorean_cuisine"],
                missing_language_notes="",
            )
        return TrilingualCulinaryOutput(
            kannada=LanguageNameBlock(
                latin_names=["Kane"],
                native_script_names=["ಕಾಣೆ"],
                attested=True,
            ),
            konkani=LanguageNameBlock(
                latin_names=["Noglo", "Kane"],
                native_script_names=[],
                attested=True,
            ),
            tulu=LanguageNameBlock(
                latin_names=[],
                native_script_names=[],
                attested=False,
            ),
            dialect_notes="Known as Kane in DK/Udupi; Noglo in parts of Uttara Kannada.",
            culinary_uses=["Kane Rava Fry", "Kane Curry"],
            source_urls=[],
            missing_language_notes="Tulu script/name and Konkani native script require speaker verification.",
        )

    @staticmethod
    def _mock_media(prompt: str) -> MediaRightsOutput:
        if "rastrelliger" in prompt or "bangude" in prompt:
            return MediaRightsOutput(
                primary_image_url="https://commons.wikimedia.org/wiki/File:Rastrelliger_kanagurta_JEG.jpg",
                primary_image_path="",
                photo_stage=PhotoStage.RAW_CATCH,
                license_status=LicenseStatus.CC_BY_SA,
                attribution="Wikimedia Commons contributor (verify exact file page before study export)",
                species_mismatch_flag=False,
                rights_notes="Verify file page license header prior to Phase 4 promotion.",
                candidates=[
                    MediaCandidate(
                        image_url="https://commons.wikimedia.org/wiki/File:Rastrelliger_kanagurta_JEG.jpg",
                        photo_stage=PhotoStage.RAW_CATCH,
                        license_status=LicenseStatus.CC_BY_SA,
                        attribution="Wikimedia Commons",
                        species_match_uncertain=False,
                    )
                ],
            )
        return MediaRightsOutput(
            primary_image_url="",
            primary_image_path="",
            photo_stage=PhotoStage.RAW_CATCH,
            license_status=LicenseStatus.UNCLEAR_NEEDS_REVIEW,
            attribution="",
            species_mismatch_flag=True,
            rights_notes="No verified CC-licensed field photo located; replace with Phase 4 field photo.",
            candidates=[],
        )
