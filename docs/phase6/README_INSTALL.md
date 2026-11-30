# InsightAI 2.0 — Phase 6: Predictive Analytics

This upgrade adds a local forecasting and regression workspace to the merged Phase 5 application.

## What is included

- `core/predictive_analysis.py` — NumPy/Pandas forecasting and regression engine.
- `tests/test_predictive_analysis.py` — deterministic unit tests.
- `tests/test_predictive_ui.py` — Streamlit AppTest smoke tests.
- `sample_data/predictive_demo.csv` — clearly labelled synthetic 24-month sample for trying the new tools.
- `apply_phase6_patch.py` — safe, idempotent installer for the Phase 5 `app.py`.

No new Python dependency is required. The project already depends on NumPy and Pandas.

## Install

1. In VS Code, open the existing InsightAI project. Check `git status` first and commit or stash any unrelated local changes.
2. Synchronize the merged Phase 5 code and create a separate feature branch:

   ```powershell
   git switch main
   git pull origin main
   git switch -c feature/insightai-phase6-predictive
   ```

3. Extract the ZIP into the InsightAI project root. It creates a `Phase6_Upgrade` folder.
4. Run the installer from the project root:

   ```powershell
   python Phase6_Upgrade/apply_phase6_patch.py
   ```

   The corrected installer supports the current double-quoted, multi-line Phase 5 navigation and sample-dataset layout (as well as the earlier single-quoted layout). It validates every insertion point and compiles the patched `app.py` before writing anything, copies the new files into their project folders, and creates a temporary backup of `app.py` outside the repository. It is safe to run a second time.

5. Install the existing development requirements if needed:

   ```powershell
   python -m pip install -r requirements-dev.txt
   ```

6. Remove the extracted installer folder after a successful install so it does not appear as an unrelated Git change:

   ```powershell
   Remove-Item -Recurse -Force .\Phase6_Upgrade
   ```

## Validate locally

Run the full test suite:

```powershell
python -m pytest -q
```

Launch the application:

```powershell
python -m streamlit run app.py
```

Open `http://localhost:8501` and choose **Predictive Analytics** in the sidebar.

### Try the forecasting workflow

1. In the sidebar's **Sample dataset** control, choose **Predictive demo · synthetic**.
2. Open **Predictive Analytics** and keep **Time-series forecast** selected.
3. Confirm the app selects a date field and numeric target, then review the chronological holdout metrics and forecast chart.
4. Change the horizon and aggregation to see the forecast update.

The demo contains 24 consecutive monthly observations and is synthetic. It is only for testing the workflow; it is not a real business dataset.

The original **Sales · original** sample contains only six calendar months. InsightAI should withhold forecasting for that sample because it does not meet the 12-month history requirement. This is intentional, not a failure.

### Try the regression workflow

1. Keep **Predictive demo · synthetic** selected.
2. Change **Predictive method** to **Regression analysis**.
3. Confirm `Revenue_NGN` is the outcome and `Units_Sold` is the suggested predictor.
4. Review held-out MAE, RMSE, R², the training-mean baseline, standardized coefficients and the actual-versus-predicted chart.

### Optional AI interpretation

The predictive calculations work without Gemini or OpenAI. To request an interpretation, first enable external AI processing in **Settings / About**, then click **Generate AI interpretation** on the Predictive Analytics page.

The AI request contains only the verified model summary, aggregate evaluation metrics, selected field names, coefficients and forecast values. It does not include raw dataset rows or holdout row values. The existing API key, consent control and per-session request budget are reused.

## Before pushing

Check the staged changes carefully:

```powershell
git status
git diff --check
git ls-files .streamlit/secrets.toml
```

The last command should print nothing. Never commit `.streamlit/secrets.toml`.

Stage only the Phase 6 application files and documentation:

```powershell
git add app.py core/predictive_analysis.py tests/test_predictive_analysis.py tests/test_predictive_ui.py sample_data/predictive_demo.csv docs/phase6/README_INSTALL.md docs/phase6/VALIDATION.md
git diff --cached --stat
git diff --cached --check
```

Then commit and push:

```powershell
git commit -m "Add predictive analytics to InsightAI"
git push -u origin feature/insightai-phase6-predictive
```

Create a pull request from `feature/insightai-phase6-predictive` into `main`. Review the tests and changed files before merging. Do not merge until local UI checks and GitHub checks pass.
