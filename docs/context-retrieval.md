# Context Retrieval — `lead-forge-engine`

## Role in System
Python discovery, link-in-bio harvesting, website auditing, qualification scoring, and structured lead persistence engine for `lead-forge` (data-first lead intelligence).

## Key Files
- `run_discovery.py` — Auto-loads `.env` (`python-dotenv`), runs YouTube Data API v3 discovery, parses channel & last 10 video descriptions, filters off-niche channels via `exclude_keywords`, computes `qualification_score` (`0–100`), and exports CSV (`leads.csv`).
- `crawler.py` — Link-in-Bio harvester (`linktr.ee`, `beacons.ai`, `bio.link`, `solo.to`) and website auditor (`https`, mobile viewport, booking/contact CTA, HTTP status), classifying `website_status`, `pitch_angle` (`new_site`, `upgrade_site`, `low_priority`), `email_type`, and `enrichment_json`.
- `logger.py` — Structured console/file run logger (`RUN_ID` correlation).
- `requirements.txt` — Python dependencies (`httpx==0.27.2`, `python-dotenv==1.0.1`).
- `.env.example` & `.gitignore` — Environment template and ignores (`.venv/`, `.env`, `__pycache__/`, `leads.csv`, `data/`).

## Cross-Platform Run Commands
Create `.venv` inside `lead-forge-engine/` on your current OS and install `requirements.txt`:

| OS / Shell | Env Config | Run Discovery (from `lead-forge-engine/`) |
| :--- | :--- | :--- |
| **macOS / Linux (`zsh`/`bash`)** | `cp .env.example .env` (auto-loaded) | `.venv/bin/python run_discovery.py --profile ../docs/lead-forge/schemas/examples/music-bands-hyderabad.json --out leads.csv` |
| **Windows (PowerShell)** | `Copy-Item .env.example .env` (auto-loaded) | `.venv\Scripts\python.exe run_discovery.py --profile ..\docs\lead-forge\schemas\examples\music-bands-hyderabad.json --out leads.csv` |

## Shared Architecture & Schemas
- Project architecture & schema docs live in `../docs/lead-forge/`.
