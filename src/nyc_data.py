"""Official NYC TLC data access for ShiftSpot.

The SODA 2 API is queried in bounded date windows (default: seven days).
If a range times out, it is recursively divided into smaller date ranges down
 to a single day. The app can cache each successful range independently.

No demo or synthetic data is generated here.
"""
from __future__ import annotations

import calendar
import os
import time
from datetime import date, timedelta
from typing import Any, Callable

import pandas as pd
import requests

TLC_TRIPS_API_URL = "https://data.cityofnewyork.us/resource/nt46-nv3c.json"
NYC_TAXI_ZONES_GEOJSON_URL = "https://data.cityofnewyork.us/resource/8meu-9t5y.geojson"

# A seven-day result can contain at most 265 pickup zones * 7 weekdays * 24
# hours = 44,520 grouped rows, below Socrata's 50,000-row response limit.
PAGE_SIZE = 50_000
DEFAULT_CHUNK_DAYS = 7
MIN_CHUNK_DAYS = 1
TRIP_REQUEST_TIMEOUT = (8, 30)  # connect timeout, read timeout (seconds)
ZONE_REQUEST_TIMEOUT = (8, 30)
MAX_RETRIES = 2
PROVIDERS = {"HV0003": "Uber", "HV0005": "Lyft"}
SUMMARY_COLUMNS = [
    "location_id", "provider", "weekday", "hour", "avg_trips",
    "avg_driver_pay_total", "avg_tips_total", "avg_trip_seconds_total",
]
RANGE_COLUMNS = [
    "location_id", "socrata_dow", "hour", "trips", "total_driver_pay",
    "total_tips", "total_trip_seconds",
]
VALUE_COLUMNS = ["trips", "total_driver_pay", "total_tips", "total_trip_seconds"]
GROUP_COLUMNS = ["location_id", "socrata_dow", "hour"]


