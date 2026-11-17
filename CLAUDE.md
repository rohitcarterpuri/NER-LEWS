# NER Landslide Early Warning (MDoNER PS 26001) — working notes for Claude

Native Windows (no WSL/Docker on this machine). Python 3.11 venv at `.venv` (managed by `uv`). Node 22.

## Layout
- `pipeline/` data download + feature building scripts (run from repo root: `.venv/Scripts/python pipeline/<x>.py`)
- `ml/` susceptibility training, dynamic risk, backtest
- `backend/app/` FastAPI (serves API + built frontend from `frontend/dist`) — SQLite DB at `data/app.db`
- `frontend/` React + Vite + TS + MapLibre + MUI, PWA
- `data/raw` (downloads, gitignored), `data/cache` (API caches), `data/processed` (derived, committed if small)
- `docs/` results, demo script, report material
- `DESIGN.md` the UI design system (tokens, components, elevation, rules): read it before any UI change

## Commands (Windows: `.\make <target>`; Linux: `make <target>`)
- `make seed` rebuild DB from processed data; `make demo` run everything offline on http://localhost:8000
- `make test` pytest

## Rules
- Never invent data or metrics. Anything simulated/synthetic must be labelled `simulated: true` in API + UI.
- Log every shortcut / fallback in DECISIONS.md.
