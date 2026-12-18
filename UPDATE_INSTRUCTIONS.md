# ShiftSpot live-data update

This update replaces the demo-enabled app with a live-data-only app and updates the
Socrata data client for the official 2025 High Volume FHV dataset.

## Files to replace

1. Replace the project's root `app.py` with this package's `app.py`.
2. Replace `src/nyc_data.py` with this package's `src/nyc_data.py`.
3. Keep your existing `src/engine.py` and other project files. This update does not
   replace or redesign the recommendation engine.

## Optional Socrata application token

Create `.streamlit/secrets.toml` in the project root and add:

```toml
SOCRATA_APP_TOKEN = "YOUR_TOKEN_HERE"
```

The example file is `.streamlit/secrets.toml.example`. The real `secrets.toml` must
not be committed to GitHub. Add this line to `.gitignore` if it is not already present:

```gitignore
.streamlit/secrets.toml
```

You can also set the `SOCRATA_APP_TOKEN` environment variable instead.

An application token can help Socrata attribute/throttle requests by application. It
does not grant access to a private dataset or guarantee that a network-level HTTP 403
will disappear.

## Run on macOS

From the project root:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

If your environment folder has a different name, activate that environment instead.

## Data handling changes

- Removed the demo-data selector and demo-data loading function from `app.py`.
- The app now stops with an error when official data cannot be loaded; it never swaps
  in synthetic/example data.
- TLC summary requests set `$limit=50000` and page with `$offset` if another page is
  necessary. Pages are consistently ordered before using offsets.
- Provider filtering maps Uber to `HV0003`, Lyft to `HV0005`, and All apps to both.
- Socrata weekday values (Sunday=0) are converted to Python weekday values
  (Monday=0) before reaching the recommendation engine.
- NYC Taxi Zone centroids are calculated from the official GeoJSON geometry.

## Remove old demo files

After replacing the code, delete the old demo files if they exist:

```bash
rm -f data/demo_zone_hourly.csv data/demo_zones.csv
```

You may remove the now-empty `data` folder if nothing else in your project uses it.
Keep automated tests and test fixtures that are not loaded by the application; those
are useful for checking the code and are not app demo data.

## Important compatibility note

The app continues to import `build_recommendations` from `src/engine.py`. This file was
not included with the uploaded `app.py`, so it is intentionally not overwritten here.
The new data module preserves the column names the app's existing engine is expected to
consume. Run your project tests after replacing the files.