class SocrataAPIError(RuntimeError):
    """An error returned by or while connecting to the Socrata API."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class SocrataTimeoutError(SocrataAPIError):
    """A read timeout likely caused by a query that is too expensive."""


class SocrataRangeTooLargeError(SocrataAPIError):
    """The grouped query filled the response limit and should be split."""


class SocrataTransportError(SocrataAPIError):
    """A retryable TLS/connection interruption; smaller date ranges may help."""


def _normalize_app_token(token: object) -> str | None:
    """Ignore blank and example placeholder values; a token is optional."""
    if token is None:
        return None
    value = str(token).strip().strip('"').strip("'").strip()
    if not value:
        return None
    normalized = value.lower().replace(" ", "_")
    placeholders = {
        "paste_your_socrata_app_token_here", "your_token_here",
        "your_socrata_app_token_here", "your_app_token_here", "changeme",
        "change_me", "none", "null",
    }
    if normalized in placeholders or "paste_your" in normalized or "your_token" in normalized:
        return None
    return value


def _get_app_token() -> str | None:
    token = _normalize_app_token(os.getenv("SOCRATA_APP_TOKEN"))
    if token:
        return token
    try:
        import streamlit as st
        return _normalize_app_token(st.secrets.get("SOCRATA_APP_TOKEN", ""))
    except Exception:
        return None


def _make_session(app_token: str | None = None) -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "Accept": "application/json, application/geo+json",
        "Accept-Encoding": "gzip",
        "Connection": "close",
        "User-Agent": "ShiftSpot/1.1 (NYC TLC public-data research project)",
    })
    token = _normalize_app_token(app_token) if app_token is not None else _get_app_token()
    if token:
        session.headers["X-App-Token"] = token
    return session


def _is_tls_eof_error(exc: BaseException) -> bool:
    """Detect abrupt TLS EOFs without misclassifying certificate failures."""
    message = f"{type(exc).__name__}: {exc}".lower()
    return any(
        marker in message
        for marker in (
            "eof occurred in violation of protocol",
            "ssleoferror",
            "unexpected eof while reading",
            "ssl routines:ssl3_read_n:unexpected eof",
        )
    )


def _get_json(
    session: requests.Session,
    url: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: tuple[int, int],
    context: str,
) -> dict[str, Any] | list[Any]:
    """GET JSON with bounded retries and typed timeout/TLS errors.

    A TLS EOF is not an HTTP status or a SoQL syntax error. It means the
    connection was closed unexpectedly. We retry it here; after retries, the
    caller may split the date range and retry with a smaller query.
    """
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(url, params=params, timeout=timeout)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES - 1:
                retry_after = response.headers.get("Retry-After")
                try:
                    pause = min(float(retry_after), 8.0) if retry_after else 1.5 * (attempt + 1)
                except (TypeError, ValueError):
                    pause = 1.5 * (attempt + 1)
                time.sleep(pause)
                continue
            if not response.ok:
                body = (response.text or "").strip().replace("\n", " ")[:700]
                diagnostic = ""
                if response.status_code == 403 and "invalid app_token" in body.lower():
                    diagnostic = (
                        " Remove the invalid SOCRATA_APP_TOKEN value; public NYC datasets "
                        "can be read without an application token."
                    )
                raise SocrataAPIError(
                    f"{context}: HTTP {response.status_code} from {response.url}. "
                    f"{body}{diagnostic}", status_code=response.status_code,
                )
            try:
                return response.json()
            except ValueError as exc:
                raise SocrataAPIError(f"{context}: Socrata returned invalid JSON: {exc}") from exc
        except SocrataAPIError:
            raise
        except requests.exceptions.ReadTimeout as exc:
            # Do not waste another full timeout retrying an expensive query.
            # Let the adaptive fetcher immediately split the date range.
            raise SocrataTimeoutError(
                f"{context}: Socrata did not return the grouped result within "
                f"{timeout[1]} seconds. ShiftSpot will retry using smaller "
                "date ranges."
            ) from exc
        except requests.exceptions.RequestException as exc:
            last_error = exc
            if attempt < MAX_RETRIES - 1:
                # Retry connection interruptions and other transient errors.
                time.sleep(1.5 * (attempt + 1))

    if isinstance(last_error, requests.exceptions.ReadTimeout):
        raise SocrataTimeoutError(
            f"{context}: Socrata did not return the grouped result within "
            f"{timeout[1]} seconds after {MAX_RETRIES} attempts."
        ) from last_error
    if last_error is not None and _is_tls_eof_error(last_error):
        raise SocrataTransportError(
            f"{context}: the TLS connection to NYC Open Data closed unexpectedly "
            f"(SSL EOF) after {MAX_RETRIES} attempts. ShiftSpot will retry the same "
            "data using a smaller date range."
        ) from last_error
    raise SocrataAPIError(
        f"{context}: request failed after {MAX_RETRIES} attempts. Last error: {last_error}"
    ) from last_error


def _provider_codes(provider: str) -> list[str]:
    normalized = provider.strip().lower()
    if normalized in {"all apps", "all", "uber + lyft", "uber and lyft"}:
        return ["HV0003", "HV0005"]
    if normalized == "uber":
        return ["HV0003"]
    if normalized == "lyft":
        return ["HV0005"]
    raise ValueError("provider must be 'All apps', 'Uber', or 'Lyft'.")


def _provider_filter(provider: str) -> str:
    """Return a SoQL license filter for compatibility with older tests/callers.

    The adaptive fetcher queries one license code at a time, but earlier
    ShiftSpot versions exposed this helper. Keep its public behavior stable.
    """
    codes = _provider_codes(provider)
    if len(codes) == 1:
        return f"hvfhs_license_num = '{codes[0]}'"
    return "hvfhs_license_num IN ('HV0003', 'HV0005')"


def _iter_date_ranges(year: int, chunk_days: int = DEFAULT_CHUNK_DAYS):
    """Yield half-open [start, end) date windows covering the calendar year."""
    if int(chunk_days) < 1:
        raise ValueError("chunk_days must be at least 1")
    cursor = date(int(year), 1, 1)
    year_end = date(int(year) + 1, 1, 1)
    while cursor < year_end:
        end = min(cursor + timedelta(days=int(chunk_days)), year_end)
        yield cursor, end
        cursor = end


def _normalize_range_frame(payload: list[dict[str, Any]], context: str) -> pd.DataFrame:
    if not payload:
        return pd.DataFrame(columns=RANGE_COLUMNS)
    frame = pd.DataFrame.from_records(payload)
    rename = {"pulocationid": "location_id", "dow": "socrata_dow"}
    frame = frame.rename(columns=rename)
    missing = set(RANGE_COLUMNS) - set(frame.columns)
    if missing:
        raise SocrataAPIError(
            f"{context}: API response missing fields: {', '.join(sorted(missing))}"
        )
    frame = frame[RANGE_COLUMNS].copy()
    frame["location_id"] = frame["location_id"].astype(str)
    for column in RANGE_COLUMNS[1:]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["socrata_dow", "hour"])
    frame[["socrata_dow", "hour"]] = frame[["socrata_dow", "hour"]].astype(int)
    frame[VALUE_COLUMNS] = frame[VALUE_COLUMNS].fillna(0.0)
    return frame.groupby(GROUP_COLUMNS, as_index=False)[VALUE_COLUMNS].sum()


def _combine_range_frames(frames: list[pd.DataFrame]) -> pd.DataFrame:
    nonempty = [frame for frame in frames if frame is not None and not frame.empty]
    if not nonempty:
        return pd.DataFrame(columns=RANGE_COLUMNS)
    combined = pd.concat(nonempty, ignore_index=True)
    return combined.groupby(GROUP_COLUMNS, as_index=False)[VALUE_COLUMNS].sum()


def fetch_provider_range(
    year: int,
    license_code: str,
    start_date: date | str,
    end_date: date | str,
    app_token: str | None = None,
) -> pd.DataFrame:
    """Aggregate one provider over [start_date, end_date) from SODA JSON."""
    if license_code not in PROVIDERS:
        raise ValueError("license_code must be HV0003 (Uber) or HV0005 (Lyft).")
    start = date.fromisoformat(start_date) if isinstance(start_date, str) else start_date
    end = date.fromisoformat(end_date) if isinstance(end_date, str) else end_date
    if end <= start:
        raise ValueError("end_date must be later than start_date")
    start_ts = f"{start.isoformat()}T00:00:00"
    end_ts = f"{end.isoformat()}T00:00:00"
    context = (
        f"NYC TLC trip API ({PROVIDERS[license_code]}, "
        f"{start.isoformat()} through { (end - timedelta(days=1)).isoformat() })"
    )
    params = {
        "$select": (
            "pulocationid, "
            "date_extract_dow(request_datetime) AS socrata_dow, "
            "date_extract_hh(request_datetime) AS hour, "
            "count(*) AS trips, "
            "sum(driver_pay) AS total_driver_pay, "
            "sum(tips) AS total_tips, "
            "sum(trip_time) AS total_trip_seconds"
        ),
        "$where": (
            f"hvfhs_license_num = '{license_code}' "
            f"AND request_datetime >= '{start_ts}' "
            f"AND request_datetime < '{end_ts}' "
            "AND driver_pay > 0 AND trip_time > 0 AND pulocationid IS NOT NULL"
        ),
        "$group": (
            "pulocationid, date_extract_dow(request_datetime), "
            "date_extract_hh(request_datetime)"
        ),
        # A <=7-day window can return at most 265 * 7 * 24 = 44,520 groups.
        # No ORDER BY is needed for this single page; omitting it avoids a costly sort.
        "$limit": PAGE_SIZE,
    }
    session = _make_session(app_token)
    try:
        payload = _get_json(
            session, TLC_TRIPS_API_URL, params=params,
            timeout=TRIP_REQUEST_TIMEOUT, context=context,
        )
    finally:
        session.close()
    if not isinstance(payload, list):
        raise SocrataAPIError(f"{context}: expected a JSON list of grouped records.")
    if len(payload) >= PAGE_SIZE:
        raise SocrataRangeTooLargeError(
            f"{context}: the grouped response reached the {PAGE_SIZE:,}-row limit. "
            "ShiftSpot will split this date range into smaller intervals."
        )
    return _normalize_range_frame(payload, context)


def _fetch_range_adaptive(
    range_fetcher: Callable[[int, str, date, date], pd.DataFrame],
    year: int,
    license_code: str,
    start: date,
    end: date,
) -> pd.DataFrame:
    """Retry timed-out/oversized ranges by recursively bisecting to one day."""
    try:
        return range_fetcher(year, license_code, start, end)
    except (SocrataTimeoutError, SocrataRangeTooLargeError, SocrataTransportError) as exc:
        days = (end - start).days
        if days <= MIN_CHUNK_DAYS:
            if isinstance(exc, SocrataTransportError):
                raise SocrataTransportError(
                    f"{exc} The TLS connection also failed for a one-day query "
                    f"({start.isoformat()} to {end.isoformat()}). This is now more "
                    "consistent with a network/proxy/TLS path problem than an oversized "
                    "date window. Try the small endpoint connectivity test in the "
                    "installation notes, or use TLC's official monthly Parquet files."
                ) from exc
            raise SocrataTimeoutError(
                f"{exc} The query still failed at the minimum one-day window "
                f"({start.isoformat()} to {end.isoformat()}). This is likely a "
                "Socrata-side query/runtime issue or a network path issue."
            ) from exc
        midpoint = start + timedelta(days=days // 2)
        left = _fetch_range_adaptive(range_fetcher, year, license_code, start, midpoint)
        right = _fetch_range_adaptive(range_fetcher, year, license_code, midpoint, end)
        return _combine_range_frames([left, right])


def _weekday_occurrences(year: int, monday_zero_weekday: int) -> int:
    """Count dates in a calendar year having the specified Python weekday."""
    jan1_weekday = date(year, 1, 1).weekday()
    days_in_year = 366 if calendar.isleap(year) else 365
    return 1 + (days_in_year - 1 - ((monday_zero_weekday - jan1_weekday) % 7)) // 7


def combine_monthly_provider_data(
    range_frames: list[pd.DataFrame], year: int, license_code: str
) -> pd.DataFrame:
    """Combine interval aggregates and normalize to one average matching weekday."""
    if license_code not in PROVIDERS:
        raise ValueError("license_code must be HV0003 or HV0005")
    raw = _combine_range_frames(range_frames)
    if raw.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    raw["weekday"] = (raw["socrata_dow"] - 1) % 7  # Socrata Sun=0 -> Python Mon=0
    occurrence_counts = {d: _weekday_occurrences(year, d) for d in range(7)}
    denominator = raw["weekday"].map(occurrence_counts).replace(0, 1)
    result = pd.DataFrame({
        "location_id": raw["location_id"].astype(str),
        "provider": PROVIDERS[license_code],
        "weekday": raw["weekday"].astype(int),
        "hour": raw["hour"].astype(int),
        "avg_trips": raw["trips"] / denominator,
        "avg_driver_pay_total": raw["total_driver_pay"] / denominator,
        "avg_tips_total": raw["total_tips"] / denominator,
        "avg_trip_seconds_total": raw["total_trip_seconds"] / denominator,
    })
    return result[SUMMARY_COLUMNS].sort_values(
        ["location_id", "weekday", "hour"], kind="stable"
    ).reset_index(drop=True)


def fetch_provider_month(
    year: int, license_code: str, month: int,
    range_fetcher: Callable[[int, str, date, date], pd.DataFrame] | None = None,
) -> pd.DataFrame:
    """Backward-compatible monthly helper, internally using adaptive 7-day ranges."""
    if not 1 <= int(month) <= 12:
        raise ValueError("month must be between 1 and 12")
    start = date(int(year), int(month), 1)
    end = date(int(year) + (int(month) == 12), (int(month) % 12) + 1, 1)
    fetcher = range_fetcher or fetch_provider_range
    frames = []
    cursor = start
    while cursor < end:
        range_end = min(cursor + timedelta(days=DEFAULT_CHUNK_DAYS), end)
        frames.append(_fetch_range_adaptive(fetcher, year, license_code, cursor, range_end))
        cursor = range_end
    return _combine_range_frames(frames)


def fetch_provider_summary(
    year: int = 2025,
    license_code: str = "HV0003",
    range_fetcher: Callable[[int, str, date, date], pd.DataFrame] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    chunk_days: int = DEFAULT_CHUNK_DAYS,
) -> pd.DataFrame:
    """Fetch one provider's year in bounded chunks, splitting slow chunks as needed."""
    if license_code not in PROVIDERS:
        raise ValueError("license_code must be HV0003 or HV0005")
    fetcher = range_fetcher or fetch_provider_range
    ranges = list(_iter_date_ranges(int(year), chunk_days))
    frames: list[pd.DataFrame] = []
    for index, (start, end) in enumerate(ranges, start=1):
        frames.append(_fetch_range_adaptive(fetcher, int(year), license_code, start, end))
        if progress_callback:
            progress_callback(
                index, len(ranges),
                f"Loaded {PROVIDERS[license_code]} {start.isoformat()} to "
                f"{(end - timedelta(days=1)).isoformat()} ({index}/{len(ranges)} ranges)",
            )
    return combine_monthly_provider_data(frames, int(year), license_code)


