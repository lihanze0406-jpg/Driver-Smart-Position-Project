"""Public NYC TLC data accessors (no Uber or Lyft credentials required)."""
from __future__ import annotations

import math

import pandas as pd
import requests

TRIP_DATASET_ID = "nt46-nv3c"  # 2025 High Volume FHV Trip Data
ZONE_DATASET_ID = "8meu-9t5y"  # NYC Taxi Zones
BASE_URL = "https://data.cityofnewyork.us/resource"
PROVIDERS = {"HV0003": "Uber", "HV0005": "Lyft"}


def _weekday_occurrences(year: int, weekday_monday_zero: int) -> int:
    """Count occurrences of a weekday in a calendar year."""
    first = pd.Timestamp(year=year, month=1, day=1)
    last = pd.Timestamp(year=year + 1, month=1, day=1)
    return int(sum(1 for day in pd.date_range(first, last - pd.Timedelta(days=1)) if day.weekday() == weekday_monday_zero))



def fetch_provider_summary(year: int = 2025, license_code: str = "HV0003", timeout: int = 90) -> pd.DataFrame:
    """Fetch one provider's historical average trips and payout by zone/weekday/hour.

    The Socrata query aggregates on the server, avoiding a download of hundreds
    of millions of individual records. The API is public and needs no app token.
    """
    if license_code not in PROVIDERS:
        raise ValueError("Only the Uber (HV0003) and Lyft (HV0005) records are supported.")
    start = f"{year}-01-01T00:00:00"
    end = f"{year + 1}-01-01T00:00:00"
    params = {
        "$select": (
            "pulocationid, date_extract_dow(request_datetime) as dow, "
            "date_extract_hh(request_datetime) as hour, count(*) as trips, "
            "sum(driver_pay) as total_driver_pay, sum(tips) as total_tips, "
            "sum(trip_time) as total_trip_seconds"
        ),
        "$where": (
            f"hvfhs_license_num='{license_code}' AND request_datetime >= '{start}' "
            f"AND request_datetime < '{end}' AND driver_pay > 0 AND trip_time > 0 "
            "AND pulocationid IS NOT NULL"
        ),
        "$group": "pulocationid, date_extract_dow(request_datetime), date_extract_hh(request_datetime)",
        "$limit": 50000,
    }
    url = f"{BASE_URL}/{TRIP_DATASET_ID}.json"
    response = requests.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    rows = response.json()
    if not rows:
        raise RuntimeError(f"The NYC TLC API returned no {PROVIDERS[license_code]} records for {year}.")
    raw = pd.DataFrame(rows)
    required = {"pulocationid", "dow", "hour", "trips", "total_driver_pay", "total_tips", "total_trip_seconds"}
    missing = required - set(raw.columns)
    if missing:
        raise RuntimeError(f"The NYC TLC API response is missing fields: {', '.join(sorted(missing))}")

    # Socrata's date_extract_dow uses Sunday=0; app logic uses Monday=0.
    raw["weekday"] = (pd.to_numeric(raw["dow"], errors="coerce").astype(int) - 1) % 7
    raw["hour"] = pd.to_numeric(raw["hour"], errors="coerce").astype(int)
    raw["location_id"] = raw["pulocationid"].astype(str)
    for column in ["trips", "total_driver_pay", "total_tips", "total_trip_seconds"]:
        raw[column] = pd.to_numeric(raw[column], errors="coerce").fillna(0.0)

    # Normalize annual totals into averages for one matching weekday/hour.
    occurrences_by_weekday = {day: _weekday_occurrences(year, day) for day in range(7)}
    raw["weekday_occurrences"] = raw["weekday"].map(occurrences_by_weekday)
    denominator = raw["weekday_occurrences"].replace(0, 1)
    output = pd.DataFrame({
        "location_id": raw["location_id"],
        "provider": PROVIDERS[license_code],
        "weekday": raw["weekday"],
        "hour": raw["hour"],
        "avg_trips": raw["trips"] / denominator,
        "avg_driver_pay_total": raw["total_driver_pay"] / denominator,
        "avg_tips_total": raw["total_tips"] / denominator,
        "avg_trip_seconds_total": raw["total_trip_seconds"] / denominator,
    })
    return output


def fetch_tlc_summary(year: int = 2025, provider: str = "All apps") -> pd.DataFrame:
    """Fetch Uber, Lyft, or both and return the common summary schema."""
    selected_codes = {
        "All apps": ["HV0003", "HV0005"],
        "Uber": ["HV0003"],
        "Lyft": ["HV0005"],
    }.get(provider)
    if selected_codes is None:
        raise ValueError("Provider must be All apps, Uber, or Lyft.")
    frames = [fetch_provider_summary(year, code) for code in selected_codes]
    return pd.concat(frames, ignore_index=True)


def _coordinate_pairs(value) -> list[tuple[float, float]]:
    """Recursively collect GeoJSON coordinate pairs from nested geometry."""
    pairs: list[tuple[float, float]] = []
    if isinstance(value, (list, tuple)):
        if len(value) >= 2 and isinstance(value[0], (int, float)) and isinstance(value[1], (int, float)):
            pairs.append((float(value[0]), float(value[1])))
        else:
            for item in value:
                pairs.extend(_coordinate_pairs(item))
    return pairs


def fetch_nyc_zones(timeout: int = 45) -> pd.DataFrame:
    """Fetch the 263 official TLC taxi zones and approximate zone centroids."""
    url = f"{BASE_URL}/{ZONE_DATASET_ID}.geojson"
    response = requests.get(url, params={"$limit": 300}, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    features = payload.get("features", [])
    rows = []
    for feature in features:
        properties = feature.get("properties", {})
        geometry = feature.get("geometry") or properties.get("the_geom") or {}
        coordinates = geometry.get("coordinates", []) if isinstance(geometry, dict) else []
        pairs = _coordinate_pairs(coordinates)
        latitude = sum(pair[1] for pair in pairs) / len(pairs) if pairs else math.nan
        longitude = sum(pair[0] for pair in pairs) / len(pairs) if pairs else math.nan
        location_id = properties.get("locationid") or properties.get("LocationID")
        zone = properties.get("zone") or properties.get("Zone")
        borough = properties.get("borough") or properties.get("Borough")
        if location_id is None or not zone or not borough:
            continue
        rows.append({
            "location_id": str(location_id),
            "zone": str(zone),
            "borough": str(borough),
            "latitude": latitude,
            "longitude": longitude,
        })
    zones = pd.DataFrame(rows)
    if zones.empty:
        raise RuntimeError("The NYC taxi-zone service returned no recognizable zone records.")
    return zones.drop_duplicates(subset=["location_id"]).reset_index(drop=True)
