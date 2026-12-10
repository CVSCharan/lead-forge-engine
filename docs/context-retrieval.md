# Context Retrieval — `lead-forge-engine`

## Role in System
Python discovery, link-in-bio harvesting, website auditing, qualification scoring, and structured lead persistence engine for `lead-forge` (data-first lead intelligence).

## Key Files
- `run_discovery.py` — Auto-loads `.env` (`python-dotenv`), runs YouTube Data API v3 + Google Search (SerpApi) discovery, parses channel & video descriptions, filters off-niche channels via `exclude_keywords`, computes `qualification_score` (`0–100`), exports CSV (`leads.csv`), and optionally syncs directly to Supabase (`--sync-supabase`).
- `adapters.py` & `query_cache.py` — Multi-platform discovery adapters (Google Search via SerpApi, Instagram Hashtag via Apify, Google Maps via SerpApi) and 7-day query cache (Supabase `query_cache` with local `data/query-cache.json` fallback).
- `crawler.py` — Link-in-Bio harvester (`linktr.ee`, `beacons.ai`, `bio.link`, `solo.to`) and website auditor (`https`, mobile viewport, booking/contact CTA, HTTP status), classifying `website_status`, `pitch_angle` (`new_site`, `upgrade_site`, `low_priority`), `email_type`, and `enrichment_json`.
- `logger.py` — Structured console/file run logger (`RUN_ID` correlation).
- `worker_server.py` — Lightweight HTTP worker (`GET /health`, `POST /scrape` with `WORKER_SHARED_SECRET` bearer auth) that executes `run_discovery.py` and delegates persistence to `supabase_sync.py`.
- `supabase_sync.py` — Shared Supabase REST upsert helper (`leads` + `scrape_runs`) used by both `worker_server.py` and `run_discovery.py --sync-supabase`.
- `Dockerfile`, `docker-compose.yml`, `Caddyfile` — One-command deployment for `n8n` + `lead-forge-engine` + automatic HTTPS on Oracle Cloud Always Free VM / Hetzner / Railway (paired with `../docs/lead-forge/n8n-scrape-workflow.json`).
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

## Hosting & Deployment Strategy
- **Do NOT deploy `lead-forge-engine` to Vercel** (Python scraping & link-in-bio crawling batches exceed serverless timeouts).
- **Recommended Free / Low-Cost Production Stack:**
  - **Phase 1 (Local Engine + Hosted Web — \$0/mo):** Run `lead-forge-engine` locally on demand; it syncs directly to the shared **Supabase** Postgres DB, so leads appear immediately on **Vercel** (`lead-forge-web`).
  - **Phase 2 (24/7 Cloud Automation — \$0/mo or ~\$4–\$5/mo):** Co-host `n8n` + `lead-forge-engine` together via **Docker Compose** + Caddy HTTPS on **Oracle Cloud Always Free ARM VM (\$0/mo)** (best free tier) or **Hetzner CX22 / Railway (~\$4–\$5/mo)** (lowest setup friction). `lead-forge-web` on Vercel triggers remote scrapes via `N8N_SCRAPE_WEBHOOK_URL` and pitches via `N8N_PITCH_WEBHOOK_URL`.
