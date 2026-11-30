"""Phase 6 predictive model eligibility, evaluation and leakage safeguards."""
import numpy as np
import pandas as pd
import pytest

from core.predictive_analysis import forecast_monthly, fit_regression
from core.data_loader import DataError


def monthly_frame(periods=24, gap=None):
    months = pd.date_range("2024-01-01", periods=periods, freq="MS")
    frame = pd.DataFrame({
        "Date": [month.strftime("%Y-%m-%d") for month in months],
        "Revenue": 100 + 10 * np.arange(periods) + np.sin(np.arange(periods)),
    })
    if gap is not None:
        frame = frame.drop(index=gap).reset_index(drop=True)
    return frame


def test_forecast_uses_chronological_holdout_and_beats_naive_on_trend():
    result = forecast_monthly(monthly_frame(), "Date", "Revenue", horizon=3)
    assert result["eligible"] is True
    assert result["model"] == "Linear trend"
    assert result["evaluation"]["train_months"] == 19
    assert result["evaluation"]["test_months"] == 5
    assert result["evaluation"]["mae"] < result["evaluation"]["baseline_mae"]
    assert len(result["forecast"]) == 3
    assert result["forecast"]["Month"].iloc[0] == pd.Timestamp("2026-01-01")
    assert {"Lower error band", "Upper error band"}.issubset(result["forecast"].columns)
    assert "not a calibrated confidence interval" in result["interval_note"]


def test_forecast_rejects_short_history():
    result = forecast_monthly(monthly_frame(6), "Date", "Revenue")
    assert result["eligible"] is False
    assert "At least 12" in result["reason"]


def test_forecast_rejects_missing_calendar_month_instead_of_filling_zero():
    result = forecast_monthly(monthly_frame(24, gap=10), "Date", "Revenue")
    assert result["eligible"] is False
    assert "missing or empty periods" in result["reason"]
    assert result["missing_months"] == ["2024-11"]


def test_forecast_rejects_ambiguous_dates_missing_dates_and_invalid_horizon():
    frame = monthly_frame()
    frame["Date"] = ["01/02/2024"] * len(frame)
    assert forecast_monthly(frame, "Date", "Revenue")["eligible"] is False
    missing_date = monthly_frame()
    missing_date.loc[0, "Date"] = None
    assert forecast_monthly(missing_date, "Date", "Revenue")["eligible"] is False
    missing_target = monthly_frame()
    missing_target.loc[0, "Revenue"] = np.nan
    assert forecast_monthly(missing_target, "Date", "Revenue")["eligible"] is False
    with pytest.raises(DataError):
        forecast_monthly(monthly_frame(), "Date", "Revenue", horizon=13)


def test_forecast_does_not_mutate_source():
    frame = monthly_frame()
    original = frame.copy(deep=True)
    forecast_monthly(frame, "Date", "Revenue")
    pd.testing.assert_frame_equal(frame, original)


def regression_frame(rows=60):
    rng = np.random.default_rng(7)
    x = rng.normal(size=rows)
    z = rng.normal(size=rows)
    y = 4 + 2 * x - 3 * z + rng.normal(0, 0.25, rows)
    return pd.DataFrame({"target": y, "x": x, "z": z})


def test_regression_evaluates_on_deterministic_held_out_rows():
    frame = regression_frame()
    result = fit_regression(frame, "target", ["x", "z"])
    again = fit_regression(frame, "target", ["x", "z"])
    assert result["eligible"] is True
    assert result["metrics"]["r2"] > 0.95
    assert result["metrics"]["mae"] < result["baseline_metrics"]["mae"]
    assert result["train_rows"] + result["test_rows"] == result["complete_rows"]
    pd.testing.assert_frame_equal(result["holdout"], again["holdout"])
    assert set(result["coefficients"]["Predictor"]) == {"x", "z"}


def test_regression_drops_incomplete_rows_and_reports_count():
    frame = regression_frame()
    frame.loc[0, "x"] = np.nan
    result = fit_regression(frame, "target", ["x", "z"])
    assert result["eligible"] is True
    assert result["dropped_rows"] == 1
    assert result["complete_rows"] == 59


def test_regression_rejects_small_samples_and_constant_predictors():
    small = regression_frame(12)
    assert fit_regression(small, "target", ["x"])["eligible"] is False
    constant = regression_frame()
    constant["flat"] = 1
    result = fit_regression(constant, "target", ["flat"])
    assert result["eligible"] is False
    assert "constant" in result["reason"]


def test_regression_rejects_redundant_predictors():
    frame = regression_frame()
    frame["x_copy"] = frame["x"] * 2
    result = fit_regression(frame, "target", ["x", "x_copy"])
    assert result["eligible"] is False
    assert "redundant" in result["reason"]


def test_regression_validates_fields_and_does_not_mutate_source():
    frame = regression_frame()
    original = frame.copy(deep=True)
    with pytest.raises(DataError):
        fit_regression(frame, "target", [])
    with pytest.raises(DataError):
        fit_regression(frame, "target", ["missing"])
    with pytest.raises(DataError):
        fit_regression(frame, "target", ["target"])
    fit_regression(frame, "target", ["x"])
    pd.testing.assert_frame_equal(frame, original)

def test_short_history_is_reported_before_missing_target_values():
    frame = monthly_frame(6)
    frame.loc[0, "Revenue"] = np.nan
    result = forecast_monthly(frame, "Date", "Revenue")
    assert result["eligible"] is False
    assert "At least 12 monthly observations" in result["reason"]
    assert result["observed_months"] == 6
    assert result["required_months"] == 12


def test_missing_target_is_still_rejected_when_history_is_sufficient():
    frame = monthly_frame(12)
    frame.loc[0, "Revenue"] = np.nan
    result = forecast_monthly(frame, "Date", "Revenue")
    assert result["eligible"] is False
    assert "missing or non-numeric values" in result["reason"]
