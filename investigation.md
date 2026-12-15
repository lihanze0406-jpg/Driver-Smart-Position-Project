# ShiftSpot — Investigation / Technical Feasibility

## Goal

Provide a driver-facing historical positioning assistant to help drivers better position themselves in the NY City.

## Data source

The project uses the NYC TLC 2025 High Volume FHV Trip Data dataset (`nt46-nv3c`) and NYC Taxi Zones (`8meu-9t5y`). TLC documents `HV0003` as Uber and `HV0005` as Lyft. The trip data includes various data such as passenger request time, pickup zone, driver pay, tips, and passenger trip duration.

The program returns trip counts, sum of driver pay, sum of tips, and sum of trip seconds. Annual counts are divided by the number of occurrences of the relevant weekday to estimate average historical activity for a matching weekday/hour.

## Components

- `src/nyc_data.py`: builds NYC Data queries, maps provider codes, normalizes annual aggregates, and retrieves taxi-zone geography.
- `src/engine.py`: applies the date/time window, filters nearby zones, calculates payout metrics, and ranks results.
- `app.py`: provides the Streamlit graphical interface, including demo and live data modes.
- `tests/test_engine.py`: tests distance calculations, proximity filtering, provider filtering, and overnight time windows.

## Calculation

For each selected hour in the requested shift window:

1. Find the historical records matching the same weekday and hour.
2. Divide that weekday/hour's annual total by the number of occurrences of the weekday in 2025.
3. Sum the hourly averages over the shift window for each pickup zone.
4. Calculate average driver pay per completed trip and average tips per trip.
5. Calculate gross driver pay plus tips per passenger-trip hour: `(driver_pay + tips) / passenger_trip_seconds * 3,600 (1 hour = 3600 seconds).
6. Rank zones using percentile scores for pickup activity and engaged-hour payout. Balanced scoring weights demand 60% and payout 40%; the other strategies change the weighting.
