# Legacy code preserved from original PRISM — DO NOT MOUNT OR IMPORT

These modules were present in original PRISM `main@4369405` but were **never
mounted** in the running application. They are kept for provenance only.

| File | Original path | Why it is not used |
|---|---|---|
| `unmounted_routes/upload.py` | `backend/route/upload.py` | Mock: always returns `doc_id: "DOC123"`. |
| `unmounted_routes/scoring.py` | `backend/route/scoring.py` | Mock: hardcoded `score: 645`, `confidence: 0.79`. |
| `unmounted_routes/dashboard.py` | `backend/route/dashboard.py` | Mock: hardcoded `score: 645`. |
| `unmounted_routes/explain.py` | `backend/route/explain.py` | Mock: fixed explanation text. |
| `unmounted_routes/fraud.py` | `backend/route/fraud.py` | Mock: fixed `fraud_score` 0.9 / 0.1. |
| `unmounted_routes/validation.py` | `backend/route/validation.py` | Mock: always `validated: true, tamper_flag: false, confidence: 0.91`. |
| `unmounted_routes/features.py`, `salary_routes.py`, `utility_routes.py`, `bank_routes.py` | `backend/route/…` | Early parser endpoints superseded by `/assess/bank-cashflow`; they write the client-supplied filename into a temp path (path-traversal risk) and have no authentication. |
| `core_scorer_broken.py` | `backend/core/scorer.py` | Loads non-existent `binning_models.pkl`; would crash on import. Superseded by `scoring/risk_scorer.py`. |

Mounting any mock route would present fabricated scores or validation results
as real outputs. The test `test_no_legacy_mock_routes_are_mounted` enforces that
none of their paths is served.

## Original dependency files

| File | Original path | Why replaced |
|---|---|---|
| `original_root_requirements_utf16.txt` | `requirements.txt` | UTF-16 encoded; listed a different stack (paddleocr, twilio, modelscope) and omitted SQLAlchemy, psycopg2, PyMuPDF, scikit-learn, optbinning. |
| `original_backend_lock_with_joLib.txt` | `backend/requirements-backend-py312.lock.txt` | Omitted `python-dotenv` (imported by `database/db.py`), contained the unexplained package `joLib==0.0.1` (possible typosquat of `joblib`). Replaced by `backend/requirements.txt` + `backend/requirements.lock`. |
