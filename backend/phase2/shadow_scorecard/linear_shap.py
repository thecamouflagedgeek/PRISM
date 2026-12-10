"""Exact SHAP values for the frozen WoE logistic-regression shadow scorecard.

For a logistic regression on transformed inputs z_j = WoE_j(x_j) with
independent (interventional) background, the SHAP value of feature j in
log-odds space is exactly

    phi_j = beta_j * (z_j - E[z_j])

and  intercept + sum_j beta_j * E[z_j] + sum_j phi_j  equals the borrower's logit.

E[z_j] is taken from the *training* bin occupancy recorded in the frozen
artefact (``training_count`` per bin, development rows only), so no data are
invented and no model is refit. This module does not modify the frozen
scorecard or its scorer (both are hash-protected).
"""
from __future__ import annotations

import math

METHOD = "LINEAR_SHAP_INTERVENTIONAL_TRAINING_BIN_BACKGROUND_V1"


def background_expectations(artifact: dict) -> dict[str, float]:
    out = {}
    for name, spec in artifact["features"].items():
        bins = [b for b in spec["bins"] if b.get("training_count")]
        total = sum(b["training_count"] for b in bins)
        out[name] = math.fsum(b["training_count"] * float(b["woe"]) for b in bins) / total
    return out


def shap_values(woe_values: dict, artifact: dict) -> dict:
    coefficients = {k: float(v) for k, v in artifact["logistic_regression"]["coefficients"].items()}
    intercept = float(artifact["logistic_regression"]["intercept"])
    expected = background_expectations(artifact)
    phi = {f: coefficients[f] * (float(woe_values[f]) - expected[f]) for f in coefficients}
    base_value = intercept + math.fsum(coefficients[f] * expected[f] for f in coefficients)
    logit = intercept + math.fsum(coefficients[f] * float(woe_values[f]) for f in coefficients)
    ranked = sorted(phi.items(), key=lambda item: abs(item[1]), reverse=True)
    return {
        "method": METHOD,
        "space": "log-odds of default (positive = increases default risk)",
        "base_value_logit": base_value,
        "logit": logit,
        "additivity_error": abs(base_value + math.fsum(phi.values()) - logit),
        "values": [{"feature": f, "shap_value": v, "direction": "INCREASES_RISK" if v > 0 else "DECREASES_RISK"}
                   for f, v in ranked],
        "background": "training bin occupancy of the frozen Phase 2B.6 development set (UCI Taiwan 2005)",
    }
