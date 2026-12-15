import pandas as pd

from src import nyc_data


class FakeResponse:
    def __init__(self, rows):
        self._rows = rows

    def raise_for_status(self):
        return None

    def json(self):
        return self._rows


def test_provider_summary_converts_weekdays_and_annual_totals(monkeypatch):
    sample_rows = [
        {
            "pulocationid": "161",
            "dow": "0",  # Sunday in Socrata
            "hour": "18",
            "trips": "520",
            "total_driver_pay": "10400",
            "total_tips": "1040",
            "total_trip_seconds": "936000",
        },
        {
            "pulocationid": "162",
            "dow": "1",  # Monday in Socrata
            "hour": "9",
            "trips": "520",
            "total_driver_pay": "10400",
            "total_tips": "1040",
            "total_trip_seconds": "936000",
        },
    ]

    def fake_get(url, params, timeout):
        assert "nt46-nv3c" in url
        assert params["$limit"] == 50000
        return FakeResponse(sample_rows)

    monkeypatch.setattr(nyc_data.requests, "get", fake_get)
    result = nyc_data.fetch_provider_summary(2025, "HV0003")

    sunday = result.loc[result["weekday"] == 6].iloc[0]
    monday = result.loc[result["weekday"] == 0].iloc[0]
    assert sunday["provider"] == "Uber"
    assert sunday["avg_trips"] == 10
    assert monday["avg_trips"] == 10
    assert monday["avg_driver_pay_total"] > 0
