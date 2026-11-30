import json
import pathlib
from importlib.metadata import PackageNotFoundError, version
import numpy as np
import pandas as pd
import joblib
import xgboost
from application_schema import CATEGORICAL_OPTIONS, NUMERIC_RULES, PURPOSE_OPTIONS, validate_application
from repayment import calculate_repayment

# ---------------------------------------------------------------------------
# Paths — artifacts live one level up from this file
# ---------------------------------------------------------------------------
_BASE = pathlib.Path(__file__).parent.parent / "lending_artifacts"

# ---------------------------------------------------------------------------
# Load artifacts once at import time
# ---------------------------------------------------------------------------
with open(_BASE / "metadata.json") as fh:
    _meta = json.load(fh)

def _model_library_version(package):
    try:
        actual = version(package)
    except PackageNotFoundError:
        if package != "xgboost":
            raise
        actual = version("xgboost-cpu")
    if package == "xgboost" and xgboost.__version__ != actual:
        raise RuntimeError("The imported xgboost module and installed distribution have different versions.")
    return actual


# Serialized estimators must run with the versions used to train them.
for package, expected in _meta["package_versions"].items():
    actual = _model_library_version(package)
    if actual != expected:
        raise RuntimeError(
            f"Model requires {package}=={expected}; found {actual}. "
            "Install flask_app/requirements.txt before starting the app."
        )
_xgb = joblib.load(_BASE / "xgb_risk_model.joblib")
_platt = joblib.load(_BASE / "platt_calibrator.joblib")

FEATURE_COLS = _meta["feature_cols"]
NUMERIC_FEATURES = _meta["numeric_features"]
CATEGORICAL_FEATURES = _meta["categorical_features"]
DEFAULTS = _meta["defaults"]
LGD = _meta["LGD_measured_net"]          # measured on training data
FUNDING_COST = _meta["FUNDING_COST_assumed"]      # 0.04
OPERATING_MARGIN = _meta["OPERATING_MARGIN_assumed"]  # 0.025
RATE_CAP = 0.40

# ---------------------------------------------------------------------------
# Decision thresholds — driven by cost rule in notebook, stored in metadata
# ---------------------------------------------------------------------------
THRESHOLDS = {
    "approve": _meta["approve_below"],
    "refer":   _meta["decline_from"],
}

if list(_xgb.feature_names_in_) != FEATURE_COLS:
    raise RuntimeError("Model columns do not match metadata.json; export all three artifacts together.")
if FEATURE_COLS != NUMERIC_FEATURES + CATEGORICAL_FEATURES:
    raise RuntimeError("Metadata feature order is inconsistent.")
if set(FEATURE_COLS) != set(NUMERIC_RULES) | set(CATEGORICAL_OPTIONS) | {"loan_to_income"}:
    raise RuntimeError("The form schema must cover every selected model input.")
if not 0 <= THRESHOLDS["approve"] < THRESHOLDS["refer"] <= 1:
    raise RuntimeError("Invalid decision thresholds in metadata.json.")

DECISION_THRESHOLDS_PCT = {
    "approve_below": THRESHOLDS["approve"] * 100,
    "decline_from": THRESHOLDS["refer"] * 100,
}

# ---------------------------------------------------------------------------
# Human-readable labels for risk driver display
# ---------------------------------------------------------------------------
DRIVER_LABELS = {
    "dti":                   "Debt-to-Income Ratio (DTI)",
    "fico_avg":              "FICO Credit Score",
    "loan_to_income":        "Loan-to-Income Ratio (LTI)",
    "mths_since_recent_inq": "Months Since Last Inquiry",
    "mort_acc":              "Mortgage Accounts",
    "acc_open_past_24mths":  "Accounts Opened Past 24 Months",
    "total_bc_limit":        "Total Bankcard Limit",
    "total_rev_hi_lim":      "Total Revolving Credit Limit",
    "mo_sin_old_rev_tl_op":  "Months Since Oldest Revolving Account",
    "tot_hi_cred_lim":       "Total High Credit Limit",
}

# Direction of "risky" deviation: +1 means higher value → more risk, -1 means lower → more risk
_RISK_DIRECTION = {
    "dti":                   +1,
    "fico_avg":              -1,
    "loan_to_income":        +1,
    "mths_since_recent_inq": -1,
    "mort_acc":              -1,
    "acc_open_past_24mths":  +1,
    "total_bc_limit":        -1,
    "total_rev_hi_lim":      -1,
    "mo_sin_old_rev_tl_op":  -1,
    "tot_hi_cred_lim":       -1,
}

# Training-period typical values (medians pre-loaded from defaults)
_TYPICAL = {k: DEFAULTS.get(k) for k in DRIVER_LABELS}


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def _build_row(form_values: dict) -> pd.DataFrame:
    """
    Merge form values over training defaults, return a single-row DataFrame
    with all feature columns in the correct order.
    """
    row = dict(DEFAULTS)
    row.update({k: v for k, v in form_values.items() if k in row})
    # Match training-time feature engineering after applying the current inputs.
    # A default ratio would otherwise describe a different loan and income.
    annual_inc = float(row["annual_inc"])
    row["loan_to_income"] = float(row["loan_amnt"]) / annual_inc if annual_inc else np.nan
    return pd.DataFrame([row], columns=FEATURE_COLS)


