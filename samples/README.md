# Sample documents (synthetic)

Everything here is made up for testing. None of these files came from a bank, employer or
utility, and none describe a real person. Each page says "SYNTHETIC TEST DOCUMENT".

`borrower_dossier/` - one fictional borrower ("Aarav Mehta (FICTIONAL)"), March to August 2026:

| Files | Upload as |
|---|---|
| Bank_Statement_2026-03.pdf ... 2026-08.pdf | Bank statements |
| Salary_Slip_2026-03.pdf ... 2026-08.pdf | Salary slips |
| Utility_Bill_2026-03.pdf ... 2026-08.pdf | Utility bills |
| Credit_Card_2026-03.pdf ... 2026-08.pdf | Credit-card statements (use prediction cut-off month 2026-09) |

They are copies of `tests/fixtures/prism_demo_validated/`; that folder also has the ground
truth and validation reports. `borrower_dossier/SHA256SUMS` lists the file hashes.

`identity_mismatch/Salary_Slip_2026-03_other_person.pdf` - the March salary slip with the
customer name changed to "Kavya Rao". Uploading it together with the bank statements must be
refused with IDENTITY_CHECK_FAILED. Rebuild it with `python samples/make_identity_mismatch_sample.py`.

`scripts/e2e_smoke.py` uses these files for the end-to-end test.
