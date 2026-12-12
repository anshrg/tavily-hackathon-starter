"""Address -> Austin City Council district lookup.

geocode (US Census Geocoder, keyless, online) -> point-in-polygon against a local
copy of the City of Austin "Single Member Districts" layer (2022 ICRC map).
Falls back to querying the live City ArcGIS layer if the local file is missing.

    from geo import council_district
    council_district("301 W 2nd St, Austin, TX 78701")
    # -> (9, 'Matched 301 W 2ND ST, AUSTIN, TX, 78701 → District 9')
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import httpx

TIMEOUT = 8.0
DATA_FILE = Path(__file__).resolve().parent / "data" / "council_districts.geojson"

CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
# City of Austin, "Council Districts Fill" (BOUNDARIES_single_member_districts), field COUNCIL_DISTRICT
DISTRICTS_URL = (
    "https://services.arcgis.com/0L95CJ0VTaxqcmED/ArcGIS/rest/services/"
    "BOUNDARIES_single_member_districts/FeatureServer/0"
)

OUTSIDE_MSG = "That address is outside the City of Austin"
NOT_FOUND_MSG = "Address not found"


# ---------------------------------------------------------------- geocoding

def _normalize(address: str) -> str:
    a = " ".join(address.split())
    low = a.lower()
    # If no city/state given, assume Austin, TX.
    if not re.search(r"\b(tx|texas)\b", low) and "austin" not in low:
        a += ", Austin, TX"
    elif "austin" not in low and not re.search(r",", a):
        a += ", Austin, TX"
    return a


def _geocode(address: str) -> tuple[float, float, str] | None:
    """Return (lon, lat, matched_address) or None if no match. Raises on network errors."""
    r = httpx.get(
        CENSUS_URL,
        params={"address": address, "benchmark": "Public_AR_Current", "format": "json"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    matches = r.json().get("result", {}).get("addressMatches", [])
    if not matches:
        return None
    m = matches[0]
    c = m["coordinates"]
    return float(c["x"]), float(c["y"]), m.get("matchedAddress", address)


# ---------------------------------------------------------- point in polygon

@lru_cache(maxsize=1)
def _load_districts() -> list[tuple[int, list, tuple[float, float, float, float]]]:
    """[(district, polygons, bbox)], polygons = list of rings-lists (outer first, then holes)."""
    gj = json.loads(DATA_FILE.read_text())
    out = []
    for f in gj["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        xs = [p[0] for poly in polys for p in poly[0]]
        ys = [p[1] for poly in polys for p in poly[0]]
        out.append((int(f["properties"]["COUNCIL_DISTRICT"]), polys,
                    (min(xs), min(ys), max(xs), max(ys))))
    return out


def _in_ring(x: float, y: float, ring: list) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _district_local(lon: float, lat: float) -> int | None:
    for dist, polys, (x0, y0, x1, y1) in _load_districts():
        if not (x0 <= lon <= x1 and y0 <= lat <= y1):
            continue
        for poly in polys:
            if _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, h) for h in poly[1:]):
                return dist
    return None


def _district_remote(lon: float, lat: float) -> int | None:
    r = httpx.get(
        DISTRICTS_URL + "/query",
        params={
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "outFields": "COUNCIL_DISTRICT",
            "returnGeometry": "false", "f": "json",
        },
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    feats = r.json().get("features", [])
    return int(feats[0]["attributes"]["COUNCIL_DISTRICT"]) if feats else None


def district_for_point(lon: float, lat: float) -> int | None:
    try:
        return _district_local(lon, lat)
    except Exception:
        return _district_remote(lon, lat)


# ------------------------------------------------------------------- public

@lru_cache(maxsize=512)
def _lookup(address: str) -> tuple[int | None, str]:
    try:
        hit = _geocode(address)
    except Exception:
        return None, "Address lookup service unavailable — please try again"
    if hit is None:
        return None, NOT_FOUND_MSG
    lon, lat, matched = hit
    try:
        d = district_for_point(lon, lat)
    except Exception:
        return None, "Council district service unavailable — please try again"
    if d is None:
        return None, f"{OUTSIDE_MSG} ({matched})"
    return d, f"Matched {matched} → District {d}"


def council_district(address: str) -> tuple[int | None, str]:
    """Return (Austin City Council district number 1-10, or None; a short human message).
    Message examples: 'Matched 301 W 2nd St, Austin, TX 78701 → District 9',
    'That address is outside the City of Austin', 'Address not found'."""
    try:
        if not address or not address.strip() or not re.search(r"[A-Za-z0-9]", address):
            return None, NOT_FOUND_MSG
        return _lookup(_normalize(address))
    except Exception:
        return None, NOT_FOUND_MSG


if __name__ == "__main__":
    import sys
    for a in sys.argv[1:]:
        print(a, "->", council_district(a))
