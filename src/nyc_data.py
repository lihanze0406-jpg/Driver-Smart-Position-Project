"""Fetch and prepare official NYC TLC trip summaries and taxi-zone centroids.

The trip endpoint is the SODA 2 JSON API supplied for ShiftSpot:
https://data.cityofnewyork.us/resource/nt46-nv3c.json

No synthetic or demo records are generated in this module.
"""

from __future__ import annotations

import os
import time
from typing import Any

import pandas as pd
import requests

TLC_TRIPS_API_URL = "https://data.cityofnewyork.us/resource/nt46-nv3c.json"
NYC_TAXI_ZONES_GEOJSON_URL = "https://data.cityofnewyork.us/resource/8meu-9t5y.geojson"

# SODA 2.0 endpoints allow a maximum of 50,000 records in one response.
PAGE_SIZE = 50_000
REQUEST_TIMEOUT_SECONDS = 120
MAX_RETRIES = 3


class SocrataAPIError(RuntimeError):
    """An error returned by the Socrata API, including its HTTP status code."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _get_app_token() -> str | None:
    """Read an optional token from Streamlit secrets or an environment variable."""
    token = os.getenv("SOCRATA_APP_TOKEN", "").strip()
    if token:
        return token

    # Import Streamlit lazily so this data module can also be used in scripts/tests.
    try:
        import streamlit as st

        token = str(st.secrets.get("SOCRATA_APP_TOKEN", "")).strip()
        return token or None
    except Exception:
        return None


def _make_session(app_token: str | None = None) -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "Accept": "application/json, application/geo+json",
            "User-Agent": "ShiftSpot/1.0 (NYC TLC public-data research project)",
        }
    )
    token = app_token or _get_app_token()
    if token:
        session.headers["X-App-Token"] = token
    return session


def _get_json(
    session: requests.Session,
    url: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any] | list[Any]:
    """GET JSON with retries for temporary errors and useful Socrata diagnostics."""
    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )

            if response.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES - 1:
                time.sleep(2**attempt)
                continue

            if not response.ok:
                body = (response.text or "").strip().replace("\n", " ")[:700]
                raise SocrataAPIError(
                    f"HTTP {response.status_code} from {response.url}. {body}",
                    status_code=response.status_code,
                )

            try:
                return response.json()
            except ValueError as exc:
                raise SocrataAPIError(
                    f"Socrata returned a response that was not valid JSON: {exc}"
                ) from exc

        except SocrataAPIError:
            raise
        except requests.RequestException as exc:
            last_error = exc
            if attempt < MAX_RETRIES - 1:
                time.sleep(2**attempt)
                continue

    raise SocrataAPIError(
        f"Could not connect to NYC Open Data after {MAX_RETRIES} attempts: {last_error}"
    ) from last_error


def _provider_filter(provider: str) -> str:
    """Return the SoQL license filter for the requested app(s)."""
    normalized = provider.strip().lower()

    if normalized in {"all apps", "all", "uber + lyft", "uber and lyft"}:
        return "hvfhs_license_num IN ('HV0003', 'HV0005')"
    if normalized == "uber":
        return "hvfhs_license_num = 'HV0003'"
    if normalized == "lyft":
        return "hvfhs_license_num = 'HV0005'"

    raise ValueError(
        "provider must be 'All apps', 'Uber', or 'Lyft'; "
        f"received {provider!r}."
    )


def _fetch_all_pages(
    session: requests.Session,
    url: str,
    base_params: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fetch a SODA result set in stable, non-overlapping 50,000-row pages."""
    all_rows: list[dict[str, Any]] = []
    offset = 0

    while True:
        params = dict(base_params)
        params["$limit"] = PAGE_SIZE
        params["$offset"] = offset

        payload = _get_json(session, url, params=params)
        if not isinstance(payload, list):
            raise SocrataAPIError(
                "Socrata returned an unexpected JSON structure; expected a list of records."
            )

        page = payload
        all_rows.extend(page)

        # A short page means the server has returned the final page.
        if len(page) < PAGE_SIZE:
            break

        offset += len(page)

    return all_rows


