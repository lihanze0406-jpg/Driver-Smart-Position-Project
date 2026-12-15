# ShiftSpot — Rideshare Driver Demand Scout

ShiftSpot is a Python/Streamlit prototype for rideshare drivers in New York City. A driver enters a starting taxi zone, planned date and time, shift length, repositioning radius, and platform preference. The app ranks nearby zones using historical Uber/Lyft pickup activity and driver payout data.

**It does not use private Uber or Lyft APIs, login credentials, or API keys.** Its live-data mode uses public NYC Taxi & Limousine Commission (TLC) records through NYC Open Data.

## What the app does

- Ranks nearby NYC taxi zones for a planned shift.
- Compares historical completed-trip activity for Uber, Lyft, or both.
- Displays estimated average completed pickups, average driver pay per trip, tips per trip, and driver pay plus tips per passenger-trip hour.
- Lets the driver prioritize ride-request activity, higher engaged-hour payout, or a balanced score.
- Displays a chart and map when zone coordinates are available.
- Includes synthetic demo data so the app can be explored without an internet connection.

## Important scope and data limitations

The first version is **NYC-only** because the public TLC dataset contains consistently structured city taxi-zone pickup records. It uses the complete 2025 High Volume FHV trip dataset.

The TLC data describes recorded completed trips. It does not provide the number of drivers waiting in a zone, all unfulfilled/cancelled requests, live surge prices, or the driver's unpaid time waiting and driving to a pickup. The app therefore reports a historical demand indicator and **gross driver pay plus tips per passenger-trip (engaged) hour**. It uses a 2025 weekday/hour average and does not separately adjust for holidays or seasonal patterns. This is not a true shift-level hourly wage, net income, or a guarantee of future earnings. Zone distances are straight-line distances between approximate zone centroids, not road distances.

## Data sources

1. [NYC TLC 2025 High Volume FHV Trip Data](https://data.cityofnewyork.us/d/nt46-nv3c) — trip request time, pickup zone, provider license code, driver pay, tips, and trip duration.
2. [NYC Taxi Zones](https://data.cityofnewyork.us/Transportation/NYC-Taxi-Zones/8meu-9t5y) — zone names, boroughs, and geographic boundaries.
3. [TLC High Volume FHV Trip Data Dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_hvfhs.pdf) — identifies `HV0003` as Uber and `HV0005` as Lyft; defines `driver_pay`, `tips`, and trip timestamps.

The live mode asks NYC Open Data for grouped aggregates rather than downloading the full trip-level files. It normalizes yearly totals into average activity for a matching weekday/hour. The query uses passenger `request_datetime` as the demand-time proxy.

## Requirements

- Python 3.10 or newer
- Internet access only for live NYC TLC mode
- No environment variables, API tokens, or credentials are required

## Setup (macOS / Linux)

```bash
# 1. Open a terminal in the project folder
cd shiftscout_driver_app

# 2. Create a virtual environment
python3 -m venv .venv

# 3. Activate it
source .venv/bin/activate

# 4. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 5. Run the app
streamlit run app.py
```

## Optional setup with Anaconda

```bash
conda create -n shiftscout python=3.11 -y
conda activate shiftscout
pip install -r requirements.txt
streamlit run app.py
```

## Setup (Windows PowerShell)

```powershell
cd shiftscout_driver_app
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Streamlit will print a local URL, usually `http://localhost:8501`. Open it in a browser.

## Using the app

1. Keep **Illustrative demo data** selected to test the interface offline. The included numbers are synthetic and must not be described as actual NYC market statistics.
2. Select **Live NYC TLC public data** to retrieve the official aggregated 2025 trip records. This can take longer on the first run; the result is cached locally in Streamlit for 24 hours.
3. Pick the starting zone, planned shift date, start time, shift duration, radius, and platform preference.
4. Choose a recommendation priority and review the top-ranked pickup zones.
5. Use the chart, map, and ranking table to understand why a zone ranks highly.

## Tests

```bash
python -m pytest -q
```

Tests use local synthetic fixtures and do not make network requests.

## Project structure

```text
shiftscout_driver_app/
├── app.py
├── src/
│   ├── __init__.py
│   ├── engine.py
│   └── nyc_data.py
├── data/
│   ├── demo_zones.csv
│   └── demo_zone_hourly.csv
├── tests/
│   └── test_engine.py
├── proposal.md
├── investigation.md
├── demo_script.md
├── requirements.txt
└── .github/workflows/tests.yml
```

## GitHub workflow for a student group

The zip is a source-code package, not a pre-created GitHub repository. One group member should create a GitHub repository, extract these files, and push the project. To preserve authentic individual contributions, each member should work on a named feature branch, commit their own changes, and open a pull request for review. The included GitHub Actions workflow runs the tests on pushes and pull requests.

Example first-time setup after creating an empty GitHub repository:

```bash
git init
git add .
git commit -m "Create ShiftSpot project scaffold"
git branch -M main
git remote add origin YOUR_GITHUB_REPOSITORY_URL
git push -u origin main
```

Replace `YOUR_GITHUB_REPOSITORY_URL` with the repository URL from GitHub. Do not commit credentials or private data.

## Quality and security

- Secrets are not needed and no credentials are stored in the repository.
- Data access and recommendation calculations are separated into modules.
- Automated tests run locally and through GitHub Actions.
- Live data is cached to reduce repeat external requests.

## Suggested future improvements

- Add current driver availability or supply data, if a legitimate public source becomes available.
- Add traffic-aware road travel times to target zones.
- Support other cities when comparable public trip data is available.
- Let drivers enter their own expenses and calculate estimated net profit.
- Incorporate driver-submitted observations while protecting privacy.

## License

This project is released under the MIT License; see `LICENSE`.
