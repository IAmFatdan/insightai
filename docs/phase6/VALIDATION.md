# Phase 6 validation notes

## Implemented

- Monthly aggregation for `sum`, `mean` and `median`.
- Minimum 12 consecutive monthly observations.
- Forecast withheld for missing/invalid dates, missing target values, empty calendar months, invalid fields or insufficient training history.
- Chronological holdout evaluation.
- Linear trend selected only when its holdout MAE beats a last-observation naive baseline; otherwise the naive baseline is used.
- Forecast values include an approximate error band based on holdout RMSE. The UI explicitly says this is **not a calibrated confidence interval**.
- Ordinary least-squares regression with a deterministic random holdout.
- Predictor scaling is fitted on training rows only.
- Holdout MAE, RMSE and R² (when defined) are compared with a training-mean baseline.
- Constant and redundant predictors are rejected.
- No external API call is made for model fitting.
- Optional AI interpretation reuses the existing evidence-linked AI service and sends only aggregate model facts, field names, coefficients and forecast values, not row-level records.

## Local checks performed in the build environment

- 10 predictive-engine tests passed using Pandas 2.2.3 and NumPy 2.3.5.
- Python syntax checks passed for the new module, tests, installer and inserted Streamlit page block.
- Installer was exercised against a structural Phase 5 `app.py` fixture and confirmed to be idempotent.
- Synthetic 24-month demo: the linear trend beat the naive forecast baseline on chronological holdout (holdout R² approximately 0.987).
- Synthetic regression demo: held-out R² approximately 0.996.

These synthetic metrics validate the demo workflow only. They are not claims about real-world model performance.

## Checks still required on the user's machine

- Run the full project test suite, including the included Streamlit AppTest smoke tests.
- Verify the Predictive Analytics page in the actual Streamlit interface.
- Verify the original six-month sales sample is correctly withheld for insufficient forecast history.
- Verify the synthetic demo forecast, regression chart and CSV downloads.
- Verify optional AI interpretation only after explicit consent.
- Review GitHub checks and the pull request before merging.

## Method limitations

- Forecasting is a simple trend-versus-naive baseline; it does not model seasonality, holidays, structural breaks or external drivers.
- The displayed error band is an approximate residual band based on holdout RMSE, not a calibrated confidence interval.
- Regression is ordinary least squares. It measures conditional linear associations, not causal effects.
- Regression uses a deterministic random holdout and assumes reasonably independent records. Sequential data should use the chronological forecast workflow.
- Only complete rows for the selected regression fields are used.
- Model results depend on the selected filters, fields and aggregation. Users must choose predictors available at the intended prediction time to avoid leakage.

## Corrected installer compatibility check

- Corrected the installer to recognize the actual Phase 5 double-quoted, multi-line navigation, sample choices, file mapping, invalidation tuple and AI Insights page marker.
- The installer now compiles the fully patched `app.py` before copying project files or writing the app.
- Re-tested against a fixture matching the supplied Phase 5 layout; installation and second-run idempotency passed.
