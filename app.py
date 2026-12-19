from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.engine import build_recommendations
from src.nyc_data import (
    SocrataAPIError,
    SocrataTimeoutError,
    SocrataTransportError,
    fetch_nyc_zones,
    fetch_provider_range,
    fetch_tlc_summary,
)

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
DATA_YEAR = 2025
CACHE_TTL_SECONDS = 24 * 60 * 60

st.set_page_config(
    page_title="ShiftSpot | Driver Demand Scout",
    page_icon="🚗",
    layout="wide",
)


@st.cache_data(show_spinner=False, ttl=CACHE_TTL_SECONDS)
def cached_nyc_zones() -> pd.DataFrame:
    """Cache the official NYC Taxi Zones lookup for one day."""
    return fetch_nyc_zones()


@st.cache_data(show_spinner=False, ttl=CACHE_TTL_SECONDS)
def cached_provider_range(
    year: int, license_code: str, start_date_iso: date, end_date_iso: date
) -> pd.DataFrame:
    """Cache each successful provider/date-range query independently for 24 hours."""
    return fetch_provider_range(
        year=year,
        license_code=license_code,
        start_date=start_date_iso,
        end_date=end_date_iso,
    )


@st.cache_data(show_spinner=False)
def load_demo_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the included synthetic dataset for an offline product demonstration."""
    summary_path = DATA_DIR / "demo_zone_hourly.csv"
    zones_path = DATA_DIR / "demo_zones.csv"
    missing_files = [str(path) for path in (summary_path, zones_path) if not path.is_file()]
    if missing_files:
        raise FileNotFoundError(
            "Demo data files are missing: " + ", ".join(missing_files)
            + ". Restore the complete data/ folder from the ShiftSpot demo package."
        )

    summary = pd.read_csv(summary_path, dtype={"location_id": "string"})
    zones = pd.read_csv(zones_path, dtype={"location_id": "string"})

    required_summary = {
        "location_id", "provider", "weekday", "hour", "avg_trips",
        "avg_driver_pay_total", "avg_tips_total", "avg_trip_seconds_total",
    }
    required_zones = {"location_id", "zone", "borough", "latitude", "longitude"}
    missing_summary = required_summary - set(summary.columns)
    missing_zones = required_zones - set(zones.columns)
    if missing_summary or missing_zones:
        details = []
        if missing_summary:
            details.append("demo trip summary missing: " + ", ".join(sorted(missing_summary)))
        if missing_zones:
            details.append("demo zone reference missing: " + ", ".join(sorted(missing_zones)))
        raise ValueError("; ".join(details))

    summary["location_id"] = summary["location_id"].astype(str)
    zones["location_id"] = zones["location_id"].astype(str)
    return summary, zones


def cached_tlc_summary(year: int, provider: str) -> pd.DataFrame:
    """Build the live annual summary while caching successful date ranges separately."""
    progress_bar = st.progress(0, text="Preparing seven-day NYC Open Data requests...")

    def update_progress(completed: int, total: int, description: str) -> None:
        progress_bar.progress(completed / total, text=description)

    try:
        return fetch_tlc_summary(
            year=year,
            provider=provider,
            range_fetcher=cached_provider_range,
            progress_callback=update_progress,
            chunk_days=7,
        )
    finally:
        progress_bar.empty()


def show_data_error(exc: Exception) -> None:
    """Show an actionable live-data error without silently substituting sample data."""
    st.error(f"ShiftSpot could not load the official NYC Open Data: {exc}")

    if not isinstance(exc, SocrataAPIError):
        return

    if exc.status_code == 403:
        message = str(exc).lower()
        if "invalid app_token" in message:
            st.info(
                "NYC Open Data rejected the application token. Remove the invalid or "
                "placeholder SOCRATA_APP_TOKEN value. Public dataset reads do not require one."
            )
        else:
            st.info(
                "NYC Open Data returned HTTP 403. Your connectivity tests showed that "
                "the API was accessible with your VPN connected but rejected requests "
                "without it. Connect your VPN and retry."
            )
    elif exc.status_code == 429:
        st.info(
            "The API is throttling requests (HTTP 429). Avoid repeatedly clearing the "
            "cache; a Socrata application token may also provide higher request limits."
        )
    elif exc.status_code in (500, 502, 503, 504):
        st.info(
            "NYC Open Data may be temporarily unavailable. Retry later or use Demo Mode "
            "to demonstrate the application without relying on the API."
        )
    elif isinstance(exc, SocrataTransportError):
        st.info(
            "NYC Open Data closed the TLS connection unexpectedly. ShiftSpot retries "
            "temporary connection failures and subdivides affected date ranges. If the "
            "problem persists, use Demo Mode for your presentation."
        )
    elif isinstance(exc, SocrataTimeoutError) or "timed out" in str(exc).lower():
        if "taxi zones geojson endpoint" in str(exc).lower():
            st.info(
                "The timeout occurred while loading the NYC Taxi Zones reference. "
                "Retry the live source later, or choose Demo Mode for your presentation."
            )
        else:
            st.info(
                "The trip-data query timed out, including after it was reduced to a "
                "one-day window. This can happen when the Socrata query service or "
                "network path is slow. Previously completed ranges remain cached for "
                "24 hours. Choose Demo Mode to continue presenting the app."
            )


# -----------------------------------------------------------------------------
# App introduction and explicit data-source choice.
# Demo Mode is the default so the application can be presented without an API call.
# -----------------------------------------------------------------------------
st.title("🚗 ShiftSpot")
st.subheader("A demand scout for rideshare drivers")
st.write(
    "Choose where you are starting, when you plan to drive, and how far you are willing "
    "to reposition. ShiftSpot ranks nearby NYC taxi zones using historical Uber and Lyft "
    "trip activity and payout indicators."
)

with st.sidebar:
    st.header("Data source")
    data_mode = st.radio(
        "Choose how to run ShiftSpot",
        ["Demo Mode — synthetic data", "Live NYC TLC data"],
        index=0,
        help=(
            "Demo Mode works offline and is recommended for presentations. Live mode "
            "retrieves official NYC TLC records and requires a working connection to NYC Open Data."
        ),
    )

if data_mode == "Demo Mode — synthetic data":
    try:
        with st.spinner("Loading included demonstration dataset..."):
            summary, zones = load_demo_data()
    except Exception as exc:
        st.error(f"ShiftSpot could not load its demo data: {exc}")
        st.info(
            "Make sure data/demo_zone_hourly.csv and data/demo_zones.csv are present "
            "inside your project folder."
        )
        st.stop()
    data_notice = "DEMO MODE — synthetic illustrative data"
    st.warning(
        "**DEMO MODE:** The pickup and payout values below are synthetic examples "
        "created only to demonstrate ShiftSpot's interface and recommendation logic. "
        "They are not actual NYC TLC statistics and should not be presented as real market data."
    )
else:
    try:
        with st.spinner("Loading official NYC Taxi Zone information..."):
            zones = cached_nyc_zones()
        if zones.empty:
            raise ValueError("The official NYC Taxi Zones endpoint returned no records.")
        with st.spinner(
            f"Loading official {DATA_YEAR} TLC records in seven-day ranges. "
            "Slow ranges are subdivided; successful ranges are cached for 24 hours..."
        ):
            summary = cached_tlc_summary(DATA_YEAR, "All apps")
    except Exception as exc:
        show_data_error(exc)
        st.info(
            "You can switch the Data source selector in the sidebar to "
            "**Demo Mode — synthetic data**. The demo does not make any NYC Open Data requests."
        )
        st.stop()
    if summary.empty:
        st.error(
            f"The NYC Open Data API returned no matching {DATA_YEAR} trip records. "
            "Switch to Demo Mode to continue the demonstration."
        )
        st.stop()

if zones.empty:
    st.error("The selected data source did not return any taxi zones. ShiftSpot cannot continue.")
    st.stop()

# -----------------------------------------------------------------------------
# Driver inputs. These controls and all recommendation outputs work in both modes.
# -----------------------------------------------------------------------------
with st.sidebar:
    st.divider()
    st.header("Plan your shift")

    zone_labels = zones.apply(
        lambda row: f"{row['zone']} — {row['borough']}", axis=1
    ).tolist()
    label_to_id = dict(zip(zone_labels, zones["location_id"].astype(str)))

    preferred_start = next(
        (label for label in zone_labels if label.startswith("Midtown Center")),
        zone_labels[0],
    )
    selected_zone_label = st.selectbox(
        "Starting area",
        zone_labels,
        index=zone_labels.index(preferred_start),
    )
    selected_zone_id = label_to_id[selected_zone_label]

    planned_date = st.date_input(
        "Planned driving date",
        value=date.today() + timedelta(days=1),
    )
    selected_hour = st.selectbox(
        "Start time",
        list(range(24)),
        index=17,
        format_func=lambda hour: datetime.strptime(str(hour), "%H").strftime("%I:00 %p"),
    )
    duration = st.slider(
        "How long will you drive?", min_value=1, max_value=12, value=4, step=1
    )
    radius = st.slider(
        "Maximum repositioning radius (miles)", min_value=1, max_value=20, value=5, step=1
    )
    provider = st.selectbox("Platform activity", ["All apps", "Uber", "Lyft"], index=0)
    priority = st.selectbox(
        "What matters most?",
        ["Balanced", "More ride requests", "Higher gross pay per engaged hour"],
        index=0,
    )

if data_mode == "Demo Mode — synthetic data":
    data_notice = "DEMO MODE — synthetic illustrative data"
else:
    data_notice = f"Official NYC TLC {DATA_YEAR} historical trip records"

st.caption(
    f"**Data:** {data_notice}. Recommendations describe historical patterns, "
    "not live driver supply or guaranteed earnings."
)

results = build_recommendations(
    summary=summary,
    zones=zones,
    start_location_id=selected_zone_id,
    target_date=planned_date,
    start_hour=int(selected_hour),
    duration_hours=int(duration),
    radius_miles=float(radius),
    provider=provider,
    priority=priority,
)

if results.empty:
    st.warning(
        "No matching historical activity was found within the selected area and time window. "
        "Try a wider radius, a longer shift, another start area, or a different platform."
    )
    st.stop()

proximity_mode = results.attrs.get("proximity_mode", "nearby zones")
if "fallback" in proximity_mode:
    st.info(
        "Zone coordinates were unavailable, so results are limited to the same borough "
        "rather than a mileage radius."
    )
else:
    st.caption(
        "Nearby-area filtering uses straight-line distances between approximate taxi-zone "
        "centroids, not driving distances."
    )

top = results.iloc[0]
col1, col2, col3, col4 = st.columns(4)
col1.metric("Top recommended area", str(top["zone"]))
col2.metric(
    "Historical pickups",
    f"{top['expected_pickups_during_shift']:.1f}",
    help="Average completed pickups in this zone over the selected weekday/hour window.",
)
col3.metric(
    "Driver pay + tips / engaged hour",
    f"${top['gross_pay_per_engaged_hour']:.2f}",
    help=(
        "Historical payout per passenger-trip hour only; excludes waiting, repositioning, "
        "vehicle expenses, and unpaid time. In Demo Mode, values are synthetic."
    ),
)
if pd.notna(top["distance_miles"]):
    col4.metric("From your starting area", f"{top['distance_miles']:.1f} mi")
else:
    col4.metric("Search area", str(top["borough"]))

st.markdown("### Best areas to position yourself")
st.write(
    f"For **{planned_date.strftime('%A, %B %d, %Y')}**, starting at "
    f"**{datetime.strptime(str(selected_hour), '%H').strftime('%I:00 %p')}** for "
    f"**{duration} hour(s)**, ShiftSpot ranks areas using your selected strategy: "
    f"**{priority.lower()}**."
)

chart_data = results.head(10).sort_values("opportunity_score", ascending=True)
fig = px.bar(
    chart_data,
    x="opportunity_score",
    y="zone",
    color="borough",
    orientation="h",
    labels={
        "opportunity_score": "Relative opportunity score (0–100)",
        "zone": "Pickup zone",
        "borough": "Borough",
    },
    hover_data={
        "expected_pickups_during_shift": ":.1f",
        "gross_pay_per_engaged_hour": ":$.2f",
        "avg_driver_pay_per_trip": ":$.2f",
        "distance_miles": ":.1f",
        "opportunity_score": False,
    },
)
fig.update_layout(
    height=420,
    margin=dict(l=10, r=10, t=20, b=10),
    xaxis_range=[0, 100],
)
st.plotly_chart(fig, use_container_width=True)

if results["latitude"].notna().any() and results["longitude"].notna().any():
    st.markdown("### Recommended zones on the map")
    map_data = results.head(15).dropna(subset=["latitude", "longitude"]).copy()
    if not map_data.empty:
        st.map(
            map_data,
            latitude="latitude",
            longitude="longitude",
            size="opportunity_score",
            color="#2878B5",
            zoom=10,
        )

st.markdown("### Ranking details")
display = results.head(15)[
    [
        "zone",
        "borough",
        "distance_miles",
        "expected_pickups_during_shift",
        "avg_driver_pay_per_trip",
        "avg_tips_per_trip",
        "gross_pay_per_engaged_hour",
        "opportunity_score",
    ]
].rename(
    columns={
        "zone": "Pickup zone",
        "borough": "Borough",
        "distance_miles": "Straight-line miles",
        "expected_pickups_during_shift": "Avg. completed pickups",
        "avg_driver_pay_per_trip": "Avg. driver pay / trip",
        "avg_tips_per_trip": "Avg. tips / trip",
        "gross_pay_per_engaged_hour": "Pay + tips / engaged hour",
        "opportunity_score": "Relative score",
    }
)
st.dataframe(
    display.style.format(
        {
            "Straight-line miles": "{:.1f}",
            "Avg. completed pickups": "{:.1f}",
            "Avg. driver pay / trip": "${:.2f}",
            "Avg. tips / trip": "${:.2f}",
            "Pay + tips / engaged hour": "${:.2f}",
            "Relative score": "{:.0f}",
        },
        na_rep="N/A",
    ),
    use_container_width=True,
    hide_index=True,
)

with st.expander("How ShiftSpot calculates the recommendations"):
    st.markdown(
        """
        1. **Historical demand:** Counts completed TLC high-volume app trips by pickup zone and the time the passenger requested the ride.
        2. **Comparable time window:** Uses records from the same weekday and hour(s) in 2025. Each hourly count is normalized to an average matching weekday. This yearly average does not separately model holidays or seasonal effects.
        3. **Driver payout:** Uses the TLC `driver_pay` field plus tips, averaged across completed trips. Demo Mode uses illustrative synthetic values.
        4. **Earnings proxy:** Divides driver pay plus tips by passenger trip time. This is an *engaged-hour* measure, not a full shift/hourly wage estimate.
        5. **Relative score:** Combines percentile ranks for pickup activity and engaged-hour payout. The selected priority changes the weights.
        """
    )

st.warning(
    "**Important limitation:** TLC trip files describe completed trips. They do not show all unfulfilled requests, "
    "how many drivers were idle or competing in each zone, surge pricing at the moment, seasonal/holiday effects, "
    "or the time a driver spent waiting and driving to a pickup. Therefore, ShiftSpot is a historical positioning aid—"
    "not a real-time dispatch tool, profit guarantee, or personalized net-income forecast."
)
if data_mode == "Demo Mode — synthetic data":
    st.caption(
        "Demo data note: all pickup, driver-pay, and tip values are synthetic examples "
        "for showcasing the interface and recommendation logic. They are not actual NYC TLC data."
    )
else:
    st.caption(
        "Data source: NYC Taxi & Limousine Commission, 2025 High Volume FHV Trip Data and "
        "NYC Taxi Zones. See README for source links and methodology."
    )
