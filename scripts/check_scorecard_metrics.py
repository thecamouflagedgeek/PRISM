"""Recompute the card scorecard's test metrics and compare them with the paper.

Uses the 6,000 held-out test predictions committed in
backend/phase2/outputs/phase2b6_recovery/recovered_test_predictions.csv (borrower ID, true
outcome, predicted PD) and computes the metrics with scikit-learn, independently of the
original research code. It checks the file's SHA-256 first. It does not refit the model:
that needs the UCI "default of credit card clients" dataset, which is not in the repository.

    python scripts/check_scorecard_metrics.py
Exit status 0 if every metric matches the paper within 0.0005 (the paper's 3-decimal rounding).
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "phase2" / "outputs" / "phase2b6_recovery"
PAPER = {"auc": 0.758, "ks": 0.427, "brier": 0.138, "calibration_intercept": 0.004, "calibration_slope": 1.003}
TOLERANCE = 0.0005


def main() -> int:
    csv = OUT / "recovered_test_predictions.csv"
    expected_hash = (OUT / "recovered_test_predictions.sha256").read_text().split()[0].lower()
    actual_hash = hashlib.sha256(csv.read_bytes()).hexdigest()
    print(f"predictions file sha256 {'matches' if actual_hash == expected_hash else 'DOES NOT MATCH'} the recorded hash")
    data = pd.read_csv(csv)
    y, p = data["target"].to_numpy(int), data["predicted_pd"].to_numpy(float)
    fpr, tpr, _ = roc_curve(y, p)
    logit = np.log(np.clip(p, 1e-8, 1 - 1e-8) / (1 - np.clip(p, 1e-8, 1 - 1e-8))).reshape(-1, 1)
    calibration = LogisticRegression(C=np.inf, solver="lbfgs", tol=1e-10, max_iter=1000).fit(logit, y)
    computed = {"auc": roc_auc_score(y, p), "ks": float(np.max(tpr - fpr)), "brier": brier_score_loss(y, p),
                "calibration_intercept": float(calibration.intercept_[0]), "calibration_slope": float(calibration.coef_[0][0])}
    stored = json.loads((OUT / "historical_metric_comparison.json").read_text(encoding="utf-8-sig"))
    print(f"n = {len(y)} test borrowers, {int(y.sum())} defaults\n")
    print(f"{'metric':<24}{'paper':>10}{'recomputed':>14}{'difference':>13}{'stored (recovered)':>21}")
    ok = actual_hash == expected_hash
    for key, paper in PAPER.items():
        diff = computed[key] - paper
        ok &= abs(diff) <= TOLERANCE
        recovered = stored["recovered_metrics"][key]
        print(f"{key:<24}{paper:>10.3f}{computed[key]:>14.7f}{diff:>+13.7f}{recovered:>21.7f}")
    print("\nresult:", "all metrics match the paper to its rounding" if ok else "DIFFERENCES FOUND (see above)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
