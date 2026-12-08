# Context Retrieval — `lead-forge-engine`

## Role in System
Python discovery, enrichment, qualification scoring, and structured lead persistence engine for `lead-forge` (data-first lead intelligence).

## Key Files
- `run_discovery.py` — Phase 1 YouTube Data API v3 discovery, video/channel description regex extraction, `qualification_score` rubric (`0–100`), and CSV export.
- `requirements.txt` — Python dependencies (`httpx==0.27.2`).
- `.gitignore` — Ignores `.venv/`, `.env`, `__pycache__/`, and `leads.csv`.

## Cross-Platform Run Commands
Create `.venv` inside `lead-forge-engine/` on your current OS (`python -m venv .venv` or `python3 -m venv .venv`) and install `requirements.txt`:

| OS / Shell | Set `YOUTUBE_API_KEY` | Run Discovery (from `lead-forge-engine/`) |
| :--- | :--- | :--- |
| **macOS / Linux (`zsh`/`bash`)** | `export YOUTUBE_API_KEY="AIza..."` | `.venv/bin/python run_discovery.py --profile ../docs/lead-forge/schemas/examples/music-bands-hyderabad.json --out leads.csv` |
| **Windows (PowerShell)** | `$env:YOUTUBE_API_KEY="AIza..."` | `.venv\Scripts\python.exe run_discovery.py --profile ..\docs\lead-forge\schemas\examples\music-bands-hyderabad.json --out leads.csv` |

## Shared Architecture & Schemas
- Project architecture & schema docs live in `../docs/lead-forge/`.
