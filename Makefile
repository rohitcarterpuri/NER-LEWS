# Linux/WSL equivalent of make.bat
PY=.venv/bin/python
.PHONY: setup data train backtest build seed demo test
setup: ; uv sync && cd frontend && npm ci
data:
	cd pipeline && ../$(PY) fetch_sources.py && ../$(PY) fetch_dem.py && ../$(PY) osm_extract.py && ../$(PY) build_rain.py && ../$(PY) build_features.py && ../$(PY) build_roads.py && ../$(PY) build_basemap.py
train: ; $(PY) ml/train_susceptibility.py
backtest: ; $(PY) ml/backtest.py
build: ; cd frontend && npm run build
seed: ; $(PY) -m backend.app.seed_cli
demo: ; test -f frontend/dist/index.html || $(MAKE) build; LEWS_TICK_S=60 $(PY) -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
test: ; $(PY) -m pytest -q tests
