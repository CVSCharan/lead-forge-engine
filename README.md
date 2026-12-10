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

## Docker Compose Deployment (`n8n` + `lead-forge-engine` + Caddy HTTPS)
For 24/7 \$0/year hosting on an **Oracle Cloud Always Free ARM VM (`VM.Standard.A1.Flex`)** (or any Linux VPS):

```bash
cp .env.example .env
# Fill YOUTUBE_API_KEY, SUPABASE_URL, SUPABASE_SECRET_KEY, N8N_DOMAIN, WORKER_SHARED_SECRET
docker compose up -d --build
```

- **n8n** runs behind automatic Let's Encrypt HTTPS via `Caddyfile` (`https://<N8N_DOMAIN>`).
- Inside n8n HTTP Request nodes, call `http://engine:8000/scrape` with header `Authorization: Bearer <WORKER_SHARED_SECRET>`.
- In Vercel (`lead-forge-web`), set `N8N_SCRAPE_WEBHOOK_URL=https://<N8N_DOMAIN>/webhook/lead-forge-scrape`.

## Docs
- [AGENTS.md](./AGENTS.md)
- [docs/context-retrieval.md](./docs/context-retrieval.md)
- [docs/progress-tracking.md](./docs/progress-tracking.md)
