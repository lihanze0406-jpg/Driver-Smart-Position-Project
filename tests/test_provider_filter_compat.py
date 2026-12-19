from src.nyc_data import _provider_filter


def test_provider_filter_uber():
    assert _provider_filter("Uber") == "hvfhs_license_num = 'HV0003'"


def test_provider_filter_lyft():
    assert _provider_filter("Lyft") == "hvfhs_license_num = 'HV0005'"


def test_provider_filter_all_apps():
    assert _provider_filter("All apps") == "hvfhs_license_num IN ('HV0003', 'HV0005')"
