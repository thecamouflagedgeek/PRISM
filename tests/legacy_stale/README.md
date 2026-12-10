# Stale tests preserved from original PRISM

`unit_test.py` targets `risk_scorer._to_score` and coverage-based score capping in
`compute_risk_score`, which no longer exist in `backend/scoring/risk_scorer.py`
(original `main@4369405` included). Its filename does not match `test_*.py`, so
the original suite never collected it. Kept for provenance; not run.
