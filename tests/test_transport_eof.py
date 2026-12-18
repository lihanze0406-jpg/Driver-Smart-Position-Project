from datetime import date

import pandas as pd
import pytest
import requests

from src import nyc_data


def _row(trips):
    return pd.DataFrame([{
        "location_id": "161",
        "socrata_dow": 1,
        "hour": 8,
        "trips": trips,
        "total_driver_pay": trips * 10,
        "total_tips": trips,
        "total_trip_seconds": trips * 600,
    }])


class AlwaysEOFSession:
    def get(self, *args, **kwargs):
        raise requests.exceptions.SSLError(
            "EOF occurred in violation of protocol (_ssl.c:992)"
        )


def test_tls_eof_is_classified_as_retryable_transport_error(monkeypatch):
    monkeypatch.setattr(nyc_data.time, "sleep", lambda *_: None)
    with pytest.raises(nyc_data.SocrataTransportError, match="TLS connection.*closed unexpectedly"):
        nyc_data._get_json(
            AlwaysEOFSession(),
            nyc_data.TLC_TRIPS_API_URL,
            params={"$limit": 1},
            timeout=(2, 5),
            context="TLS EOF test",
        )


def test_adaptive_fetch_splits_tls_eof_range_until_daily_calls():
    calls = []

    def fake_fetcher(year, code, start, end):
        calls.append((start, end))
        if (end - start).days > 1:
            raise nyc_data.SocrataTransportError("simulated TLS EOF")
        return _row(1)

    result = nyc_data._fetch_range_adaptive(
        fake_fetcher,
        2025,
        "HV0003",
        date(2025, 1, 4),
        date(2025, 1, 8),
    )

    # 4-day parent + 2 two-day children + 4 one-day leaves = 7 calls.
    assert len(calls) == 7
    assert sum(result["trips"]) == 4


def test_adaptive_fetch_explains_tls_eof_at_one_day():
    def fake_fetcher(year, code, start, end):
        raise nyc_data.SocrataTransportError("simulated TLS EOF")

    with pytest.raises(
        nyc_data.SocrataTransportError,
        match="TLS connection also failed for a one-day query",
    ):
        nyc_data._fetch_range_adaptive(
            fake_fetcher,
            2025,
            "HV0003",
            date(2025, 1, 4),
            date(2025, 1, 5),
        )