def fetch_tlc_summary(
    year: int = 2025,
    provider: str = "All apps",
    range_fetcher: Callable[[int, str, date, date], pd.DataFrame] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    chunk_days: int = DEFAULT_CHUNK_DAYS,
) -> pd.DataFrame:
    """Fetch selected provider(s), with per-range progress and adaptive splitting."""
    codes = _provider_codes(provider)
    total_ranges = len(list(_iter_date_ranges(int(year), chunk_days))) * len(codes)
    completed = 0
    results = []
    fetcher = range_fetcher or fetch_provider_range
    for code in codes:
        provider_frames = []
        ranges = list(_iter_date_ranges(int(year), chunk_days))
        for start, end in ranges:
            # Successful base ranges or recursively split subranges are cached by
            # the app's range_fetcher; failed ranges are not cached.
            provider_frames.append(_fetch_range_adaptive(fetcher, int(year), code, start, end))
            completed += 1
            if progress_callback:
                progress_callback(
                    completed, total_ranges,
                    f"Loaded {PROVIDERS[code]} through {(end - timedelta(days=1)).isoformat()} "
                    f"({completed}/{total_ranges} base ranges)",
                )
        results.append(combine_monthly_provider_data(provider_frames, int(year), code))
    if not results:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    return pd.concat(results, ignore_index=True)[SUMMARY_COLUMNS]


