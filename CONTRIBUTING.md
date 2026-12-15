# Contributing to ShiftSpot

1. Create a feature branch for one logical task, such as `feature/tlc-data` or `feature/recommendation-ui`.
2. Make a focused change and add or update tests.
3. Run `python -m pytest -q` before pushing.
4. Push the branch and open a pull request.
5. Ask another group member to review the change and confirm GitHub Actions passes before merging.

Suggested task split for a group:

- Data pipeline: TLC API queries, schema checks, and zone reference data.
- Recommendation engine: time-window logic, proximity filtering, metrics, and tests.
- User experience: Streamlit interface, chart, map, and user feedback.
- Integration/documentation: end-to-end testing, README, proposal, and presentation.

Everyone should make their own meaningful commits; do not use shared credentials or commit API secrets.
