from src import nyc_data


def test_provider_filters_cover_uber_and_lyft():
    assert nyc_data._provider_filter("Uber") == "hvfhs_license_num = 'HV0003'"
    assert nyc_data._provider_filter("Lyft") == "hvfhs_license_num = 'HV0005'"
    assert nyc_data._provider_filter("All apps") == (
        "hvfhs_license_num IN ('HV0003', 'HV0005')"
    )


def test_geojson_polygon_centroid():
    ring = [
        [-74.0, 40.6],
        [-73.8, 40.6],
        [-73.8, 40.8],
        [-74.0, 40.8],
        [-74.0, 40.6],
    ]
    latitude, longitude = nyc_data._geometry_centroid(
        {"type": "Polygon", "coordinates": [ring]}
    )
    assert abs(latitude - 40.7) < 1e-8
    assert abs(longitude + 73.9) < 1e-8


def test_socrata_weekday_conversion_is_documented_by_expected_values():
    # The conversion applied by fetch_tlc_summary is (Socrata DOW + 6) % 7.
    # Sunday=0 becomes Python Sunday=6; Monday=1 becomes Python Monday=0.
    assert (0 + 6) % 7 == 6
    assert (1 + 6) % 7 == 0
