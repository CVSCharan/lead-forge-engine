# Agent Instructions — `lead-forge-engine`

## Context & Progress
- Read [docs/context-retrieval.md](./docs/context-retrieval.md) and [docs/progress-tracking.md](./docs/progress-tracking.md) before making changes.
- Shared `NicheProfile` schemas and architecture live in `../docs/lead-forge/`.

## Rules
1. Keep Python scripts OS-agnostic (`pathlib`, no shell-outs).
2. Enforce `qualification_rubric.weights` sum == 100 and `reach_band.min <= reach_band.max` at profile load time.
3. Never commit `.venv/`, `.env`, or generated `leads.csv` (already in `.gitignore`).
4. Update [docs/progress-tracking.md](./docs/progress-tracking.md) after completing any milestone.
