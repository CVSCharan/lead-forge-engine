# `lead-forge-engine`

Python discovery, qualification scoring, and enrichment engine for **Lead Forge**.

## Setup (OS-Specific `.venv`)
Create `.venv` inside `lead-forge-engine/` on your current OS and install dependencies:

**macOS / Linux (`zsh`/`bash`):**
```zsh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export YOUTUBE_API_KEY="AIza..."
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
- [docs/context-retrieval.md](./docs/context-retrieval.md)
- [docs/progress-tracking.md](./docs/progress-tracking.md)
