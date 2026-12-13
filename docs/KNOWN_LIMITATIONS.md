# Known limitations

PRISM is a working research prototype. It installs and runs, and its workflow has been tested
end to end. Its scores are **not** fit for real lending decisions. Every result is labelled
`NOT_FOR_CREDIT_DECISION`. Everything below is known and deliberate, not hidden.

## 1. Models and scores (most important)

| Output | What it is | What is not known |
|---|---|---|
| Bank Financial Health Index V1 (300 to 900), shown for bank statements | Fixed, hand-set weights over five cash-flow factors (`backend/features/bank_health_index.py`) | **Not trained and not validated against repayment.** The arithmetic is tested. Whether it predicts default is unknown. The 300 to 900 range looks like a bureau score but is not comparable to one. |
| Card scorecard PD, score and reason codes (credit-card statements) | Frozen weight-of-evidence + logistic regression scorecard, fitted on the UCI "default of credit card clients" dataset (Taiwan, 2005, 30,000 people) | **Trained on Taiwanese card holders from 2005, not Indian borrowers.** Balance bins are in 2005 New Taiwan dollars and are applied to rupee statements without conversion. Its research status is `PHASE_2B6_INCONCLUSIVE`. |
| Legacy WoE scorecard (`backend/scoring/`, `/assess` endpoint) | Trained on synthetic data | Not shown in the web UI. Kept for provenance only. |