# ---------- Taxi-zone GeoJSON helpers ----------
def _ring_centroid(ring: list[list[float]]) -> tuple[float, float, float]:
    points = [(float(p[0]), float(p[1])) for p in ring if len(p) >= 2]
    if len(points) < 3:
        if not points:
            raise ValueError("Polygon ring has no coordinates")
        return sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points), 0.0
    if points[0] != points[-1]:
        points.append(points[0])
    cross_sum = cx_sum = cy_sum = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        cross = x1 * y2 - x2 * y1
        cross_sum += cross
        cx_sum += (x1 + x2) * cross
        cy_sum += (y1 + y2) * cross
    if abs(cross_sum) < 1e-15:
        inner = points[:-1]
        return sum(x for x, _ in inner) / len(inner), sum(y for _, y in inner) / len(inner), 0.0
    return cx_sum / (3 * cross_sum), cy_sum / (3 * cross_sum), abs(cross_sum) / 2


def _geometry_centroid(geometry: dict[str, Any]) -> tuple[float | None, float | None]:
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    polygons = [coordinates] if geometry_type == "Polygon" else coordinates if geometry_type == "MultiPolygon" else []
    weighted_lon = weighted_lat = area_total = 0.0
    fallback: list[tuple[float, float]] = []
    for polygon in polygons:
        if not polygon:
            continue
        try:
            lon, lat, area = _ring_centroid(polygon[0])
            if area > 0:
                weighted_lon += lon * area
                weighted_lat += lat * area
                area_total += area
            else:
                fallback.extend((float(p[0]), float(p[1])) for p in polygon[0] if len(p) >= 2)
        except (TypeError, ValueError, IndexError):
            continue
    if area_total:
        return weighted_lat / area_total, weighted_lon / area_total
    if fallback:
        return sum(y for _, y in fallback) / len(fallback), sum(x for x, _ in fallback) / len(fallback)
    return None, None


