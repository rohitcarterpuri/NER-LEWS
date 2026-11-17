"""NASA GPM IMERG Early Run (half-hourly, 0.1 deg, ~4-5 h latency) -> last-24 h observed rain per IMD 0.25 deg pixel.

Source: GES DISC, collection GPM_3IMERGHHE.07. File names come from the public directory listing
(https://gpm1.gesdisc.eosdis.nasa.gov/data/GPM_L3/GPM_3IMERGHHE.07/YYYY/DDD/); each half-hour is fetched as a small
NER-only OPeNDAP subset (`.ascii?precipitation[0:0][lon0:lon1][lat0:lat1]`) and cached under data/cache/imerg/
(Early-run files do not change). Data access needs a free NASA Earthdata login, read from EARTHDATA_USERNAME /
EARTHDATA_PASSWORD or ~/.netrc (machine urs.earthdata.nasa.gov); the "NASA GESDISC DATA ARCHIVE" application must be
approved in the Earthdata profile. Without credentials the feed is disabled (never raises).

usage: python fetch_imerg.py
"""
from __future__ import annotations
import json, netrc, os, re, sys, time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
import numpy as np, requests
from common import CACHE, PROC

HOST = "https://gpm1.gesdisc.eosdis.nasa.gov"
COLL = "GPM_L3/GPM_3IMERGHHE.07"
URS = "urs.earthdata.nasa.gov"
OUT = CACHE / "imerg"; OUT.mkdir(parents=True, exist_ok=True)
IMERG_FILE = PROC / "imerg_ner_24h.json"
NAME_RE = re.compile(r"3B-HHR-E\.MS\.MRG\.3IMERG\.(\d{8})-S(\d{6})-E(\d{6})\.(\d{4})\.(V\w+)\.HDF5")
MIN_HALFHOURS = 36          # need >= 18 of the last 24 h to publish a 24 h total


class EarthdataSession(requests.Session):
    """Keeps the Authorization header across the GES DISC -> URS -> GES DISC OAuth redirects (NASA's documented
    pattern), but drops it for any other host."""

    def __init__(self, auth=None):
        super().__init__()
        self.auth = auth

    def rebuild_auth(self, prepared_request, response):
        h = prepared_request.headers
        if "Authorization" in h:
            a, b = urlparse(response.request.url).hostname, urlparse(prepared_request.url).hostname
            if a != b and URS not in (a, b):
                del h["Authorization"]


def credentials():
    u, p = os.getenv("EARTHDATA_USERNAME"), os.getenv("EARTHDATA_PASSWORD")
    if u and p:
        return (u, p)
    try:
        a = netrc.netrc().authenticators(URS)
        return (a[0], a[2]) if a else None
    except Exception:
        return None


def enabled() -> bool:
    return os.getenv("LEWS_IMERG", "1") != "0" and credentials() is not None


# ------------------------------------------------------------------ grid helpers
def imerg_index(lon0, lon1, lat0, lat1):
    """IMERG 0.1 deg cell-centre indices covering a lon/lat box. Grid: lon -179.95 + 0.1 i, lat -89.95 + 0.1 j."""
    i0 = int(np.floor((lon0 + 180) / 0.1)); i1 = int(np.ceil((lon1 + 180) / 0.1)) - 1
    j0 = int(np.floor((lat0 + 90) / 0.1)); j1 = int(np.ceil((lat1 + 90) / 0.1)) - 1
    return max(i0, 0), min(i1, 3599), max(j0, 0), min(j1, 1799)


def ner_box(pixels):
    la = [a for a, _ in pixels]; lo = [b for _, b in pixels]
    return imerg_index(min(lo) - 0.125, max(lo) + 0.125, min(la) - 0.125, max(la) + 0.125)


def pixel_means(grid_mm, box, pixels):
    """grid_mm [lon, lat] subset starting at (i0, j0) -> mean over the 0.1 deg cells inside each 0.25 deg pixel."""
    i0, _, j0, _ = box
    lon_c = -179.95 + 0.1 * (i0 + np.arange(grid_mm.shape[0]))
    lat_c = -89.95 + 0.1 * (j0 + np.arange(grid_mm.shape[1]))
    out = np.full(len(pixels), np.nan)
    for k, (la, lo) in enumerate(pixels):
        ii = np.where(np.abs(lon_c - lo) < 0.125 + 1e-6)[0]; jj = np.where(np.abs(lat_c - la) < 0.125 + 1e-6)[0]
        if len(ii) and len(jj):
            v = grid_mm[np.ix_(ii, jj)]
            if np.isfinite(v).any():
                out[k] = float(np.nanmean(v))
    return out


