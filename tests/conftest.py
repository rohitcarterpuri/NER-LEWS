import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))


@pytest.fixture(autouse=True)
def _isolated_call_budget(tmp_path, monkeypatch):
    """Faked fetches in tests must never count against the real Open-Meteo daily budget file."""
    import fetch_openmeteo as fo
    monkeypatch.setattr(fo, "QUOTA_FILE", tmp_path / "quota.json")


DATA_OK = (ROOT / "data" / "processed" / "imd_ner.npz").exists() and (ROOT / "data" / "processed" / "districts_all.gpkg").exists()


def pytest_configure(config):
    config.addinivalue_line("markers", "needs_data: needs the gitignored rasters/vectors in data/processed (skipped in CI)")


def pytest_collection_modifyitems(config, items):
    """Engine and API tests need data that is not in git (IMD raster, OSM geopackages); skip them where it is missing."""
    if DATA_OK:
        return
    skip = pytest.mark.skip(reason="data/processed rasters not present (CI)")
    for it in items:
        if it.get_closest_marker("needs_data") or {"client", "eng"} & set(getattr(it, "fixturenames", ())):
            it.add_marker(skip)
