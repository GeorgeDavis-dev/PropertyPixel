"""Free NSW government data lookups. No API keys, no captchas.

Sources (all public, tested Dec 2026):
  * NSW ePlanning API        address -> property id -> lot / plan (SP, DP)
  * NSW Spatial StrataHub    strata plan number -> registration date, lot count
  * NSW Historical Imagery   aerial photo tiles from 1943 to 2005
  * SIX Maps NSW_Imagery     current aerial photo tile
"""

from __future__ import annotations

import asyncio
import math
import re
from datetime import datetime, timezone

import httpx

EPLANNING = "https://api.apps1.nsw.gov.au/planning/viewersf/V1/ePlanningApi"
STRATAHUB = "https://portal.spatial.nsw.gov.au/server/rest/services/StrataHub/MapServer/0/query"
HIST_TILE = "https://portal.spatial.nsw.gov.au/tileservices/Hosted/HistoricalImagery{year}/MapServer/tile/{z}/{y}/{x}"
CURRENT_TILE = "https://maps.six.nsw.gov.au/arcgis/rest/services/public/NSW_Imagery/MapServer/tile/{z}/{y}/{x}"

# Years Spatial Services has published for Sydney. Not every year covers every suburb,
# so each tile is checked before it is returned.
HIST_YEARS = [1943, 1951, 1955, 1961, 1965, 1971, 1975, 1978, 1982, 1986, 1991, 1994, 1998, 2004]
TILE_ZOOM = 18
HEADERS = {"User-Agent": "PropertyPixel/0.1 (building age research tool)"}

STREET_TYPES = {
    "st": "street", "rd": "road", "ave": "avenue", "av": "avenue", "pl": "place", "pde": "parade",
    "cres": "crescent", "cr": "crescent", "dr": "drive", "hwy": "highway", "ln": "lane", "tce": "terrace",
    "ct": "court", "cct": "circuit", "cl": "close", "bvd": "boulevard", "blvd": "boulevard",
}


def normalise_address(text: str) -> dict:
    """'5/20 Bayley St, Marrickville NSW 2204' -> parts used for searching."""
    t = text.upper().replace(",", " ")
    t = re.sub(r"\b(NSW|N\.S\.W\.)\b", " ", t)
    t = re.sub(r"\b\d{4}\b\s*$", " ", t.strip())
    unit = None
    m = re.match(r"\s*(?:UNIT|APT|APARTMENT)?\s*([0-9A-Z]+)\s*/\s*(.*)", t)
    if m:
        unit, t = m.group(1), m.group(2)
    words = t.split()
    words = [STREET_TYPES.get(w.lower(), w.lower()).upper() for w in words]
    number = words[0] if words and re.match(r"^\d", words[0]) else None
    rest = words[1:] if number else words
    return {"unit": unit, "number": number, "rest": " ".join(rest), "full": " ".join(words)}


def _num_in_range(target: str, label: str) -> bool:
    """Does street number '19' sit inside an address label like '19-25A'?"""
    try:
        tn = int(re.match(r"\d+", target).group())
    except (AttributeError, TypeError):
        return False
    m = re.match(r"(\d+)[A-Z]?(?:-(\d+)[A-Z]?)?$", label)
    if not m:
        return False
    lo = int(m.group(1))
    hi = int(m.group(2) or lo)
    return lo <= tn <= hi


def mercator_to_lonlat(x: float, y: float) -> tuple[float, float]:
    lon = x / 6378137.0 * 180 / math.pi
    lat = (2 * math.atan(math.exp(y / 6378137.0)) - math.pi / 2) * 180 / math.pi
    return lon, lat


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int, float, float]:
    """Tile x, y plus where the point sits inside that tile (0..1 from the top left)."""
    n = 2 ** z
    fx = (lon + 180) / 360 * n
    fy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int(fx), int(fy), fx - int(fx), fy - int(fy)


async def _eplanning_address(client: httpx.AsyncClient, query: str) -> list[dict]:
    r = await client.get(f"{EPLANNING}/address", params={"a": query, "noOfRecords": 10})
    r.raise_for_status()
    return r.json() or []


async def find_property(client: httpx.AsyncClient, address: str) -> dict | None:
    parts = normalise_address(address)
    queries = []
    if parts["unit"] and parts["number"]:
        queries.append(f"{parts['unit']} {parts['number']} {parts['rest']}")
    queries.append(parts["full"])
    street = parts["rest"]
    for q in queries:
        for hit in await _eplanning_address(client, q):
            label = hit["address"].upper()
            # ePlanning does fuzzy matching (PILE -> PINE), so insist the street words match.
            if all(w in label for w in street.split()[:-1] or street.split()):
                return hit
    return None


async def lots_for_property(client: httpx.AsyncClient, prop_id: int) -> list[dict]:
    r = await client.get(f"{EPLANNING}/lot", params={"propId": prop_id})
    r.raise_for_status()
    return r.json() or []


async def strata_plan(client: httpx.AsyncClient, plan_number: int) -> dict | None:
    r = await client.get(STRATAHUB, params={
        "where": f"plannumber={plan_number}",
        "outFields": "plannumber,registrationdate,lottotal,address",
        "returnGeometry": "false", "f": "json",
    })
    feats = r.json().get("features", [])
    return feats[0]["attributes"] if feats else None


