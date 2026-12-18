from datetime import date, timedelta

import pandas as pd
import pytest
import requests

from src import nyc_data


def _row(location="161", dow=1, hour=8, trips=10):
    return {
        "location_id": location,
        "socrata_dow": dow,
        "hour": hour,
        "trips": trips,
        "total_driver_pay": trips * 10,
        "total_tips": trips,
        "total_trip_seconds": trips * 600,
    }


def test_iter_date_ranges_covers_2025_in_seven_day_chunks():
    ranges = list(nyc_data._iter_date_ranges(2025, 7))
    assert ranges[0] == (date(2025, 1, 1), date(2025, 1, 8))
    assert ranges[-1][1] == date(2026, 1, 1)
    assert len(ranges) == 53
    assert all(0 < (end - start).days <= 7 for start, end in ranges)
    assert all(ranges[i][1] == ranges[i + 1][0] for i in range(len(ranges) - 1))


def test_weekday_occurrences_matches_calendar_count():
    for year in (2024, 2025, 2026):
        days = 366 if nyc_data.calendar.isleap(year) else 365
        for weekday in range(7):
            expected = sum(
                1 for offset in range(days)
                if (date(year, 1, 1) + timedelta(days=offset)).weekday() == weekday
            )
            assert nyc_data._weekday_occurrences(year, weekday) == expected


def test_combination_matches_original_engine_schema_and_weekday_convention():
    frames = [
        pd.DataFrame([_row(dow=1, trips=310)]),  # Monday in Socrata
        pd.DataFrame([_row(dow=0, hour=9, trips=520)]),  # Sunday in Socrata
    ]
    summary = nyc_data.combine_monthly_provider_data(frames, 2025, "HV0003")
    assert list(summary.columns) == nyc_data.SUMMARY_COLUMNS
    monday = summary.loc[summary["weekday"] == 0].iloc[0]
    sunday = summary.loc[summary["weekday"] == 6].iloc[0]
    assert monday["provider"] == "Uber"
    assert monday["avg_trips"] == pytest.approx(310 / 52)
    assert sunday["avg_trips"] == pytest.approx(520 / 52)


def test_adaptive_fetch_splits_timed_out_range_and_aggregates_children():
    calls = []

    def fake_fetcher(year, code, start, end):
        calls.append((start, end))
        if (end - start).days > 4:
            raise nyc_data.SocrataTimeoutError("slow query")
        return pd.DataFrame([_row(trips=(end - start).days)])

    result = nyc_data._fetch_range_adaptive(
        fake_fetcher, 2025, "HV0003", date(2025, 1, 1), date(2025, 1, 8)
    )
    assert len(calls) == 3  # seven-day parent failed; 3-day and 4-day parts succeeded
    assert result.loc[0, "trips"] == 7


def test_adaptive_fetch_stops_after_single_day_timeout():
    def fake_fetcher(year, code, start, end):
        raise nyc_data.SocrataTimeoutError("one-day timeout")

    with pytest.raises(nyc_data.SocrataTimeoutError, match="minimum one-day window"):
        nyc_data._fetch_range_adaptive(
            fake_fetcher, 2025, "HV0003", date(2025, 1, 1), date(2025, 1, 2)
        )


def test_fetch_tlc_summary_uses_week_ranges_per_provider():
    calls = []
    progress = []

    def fake_fetcher(year, code, start, end):
        calls.append((year, code, start, end))
        return pd.DataFrame(columns=nyc_data.RANGE_COLUMNS)

    result = nyc_data.fetch_tlc_summary(
        2025,
        "All apps",
        range_fetcher=fake_fetcher,
        progress_callback=lambda done, total, message: progress.append((done, total, message)),
    )
    assert len(calls) == 106  # 53 ranges * 2 providers
    assert {call[1] for call in calls} == {"HV0003", "HV0005"}
    assert result.empty
    assert progress[-1][0:2] == (106, 106)


class FakeResponse:
    ok = True
    status_code = 200
    headers = {}
    text = ""
    url = "https://data.cityofnewyork.us/resource/nt46-nv3c.json"

    def __init__(self, rows):
        self.rows = rows

    def json(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows
        self.headers = {}
        self.params = None
        self.url = None

    def get(self, url, params, timeout):
        self.url = url
        self.params = params
        assert timeout == nyc_data.TRIP_REQUEST_TIMEOUT
        return FakeResponse(self.rows)

    def close(self):
        pass


def test_fetch_provider_range_sends_bounded_soda_query(monkeypatch):
    session = FakeSession([{
        "pulocationid": "161", "socrata_dow": "1", "hour": "8",
        "trips": "12", "total_driver_pay": "120", "total_tips": "12",
        "total_trip_seconds": "7200",
    }])
    monkeypatch.setattr(nyc_data, "_make_session", lambda app_token=None: session)

    result = nyc_data.fetch_provider_range(
        2025, "HV0003", date(2025, 1, 1), date(2025, 1, 8), app_token=""
    )
    assert "nt46-nv3c.json" in session.url
    assert session.params["$limit"] == 50000
    assert "request_datetime >= '2025-01-01T00:00:00'" in session.params["$where"]
    assert "request_datetime < '2025-01-08T00:00:00'" in session.params["$where"]
    assert "HV0003" in session.params["$where"]
    assert "$order" not in session.params
    assert result.loc[0, "location_id"] == "161"


def test_placeholder_token_is_ignored():
    assert nyc_data._normalize_app_token("PASTE_YOUR_SOCRATA_APP_TOKEN_HERE") is None
    assert nyc_data._normalize_app_token("YOUR_TOKEN_HERE") is None
    assert nyc_data._normalize_app_token("") is None


def test_real_token_is_preserved():
    assert nyc_data._normalize_app_token("abc123-real-token") == "abc123-real-token"


def test_normalize_range_frame_accepts_original_dow_response_alias():
    frame = nyc_data._normalize_range_frame([{
        "pulocationid": "161", "dow": "1", "hour": "8", "trips": "2",
        "total_driver_pay": "20", "total_tips": "2", "total_trip_seconds": "1200",
    }], "unit test")
    assert frame.loc[0, "socrata_dow"] == 1


def test_combined_api_schema_is_accepted_by_recommendation_engine():
    from src.engine import build_recommendations

    raw = pd.DataFrame([
        _row(location="161", dow=1, hour=8, trips=520),
        _row(location="162", dow=1, hour=8, trips=260),
    ])
    summary = nyc_data.combine_monthly_provider_data([raw], 2025, "HV0003")
    zones = pd.DataFrame([
        {"location_id": "161", "zone": "Midtown Center", "borough": "Manhattan", "latitude": 40.75, "longitude": -73.99},
        {"location_id": "162", "zone": "Midtown East", "borough": "Manhattan", "latitude": 40.755, "longitude": -73.98},
    ])
    results = build_recommendations(
        summary=summary,
        zones=zones,
        start_location_id="161",
        target_date=date(2025, 1, 6),  # Monday
        start_hour=8,
        duration_hours=1,
        radius_miles=5,
        provider="Uber",
        priority="Balanced",
    )
    assert not results.empty
    assert set(results["location_id"]) == {"161", "162"}
    assert "opportunity_score" in results.columns
