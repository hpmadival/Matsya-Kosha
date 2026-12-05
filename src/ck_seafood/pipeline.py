"""End-to-end 4-agent orchestration pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field

from ck_seafood.agents import (
    AuditorGatekeeperAgent,
    MediaRightsAgent,
    TaxonomyHabitatAgent,
    TrilingualCulinaryAgent,
)
from ck_seafood.client import StructuredLLMClient
from ck_seafood.schemas import AuditorGatekeeperOutput, SeedSpeciesInput
from ck_seafood.storage import SeafoodStorage


@dataclass
class PipelineError:
    """Captures a per-species failure without aborting the batch."""

    seed_name: str
    error: str


@dataclass
class PipelineRunSummary:
    """Batch run results across all processed seed items."""

    outputs: list[AuditorGatekeeperOutput] = field(default_factory=list)
    errors: list[PipelineError] = field(default_factory=list)

    @property
    def staged_count(self) -> int:
        return sum(1 for item in self.outputs if item.saved_to_staging)

    @property
    def duplicate_count(self) -> int:
        return sum(1 for item in self.outputs if item.is_duplicate)


class CoastalSeafoodPipeline:
    """Runs Seed -> Agent 1 -> Agent 2 -> Agent 3 -> Agent 4 -> staging_seafood.csv."""

    def __init__(
        self,
        client: StructuredLLMClient,
        storage: SeafoodStorage,
        use_search: bool = True,
    ) -> None:
        self.storage = storage
        self.agent1 = TaxonomyHabitatAgent(client=client, use_search=use_search)
        self.agent2 = TrilingualCulinaryAgent(client=client, use_search=use_search)
        self.agent3 = MediaRightsAgent(client=client, use_search=use_search)
        self.agent4 = AuditorGatekeeperAgent(storage=storage)

    def process_one(self, seed: SeedSpeciesInput) -> AuditorGatekeeperOutput:
        taxonomy = self.agent1.run(seed)
        trilingual = self.agent2.run(seed, taxonomy)
        media = self.agent3.run(taxonomy, trilingual)
        return self.agent4.run(seed, taxonomy, trilingual, media)

    def run_batch(self, seeds: list[SeedSpeciesInput]) -> PipelineRunSummary:
        self.storage.initialize()
        summary = PipelineRunSummary()
        for seed in seeds:
            try:
                result = self.process_one(seed)
                summary.outputs.append(result)
            except Exception as exc:  # Isolate per-species errors in batch mode
                summary.errors.append(PipelineError(seed_name=seed.seed_name, error=str(exc)))
        return summary