def fetch_nyc_zones(app_token: str | None = None) -> pd.DataFrame:
    """Fetch the official NYC taxi-zone GeoJSON and calculate zone centroids."""
    session = _make_session(app_token)
    try:
        payload = _get_json(
            session,
            NYC_TAXI_ZONES_GEOJSON_URL,
            params={"$limit": 300},
            timeout=ZONE_REQUEST_TIMEOUT,
            context="NYC Taxi Zones GeoJSON endpoint",
        )
    finally:
        session.close()
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise SocrataAPIError("NYC Taxi Zones endpoint: expected a GeoJSON FeatureCollection.")
    rows: list[dict[str, Any]] = []
    for feature in payload["features"]:
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        loc_id = properties.get("locationid", properties.get("LocationID"))
        zone = properties.get("zone", properties.get("Zone"))
        borough = properties.get("borough", properties.get("Borough"))
        if loc_id is None or zone is None:
            continue
        lat, lon = _geometry_centroid(geometry)
        rows.append({
            "location_id": str(loc_id),
            "zone": str(zone),
            "borough": str(borough) if borough is not None else "Unknown",
            "latitude": lat,
            "longitude": lon,
        })
    zones = pd.DataFrame(rows, columns=["location_id", "zone", "borough", "latitude", "longitude"])
    if zones.empty:
        raise SocrataAPIError("NYC Taxi Zones endpoint returned no usable zone records.")
    zones = zones.drop_duplicates("location_id").copy()
    zones["latitude"] = pd.to_numeric(zones["latitude"], errors="coerce")
    zones["longitude"] = pd.to_numeric(zones["longitude"], errors="coerce")
    return zones.sort_values("location_id", key=lambda s: s.astype(int), kind="stable").reset_index(drop=True)
