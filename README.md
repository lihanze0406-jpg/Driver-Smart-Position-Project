# Driver Position Assistant

**A Rideshare Driver Demand Scout for New York City**

Driver Position Assistant is a Python and Streamlit prototype designed to help rideshare drivers make more informed decisions about where to position themselves before and during a planned shift. A driver enters a starting NYC taxi zone, planned date and time, shift length, repositioning radius, and preferred platform. The app then ranks nearby zones using historical Uber and Lyft trip activity and driver payout data from public New York City datasets.

The project is an independent educational prototype. It is not affiliated with, endorsed by, or connected to Uber or Lyft, and it does not access either platform's private APIs.

## Features

- **Plan a shift:** Select a starting taxi zone, date, start time, shift length, repositioning radius, and platform preference.
- **Compare platforms:** Analyze historical completed-trip activity for Uber, Lyft, or both.
- **Rank pickup zones:** Identify nearby zones with stronger historical pickup activity and payout indicators.
- **Compare earnings indicators:** Review average completed pickups, average driver pay per trip, tips per trip, and gross driver pay plus tips per passenger-trip hour.
- **Choose a recommendation strategy:** Prioritize historical ride-request activity, higher engaged-hour payout, or a balanced score.
- **Explore results:** Review rankings, charts, and a map when zone coordinates are available.
- **Try demo mode:** Explore the interface with included synthetic data without an internet connection.

## Data Sources

The application uses public NYC Open Data records; it does not require Uber or Lyft API credentials.

1. **[NYC TLC 2025 High Volume FHV Trip Data](https://data.cityofnewyork.us/d/nt46-nv3c)** — trip request and pickup timestamps, pickup taxi zones, provider license codes, driver pay, tips, and trip duration.
2. **[NYC Taxi Zones](https://data.cityofnewyork.us/Transportation/NYC-Taxi-Zones/8meu-9t5y)** — taxi-zone names, borough information, and geographic boundaries.
3. **[TLC High Volume FHV Trip Data Dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_hvfhs.pdf)** — definitions of the trip fields and provider codes. The data dictionary identifies `HV0003` as Uber and `HV0005` as Lyft.

## Important Limitations

- **Geographic scope:** The current version focuses on New York City because its data and taxi-zone geography are NYC-specific. Supporting other cities would require equivalent local trip and geographic datasets.
- **Historical, not live, demand:** TLC records describe completed trips. They do not show all unfulfilled or cancelled requests, live surge pricing, or real-time demand.
- **No driver-supply data:** The dataset does not report how many drivers are waiting in a zone or competing for requests.
- **Gross, not net, earnings:** Driver pay plus tips per passenger-trip hour is an engaged-time indicator. It excludes unpaid waiting time, repositioning time, fuel, tolls, vehicle expenses, taxes, and other costs. It should not be interpreted as a driver's actual hourly wage or take-home income.
- **Historical averages:** The first version uses historical weekday/hour averages and does not fully adjust for holidays, special events, weather, or seasonal changes.
- **Approximate distance:** Repositioning distances are calculated from approximate taxi-zone centroids using straight-line distance, not actual driving routes or travel times.
- **No guarantee:** Recommendations are statistical indicators based on historical observations. They do not guarantee a ride, a particular fare, or higher earnings.

## Requirements

- Python 3.10 or newer
- Internet connection for live NYC TLC data mode
- No Uber or Lyft API key or account credentials required

## Setup and Installation

### Option A: Clone with GitHub Desktop (recommended for Windows users)

1. Install and open [GitHub Desktop](https://desktop.github.com/).
2. Select **File → Clone Repository**.
3. Open the **URL** tab and enter:

   `https://github.com/lihanze0406-jpg/Driver-Smart-Position-Project.git`

4. Choose a local folder where you want to save the project, then click **Clone**.
5. In GitHub Desktop, choose **Repository → Show in Explorer** to open the project folder.
6. Open PowerShell in that folder and follow the Windows setup steps below.

### Option B: Clone from PowerShell or a terminal

First, navigate to the directory where you want to save the project. Then run:

```bash
git clone https://github.com/lihanze0406-jpg/Driver-Smart-Position-Project.git
cd Driver-Smart-Position-Project
```

### Windows PowerShell

Run these commands from the project folder:

```powershell
# Create a virtual environment
py -m venv .venv

# Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# Install the required packages
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Start the Streamlit application
python -m streamlit run app.py
```

If PowerShell blocks virtual-environment activation, allow it for the current PowerShell session only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Alternatively, you can run Streamlit without activating the environment:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### macOS or Linux

Run these commands from the project folder:

```bash
# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install the required packages
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Start the Streamlit application
python -m streamlit run app.py
```

After the application starts, open the local URL printed in the terminal. It is usually `http://localhost:8501`.

## Using the Application

1. Select **Illustrative demo data** to explore the application without an internet connection. Demo values are synthetic and must not be presented as actual NYC market statistics.
2. Select **Live NYC TLC public data** to retrieve historical records from NYC Open Data. The first live request may take longer because the app needs to retrieve and summarize the data.
3. Enter your starting taxi zone, planned shift date and start time, shift duration, repositioning radius, and platform preference.
4. Select the recommendation priority: ride-request activity, higher engaged-hour payout, or balanced.
5. Review the recommended zones, comparison chart, map, and ranking table.

## Running Tests

From the project folder, with the virtual environment activated, run:

```bash
python -m pytest -q
```

## Future Development

Potential improvements include incorporating additional public traffic data, better road-network travel distances, weather and special-event information, more recent trip records, and a more precise measure of driver supply. NYC DOT traffic counts could provide supplementary context about historical road activity, but vehicle counts should not be treated as rideshare demand or live congestion. Any traffic integration should be clearly separated from the TLC pickup-demand score unless a reliable geographic and time-based match is established.

## License

This project is released under the MIT License. See the `LICENSE` file for details.
