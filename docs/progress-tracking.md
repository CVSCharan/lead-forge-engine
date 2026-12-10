# Progress Tracking — `lead-forge-engine`

**Status:** Phase 2 Enriched Discovery & Website Auditing Live
**Last Updated:** 2026-12-11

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
