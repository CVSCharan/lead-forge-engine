# `lead-forge-engine`

Python discovery, qualification scoring, link-in-bio harvesting, and website-auditing engine for **Lead Forge**.

## Features
- **YouTube Data API v3 Discovery (`run_discovery.py`):** Searches niche queries, parses channel & recent video descriptions, extracts emails (classifying `custom_domain` vs `personal`), WhatsApp, Instagram handles, and external links, and filters off-niche channels via `exclude_keywords`.
- **Link-in-Bio Harvester & Website Auditor (`crawler.py`):** Crawls `linktr.ee` / `beacons.ai` / `bio.link` / `solo.to` pages and audits custom websites for HTTPS, mobile viewport, booking/contact CTA, and HTTP status, computing `website_status`, `pitch_angle` (`new_site`, `upgrade_site`, `low_priority`), and `enrichment_json`.

## Setup (OS-Specific `.venv`)
Create `.venv` inside `lead-forge-engine/` on your current OS and install dependencies:

**macOS / Linux (`zsh`/`bash`):**
```zsh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
set -a; source .env; set +a
.venv/bin/python run_discovery.py --profile ../docs/lead-forge/schemas/examples/music-bands-hyderabad.json --out leads.csv
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:YOUTUBE_API_KEY="AIza..."
.venv\Scripts\python.exe run_discovery.py --profile ..\docs\lead-forge\schemas\examples\music-bands-hyderabad.json --out leads.csv
```

*(Add `--dry-run` to preview YouTube quota spend without making API calls.)*

## Docs
- [AGENTS.md](./AGENTS.md)
- [docs/context-retrieval.md](./docs/context-retrieval.md)
- [docs/progress-tracking.md](./docs/progress-tracking.md)
