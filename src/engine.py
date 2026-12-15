"""Recommendation logic for ShiftSpot.

The engine ranks taxi zones using historical completed-trip activity and driver
payout data. It intentionally does not claim to know the number of idle drivers
or real-time ride availability.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

REQUIRED_SUMMARY_COLUMNS = {
    "location_id",
    "provider",
    "weekday",
    "hour",
    "avg_trips",
    "avg_driver_pay_total",
    "avg_tips_total",
    "avg_trip_seconds_total",
}
REQUIRED_ZONE_COLUMNS = {"location_id", "zone", "borough", "latitude", "longitude"}


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the straight-line distance between two coordinate pairs in miles."""
    earth_radius_miles = 3958.7613
    phi1, phi2 = np.radians([float(lat1), float(lat2)])
    d_phi = np.radians(float(lat2) - float(lat1))
    d_lambda = np.radians(float(lon2) - float(lon1))
    a = np.sin(d_phi / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(d_lambda / 2) ** 2
    return float(2 * earth_radius_miles * np.arcsin(np.sqrt(a)))


def _score_percentile(values: pd.Series) -> pd.Series:
    """Convert a metric to a 0-100 relative percentile score."""
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().sum() <= 1 or numeric.max() == numeric.min():
        return pd.Series(50.0, index=values.index)
    return numeric.rank(method="average", pct=True) * 100


def _hour_buckets(target_date: date, start_hour: int, duration_hours: int) -> list[tuple[int, int]]:
    """Return (Monday=0 weekday, hour) buckets, including midnight crossover."""
    start = datetime.combine(target_date, time(hour=start_hour))
    buckets = []
    for offset in range(duration_hours):
        current = start + timedelta(hours=offset)
        buckets.append((current.weekday(), current.hour))
    return buckets


def build_recommendations(
    summary: pd.DataFrame,
    zones: pd.DataFrame,
    start_location_id: str | int,
    target_date: date,
    start_hour: int,
    duration_hours: int,
    radius_miles: float = 5.0,
    provider: str = "All apps",
    priority: str = "Balanced",
) -> pd.DataFrame:
    """Rank nearby pickup zones for a planned driver shift.

    ``summary`` contains average activity for one occurrence of each weekday/hour
    (not raw annual totals). All pay measures are historical gross driver pay plus
    tips. The engaged-hour measure excludes time spent waiting or driving to a
    pickup, so it is not a true online hourly earning rate.
    """
    missing_summary = REQUIRED_SUMMARY_COLUMNS - set(summary.columns)
    missing_zones = REQUIRED_ZONE_COLUMNS - set(zones.columns)
    if missing_summary:
        raise ValueError(f"Trip summary is missing columns: {', '.join(sorted(missing_summary))}")
    if missing_zones:
        raise ValueError(f"Zone reference is missing columns: {', '.join(sorted(missing_zones))}")
    if not 0 <= int(start_hour) <= 23:
        raise ValueError("Start hour must be between 0 and 23.")
    if not 1 <= int(duration_hours) <= 12:
        raise ValueError("Duration must be between 1 and 12 hours.")
    if float(radius_miles) <= 0:
        raise ValueError("Radius must be greater than zero.")

    zones = zones.copy()
    summary = summary.copy()
    zones["location_id"] = zones["location_id"].astype(str)
    summary["location_id"] = summary["location_id"].astype(str)
    start_id = str(start_location_id)
    start_rows = zones.loc[zones["location_id"] == start_id]
    if start_rows.empty:
        raise ValueError("The selected starting zone was not found in the zone reference.")
    start_zone = start_rows.iloc[0]

    if provider != "All apps":
        summary = summary.loc[summary["provider"].astype(str).str.lower() == provider.lower()]

    buckets = _hour_buckets(target_date, int(start_hour), int(duration_hours))
    selected_parts = []
    for weekday, hour in buckets:
        part = summary.loc[
            (pd.to_numeric(summary["weekday"], errors="coerce") == weekday)
            & (pd.to_numeric(summary["hour"], errors="coerce") == hour)
        ]
        if not part.empty:
            selected_parts.append(part)
    if not selected_parts:
        return pd.DataFrame()

    selected = pd.concat(selected_parts, ignore_index=True)
    numeric_fields = ["avg_trips", "avg_driver_pay_total", "avg_tips_total", "avg_trip_seconds_total"]
    for field in numeric_fields:
        selected[field] = pd.to_numeric(selected[field], errors="coerce").fillna(0)
    by_zone = selected.groupby("location_id", as_index=False)[numeric_fields].sum()
    by_zone = by_zone.rename(columns={
        "avg_trips": "expected_pickups_during_shift",
        "avg_driver_pay_total": "expected_driver_pay_during_shift",
        "avg_tips_total": "expected_tips_during_shift",
        "avg_trip_seconds_total": "expected_passenger_trip_seconds",
    })
    results = by_zone.merge(zones, on="location_id", how="inner")
    if results.empty:
        return results

    # Prefer a real geographic radius. If centroids are missing, use the same
    # borough as a transparent fallback rather than inventing distances.
    coords_available = (
        pd.notna(start_zone.get("latitude"))
        and pd.notna(start_zone.get("longitude"))
        and results["latitude"].notna().all()
        and results["longitude"].notna().all()
    )
    if coords_available:
        results["distance_miles"] = results.apply(
            lambda row: haversine_miles(
                start_zone["latitude"], start_zone["longitude"], row["latitude"], row["longitude"]
            ),
            axis=1,
        )
        results = results.loc[results["distance_miles"] <= float(radius_miles)].copy()
        results.attrs["proximity_mode"] = "straight-line radius"
    else:
        results = results.loc[results["borough"] == start_zone["borough"]].copy()
        results["distance_miles"] = np.nan
        results.attrs["proximity_mode"] = "same-borough fallback (zone coordinates unavailable)"

    if results.empty:
        return results

    results["avg_driver_pay_per_trip"] = np.where(
        results["expected_pickups_during_shift"] > 0,
        results["expected_driver_pay_during_shift"] / results["expected_pickups_during_shift"],
        np.nan,
    )
    results["avg_tips_per_trip"] = np.where(
        results["expected_pickups_during_shift"] > 0,
        results["expected_tips_during_shift"] / results["expected_pickups_during_shift"],
        np.nan,
    )
    engaged_hours = results["expected_passenger_trip_seconds"] / 3600
    results["gross_pay_per_engaged_hour"] = np.where(
        engaged_hours > 0,
        (results["expected_driver_pay_during_shift"] + results["expected_tips_during_shift"]) / engaged_hours,
        np.nan,
    )

    results["demand_score"] = _score_percentile(results["expected_pickups_during_shift"])
    results["pay_score"] = _score_percentile(results["gross_pay_per_engaged_hour"])
    if priority == "More ride requests":
        demand_weight, pay_weight = 0.80, 0.20
    elif priority == "Higher gross pay per engaged hour":
        demand_weight, pay_weight = 0.30, 0.70
    else:
        demand_weight, pay_weight = 0.60, 0.40
    results["opportunity_score"] = (
        demand_weight * results["demand_score"] + pay_weight * results["pay_score"]
    )
    results = results.sort_values(
        ["opportunity_score", "expected_pickups_during_shift"], ascending=[False, False]
    ).reset_index(drop=True)
    return results
