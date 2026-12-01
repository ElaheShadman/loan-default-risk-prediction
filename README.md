# Loan Default Risk & Pricing, LendingClub Dataset

**By Elahe, Ayush and Benjamin**

**Live app:** https://eab-credit.preview.james-benjamin.com/

## The Problem
A loan officer (lender) commits money to a borrower without knowing whether it will be repaid or not (defaulted).
We predict the **probability of default** using only what is known at application time.

From a business perspective, there are two errors with unequal costs:
- **Approving a defaulter** loses most of the principal
- **Rejecting a good borrower** loses only the profit on that loan

We assume the first mistake costs more to the business (5×), and this asymmetry drives how we set the decision threshold and the loan pricing.

**Research question:** *Can a loan officer, using only application-time information, predict whether a requested loan will default, and use this likelihood to decide whether to grant the loan?*

## Data
- Source: [LendingClub accepted loans 2007–2018](https://www.kaggle.com/datasets/wordsforthewise/lending-club) (Kaggle, ~2.2 million loans)
- Finished loans only: `Fully Paid` = 0, `Charged Off` = 1 (about 20% defaults)
- Only information known at application time is used as model input. LendingClub's own grade and interest rate
  are kept only as a benchmark, and post-loan fields only to measure losses.
- The notebook downloads the source data automatically with `kagglehub` and engineers features in memory (`loan_to_income`, credit history length). Local datasets in `data/` are excluded from Git.

## Notebook
`lending_notebook.ipynb`

| Part | Sections | Owner | Content |
|---|---|---|---|
| A | 1–8 | Elahe | Problem, leakage policy, cleaning, EDA, feature engineering, time-based split, preprocessing, baselines |
| B | 9–12 | Ayush | Bias–variance, Random Forest, tuned XGBoost, feature selection |
| C | 13–17 | Benjamin | Model comparison, calibration, evaluation, pricing, deployment |

## Run the app locally

Use Python 3.13 and Node.js 22.12+ (or 24+). From the repository root:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r flask_app/requirements.txt
npm --prefix flask_app/frontend ci
npm --prefix flask_app/frontend run build
.venv/bin/python flask_app/app.py
```

Open http://127.0.0.1:5001. Flask serves both the built React portal and the API. The app loads the three files in `lending_artifacts/`; it does not download Kaggle data or train a model. Dependencies are pinned to the versions recorded in the model metadata, and startup checks the input columns and library versions.

The form collects the selected inputs, derives loan-to-income from amount and income, and calculates DTI from monthly debt payments. Decisions use the unrounded calibrated probability and the thresholds from metadata. Optional blank fields use training defaults. Pricing and repayment calculations use the notebook's illustrative assumptions.

For frontend development, keep Flask running and start `npm --prefix flask_app/frontend run dev` in another terminal. Open http://localhost:5173; Vite forwards `/api` requests to Flask.

## Run the notebook

After installing the app requirements above:

```bash
.venv/bin/python -m pip install matplotlib kagglehub jupyter
.venv/bin/jupyter notebook lending_notebook.ipynb
```

The dataset is downloaded automatically with `kagglehub` on the first run. Rerunning the notebook replaces all three model artifacts. If the selected features or library versions change, update the app schema, requirements, and examples, then rerun the checks before serving the new model.

## Checks

```bash
PYTHONPATH=flask_app .venv/bin/python -m unittest discover -s flask_app/tests -v
npm --prefix flask_app/frontend test
npm --prefix flask_app/frontend run lint
npm --prefix flask_app/frontend run build
```

These cover input validation, selected feature mapping, calibration and decision boundaries, repayment calculations, and the example applications.

## VM deployment

See [deploy/README.md](deploy/README.md) for Debian 13 deployment with Gunicorn, nginx, systemd, release packaging, verification, and rollback. Prepare a release bundle locally with `.venv/bin/python scripts/package_release.py` after committing the source and artifacts.