def fetch_tlc_summary(
    year: int = 2025,
    provider: str = "All apps",
    app_token: str | None = None,
) -> pd.DataFrame:
    """Return pickup-zone × weekday × hour aggregates from the TLC trip API.

    Returned columns are compatible with the existing ShiftSpot recommendation
    engine: location_id, dow, hour, trips, total_driver_pay, total_tips,
    total_trip_seconds.

    Socrata's weekday is Sunday=0 through Saturday=6. This function converts it
    to Python's weekday convention, Monday=0 through Sunday=6, because the app
    passes Python ``date`` objects to the recommendation engine.
    """
    provider_clause = _provider_filter(provider)
    start_timestamp = f"{int(year)}-01-01T00:00:00"
    end_timestamp = f"{int(year) + 1}-01-01T00:00:00"

    params = {
        "$select": (
            "pulocationid, "
            "date_extract_dow(request_datetime) AS dow, "
            "date_extract_hh(request_datetime) AS hour, "
            "count(*) AS trips, "
            "sum(driver_pay) AS total_driver_pay, "
            "sum(tips) AS total_tips, "
            "sum(trip_time) AS total_trip_seconds"
        ),
        "$where": (
            f"{provider_clause} "
            f"AND request_datetime >= '{start_timestamp}' "
            f"AND request_datetime < '{end_timestamp}' "
            "AND driver_pay > 0 "
            "AND trip_time > 0 "
            "AND pulocationid IS NOT NULL"
        ),
        "$group": (
            "pulocationid, "
            "date_extract_dow(request_datetime), "
            "date_extract_hh(request_datetime)"
        ),
        # Stable ordering is important when using OFFSET to retrieve later pages.
        "$order": (
            "pulocationid ASC, "
            "date_extract_dow(request_datetime) ASC, "
            "date_extract_hh(request_datetime) ASC"
        ),
    }

    session = _make_session(app_token)
    try:
        records = _fetch_all_pages(session, TLC_TRIPS_API_URL, params)
    finally:
        session.close()

    expected_columns = [
        "location_id",
        "dow",
        "hour",
        "trips",
        "total_driver_pay",
        "total_tips",
        "total_trip_seconds",
    ]
    if not records:
        return pd.DataFrame(columns=expected_columns)

    summary = pd.DataFrame.from_records(records)
    summary = summary.rename(columns={"pulocationid": "location_id"})

    missing = set(expected_columns) - set(summary.columns)
    if missing:
        raise SocrataAPIError(
            "The TLC API response is missing expected fields: " + ", ".join(sorted(missing))
        )

    summary = summary[expected_columns].copy()
    summary["location_id"] = summary["location_id"].astype(str)

    numeric_columns = [
        "dow",
        "hour",
        "trips",
        "total_driver_pay",
        "total_tips",
        "total_trip_seconds",
    ]
    for column in numeric_columns:
        summary[column] = pd.to_numeric(summary[column], errors="coerce")

    # Convert Socrata Sunday=0 to Python Monday=0.
    summary["dow"] = (summary["dow"] + 6) % 7

    summary = summary.dropna(subset=["location_id", "dow", "hour"])
    summary["dow"] = summary["dow"].astype(int)
    summary["hour"] = summary["hour"].astype(int)

    for column in ["trips", "total_driver_pay", "total_tips", "total_trip_seconds"]:
        summary[column] = summary[column].fillna(0.0)

    # Defensively combine any duplicate groups returned across pages.
    summary = (
        summary.groupby(["location_id", "dow", "hour"], as_index=False)[
            ["trips", "total_driver_pay", "total_tips", "total_trip_seconds"]
        ]
        .sum()
    )

    return summary[expected_columns].sort_values(
        ["location_id", "dow", "hour"], kind="stable"
    ).reset_index(drop=True)