# ------------------------------------------------------------------ remote access
def parse_listing(html: str):
    """Directory listing -> sorted unique [(end_utc datetime, file name)]."""
    files = {}
    for m in NAME_RE.finditer(html):
        d, s, e = m.group(1), m.group(2), m.group(3)
        start = datetime.strptime(d + s, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        files[m.group(0)] = start + timedelta(minutes=30)
    return sorted((t, n) for n, t in files.items())


def parse_ascii(text: str, shape):
    """OPeNDAP ASCII response for precipitation[0:0][nlon][nlat] -> float array [nlon, nlat] (mm/h, NaN = fill).
    Rows look like `precipitation[0][k], v, v, ...` (the variable prefix may be dotted)."""
    arr = np.full(shape, np.nan)
    rows = 0
    for line in text.splitlines():
        m = re.match(r"^\s*[\w.]*precipitation(?:\.[\w.]+)?((?:\[\d+\])+),\s*(.*)$", line)
        if not m:
            continue
        idx = [int(x) for x in re.findall(r"\[(\d+)\]", m.group(1))]
        vals = [float(x) for x in m.group(2).split(",") if x.strip()]
        k = idx[-1]                       # [t][k] rows -> k is the lon offset; values run along lat
        if k < shape[0]:
            arr[k, :min(len(vals), shape[1])] = vals[:shape[1]]; rows += 1
    if rows == 0:
        raise ValueError("no precipitation rows in OPeNDAP response: " + text[:120].replace("\n", " "))
    arr[arr < 0] = np.nan                 # fill value -9999.9
    return arr


def list_files(session, day: datetime):
    url = f"{HOST}/data/{COLL}/{day:%Y}/{day.timetuple().tm_yday:03d}/"
    r = session.get(url, timeout=60)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return parse_listing(r.text)


def fetch_halfhour(session, name: str, end_utc: datetime, box):
    """One half-hour subset -> mm accumulated over the half hour [nlon, nlat]; cached as .npy."""
    f = OUT / f"{name}_{box[0]}_{box[1]}_{box[2]}_{box[3]}.npy"
    if f.exists():
        return np.load(f)
    start = end_utc - timedelta(minutes=30)
    i0, i1, j0, j1 = box
    url = (f"{HOST}/opendap/{COLL}/{start:%Y}/{start.timetuple().tm_yday:03d}/{name}.ascii"
           f"?precipitation[0:0][{i0}:{i1}][{j0}:{j1}]")
    r = session.get(url, timeout=120)
    if "urs.earthdata.nasa.gov" in r.url or r.status_code in (401, 403):
        raise PermissionError("Earthdata login rejected (check credentials and that the GES DISC app is approved)")
    r.raise_for_status()
    mm = parse_ascii(r.text, (i1 - i0 + 1, j1 - j0 + 1)) * 0.5          # mm/h over 30 min -> mm
    np.save(f, mm.astype("float32"))
    return mm


def fetch_imerg(pixels=None, session=None, now=None, log=print, pause=0.3):
    """Sum the latest 48 half-hours (24 h) -> per-pixel mm. Writes IMERG_FILE atomically. Never raises."""
    now = now or datetime.now(timezone.utc)
    fetched_at = datetime.now().isoformat(timespec="seconds")
    try:
        if pixels is None:
            from fetch_openmeteo import imd_pixels
            pixels = imd_pixels()
        if session is None:
            cred = credentials()
            if cred is None:
                return {"ok": False, "fetched_at": fetched_at, "error": "disabled: no Earthdata credentials"}
            session = EarthdataSession(cred)
        box = ner_box(pixels)
        files = []
        for back in (2, 1, 0):
            files += list_files(session, now - timedelta(days=back))
        files = sorted(set(files))
        if not files:
            return {"ok": False, "fetched_at": fetched_at, "error": "no IMERG files listed"}
        latest = files[-1][0]
        want = [(t, n) for t, n in files if latest - timedelta(hours=24) < t <= latest]
        total, n_ok = None, 0
        for t, n in want:
            try:
                mm = fetch_halfhour(session, n, t, box)
            except PermissionError:
                raise
            except Exception as e:
                log(f"imerg {n}: {e}"); continue
            total = mm if total is None else np.nansum(np.stack([total, mm]), axis=0)
            n_ok += 1
            time.sleep(pause)
        if n_ok < MIN_HALFHOURS:
            return {"ok": False, "fetched_at": fetched_at, "halfhours": n_ok, "error": f"only {n_ok}/48 half-hours available"}
        vals = pixel_means(total, box, pixels)
        payload = {"fetched_at": fetched_at, "end_utc": latest.isoformat(), "halfhours": n_ok,
                   "latency_h": round((now - latest).total_seconds() / 3600, 1),
                   "source": f"NASA GPM IMERG Early Run V07 (GES DISC {COLL}), 24 h total ending {latest:%Y-%m-%d %H:%M} UTC",
                   "points": {f"{a:.2f},{b:.2f}": round(float(v), 2) for (a, b), v in zip(pixels, vals) if np.isfinite(v)}}
        tmp = IMERG_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload)); os.replace(tmp, IMERG_FILE)
        return {"ok": True, "fetched_at": fetched_at, "end_utc": payload["end_utc"], "halfhours": n_ok,
                "latency_h": payload["latency_h"], "points": len(payload["points"]), "error": None}
    except Exception as e:
        return {"ok": False, "fetched_at": fetched_at, "error": f"{type(e).__name__}: {e}"[:300]}


if __name__ == "__main__":
    print(fetch_imerg())
    sys.exit(0)
