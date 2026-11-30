"""Phase 6 Streamlit smoke tests; no external AI request is made."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def app():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()


def widget(at, kind, label):
    return next(item for item in getattr(at, kind) if item.label == label)


def navigate(at):
    at.radio(key="page").set_value("Predictive Analytics").run()
    assert not at.exception, [error.message for error in at.exception]
    return at


def test_original_sales_sample_is_withheld_for_short_forecast_history():
    at = navigate(app())
    assert any("At least 12 monthly observations" in item.value for item in at.info)


def test_synthetic_demo_supports_forecast_and_regression_without_ai():
    at = app()
    widget(at, "selectbox", "Sample dataset").set_value("Predictive demo · synthetic").run()
    at = navigate(at)
    assert not at.exception
    assert any(item.label == "Selected model" for item in at.metric)
    assert any(item.label == "Holdout MAE" for item in at.metric)

    at.radio(key="predictive_mode").set_value("Regression analysis").run()
    assert not at.exception, [error.message for error in at.exception]
    assert any(item.label == "Holdout R²" for item in at.metric)
    assert at.session_state.get("ai_enabled") is False