def _ring_centroid(ring: list[list[float]]) -> tuple[float, float, float]:
    """Return planar (longitude, latitude, absolute area) for one polygon ring."""
    points = [(float(point[0]), float(point[1])) for point in ring if len(point) >= 2]
    if len(points) < 3:
        if not points:
            raise ValueError("Polygon ring has no coordinate points.")
        return (
            sum(point[0] for point in points) / len(points),
            sum(point[1] for point in points) / len(points),
            0.0,
        )

    if points[0] != points[-1]:
        points.append(points[0])

    cross_sum = 0.0
    centroid_x_sum = 0.0
    centroid_y_sum = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        cross = x1 * y2 - x2 * y1
        cross_sum += cross
        centroid_x_sum += (x1 + x2) * cross
        centroid_y_sum += (y1 + y2) * cross

    if abs(cross_sum) < 1e-15:
        inner = points[:-1]
        return (
            sum(point[0] for point in inner) / len(inner),
            sum(point[1] for point in inner) / len(inner),
            0.0,
        )

    centroid_x = centroid_x_sum / (3.0 * cross_sum)
    centroid_y = centroid_y_sum / (3.0 * cross_sum)
    area = abs(cross_sum) / 2.0
    return centroid_x, centroid_y, area


def _geometry_centroid(geometry: dict[str, Any]) -> tuple[float | None, float | None]:
    """Calculate an approximate centroid from GeoJSON Polygon/MultiPolygon data."""
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates") or []

    if geometry_type == "Polygon":
        polygons = [coordinates]
    elif geometry_type == "MultiPolygon":
        polygons = coordinates
    else:
        return None, None

    weighted_lon = 0.0
    weighted_lat = 0.0
    total_area = 0.0
    fallback_points: list[tuple[float, float]] = []

    for polygon in polygons:
        if not polygon:
            continue
        exterior_ring = polygon[0]
        try:
            lon, lat, area = _ring_centroid(exterior_ring)
            if area > 0:
                weighted_lon += lon * area
                weighted_lat += lat * area
                total_area += area
            else:
                fallback_points.extend(
                    (float(point[0]), float(point[1]))
                    for point in exterior_ring
                    if len(point) >= 2
                )
        except (TypeError, ValueError, IndexError):
            continue

    if total_area > 0:
        return weighted_lat / total_area, weighted_lon / total_area

    if fallback_points:
        return (
            sum(point[1] for point in fallback_points) / len(fallback_points),
            sum(point[0] for point in fallback_points) / len(fallback_points),
        )

    return None, None


def fetch_nyc_zones(app_token: str | None = None) -> pd.DataFrame:
    """Fetch official NYC Taxi Zones and calculate approximate centroid points.

    Output columns match the existing ShiftSpot engine/app: location_id, zone,
    borough, latitude, longitude.
    """
    session = _make_session(app_token)
    try:
        payload = _get_json(
            session,
            NYC_TAXI_ZONES_GEOJSON_URL,
            params={"$limit": 500},
        )
    finally:
        session.close()

    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise SocrataAPIError(
            "The NYC Taxi Zones endpoint returned an unexpected GeoJSON structure."
        )

    rows: list[dict[str, Any]] = []
    for feature in payload["features"]:
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}

        location_id = properties.get("locationid", properties.get("LocationID"))
        zone_name = properties.get("zone", properties.get("Zone"))
        borough = properties.get("borough", properties.get("Borough"))
        if location_id is None or zone_name is None:
            continue

        latitude, longitude = _geometry_centroid(geometry)
        rows.append(
            {
                "location_id": str(location_id),
                "zone": str(zone_name),
                "borough": str(borough) if borough is not None else "Unknown",
                "latitude": latitude,
                "longitude": longitude,
            }
        )

    zones = pd.DataFrame(
        rows,
        columns=["location_id", "zone", "borough", "latitude", "longitude"],
    )
    if zones.empty:
        raise SocrataAPIError("The NYC Taxi Zones endpoint returned no usable zone records.")

    zones = zones.drop_duplicates(subset=["location_id"]).sort_values(
        "location_id", key=lambda column: column.astype(int), kind="stable"
    )
    zones["latitude"] = pd.to_numeric(zones["latitude"], errors="coerce")
    zones["longitude"] = pd.to_numeric(zones["longitude"], errors="coerce")
    return zones.reset_index(drop=True)
