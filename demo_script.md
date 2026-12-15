# ShiftSpot — Five-Minute Demonstration Guide

## 1. Introduction (30 seconds)

“Our project is ShiftSpot, a historical demand scout for rideshare drivers. Instead of comparing rides as a passenger, we help drivers decide where to position themselves before and during a planned shift.”

## 2. Problem and user needs (45 seconds)

“Drivers often choose where to wait based on experience or guesswork. They need a simple way to compare nearby pickup areas at the time they plan to work. ShiftSpot turns public NYC trip records into a ranked set of areas, while letting a driver prioritize more ride activity or higher historical payout per passenger-trip hour.”

## 3. Solution and information flow (60 seconds)

“Drivers enter a starting area, date, start time, shift duration, radius, and platform preference. The app retrieves or loads historical trip activity, filters comparable weekday/hour periods, combines trip counts and payout fields, and ranks zones. The output is a table, chart, and map.”

Data flow:

```text
Driver inputs
    ↓
Streamlit interface
    ↓
NYC TLC public trip records + taxi-zone reference
    ↓
Pandas cleaning and time-window aggregation
    ↓
Recommendation engine (demand + engaged-hour payout)
    ↓
Ranked zones + chart + map + methodology caveats
```

## 4. Live application demonstration (2 minutes)

1. Launch the app with `streamlit run app.py`.
2. Keep “Illustrative demo data” selected and explain that it is synthetic and is used to demonstrate the workflow offline.
3. Choose Midtown Center as the starting area.
4. Select a Friday evening start time, four-hour shift, and five-mile repositioning radius.
5. Show the ranked zones, opportunity score, pickup activity, and engaged-hour payout metric.
6. Change the strategy from “Balanced” to “More ride requests” and show how the ranking changes.
7. Explain that “Live NYC TLC public data” queries the official public source and requires an internet connection.

## 5. Reflection / limitations (45 seconds)

“The hardest part is making sure the data supports only the claims we make. Public TLC records allow us to compare historical completed-trip patterns and driver payout, but they do not tell us how many drivers are waiting in each area or what a driver's full shift earnings will be. Our score is therefore a historical positioning aid, not a guarantee. A next step would be validating the live endpoint and interviewing drivers before adding traffic, expense, or supply features.”
