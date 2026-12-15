# ShiftSpot — Investigation / Technical Feasibility

## Goal

Demonstrate that public trip data can support a driver-facing historical positioning assistant without private Uber or Lyft API credentials.

## Data source investigation

The project uses the NYC TLC 2025 High Volume FHV Trip Data dataset (`nt46-nv3c`) and NYC Taxi Zones (`8meu-9t5y`). TLC documents `HV0003` as Uber and `HV0005` as Lyft. The trip data includes passenger request time, pickup zone, driver pay, tips, and passenger trip duration.

The program requests grouped aggregates through the public Socrata JSON endpoint rather than downloading the full trip-level data. The planned aggregation is by pickup zone, weekday, and hour for each provider. It returns trip counts, sum of driver pay, sum of tips, and sum of trip seconds. Annual counts are divided by the number of occurrences of the relevant weekday to estimate average historical activity for a matching weekday/hour.

## Proof-of-concept components

- `src/nyc_data.py`: builds public NYC Open Data queries, maps provider codes, normalizes annual aggregates, and retrieves taxi-zone geography.
- `src/engine.py`: applies the date/time window, filters nearby zones, calculates payout metrics, and ranks results.
- `app.py`: provides the Streamlit graphical interface, including demo and live data modes.
- `tests/test_engine.py`: tests distance calculations, proximity filtering, provider filtering, and overnight time windows.

## Calculation design

For each selected hour in the requested shift window:

1. Find the historical records matching the same weekday and hour.
2. Divide that weekday/hour's annual total by the number of occurrences of the weekday in 2025.
3. Sum the hourly averages over the shift window for each pickup zone.
4. Calculate average driver pay per completed trip and average tips per trip.
5. Calculate gross driver pay plus tips per passenger-trip hour: `(driver_pay + tips) / passenger_trip_seconds * 3,600`.
6. Rank zones using percentile scores for pickup activity and engaged-hour payout. Balanced scoring weights demand 60% and payout 40%; the other strategies change the weighting.

## What is known vs. unknown

**Known:** the official TLC schema exposes the fields needed for a historical demand and payout comparison; the app does not require private platform access; and the core ranking logic can be tested locally with fixed data.

**Unknown / requires a live validation step:** NYC Open Data request latency, API throttling or row limits, and any future schema changes. The current build environment could not resolve external internet hosts, so a live network request was not executed here. The live mode is implemented with exception handling; use demo mode to test the rest of the application offline, then verify live mode from a normal internet connection.

**Not measured by this dataset:** number of available/idle drivers, cancelled or unfulfilled ride requests, live surge, driver's wait time, deadhead time to pickup, operating expenses, and taxes. For these reasons the app reports a historical demand indicator and passenger-trip engaged-hour payout proxy, not a true hourly income prediction.

## Suggested next investigation steps

1. Run the live mode and confirm the current NYC Open Data endpoint returns the expected grouped fields.
2. Compare a handful of grouped totals against a manually filtered TLC monthly file.
3. Review the weekday extraction convention using known dates before relying on the pattern in a final presentation.
4. Ask drivers to review whether the output table and priorities help them make a positioning decision.
5. Consider whether a legitimate source of driver supply or traffic data is available before adding competitive-saturation or drive-time claims.
