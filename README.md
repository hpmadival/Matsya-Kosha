# Coastal Karnataka Trilingual Seafood Database & 4-Agent Pipeline

Structured database and 4-agent Google GenAI (`google-genai`) pipeline for documenting Coastal Karnataka seafood across **Dakshina Kannada (DK)**, **Udupi**, and **Uttara Kannada (UK)** in **Kannada**, **Konkani**, and **Tulu**.

## Project Layout

- `src/ck_seafood/schemas.py` — Pydantic v2 schemas for all 4 agents and canonical CSV records
- `src/ck_seafood/storage.py` — Staging/verified CSV persistence, duplicate detection, and Phase 4 promotion gate
- `src/ck_seafood/client.py` — `google-genai` structured output client (`gemini-3.5-flash` default, Google Search grounding) + offline `MockStructuredClient`
- `src/ck_seafood/agents/` — Agent 1 (Taxonomy & Habitat), Agent 2 (Trilingual & Culinary), Agent 3 (Media & Rights), Agent 4 (Auditor & Gatekeeper)
- `src/ck_seafood/pipeline.py` — Batch orchestrator (`Seed -> Agent 1 -> Agent 2 -> Agent 3 -> Agent 4 -> staging_seafood.csv`)
- `data/seed_species.csv` — Starter seed list ordered from `hyper_local_niche` to `widely_known_icon`
- `data/staging_seafood.csv` — AI-drafted rows (`pending_review` only)
- `data/verified_seafood.csv` — Human-verified study rows (`verified` + cleared media rights only)
- `media/{raw_catch,market,dish}/` — Local image archive organized by photo stage

## Quickstart

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Initialize storage and run an offline dry-run first:

```powershell
ck-seafood init
ck-seafood run --mock --limit 3
ck-seafood status
```

To run with the live Gemini API:

```powershell
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY
ck-seafood run --tier hyper_local_niche --limit 5
```

After native-speaker review and media verification in `data/staging_seafood.csv` (setting `review_status=verified` and a cleared `license_status`), promote approved rows:

```powershell
ck-seafood audit-staging --check-urls
ck-seafood export-review
ck-seafood attach-media --id ck-fin-rastrelliger-kanagurta --file path\to\photo.jpg --stage market --license permission_granted --attribution "Informant / Collector"
ck-seafood promote
```
