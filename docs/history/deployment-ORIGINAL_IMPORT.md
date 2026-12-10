# Import record: original PRISM main@4369405

Source: `github.com/thecamouflagedgeek/PRISM`, branch `main`, commit
`436940535693c8284a6f8810ee0a60f6f02d6fd3`, exported with `git archive` from a local clone
whose `main` was verified identical to `origin/main` via `git ls-remote` on 13 Nov 2026.

* Files in the original tree: 610 tracked paths.
* Imported: 578 files (first commit of this repository).
* Not imported: the 32 paths below.

## Excluded paths and reasons

* **28 PDF documents** under `data/sample/`, `backend/temp/` and `backend/temp_*.pdf`. None
  carries a synthetic/sample marker, several are image-only scans, and several contain
  account-number-length digit strings. Their provenance (synthetic, public specimen or a real
  person's document) is **not recorded**. They were therefore not redistributed. One original
  test (`test_phase1_assess_endpoint.py`) used two of them; it now uses labelled synthetic
  fixtures from `tests/fixtures/prism_demo_validated/`.
* **4 compiled bytecode files** under tracked `__pycache__/` directories (build residue).

The file names are not reproduced here because some may themselves be identifying. They can
be listed read-only from the original repository with:
`git ls-tree -r --name-only 4369405 | grep -E '^data/sample/.*\.pdf$|^backend/temp/|^backend/temp_.*\.pdf$|__pycache__'`

## Not present in the original `main` either

`data/real world/` (removed on the original branches), `data/testing/`, `backend/storage/`,
`backend/.env`, and the research inputs
`backend/phase2/real_evidence/inputs/uci_default_of_credit_card_clients.csv`, the Berka
source files, Phase 3 and Phase 4 generated outputs, and
`backend/phase2/feature_compatibility/protected_hashes_before.json`.
