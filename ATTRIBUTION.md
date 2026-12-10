# Attribution and provenance

## Original project

**PRISM — Predictive Risk Insights & Scoring Model**, developed under the IIT Bombay TIH
(CHANAKYA Fellowship) programme.

| | |
|---|---|
| Fellows (per project fellowship deck) | Hazel Sequeira, Freia Carmelica Quadros |
| Mentor (per project fellowship deck) | Dr. K. Sailakshmi Parvathi |
| Affiliation (per project fellowship deck) | Fr. Conceicao Rodrigues College of Engineering, Bandra |
| Original repository | `https://github.com/thecamouflagedgeek/PRISM` |
| Imported commit | `main@4369405` — "Add borrower cashflow review and lender tools" (first commit on main: 2026-03-15) |
| Import method | `git archive 4369405` (read-only; the original repository was not modified) |

Commit authors in the original repository's history (`git shortlog -sn --all --no-merges`,
13 Nov 2026): `thecamouflagedgeek` (66), `feeqee` (17), `feeqee66` (2), `Hazel Sequeira` (1).
Mapping of these Git identities to the fellows is not recorded in the repository.

All application code, models, research phases (Phase 2–4), fixtures and documentation in
the first commit of this repository (`Import original PRISM main@4369405`) are the original
team's work, imported verbatim apart from the exclusions listed in
[docs/history/deployment-ORIGINAL_IMPORT.md](docs/history/deployment-ORIGINAL_IMPORT.md).

## Original branches that were not merged into `main`

The original repository had four remote branches that are not ancestors of `main`:
`hazel`, `freia`, `integrate-freia-shap`, `person1-risk-intelligence`. They were inspected
read-only (13 Nov 2026):

* No file exists only on a branch (`git diff --diff-filter=A main <branch>` is empty, excluding
  `data/real world/`).
* Every file touched by each branch-tip commit is present on `main`, identical or in a later
  form. `person1-risk-intelligence` (`7f48f13`, fraud/document-validation foundation) is
  byte-identical on `main` for all its modules except `fraud/test_fraud.py` and
  `route/assessment_routes.py`, which evolved further on `main`.
* The branches' "SHAP" work (`95cc2a2`, `bad0c07`) computed `-FACTOR × β × WoE` scorecard
  contributions and labelled them `shap_value`. `main` deliberately replaced this, and its
  tests assert `shap_reasons` is absent. It was **not** imported. A mathematically exact SHAP
  for the frozen scorecard was implemented instead (`phase2/shadow_scorecard/linear_shap.py`).
* One commit on those branches contains real-world financial documents (identified in the separate,
  non-published audit report). **Nothing from it was imported.**
* The original local stashes (an `AuditLog` model; salary/utility parser work in progress) were
  not imported: `AuditEvent` on `main` supersedes `AuditLog`, and the stash parser changes are
  unreviewed work in progress.

Conclusion: no branch work needed to be merged.

## PRISM-Deployment changes

Changes after the import commit were made on 13 Nov 2026 by the project team. They are listed in
[CHANGELOG.md](CHANGELOG.md) and analysed file by file in
[docs/history/deployment-COMPARISON_ORIGINAL_VS_DEPLOYMENT.md](docs/history/deployment-COMPARISON_ORIGINAL_VS_DEPLOYMENT.md).

## Third-party data

* UCI "Default of Credit Card Clients" (Taiwan, 2005; CC BY 4.0), used by the original research
  phases for the frozen credit-card shadow scorecard. The dataset is not redistributed here.
* All documents in `tests/fixtures/` and `backend/test_fixtures/` are fictional and labelled
  `SYNTHETIC TEST DOCUMENT`.
