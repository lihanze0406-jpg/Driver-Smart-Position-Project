# ShiftSpot — Freestyle Project Proposal

## Group Membership

Add the university email addresses of all other group members here. If working alone, write `N/A`.

## User Needs

- Rideshare drivers in New York City need to identify pickup zones that historically have stronger ride activity during their planned driving hours so they can choose where to position themselves and reduce unproductive repositioning.
- Drivers who use multiple platforms need to compare historical Uber and Lyft activity so they can decide which platform's demand patterns are more attractive for a particular shift.
- Drivers who value different outcomes need to adjust the recommendation between more ride requests and higher gross pay per passenger-trip hour so the result reflects their own driving strategy.

## Information Inputs

### User-provided inputs

- Starting taxi zone / neighborhood.
- Planned driving date and start time.
- Planned shift duration (1–12 hours).
- Maximum repositioning radius (straight-line miles).
- Platform selection: all high-volume apps, Uber, or Lyft.
- Recommendation priority: balanced, more ride requests, or higher gross pay per engaged hour.

### Public data inputs

The live version uses the NYC Taxi & Limousine Commission (TLC) 2025 High Volume FHV Trip Data dataset through NYC Open Data. Important fields include:

- `hvfhs_license_num`: identifies the service (`HV0003` Uber; `HV0005` Lyft).
- `request_datetime`: when the passenger requested the ride; used as the demand-time proxy.
- `PULocationID`: TLC taxi zone where the trip began.
- `driver_pay`: driver pay excluding tolls and tips, net of commission/surcharges/taxes as defined by TLC.
- `tips`: recorded passenger tips.
- `trip_time`: passenger trip duration in seconds.

The application also retrieves NYC TLC taxi-zone reference data to map location IDs to zone names, boroughs, and approximate centroids. No private Uber or Lyft API permission, login, or API key is required.

For an offline demonstration, the repository includes clearly labeled synthetic data. It is only for demonstrating the interface and recommendation logic; it is not a representation of actual NYC market conditions.

## Information Outputs

- Ranked list of NYC taxi zones to consider for the selected shift.
- Historical average completed pickups for each zone across the selected weekday/hour window.
- Average driver pay per completed trip and average tips per trip.
- Historical driver pay plus tips per passenger-trip (engaged) hour.
- Relative opportunity score based on the driver's selected priority.
- Straight-line distance from the starting zone to each recommended zone, plus a map and interactive comparison chart where geographic data is available.

The app will label its results as historical estimates. It will not claim to forecast live fares, surge pricing, the number of competing drivers, or true net earnings per hour.

## Technical Feasibility Analysis

The project is implementable as a Python web application using Streamlit. Pandas will clean and aggregate data, Requests will retrieve the public NYC Open Data endpoints, and Plotly / Streamlit will render the charts, table, and map. Pytest will test the recommendation logic without requiring network access.

The NYC TLC dataset is public and records both Uber and Lyft trips. The TLC data dictionary documents the provider codes and the driver-pay, tips, pickup-zone, request-time, and trip-duration fields. To avoid downloading hundreds of millions of individual rows, the live data client asks the Socrata API to aggregate records server-side by provider, pickup zone, weekday, and hour.

**Known / feasible:** user input collection, time-window construction, platform filtering, percentile-based ranking, demo data mode, public API request construction, result visualization, and automated tests.

**Known limitations / unknowns to validate during development:** the live endpoint may impose request limits or change its schema; first-time aggregation can take time; zone centroid averages are approximations; and trip data cannot measure driver supply, cancelled/unfulfilled requests, full online time, or vehicle costs. The current development environment used to assemble this project could not reach external hosts, so the public endpoint's runtime response still needs to be verified on a normal internet connection. The app includes an offline demo mode and clear error handling for that reason.

Useful technical references:

- [NYC TLC 2025 High Volume FHV Trip Data](https://data.cityofnewyork.us/d/nt46-nv3c)
- [NYC TLC Taxi Zones](https://data.cityofnewyork.us/Transportation/NYC-Taxi-Zones/8meu-9t5y)
- [TLC High Volume FHV Data Dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_hvfhs.pdf)
- [Streamlit documentation](https://docs.streamlit.io/)
- [Pandas documentation](https://pandas.pydata.org/docs/)
- [Plotly Python documentation](https://plotly.com/python/)
- [Requests documentation](https://requests.readthedocs.io/)
- [Pytest documentation](https://docs.pytest.org/)

## Feature Prioritization

| Priority | Feature | Reason |
|---|---|---|
| 1 | Retrieve and normalize public trip data | Recommendations depend on a reliable data foundation. |
| 2 | Filter trips by weekday, hour, platform, and pickup zone | Converts raw records into comparable historical periods. |
| 3 | Rank nearby zones | Provides the core driver decision-support output. |
| 4 | Build a Streamlit interface | Makes the system usable by drivers without Python knowledge. |
| 5 | Add maps, charts, and explanations | Makes recommendations easier to understand and compare. |
| 6 | Add driver expense inputs and net-profit estimates | Valuable extension, but requires more assumptions and user-specific inputs. |
| 7 | Add more cities or live supply data | Future scope dependent on comparable data availability. |

For a group, a divide-and-conquer workflow is practical: one member can investigate and validate the TLC data pipeline; another can implement the recommendation engine and tests; another can build and test the Streamlit interface and documentation. The group should integrate the parts early and use GitHub branches and pull requests. If the group is small, pair programming on the data pipeline and recommendation engine is recommended.