def _top_risk_drivers(row_values: dict) -> list[dict]:
    """
    Return up to 3 interpretable risk factors where the customer deviates
    most from the typical borrower in the risky direction.
    """
    scored = []
    for feat, label in DRIVER_LABELS.items():
        val = row_values.get(feat)
        if val is None:
            continue
        try:
            val = float(val)
        except (TypeError, ValueError):
            continue
        if not np.isfinite(val):
            continue

        typical = _TYPICAL.get(feat)
        if typical is None:
            continue
        try:
            typical = float(typical)
        except (TypeError, ValueError):
            continue

        direction = _RISK_DIRECTION.get(feat, +1)
        # Normalise by typical so magnitudes are comparable
        if typical != 0:
            deviation = direction * (val - typical) / abs(typical)
        else:
            deviation = direction * val

        scored.append({
            "feature": feat,
            "label": label,
            "value": val,
            "typical": typical,
            "deviation": deviation,
        })

    scored.sort(key=lambda x: -x["deviation"])
    drivers = []
    for item in scored[:3]:
        if item["deviation"] <= 0:
            break  # customer is not risky on any measured dimension
        feat = item["feature"]
        val = item["value"]
        typical = item["typical"]

        # Format values nicely
        if feat == "fico_avg":
            val_str = f"{val:.0f}"
            typ_str = f"{typical:.0f}"
            unit = ""
        elif feat == "dti":
            val_str = f"{val:.1f}%"
            typ_str = f"{typical:.1f}%"
            unit = ""
        elif feat == "loan_to_income":
            val_str = f"{val:.2f}"
            typ_str = f"{typical:.2f}"
            unit = ""
        elif feat in ("total_bc_limit", "total_rev_hi_lim", "tot_hi_cred_lim"):
            val_str = f"${val:,.0f}"
            typ_str = f"${typical:,.0f}"
            unit = ""
        else:
            val_str = f"{val:.0f}"
            typ_str = f"{typical:.0f}"
            unit = ""

        drivers.append({
            "label": item["label"],
            "value_str": val_str,
            "typical_str": typ_str,
            "unit": unit,
        })

    return drivers


def score(form_values: dict) -> dict:
    """
    Score a single application from form input.

    Parameters
    ----------
    form_values : dict
        Keys are feature names from the form; values are raw strings or numbers.

    Returns
    -------
    dict with keys:
        pd_pct, el_rate_pct, el_dollars, suggested_rate_pct,
        decision, risk_tier, risk_drivers,
        loan_amnt, lgd_pct, funding_cost_pct, operating_margin_pct
    """
    form_values = validate_application(form_values)
    row = _build_row(form_values)
    row_values = row.iloc[0].to_dict()
    loan_amnt = float(row_values["loan_amnt"])
    raw_pd = _xgb.predict_proba(row)[:, 1]
    pd_prob = float(_platt.predict_proba(_logit(raw_pd))[:, 1][0])

    el_rate = pd_prob * LGD
    uncapped_rate = FUNDING_COST + OPERATING_MARGIN + el_rate
    suggested_rate = float(np.clip(uncapped_rate, 0, RATE_CAP))
    suggested_rate_pct = round(suggested_rate * 100, 2)
    # Repayments must use the same rate and term that the officer sees.
    term_months = int(row_values["term"].split()[0])
    repayment = calculate_repayment(loan_amnt, suggested_rate_pct, term_months)
    el_dollars = el_rate * loan_amnt

    if pd_prob < THRESHOLDS["approve"]:
        decision = "Approve"
        risk_tier = "Low Risk"
    elif pd_prob < THRESHOLDS["refer"]:
        decision = "Refer to Senior Officer"
        risk_tier = "Medium Risk"
    else:
        decision = "Decline"
        risk_tier = "High Risk"

    risk_drivers = _top_risk_drivers(row_values)

    return {
        "pd_pct": round(pd_prob * 100, 1),
        "decision_thresholds_pct": DECISION_THRESHOLDS_PCT,
        "el_rate_pct": round(el_rate * 100, 1),
        "el_dollars": round(el_dollars, 2),
        "suggested_rate_pct": suggested_rate_pct,
        **repayment,
        "pricing_capped": uncapped_rate > RATE_CAP,
        "rate_cap_pct": round(RATE_CAP * 100, 2),
        "uncapped_suggested_rate_pct": round(uncapped_rate * 100, 2),
        "decision": decision,
        "risk_tier": risk_tier,
        "risk_drivers": risk_drivers,
        "loan_amnt": loan_amnt,
        "purpose_label": next(option["label"] for option in PURPOSE_OPTIONS if option["value"] == row_values["purpose"]),
        "lgd_pct": round(LGD * 100, 2),
        "funding_cost_pct": round(FUNDING_COST * 100, 2),
        "operating_margin_pct": round(OPERATING_MARGIN * 100, 2),
    }
