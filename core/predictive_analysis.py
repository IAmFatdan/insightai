"""Phase 6: conservative forecasting and regression with holdout evaluation.

All models run locally with NumPy/Pandas. No external AI call is made here.
Forecasts are only produced for complete monthly series with enough history.
Regression is exploratory association, not causal inference.
"""
from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pandas as pd

from .data_analysis import date_series, numeric_columns
from .data_loader import DataError


_ALLOWED_AGGREGATIONS = {"sum", "mean", "median"}


def _not_eligible(reason: str, **extra) -> dict:
    return {"eligible": False, "reason": reason, **extra}


def _regression_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    residual = actual - predicted
    mae = float(np.mean(np.abs(residual)))
    rmse = float(np.sqrt(np.mean(np.square(residual))))
    total = float(np.sum(np.square(actual - np.mean(actual))))
    r2 = None if total <= 0 else float(1 - np.sum(np.square(residual)) / total)
    return {"mae": mae, "rmse": rmse, "r2": r2}


def _linear_fit(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    design = np.column_stack([np.ones(len(x), dtype=float), x.astype(float)])
    coefficients, _, rank, _ = np.linalg.lstsq(design, y.astype(float), rcond=None)
    if rank < 2:
        raise DataError("The time index does not support a stable linear trend.")
    return float(coefficients[0]), float(coefficients[1])


def forecast_monthly(
    df: pd.DataFrame,
    date_column: str,
    target_column: str,
    horizon: int = 3,
    aggregation: str = "sum",
    min_periods: int = 12,
) -> dict:
    """Forecast a complete monthly aggregate using a trend-vs-naive comparison.

    The last chronological observations form the holdout set. A linear trend is
    selected only when its holdout MAE beats the last-value naive baseline.
    The displayed error band is +/- 1.96 * holdout RMSE; it is explicitly not
    a calibrated confidence interval or a guarantee of future coverage.
    """
    if not isinstance(df, pd.DataFrame):
        raise DataError("Forecasting requires a pandas DataFrame.")
    if date_column not in df:
        raise DataError("Choose an existing date column.")
    if target_column not in numeric_columns(df):
        raise DataError("Choose a numeric target field for the forecast.")
    if aggregation not in _ALLOWED_AGGREGATIONS:
        raise DataError("Choose sum, mean or median for monthly aggregation.")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 12:
        raise DataError("Forecast horizon must be between 1 and 12 months.")
    if isinstance(min_periods, bool) or not isinstance(min_periods, int) or min_periods < 12:
        raise DataError("The minimum history requirement cannot be below 12 months.")

    dates = date_series(df[date_column])
    if dates is None:
        return _not_eligible(
            "The selected date field is not already a valid, unambiguous date. Convert it in Data Cleaning first."
        )
    if dates.isna().any():
        return _not_eligible(
            "Some records have missing or invalid dates. Resolve them before forecasting.",
            undated_records=int(dates.isna().sum()),
        )

    # Check the amount of observed calendar history before target completeness.
    # This lets short datasets receive the most relevant eligibility message,
    # while longer datasets still fail safely if any target values are missing.
    observed_months = int(dates.dt.to_period("M").nunique())
    if observed_months < min_periods:
        return _not_eligible(
            f"At least {min_periods} monthly observations are required; this selection has {observed_months}.",
            observed_months=observed_months,
            required_months=min_periods,
        )

    values = pd.to_numeric(df[target_column], errors="coerce")
    if values.isna().any():
        return _not_eligible(
            "The selected target contains missing or non-numeric values. Resolve them before forecasting.",
            missing_target_values=int(values.isna().sum()),
        )
    work = pd.DataFrame({"Date": dates, "Value": values})
    if work.empty:
        return _not_eligible("No valid dated observations are available.")

    grouped = work.set_index("Date")["Value"].resample("MS")
    if aggregation == "sum":
        series = grouped.sum(min_count=1)
    elif aggregation == "mean":
        series = grouped.mean()
    else:
        series = grouped.median()

    history = series.rename("Actual").reset_index().rename(columns={"Date": "Month"})
    if len(series) < min_periods:
        return _not_eligible(
            f"At least {min_periods} monthly observations are required; this selection has {len(series)}.",
            history=history,
            observed_months=int(len(series)),
            required_months=min_periods,
        )
    if series.isna().any():
        missing_months = [stamp.strftime("%Y-%m") for stamp in series.index[series.isna()]]
        return _not_eligible(
            "The monthly series contains missing or empty periods. Resolve the gaps before forecasting.",
            history=history,
            missing_months=missing_months[:12],
        )

    y = series.to_numpy(dtype=float)
    if len(y) < 12 or not np.isfinite(y).all():
        return _not_eligible("The monthly series does not contain enough finite observations.")
    test_size = max(3, int(math.ceil(len(y) * 0.20)))
    train_size = len(y) - test_size
    if train_size < 8:
        return _not_eligible(
            "There are too few training months after reserving a chronological holdout."
        )

    x = np.arange(len(y), dtype=float)
    train_x, test_x = x[:train_size], x[train_size:]
    train_y, test_y = y[:train_size], y[train_size:]

    naive_test = np.full(test_size, train_y[-1], dtype=float)
    intercept, slope = _linear_fit(train_x, train_y)
    trend_test = intercept + slope * test_x
    naive_metrics = _regression_metrics(test_y, naive_test)
    trend_metrics = _regression_metrics(test_y, trend_test)

    # Prefer the simpler last-value baseline on ties or negligible differences.
    tolerance = max(1e-12, naive_metrics["mae"] * 1e-9)
    if trend_metrics["mae"] + tolerance < naive_metrics["mae"]:
        selected_model = "Linear trend"
        selected_test = trend_test
        selected_metrics = trend_metrics
        full_intercept, full_slope = _linear_fit(x, y)
        future_x = np.arange(len(y), len(y) + horizon, dtype=float)
        predictions = full_intercept + full_slope * future_x
        model_details = {"intercept": full_intercept, "slope_per_month": full_slope}
    else:
        selected_model = "Naive last-value baseline"
        selected_test = naive_test
        selected_metrics = naive_metrics
        predictions = np.full(horizon, y[-1], dtype=float)
        model_details = {"last_observed_value": float(y[-1])}

    error_band = 1.96 * selected_metrics["rmse"]
    future_months = pd.date_range(
        series.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS"
    )
    forecast = pd.DataFrame({
        "Month": future_months,
        "Forecast": predictions.astype(float),
        "Lower error band": (predictions - error_band).astype(float),
        "Upper error band": (predictions + error_band).astype(float),
    })
    evaluation = {
        **selected_metrics,
        "baseline_mae": naive_metrics["mae"],
        "baseline_rmse": naive_metrics["rmse"],
        "trend_mae": trend_metrics["mae"],
        "trend_rmse": trend_metrics["rmse"],
        "train_months": int(train_size),
        "test_months": int(test_size),
        "test_r2": selected_metrics["r2"],
    }
    cautions = [
        "The model is a simple trend or last-value baseline; it does not model seasonality, holidays or external drivers.",
        "The holdout is chronological, but future conditions may differ from the observed history.",
        "The displayed band is +/- 1.96 x holdout RMSE, not a calibrated confidence interval or a guarantee of coverage.",
        "Monthly aggregation and selected filters define the forecast scope; incomplete source periods can distort results.",
    ]
    return {
        "eligible": True,
        "date_column": date_column,
        "target_column": target_column,
        "aggregation": aggregation,
        "horizon": horizon,
        "model": selected_model,
        "model_details": model_details,
        "history": history,
        "forecast": forecast,
        "evaluation": evaluation,
        "cautions": cautions,
        "interval_note": "Approximate error band based on holdout RMSE; not a calibrated confidence interval.",
    }


def fit_regression(
    df: pd.DataFrame,
    target_column: str,
    predictor_columns: Iterable[str],
    test_fraction: float = 0.20,
    random_state: int = 42,
    min_rows: int = 20,
    max_predictors: int = 5,
) -> dict:
    """Fit ordinary least squares with a deterministic random holdout.

    Predictors are standardized using training rows only. Metrics are evaluated
    on untouched holdout rows and compared with a training-mean baseline.
    Coefficients describe conditional linear associations, not causal effects.
    """
    if not isinstance(df, pd.DataFrame):
        raise DataError("Regression requires a pandas DataFrame.")
    if target_column not in numeric_columns(df):
        raise DataError("Choose a numeric target field.")
    predictors = list(dict.fromkeys(predictor_columns))
    if not predictors:
        raise DataError("Choose at least one numeric predictor.")
    if target_column in predictors:
        raise DataError("The target field cannot also be a predictor.")
    if len(predictors) > max_predictors:
        raise DataError(f"Choose no more than {max_predictors} predictors.")
    if any(column not in numeric_columns(df) for column in predictors):
        raise DataError("Every predictor must be an existing numeric field.")
    if not 0.10 <= float(test_fraction) <= 0.40:
        raise DataError("The holdout fraction must be between 10% and 40%.")
    if min_rows < 12:
        raise DataError("The minimum complete-row requirement cannot be below 12.")

    selected = [target_column, *predictors]
    numeric = df[selected].apply(pd.to_numeric, errors="coerce")
    numeric = numeric.replace([np.inf, -np.inf], np.nan)
    complete = numeric.dropna()
    dropped_rows = int(len(df) - len(complete))
    if len(complete) < min_rows:
        return _not_eligible(
            f"At least {min_rows} complete records are required; only {len(complete)} remain after missing-value checks.",
            complete_rows=int(len(complete)),
            dropped_rows=dropped_rows,
            required_rows=min_rows,
        )
    if complete[target_column].nunique() < 2:
        return _not_eligible("The selected target has no variation, so a useful regression model cannot be evaluated.")

    n = len(complete)
    test_size = max(4, int(math.ceil(n * test_fraction)))
    train_size = n - test_size
    if train_size <= len(predictors) + 2:
        return _not_eligible("There are too few training records for the selected number of predictors.")

    rng = np.random.default_rng(random_state)
    order = rng.permutation(n)
    train_positions, test_positions = order[test_size:], order[:test_size]
    train = complete.iloc[train_positions]
    test = complete.iloc[test_positions]
    x_train = train[predictors].to_numpy(dtype=float)
    x_test = test[predictors].to_numpy(dtype=float)
    y_train = train[target_column].to_numpy(dtype=float)
    y_test = test[target_column].to_numpy(dtype=float)

    means = x_train.mean(axis=0)
    scales = x_train.std(axis=0, ddof=0)
    if np.any(~np.isfinite(scales)) or np.any(scales <= 1e-12):
        constant = [predictors[i] for i, value in enumerate(scales) if not np.isfinite(value) or value <= 1e-12]
        return _not_eligible(
            "One or more predictors are constant in the training data: " + ", ".join(constant),
            complete_rows=n,
            dropped_rows=dropped_rows,
        )

    train_scaled = (x_train - means) / scales
    test_scaled = (x_test - means) / scales
    design_train = np.column_stack([np.ones(train_size), train_scaled])
    design_test = np.column_stack([np.ones(test_size), test_scaled])
    coefficients, _, rank, _ = np.linalg.lstsq(design_train, y_train, rcond=None)
    condition_number = float(np.linalg.cond(design_train))
    if rank < design_train.shape[1] or not np.isfinite(condition_number) or condition_number > 1e10:
        return _not_eligible(
            "The selected predictors are perfectly or near-perfectly redundant. Remove one and try again.",
            complete_rows=n,
            dropped_rows=dropped_rows,
        )

    predicted = design_test @ coefficients
    baseline = np.full(test_size, float(y_train.mean()), dtype=float)
    metrics = _regression_metrics(y_test, predicted)
    baseline_metrics = _regression_metrics(y_test, baseline)
    coefficient_rows = [
        {"Predictor": name, "Standardized coefficient": float(value),
         "Meaning": "Expected target-unit change per 1 standard-deviation increase, holding other selected predictors constant."}
        for name, value in zip(predictors, coefficients[1:])
    ]
    holdout = pd.DataFrame({
        "Source row": [str(index) for index in test.index],
        "Actual": y_test,
        "Predicted": predicted,
        "Training-mean baseline": baseline,
    })
    cautions = [
        "This is an ordinary least-squares linear model; nonlinear patterns and omitted variables are not represented.",
        "A random holdout assumes records are reasonably independent. For sequential data, use the chronological time-series forecast instead.",
        "Coefficients describe conditional associations, not causes or intervention effects.",
        f"Evaluation uses {test_size} held-out complete records; {dropped_rows} records were excluded for missing or non-finite selected fields.",
    ]
    return {
        "eligible": True,
        "model": "Ordinary least-squares linear regression",
        "target_column": target_column,
        "predictor_columns": predictors,
        "complete_rows": n,
        "dropped_rows": dropped_rows,
        "train_rows": int(train_size),
        "test_rows": int(test_size),
        "metrics": metrics,
        "baseline_metrics": baseline_metrics,
        "coefficients": pd.DataFrame(coefficient_rows),
        "holdout": holdout,
        "cautions": cautions,
        "intercept_at_predictor_means": float(coefficients[0]),
    }