**The paper's metrics were checked, and they hold for the test set they describe.**
`python scripts/check_scorecard_metrics.py` recomputes them with scikit-learn from the 6,000
committed test predictions (the file's SHA-256 is checked first):

| Metric | Paper | Recomputed | Difference |
|---|---|---|---|
| ROC-AUC | 0.758 | 0.7578636 | -0.0001364 |
| KS | 0.427 | 0.4267192 | -0.0002808 |
| Brier score | 0.138 | 0.1381373 | +0.0001373 |
| Calibration intercept | 0.004 | 0.0042646 | +0.0002646 |
| Calibration slope | 1.003 | 1.0030538 | +0.0000538 |

All differences are within the paper's 3-decimal rounding. The scorecard the application serves
(`backend/phase2/outputs/phase2f/frozen_shadow_scorecard.json`) has the same intercept,
coefficients and bins as the recovered scorecard these predictions came from. What this does
**not** show: the model was not refitted here, because the UCI dataset is not in the repository
(it is CC BY 4.0 and can be downloaded to rerun `backend/phase2/phase2b6_recovery/recover.py`).
And metrics on Taiwanese 2005 data say nothing about Indian borrowers.

**Before any decision use:** a licensed, consented Indian dataset with repayment outcomes;
out-of-time validation (discrimination, calibration, stability, fairness); independent model
risk review; recalibration or retraining.

## 2. Document reading

* **Extraction accuracy has not been measured systematically** on real documents. It is tested
  automatically only on the synthetic documents in `samples/` and `tests/fixtures/`, where
  expected values are known, and was checked by hand on one real set (table below).
* The bank-statement parser handles digitally generated statements with Date / Narration /
  Debit / Credit / Balance columns. Other layouts fail safely ("Review Required"). Coverage of
  real Indian bank formats is not claimed.
* Scans and photos need Tesseract OCR. OCR accuracy on real scans is not measured.
* Salary slips and utility bills are supporting evidence: their names are cross-checked against
  the bank statements and their figures are shown to the lender, but they do not change the
  index.

**Results of a test with real documents (13 Dec 2026, one team member's set, not kept):**

| Document | Result |
|---|---|
| Five monthly statements, one bank, password-protected | Read correctly with the password: transaction counts, monthly credit and debit totals, opening and closing balances and holder name all match the documents. Linked as one account. Snapshot score; full-history index withheld because the statements print no page numbers (`DECISIONS.md` D34). |
| Two monthly statements from another bank, password-protected | Both read correctly after two fixes (last page with one row; values printed under their labels). Holder name read. |
| One-page statement from a third bank | Read correctly (counts and totals). Opening balance in this layout ("Balance as on") is not read. For a joint account both names are joined into one, so it would not match either holder's other documents. |
| Ten-page statement printed in a line-printer layout, and the same data as a `.RPT` text export | **Not supported.** The PDF fails safely with "Review Required"; `.rpt` uploads are refused (415). |
| Salary slip photographed as a JPEG | OCR reads the name; month and net salary are now read. Gross pay and deductions in this layout are not. |
| Gas bill (PDF) | **Not read.** The utility-bill reader understands only the labelled layout of the synthetic samples; this bill has no "utility bill" heading and no labels, and its name has no label, so it is listed as unreadable/unverified. |
| Statements whose password was not available | Refused with "Password Required" / "Password Incorrect", as intended. |

* Names must match exactly after removing titles and case. A spelling difference between two
  documents of the same person (seen on the real gas bill) is reported as a mismatch.
* Password-protected salary slips and utility bills cannot be opened (only bank statements
  have a password box). One password applies to all bank statements in one upload.
* Joint accounts: only one holder name is compared; a salary slip of the other joint holder is
  reported as a different person.

## 3. Fraud and review flags

* The fraud rules, loan-obligation review, cross-applicant duplicate check and PDF metadata
  review are **pointers for a human reviewer, without measured detection rates**. No labelled
  fraud data was available to measure false positives or misses.
* The cross-applicant check only sees applications on the same PRISM installation.
* Pixel-level forgery detection (error-level analysis, font checks, copy-move) is not built.

## 4. Cash-flow index

* The cash-flow factors (income stability, expense ratio, balance buffer, and so on) have
  **not been validated against repayment**. See section 1.

## 5. Sign-in

* The default sign-in uses an authenticator app. Each borrower and lender needs a smartphone
  with an authenticator app installed.
* E-mail sign-in was tested against a local test mail server, not IIT's mail server.
* The SMS adapters (SMS Gateway for Android, Kannel) were tested against local servers that
  copy their APIs, **not with a real phone, modem or SIM**. Sending SMS needs that hardware
  and may need TRAI DLT registration (see `OTP_OPTIONS.md`).
* Lender and admin accounts are managed from the command line. There is no admin web page.
* Lenders are not grouped into organisations. Unassigned cases are visible to every lender.
* At most 30 sign-in requests per hour come from one network address by default. In a room where
  everyone shares one Wi-Fi address this is reached quickly; raise
  `PRISM_OTP_MAX_PER_IP_PER_HOUR` in `.env` and run `docker compose up -d`. (Before 13 Dec 2026
  this and nine other settings were silently ignored in the Docker install; now fixed.)

## 6. External services not connected

These need commercial or regulatory access that PRISM does not have. Each shows as
`NOT_CONFIGURED` in `/api/integrations/status` and never produces a result: EPFO employment
verification, KYC (CKYC, Aadhaar, PAN), AML and sanctions screening, credit bureau, Account
Aggregator, and portfolio sentiment (the repository's 20-row text sample has no source).

## 7. Testing gaps

* The browser UI is checked by build, lint and 15 unit tests, and was clicked through by hand
  (sign-in with an authenticator code, consent, upload page, logout, lender case list and case
  review). There are no automated browser tests: the end-to-end test drives the same HTTP API
  the UI uses.
* 89 research tests need datasets that are not in the repository (UCI, Berka, regenerated
  research outputs). They are excluded from the default run, not faked. One research test
  module (`backend/phase2/tests/test_phase2c.py`) cannot load because its baseline file was
  never committed.
* Docker Compose and the native install were tested on Windows 11 (Docker Desktop with WSL 2).
  The Linux scripts (`*.sh`) run in the GitHub Actions workflow on Ubuntu. They were not run on
  a real Linux server.
* No load testing was done. The design is a single server and a single database.

## 8. Security and privacy

* **Git history contains files that should not be public**: sample PDFs of unknown origin
  (possibly real people's statements and bills), `backend/diagnose.py` with text that looks like
  a real bank statement, and, according to the earlier deployment audit, a database password in
  an old commit. History cannot be rewritten under the handover rules. Before the repository is
  made public or shared outside the team, IIT should decide whether to rewrite history (for
  example with `git filter-repo`) and change any password that ever appeared in it.
* Sessions are bearer tokens in the browser's session storage, cleared when the tab closes. A
  Content-Security-Policy header reduces, but does not remove, cross-site-scripting risk.
* PRISM serves plain HTTP. For use beyond a closed lab network, put it behind HTTPS (for example
  IIT's reverse proxy) and set `PRISM_PUBLIC_URL` to the HTTPS address.
* RBI and DPDPA references in the UI and documents have not been legally reviewed.
* Accepted dependency risk: protobuf 5.26.1 (PYSEC-2026-1805, -1806). See `DECISIONS.md` D20.
* Some research output files record the original developer's local paths (for example
  `C:\Users\hp\Desktop\...`) as provenance. They are covered by hashes, are not used at run time,
  and were left unchanged.

## 9. Operations

* Backups are manual (`scripts/backup_docker.*`, `scripts/backup_native.py`). Nothing schedules
  them. Schedule them with Windows Task Scheduler or cron (see `ADMIN_GUIDE.md`).
* Document retention clean-up (`backend/scripts/purge_expired.py`) is also not scheduled.
* The `.env` file holds all secrets in plain text on the server. Protect it with file
  permissions and keep a copy somewhere safe: without `PRISM_DOCUMENT_ENCRYPTION_KEY` stored
  documents cannot be read, and without `PRISM_SECRET_KEY` every authenticator must be set up
  again.
