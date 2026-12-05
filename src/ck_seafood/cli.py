"""CLI entrypoint for the Coastal Karnataka Trilingual Seafood pipeline."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from ck_seafood.client import GeminiStructuredClient, MockStructuredClient, StructuredLLMClient
from ck_seafood.pipeline import CoastalSeafoodPipeline
from ck_seafood.review_tools import (
    attach_local_media,
    audit_staging_records,
    export_speaker_review_sheet,
)
from ck_seafood.schemas import FamiliarityTier, LicenseStatus, PhotoStage
from ck_seafood.site_builder import build_pages_data, export_study_dataset
from ck_seafood.storage import SeafoodStorage


def _load_dotenv_if_present(root_dir: Path) -> None:
    env_path = root_dir / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ck-seafood",
        description="Coastal Karnataka Trilingual Seafood Database & 4-Agent GenAI Pipeline",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Project root containing data/ and media/ (defaults to current directory).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Initialize data/ CSVs and media/ subdirectories.")

    run_parser = subparsers.add_parser("run", help="Run the 4-agent workflow on seed species.")
    run_parser.add_argument(
        "--seed-file",
        type=Path,
        default=None,
        help="Optional custom seed CSV path (defaults to <root>/data/seed_species.csv).",
    )
    run_parser.add_argument(
        "--tier",
        choices=[tier.value for tier in FamiliarityTier],
        default=None,
        help="Filter seed species by familiarity_tier.",
    )
    run_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of seed rows to process.",
    )
    run_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Gemini model override (default: CK_SEAFOOD_MODEL or gemini-3.5-flash).",
    )
    run_parser.add_argument(
        "--no-search",
        action="store_true",
        help="Disable Google Search grounding on Gemini calls.",
    )
    run_parser.add_argument(
        "--mock",
        action="store_true",
        help="Use offline deterministic mock client instead of calling Gemini API.",
    )

    subparsers.add_parser("status", help="Show counts and review flags in staging and verified CSVs.")

    audit_parser = subparsers.add_parser(
        "audit-staging",
        help="Re-run deterministic script/media/URL quality checks on staging_seafood.csv.",
    )
    audit_parser.add_argument(
        "--check-urls",
        action="store_true",
        help="Verify HTTP reachability of candidate image_url values.",
    )

    subparsers.add_parser(
        "export-review",
        help="Export speaker_review_sheet.csv and speaker_review_sheet.md for Phase 4 review.",
    )

    media_parser = subparsers.add_parser(
        "attach-media",
        help="Copy a local field/market/dish photo into media/ and log attribution in media_manifest.csv.",
    )
    media_parser.add_argument("--id", required=True, dest="canonical_id", help="Target canonical_id.")
    media_parser.add_argument("--file", required=True, type=Path, help="Path to local photo file.")
    media_parser.add_argument(
        "--stage",
        required=True,
        choices=[s.value for s in PhotoStage],
        help="Photo stage: raw_catch, market, or dish.",
    )
    media_parser.add_argument(
        "--license",
        required=True,
        choices=[lic.value for lic in LicenseStatus],
        help="Cleared license status (e.g. permission_granted, cc_by, cc0).",
    )
    media_parser.add_argument("--attribution", required=True, help="Photographer/informant credit.")
    media_parser.add_argument("--consent", default="", help="Consent or field location notes.")

    subparsers.add_parser(
        "promote",
        help="Promote human-verified rows from staging_seafood.csv to verified_seafood.csv.",
    )

    site_parser = subparsers.add_parser(
        "build-site",
        help="Export docs/data/seafood.json for the GitHub Pages interactive wiki.",
    )
    site_parser.add_argument(
        "--verified-only",
        action="store_true",
        help="Include only verified_seafood.csv rows in the public site dataset.",
    )

    export_parser = subparsers.add_parser(
        "export-dataset",
        help="Export Phase 5 JSON and SQLite dataset files under exports/.",
    )
    export_parser.add_argument(
        "--include-staging",
        action="store_true",
        help="Include pending_review staging rows alongside verified rows.",
    )
    return parser


def _cmd_init(storage: SeafoodStorage) -> int:
    storage.initialize()
    print(f"Initialized storage at: {storage.root_dir}")
    print(f"  Staging CSV : {storage.staging_csv}")
    print(f"  Verified CSV: {storage.verified_csv}")
    print(f"  Media dir   : {storage.media_dir}")
    return 0


def _cmd_run(storage: SeafoodStorage, args: argparse.Namespace) -> int:
    _load_dotenv_if_present(storage.root_dir)
    storage.initialize()

    seeds = storage.load_seed_species(args.seed_file)
    if args.tier:
        seeds = [s for s in seeds if s.familiarity_tier.value == args.tier]
    if args.limit is not None:
        seeds = seeds[: max(0, args.limit)]

    if not seeds:
        print("No seed species matched the selection.", file=sys.stderr)
        return 1

    client: StructuredLLMClient
    if args.mock:
        client = MockStructuredClient()
    else:
        client = GeminiStructuredClient(model=args.model)

    use_search = not args.no_search and os.getenv("CK_SEAFOOD_USE_SEARCH", "true").lower() != "false"
    pipeline = CoastalSeafoodPipeline(client=client, storage=storage, use_search=use_search)
    summary = pipeline.run_batch(seeds)

    for outcome in summary.outputs:
        print(f"[OK] {outcome.audit_summary}")
    for err in summary.errors:
        print(f"[ERR] {err.seed_name}: {err.error}", file=sys.stderr)

    print(
        f"\nRun complete: processed={len(seeds)}, staged={summary.staged_count}, "
        f"duplicates={summary.duplicate_count}, errors={len(summary.errors)}"
    )
    return 1 if summary.errors and summary.staged_count == 0 else 0


def _cmd_status(storage: SeafoodStorage) -> int:
    staging = storage.load_staging()
    verified = storage.load_verified()
    print(f"Staging records : {len(staging)} ({storage.staging_csv})")
    print(f"Verified records: {len(verified)} ({storage.verified_csv})")
    if staging:
        avg_conf = sum(r.confidence_score for r in staging) / len(staging)
        print(f"Avg staging confidence: {avg_conf:.3f}")
        for rec in staging:
            flags = ", ".join(rec.review_flags) if rec.review_flags else "none"
            print(
                f"  - {rec.canonical_id} | {rec.familiarity_tier.value} | "
                f"status={rec.review_status.value} | conf={rec.confidence_score:.3f} | flags=[{flags}]"
            )
    return 0


def _cmd_promote(storage: SeafoodStorage) -> int:
    result = storage.promote_verified_rows()
    print(f"Promoted          : {len(result.promoted_ids)} -> {result.promoted_ids}")
    print(f"Skipped (unmarked): {len(result.skipped_unapproved_ids)}")
    if result.skipped_blocked_ids:
        print(f"Skipped (blocked) : {result.skipped_blocked_ids}")
    if result.already_verified_ids:
        print(f"Already verified  : {result.already_verified_ids}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    storage = SeafoodStorage(args.root)

    if args.command == "init":
        return _cmd_init(storage)
    if args.command == "run":
        return _cmd_run(storage, args)
    if args.command == "status":
        return _cmd_status(storage)
    if args.command == "audit-staging":
        summary = audit_staging_records(storage, verify_urls=args.check_urls)
        print(
            f"Audited {summary.total_records} records: "
            f"flagged={summary.records_with_flags}, "
            f"cleared_fake_paths={summary.cleared_fake_paths}, "
            f"broken_urls={len(summary.broken_urls)}"
        )
        return 0
    if args.command == "export-review":
        csv_path, md_path = export_speaker_review_sheet(storage)
        print(f"Exported review sheets:\n  CSV: {csv_path}\n  MD : {md_path}")
        return 0
    if args.command == "attach-media":
        updated = attach_local_media(
            storage,
            canonical_id=args.canonical_id,
            source_file=args.file,
            photo_stage=PhotoStage(args.stage),
            license_status=LicenseStatus(args.license),
            attribution=args.attribution,
            consent_notes=args.consent,
        )
        print(f"Attached media for {updated.canonical_id}: {updated.image_path}")
        return 0
    if args.command == "promote":
        return _cmd_promote(storage)
    if args.command == "build-site":
        out_path = build_pages_data(storage, include_staging=not args.verified_only)
        print(f"Built GitHub Pages dataset: {out_path}")
        return 0
    if args.command == "export-dataset":
        json_path, sqlite_path = export_study_dataset(
            storage,
            include_staging=args.include_staging,
        )
        print(f"Exported study dataset:\n  JSON  : {json_path}\n  SQLite: {sqlite_path}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
