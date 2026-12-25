# Progress Tracking — `lead-forge-engine`

**Status:** Phase 2 Enriched Discovery & Website Auditing Live
**Last Updated:** 2026-12-24

## Completed
- [x] Initialize `lead-forge-engine` (`requirements.txt`, OS-local `.venv`, `.gitignore`, structured logging)
- [x] Implement YouTube Data API v3 discovery (`run_discovery.py`: channel + last 10 video descriptions + regex social/contact extraction + `qualification_score` + `exclude_keywords` + CSV export)
- [x] Implement Link-in-Bio harvester & website auditor (`crawler.py`: `website_url`, `website_status`, `pitch_angle`, `fired_signals`, `email_type`, `last_upload_days`, `enrichment_json`)
- [x] Run live enriched discovery batch (`music-bands-hyderabad.json`: `38` excluded, `155` enriched leads, `44` reachable, `25` score `>= 55`, `823u` quota) and sync to Supabase Postgres
- [x] Add `.env.example` + `python-dotenv` auto-loading in `run_discovery.py` and verify `py_compile` + `--dry-run`
- [x] Add `pytest` unit tests (`tests/test_crawler_and_scoring.py`, 5/5 passing)
- [x] Finalize hosting decision: `lead-forge-engine` runs locally on-demand (\$0) or co-hosted with `n8n` in Docker Compose on Oracle Cloud Always Free VM (\$0/mo) / Hetzner (~\$4/mo) — never on Vercel
- [x] Add `worker_server.py`, `Dockerfile`, `docker-compose.yml`, and `Caddyfile` for one-command `n8n` + `lead-forge-engine` HTTPS deployment
- [x] Extract shared `supabase_sync.py` (used by `worker_server.py` + `run_discovery.py --sync-supabase`) and add `../docs/lead-forge/n8n-scrape-workflow.json`
- [x] Implement Google Search discovery adapter (`adapters.py`, `site:instagram.com` via SerpApi) and `query_cache.py` deduplication (Supabase `query_cache` + local JSON fallback)
- [x] Implement Instagram Hashtag / Profile adapter (Apify `discover_instagram_apify`) and Google Maps local venue discovery adapter (SerpApi `discover_google_maps`)

## Next / Pending
- [ ] Configure `SERPAPI_API_KEY` & `APIFY_API_TOKEN` in `.env` when enabling Google Search / Instagram / Google Maps runs

## 2026-12-21 — Truncation Fix & Fresh E2E Validation
- [x] Fixed content cut-off: removed `[:500]` cap on `_bio_text` (`run_discovery.py`, `adapters.py`), removed `[:3]` slice on `top_videos`, removed `[:120]` on adapter `band_name`
- [x] Added regression test `tests/test_no_truncation.py` (13/13 passing)
- [x] Filled missing `SUPABASE_SERVICE_ROLE_KEY` in `.env` (sync was silently no-op before)
- [x] Backed up old DB state to `exports/db-backup-2026-12-20/` (278 leads, 3 runs), dropped all leads + scrape_runs, re-ran fresh E2E scrape
- [x] Fresh run verified in Supabase: 155 leads synced, 0 bios at any cap (max 1000 = YouTube's own channel-description limit), top_videos up to 10, 31 leads ≥55, run `f110d776` completed

## 2026-12-24 — Atomic Idempotency + n8n 202/HMAC Workflow
- [x] `supabase_sync.py`: `claim_run()` inserts the `scrape_runs` row with `status='running'` BEFORE any SerpApi/Apify/YouTube quota is spent; on unique-violation it classifies the existing row as `running` (in-flight, 409), `completed` (409), or reclaims a `failed` row atomically via conditional PATCH (`finalize_run_failure()` marks claimed runs failed on errors/timeouts)
- [x] `worker_server.py`: `409` with `run_status: in_flight|completed` on duplicate `run_id`/Idempotency-Key; `sync_to_supabase` upserts the run row via `on_conflict=id`
- [x] New `n8n/lead-forge-scrape-workflow.json`: webhook `responseMode: responseNode`, rawBody HMAC-SHA256 verification Code node (timestamp ±300s + `timingSafeEqual`), `Respond 401`, `Respond 202 Accepted`, then background `Call Lead Forge Engine` — mirrored to `docs/lead-forge/n8n-scrape-workflow.json`
- [x] `docker-compose.yml` requires `N8N_WEBHOOK_SECRET` in the n8n container; `.env.example` documents it
- [x] Added `tests/test_worker_idempotency.py` (claim in-flight/claimed, finalize failure) — full suite 16 passed
