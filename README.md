# EAB Credit: Loan Default Risk and Pricing

EAB Credit is a loan officer portal that estimates a borrower's probability of default from application-time information. It combines a calibrated XGBoost model with an interactive form to show a risk assessment, suggested interest rate, repayment amounts, and expected credit loss.

The project connects a reproducible data science notebook with a working React and Flask application. It explores how default prediction can support lending decisions when approving a defaulter is more costly than rejecting a borrower who would repay.

**[Open the live application](https://eab-credit.preview.james-benjamin.com/)** · **[Explore the notebook](notebook.ipynb)** · **[VM deployment guide](deploy/README.md)**

## Table of contents

- [What the application does](#what-the-application-does)
- [Installation and local setup](#installation-and-local-setup)
- [Usage](#usage)
- [Data and model](#data-and-model)
- [Repository guide](#repository-guide)
- [Development and checks](#development-and-checks)
- [VM deployment](#vm-deployment)
- [Contributors](#contributors)

![EAB Credit loan application form](docs/images/loan-officer-portal.png)

## What the application does

- Scores loan applications using 15 selected features and calibrated default probabilities.
- Recommends approval, senior review, or decline using validation-chosen decision thresholds.
- Calculates suggested rates, monthly payments, total repayment, and expected losses.
- Displays borrower risk indicators and provides examples for each decision band.

Loan amounts of $500 or more are accepted, including cents, with no application upper cap. Predictions for amounts beyond the training data's range are extrapolations. Pricing uses illustrative funding-cost and margin assumptions alongside predicted lifetime loss.

## Installation and local setup

### Requirements

- Python **3.13**
- Node.js **22.12+** or **24+**, with npm
- Git

Run these commands in a macOS or Linux terminal:

```bash
git clone https://github.com/ElaheShadman/loan-default-risk-prediction.git
cd loan-default-risk-prediction

python3.13 -m venv .venv
.venv/bin/python -m pip install -r flask_app/requirements.txt

npm --prefix flask_app/frontend ci
npm --prefix flask_app/frontend run build

.venv/bin/python flask_app/app.py
```

Open **http://127.0.0.1:5001**. Flask serves the built frontend and loads the model, calibrator, and metadata from `lending_artifacts/`. The saved artifacts let you run the application immediately; downloading data and retraining are separate notebook steps.

Python dependencies are pinned to the artifact versions. Linux installs CPU-only XGBoost. Startup checks that the model columns and library versions match the metadata.

## Usage

### Assess a loan in the browser

1. Enter the loan amount, term, income, existing debt payments, and credit information. Alternatively, open **Examples** and select **Successful**, **Review**, or **Declined**.
2. Click **Assess Application**.
3. Review the risk assessment, interest rate, repayment amounts, and expected loss. Use **New Assessment** to start again.

DTI is calculated from monthly debt payments and annual income. Loan-to-income is calculated from the requested amount and annual income. Optional blank fields use the training defaults stored in metadata.

### Score an application through the API

With the local server running:

```bash
curl -sS http://127.0.0.1:5001/api/score \
  -H 'Content-Type: application/json' \
  -d '{
    "loan_amnt": 100000,
    "annual_inc": 200000,
    "fico_avg": 740,
    "dti": 10,
    "term": "36 months",
    "home_ownership": "MORTGAGE",
    "purpose": "debt_consolidation"
  }'
```

The JSON response includes `pd_pct`, `decision`, `suggested_rate_pct`, `monthly_payment`, `total_repayment`, and `el_dollars`. This example uses training defaults for the omitted credit fields.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Check that the application is running |
| `GET /api/options` | Get form options, defaults, and decision thresholds |
| `POST /api/score` | Score a JSON application and calculate its assessment |

## Data and model

The source is the [LendingClub accepted loans dataset, 2007–2018](https://www.kaggle.com/datasets/wordsforthewise/lending-club), containing approximately 2.2 million loans. The notebook samples completed loans, labels **Fully Paid** as 0 and **Charged Off** as 1, and uses a chronological **70% train / 15% validation / 15% test** split.

Model inputs contain information available at application time. LendingClub's grades and interest rates provide a benchmark; repayment and recovery fields are used to measure losses. Preprocessing is fitted on training data. The notebook compares baselines, Random Forest, and tuned XGBoost, selects up to 15 features using permutation importance, and calibrates the selected model with Platt scaling.

The saved calibrated model reports these results on the held-out test period:

| Metric | Result |
|---|---:|
| ROC-AUC | 0.6787 |
| Average precision (PR-AUC) | 0.3585 |
| Brier score | 0.1584 |
| Expected calibration error | 0.0325 |
| Top-decile lift | 2.02× |

The approval boundary minimises a validation cost of **5 × missed defaults + false alarms**. The decline boundary targets the riskiest 20% of validation applications. The app reads these decision bands and pricing assumptions from metadata. The notebook includes comparisons, calibration results, and limitations needed to interpret these numbers.

### Reproduce the notebook

After completing the Python setup above:

```bash
.venv/bin/python -m pip install matplotlib kagglehub jupyter
.venv/bin/jupyter notebook notebook.ipynb
```

Run the cells in order. The first run downloads the source data through `kagglehub`. The final export replaces all three files in `lending_artifacts/`. After retraining, check that the app's inputs, dependencies, and example predictions still match the new artifacts.

## Repository guide

| Path | Contents |
|---|---|
| [notebook.ipynb](notebook.ipynb) | Data preparation, exploration, modelling, evaluation, and artifact export |
| [flask_app/](flask_app/) | Flask API, input validation, prediction, and repayment calculations |
| [flask_app/frontend/](flask_app/frontend/) | React portal, components, and frontend tests |
| [lending_artifacts/](lending_artifacts/) | Trained pipeline, Platt calibrator, and model metadata |
| [deploy/](deploy/) | Existing-VM update script, requirements, and deployment guide |
| [scripts/](scripts/) | Release packaging, artifact checks, and HTTP verification |

## Development and checks

For frontend development, keep Flask running and start Vite in another terminal:

```bash
npm --prefix flask_app/frontend run dev
```

Open http://localhost:5173. Vite forwards API requests to Flask on port 5001.

Run the project checks from the repository root:

```bash
PYTHONPATH=flask_app .venv/bin/python -m unittest discover -s flask_app/tests -v
.venv/bin/python -m unittest discover -s scripts/tests -v
npm --prefix flask_app/frontend test
npm --prefix flask_app/frontend run lint
npm --prefix flask_app/frontend run build
```

These checks cover model input mapping, larger loan amounts, decision boundaries, repayment calculations, example applications, frontend calculations, and deployment behaviour.

## VM deployment

The [deployment guide](deploy/README.md) covers updates to the existing Debian 13 x86_64 EAB service, verification, and rollback. The updater preserves nginx and service configuration and uses CPU-only inference with package staging on disk.

After committing the source and artifacts, prepare a checksummed release bundle:

```bash
.venv/bin/python scripts/package_release.py
```

Bundles are generated locally in `release-bundles/` and excluded from Git.

## Contributors

| Contributor | Focus |
|---|---|
| Elahe | Notebook Sections 1–6: problem, data policy, cleaning, exploration, feature engineering, and time split |
| Ayush | Notebook Sections 7–9: preprocessing and metrics, model selection, and feature importance |
| Benjamin | Notebook Sections 10–15: validation, calibration, testing, pricing, artifacts, conclusions, and glossary; application and deployment |
