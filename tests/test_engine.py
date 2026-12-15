from datetime import date

import pandas as pd
import pytest

from src.engine import build_recommendations, haversine_miles


@pytest.fixture
def zones():
    return pd.DataFrame([
        {"location_id": "A", "zone": "Area A", "borough": "Manhattan", "latitude": 40.7500, "longitude": -73.9900},
        {"location_id": "B", "zone": "Area B", "borough": "Manhattan", "latitude": 40.7510, "longitude": -73.9910},
        {"location_id": "C", "zone": "Area C", "borough": "Queens", "latitude": 40.7800, "longitude": -73.8700},
    ])


@pytest.fixture
def summary():
    return pd.DataFrame([
        {"location_id": "A", "provider": "Uber", "weekday": 0, "hour": 9,
         "avg_trips": 10, "avg_driver_pay_total": 200, "avg_tips_total": 20, "avg_trip_seconds_total": 10000},
        {"location_id": "B", "provider": "Uber", "weekday": 0, "hour": 9,
         "avg_trips": 5, "avg_driver_pay_total": 150, "avg_tips_total": 15, "avg_trip_seconds_total": 6000},
        {"location_id": "C", "provider": "Uber", "weekday": 0, "hour": 9,
         "avg_trips": 20, "avg_driver_pay_total": 300, "avg_tips_total": 30, "avg_trip_seconds_total": 18000},
        {"location_id": "A", "provider": "Lyft", "weekday": 0, "hour": 9,
         "avg_trips": 2, "avg_driver_pay_total": 40, "avg_tips_total": 4, "avg_trip_seconds_total": 2000},
    ])


def test_haversine_same_point_is_zero():
    assert haversine_miles(40.0, -73.0, 40.0, -73.0) == pytest.approx(0.0)


def test_recommendations_prioritize_nearby_zones(summary, zones):
    result = build_recommendations(
        summary, zones, "A", date(2025, 6, 2), 9, 1,
        radius_miles=2, provider="Uber", priority="More ride requests"
    )
    assert set(result["location_id"]) == {"A", "B"}
    assert result.iloc[0]["location_id"] == "A"


def test_provider_filter_changes_trip_activity(summary, zones):
    uber = build_recommendations(summary, zones, "A", date(2025, 6, 2), 9, 1, 2, "Uber")
    all_apps = build_recommendations(summary, zones, "A", date(2025, 6, 2), 9, 1, 2, "All apps")
    a_uber = uber.loc[uber.location_id == "A", "expected_pickups_during_shift"].iloc[0]
    a_all = all_apps.loc[all_apps.location_id == "A", "expected_pickups_during_shift"].iloc[0]
    assert a_all == pytest.approx(a_uber + 2)


def test_overnight_window_rolls_to_next_weekday(zones):
    rows = []
    for location_id in ["A", "B"]:
        rows.extend([
            {"location_id": location_id, "provider": "Uber", "weekday": 0, "hour": 23,
             "avg_trips": 1, "avg_driver_pay_total": 20, "avg_tips_total": 2, "avg_trip_seconds_total": 1800},
            {"location_id": location_id, "provider": "Uber", "weekday": 1, "hour": 0,
             "avg_trips": 2, "avg_driver_pay_total": 40, "avg_tips_total": 4, "avg_trip_seconds_total": 3600},
        ])
    summary = pd.DataFrame(rows)
    result = build_recommendations(summary, zones, "A", date(2025, 6, 2), 23, 2, 2, "Uber")
    a = result.loc[result.location_id == "A", "expected_pickups_during_shift"].iloc[0]
    assert a == pytest.approx(3)


def test_invalid_start_hour_raises(summary, zones):
    with pytest.raises(ValueError):
        build_recommendations(summary, zones, "A", date(2025, 6, 2), 24, 1)
