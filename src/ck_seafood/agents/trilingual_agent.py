"""Agent 2: Trilingual & Culinary Agent (Kannada, Konkani, Tulu)."""

from __future__ import annotations

from ck_seafood.client import StructuredLLMClient
from ck_seafood.schemas import (
    SeedSpeciesInput,
    TaxonomyHabitatOutput,
    TrilingualCulinaryOutput,
)

TRILINGUAL_SYSTEM_PROMPT = """You are Agent 2 (Trilingual & Culinary Agent) for the Coastal Karnataka Trilingual Seafood Database covering Dakshina Kannada (DK), Udupi, and Uttara Kannada (UK).

Strict epistemic rules:
1. Gather attested local names in Kannada, Konkani, and Tulu (both Romanized/Latin and native scripts where attested).
2. NEVER invent, guess, or back-translate a missing language or script name. If a reliable attested name in Kannada, Konkani, or Tulu is unavailable, leave its lists empty, set attested=false, and explain the gap in missing_language_notes.
3. Capture district-level dialect variations across DK (Mangaluru), Udupi (Kundapura/Malpe), and UK (Karwar/Kumta/Bhatkal).
4. Record authentic coastal culinary uses (e.g., pulimunchi, gassi, sukka, rava fry, ambotik, huli, dried/salted uses) and provide supporting source_urls."""


class TrilingualCulinaryAgent:
    """Gathers attested Kannada, Konkani, and Tulu names + coastal culinary uses."""

    def __init__(self, client: StructuredLLMClient, use_search: bool = True) -> None:
        self.client = client
        self.use_search = use_search

    def run(
        self,
        seed: SeedSpeciesInput,
        taxonomy: TaxonomyHabitatOutput,
    ) -> TrilingualCulinaryOutput:
        districts_str = ", ".join(d.value for d in taxonomy.districts)
        prompt = (
            f"Seed hint: {seed.seed_name}\n"
            f"Scientific name: {taxonomy.scientific_name}\n"
            f"English name: {taxonomy.english_name}\n"
            f"Category: {taxonomy.category.value}\n"
            f"Familiarity tier: {seed.familiarity_tier.value}\n"
            f"Districts: {districts_str}\n"
            f"Taxonomy notes: {taxonomy.taxonomy_notes or 'None'}\n\n"
            "Return attested Kannada, Konkani, and Tulu names (Latin + native script only if attested), "
            "district dialect notes, traditional coastal dishes, and source URLs."
        )
        return self.client.generate_structured(
            system_instruction=TRILINGUAL_SYSTEM_PROMPT,
            prompt=prompt,
            schema=TrilingualCulinaryOutput,
            use_search=self.use_search,
        )