async def strata_at_point(client: httpx.AsyncClient, x: float, y: float) -> dict | None:
    """Strata plan whose boundary contains a Web Mercator point (the lot centre)."""
    r = await client.get(STRATAHUB, params={
        "geometry": f"{x},{y}", "geometryType": "esriGeometryPoint", "inSR": 3857,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "plannumber,registrationdate,lottotal,address",
        "returnGeometry": "false", "f": "json",
    })
    feats = r.json().get("features", [])
    # Oldest plan first: a later plan on the same land is usually a redevelopment or subdivision.
    feats.sort(key=lambda f: f["attributes"].get("registrationdate") or 0)
    return feats[0]["attributes"] if feats else None


async def strata_by_street(client: httpx.AsyncClient, number: str, street_and_suburb: str) -> dict | None:
    """Fallback when the address search fails: scan StrataHub for the street and match number ranges."""
    safe = street_and_suburb.replace("'", "")
    r = await client.get(STRATAHUB, params={
        "where": f"address LIKE '%{safe}%'",
        "outFields": "plannumber,registrationdate,lottotal,address",
        "returnGeometry": "false", "f": "json",
    })
    for f in r.json().get("features", []):
        a = f["attributes"]
        label = a["address"].split()[0] if a.get("address") else ""
        if number and _num_in_range(number, label):
            return a
    return None


def _ms_to_date(ms: int | None) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat()


async def aerial_history(client: httpx.AsyncClient, lon: float, lat: float) -> list[dict]:
    x, y, px, py = lonlat_to_tile(lon, lat, TILE_ZOOM)
    marker = {"x": round(px, 3), "y": round(py, 3)}

    async def check(year: int):
        url = HIST_TILE.format(year=year, z=TILE_ZOOM, y=y, x=x)
        try:
            r = await client.get(url)
            # Blank tiles outside a survey's coverage come back as tiny PNGs.
            if r.status_code == 200 and len(r.content) > 3000:
                return {"year": year, "url": url, "marker": marker}
        except httpx.HTTPError:
            pass
        return None

    found = await asyncio.gather(*(check(yr) for yr in HIST_YEARS))
    tiles = [t for t in found if t]
    tiles.append({"year": "current", "url": CURRENT_TILE.format(z=TILE_ZOOM, y=y, x=x), "marker": marker})
    return tiles


def score_from_records(plan_type: str | None, reg_date: str | None) -> dict:
    """Turn title records into a pre-1990 probability with a plain reason.

    A strata plan can only be registered once the building exists, so a registration date
    before 1990 is near proof. A later date is weak evidence because many 1960s and 1970s
    blocks were converted from company title to strata in the 1980s to 2000s.
    """
    if plan_type == "SP" and reg_date:
        year = int(reg_date[:4])
        if year < 1990:
            return {"p_pre1990": 0.98, "weight": 3.0,
                    "reason": f"Strata plan registered {reg_date}, so the building existed before 1990."}
        if year < 2000:
            return {"p_pre1990": 0.55, "weight": 0.6,
                    "reason": f"Strata plan registered {reg_date}. Could be new build or a conversion of an older block."}
        return {"p_pre1990": 0.2, "weight": 1.0,
                "reason": f"Strata plan registered {reg_date}. Most likely a newer building, unless it was a late conversion."}
    if plan_type == "DP":
        return {"p_pre1990": 0.7, "weight": 0.8,
                "reason": "No strata plan, only a deposited plan. Unit blocks like this are often older company title buildings."}
    return {"p_pre1990": 0.5, "weight": 0.0, "reason": "No title record found."}


async def lookup(address: str) -> dict:
    out: dict = {"address_input": address, "matched_address": None, "plans": [], "strata": None,
                 "aerials": [], "records_score": score_from_records(None, None), "notes": []}
    parts = normalise_address(address)
    async with httpx.AsyncClient(timeout=20, headers=HEADERS) as client:
        hit = await find_property(client, address)
        lonlat = None
        centre = None
        plan_type = None
        if hit:
            out["matched_address"] = hit["address"]
            lots = await lots_for_property(client, hit["propId"])
            plans = sorted({l["attributes"]["LotDescription"].split("/")[-1] for l in lots})
            out["plans"] = plans
            ring = lots[0]["geometry"]["rings"][0] if lots else None
            if ring:
                cx = sum(p[0] for p in ring) / len(ring)
                cy = sum(p[1] for p in ring) / len(ring)
                centre = (cx, cy)
                lonlat = mercator_to_lonlat(cx, cy)
            sps = [int(p[2:]) for p in plans if p.startswith("SP")]
            if sps:
                plan_type = "SP"
                s = await strata_plan(client, min(sps))
                if s:
                    out["strata"] = {**s, "registrationdate": _ms_to_date(s.get("registrationdate"))}
            elif any(p.startswith("DP") for p in plans):
                plan_type = "DP"
        if not out["strata"] and centre and plan_type != "DP":
            s = await strata_at_point(client, *centre)
            if s:
                plan_type = "SP"
                out["strata"] = {**s, "registrationdate": _ms_to_date(s.get("registrationdate"))}
                out["notes"].append(f"Matched strata plan by map position: {s.get('address')}")
        if not hit and parts["number"]:
            s = await strata_by_street(client, parts["number"], parts["rest"])
            if s:
                plan_type = "SP"
                out["strata"] = {**s, "registrationdate": _ms_to_date(s.get("registrationdate"))}
                out["notes"].append(f"Matched strata plan by street scan: {s.get('address')}")
        if not hit and not out["strata"]:
            out["notes"].append("Address not found in NSW ePlanning. Try the format '5/20 Bayley Street Marrickville'.")
        if lonlat:
            out["lonlat"] = lonlat
            out["aerials"] = await aerial_history(client, *lonlat)
        reg = out["strata"]["registrationdate"] if out["strata"] else None
        out["records_score"] = score_from_records(plan_type, reg)
    return out
