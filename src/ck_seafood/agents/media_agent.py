"""Agent 3: Media & Rights Agent."""

from __future__ import annotations

from ck_seafood.client import StructuredLLMClient
from ck_seafood.schemas import (
    MediaRightsOutput,
    TaxonomyHabitatOutput,
    TrilingualCulinaryOutput,
)

MEDIA_SYSTEM_PROMPT = """You are Agent 3 (Media & Rights Agent) for the Coastal Karnataka Trilingual Seafood Database.

Your job:
1. Identify candidate image URLs from open/verifiable sources (preferring Wikimedia Commons, iNaturalist CC-licensed observations, FishBase/SeaLifeBase public images, or CMFRI open resources).
2. Tag photo_stage accurately: 'raw_catch', 'market', or 'dish'.
3. Record exact license_status (cc0, cc_by, cc_by_sa, public_domain, permission_granted, unclear_needs_review, or all_rights_reserved_do_not_use) and attribution.
4. NEVER mark an image as CC/public_domain unless the license is explicitly verified. If license or species match is unclear, set license_status='unclear_needs_review' and species_mismatch_flag=true (or leave primary_image_url empty) so human reviewers replace it with a field photo in Phase 4."""


class MediaRightsAgent:
    """Finds candidate image URLs, tags stage, and audits source/license rights."""

    def __init__(self, client: StructuredLLMClient, use_search: bool = True) -> None:
        self.client = client
        self.use_search = use_search

    def run(
        self,
        taxonomy: TaxonomyHabitatOutput,
        trilingual: TrilingualCulinaryOutput,
    ) -> MediaRightsOutput:
        local_names = [
            *trilingual.kannada.latin_names,
            *trilingual.konkani.latin_names,
            *trilingual.tulu.latin_names,
        ]
        prompt = (
            f"Scientific name: {taxonomy.scientific_name}\n"
            f"English name: {taxonomy.english_name}\n"
            f"Category: {taxonomy.category.value}\n"
            f"Attested local names: {', '.join(local_names) or 'None'}\n\n"
            "Find candidate image URLs, tag photo_stage (raw_catch, market, dish), "
            "record license_status and attribution, and flag any unclear rights or species mismatch."
        )
        return self.client.generate_structured(
            system_instruction=MEDIA_SYSTEM_PROMPT,
            prompt=prompt,
            schema=MediaRightsOutput,
            use_search=self.use_search,
        )
