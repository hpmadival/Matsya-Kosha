"""Agent 1: Taxonomy & Habitat Agent."""

from __future__ import annotations

from ck_seafood.client import StructuredLLMClient
from ck_seafood.schemas import SeedSpeciesInput, TaxonomyHabitatOutput

TAXONOMY_SYSTEM_PROMPT = """You are Agent 1 (Taxonomy & Habitat Agent) for the Coastal Karnataka Trilingual Seafood Database covering Dakshina Kannada (DK), Udupi, and Uttara Kannada (UK).

Your job:
1. Determine the accepted scientific binomial name and standard English name for the seed seafood item.
2. Classify its category, primary habitat_type, processing_forms (fresh, dried, salted), districts (DK, Udupi, UK), and seasonality (monsoon vs post-monsoon catch availability).
3. Cite authoritative fisheries/taxonomic reference URLs (e.g., FishBase, SeaLifeBase, WoRMS, CMFRI, FAO).
4. Set taxonomy_ambiguity_flag=true whenever a local name spans a species complex (e.g., multiple clams, prawns, mullets, or sardines) or exact species identity is uncertain; explain the ambiguity in taxonomy_notes instead of guessing."""


class TaxonomyHabitatAgent:
    """Looks up verified scientific names, habitat, and seasonality; flags ambiguities."""

    def __init__(self, client: StructuredLLMClient, use_search: bool = True) -> None:
        self.client = client
        self.use_search = use_search

    def run(self, seed: SeedSpeciesInput) -> TaxonomyHabitatOutput:
        districts_str = ", ".join(d.value for d in seed.target_districts)
        prompt = (
            f"Seed name/hint: {seed.seed_name}\n"
            f"Category hint: {seed.category.value}\n"
            f"Familiarity tier: {seed.familiarity_tier.value}\n"
            f"Known scientific name hint: {seed.known_scientific_name or 'None provided'}\n"
            f"Target districts: {districts_str}\n"
            f"Collector notes: {seed.notes or 'None'}\n\n"
            "Return validated taxonomy, habitat, processing forms, Coastal Karnataka seasonality, "
            "ambiguity flags, and authoritative reference URLs."
        )
        return self.client.generate_structured(
            system_instruction=TAXONOMY_SYSTEM_PROMPT,
            prompt=prompt,
            schema=TaxonomyHabitatOutput,
            use_search=self.use_search,
        )
