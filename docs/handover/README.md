# IIT Bombay TIH handover documents (PRISM)

Generated on 13 Nov 2026 from the templates supplied in `docs.zip` (kept unchanged in
[`templates/`](templates/)). Template structure, headings, tables, slides and drop-downs are preserved.
Information not recorded in the project's repository or documents is marked
**"[TO BE PROVIDED BY PI – not recorded in project repository]"** and must be completed by the
team. Nothing was invented: grant number, PI designation, budget, contact details, publications,
patents, awards and exact sanction dates are unknown to the preparer.

| Document | Template | Notes |
|---|---|---|
| [PRISM_Project_Completion_Report.docx](PRISM_Project_Completion_Report.docx) | `Project Completion Report-Format (1).docx` | Objectives, deliverables, performance, S&T achievements and Part B reflect the verified state of PRISM-Deployment (13 Nov 2026). |
| [PRISM_Project_Closure_Review.pptx](PRISM_Project_Closure_Review.pptx) | `CHANAKYA Project Closure Review Template - Presentation.pptx` | Title and Project Card filled; one slide added per Outline item (cloned from the Outline slide layout). |
| [Fellowship_Project_Tracker_PRISM.xlsx](Fellowship_Project_Tracker_PRISM.xlsx) | `Fellowship_Project_Tracker_BW_v2.xlsx` | Ten milestones from the project PlanBook; status uses only the template's drop-down values. |

**Update (13 Nov 2026, later the same day):** test and deployment statements in all three documents
were updated to the verified results: Docker Compose stack healthy from a fresh clone, end-to-end
30/30 (local and Docker), OCR tests 12/12 in the Docker image, backend 426 passed / 0 failed /
4 skipped, GitHub Actions CI passing. Only those statements changed: milestone statuses,
limitations and template structure are unchanged (see `docs/history/deployment-TESTING_AND_VALIDATION_REPORT.md` §8).

Technical handover documents are now in [`../`](../README.md) (the deployment copy's manuals moved
to [`../history/`](../history/README.md)).

Sources used for project facts: `docs/PRISM - Chanakya Fellowship PPT.pptx.pdf` (team, mentor,
affiliation, objectives), `docs/Prism PlanBook.xlsx` (milestones, responsibilities),
`docs/TIH-CFP *.pptx` (TRL, timeline), and the repository itself (implementation status, tests).

Please review before submission: the documents could not be rendered on the preparation machine
(no LibreOffice/PowerPoint), so check layout in Word and PowerPoint.

## Statements in these files that are out of date (10 Dec 2026)

The three Office files were not edited during the final handover (they are the PI's templates).
Before submission, update these points:

* **SMS / OTP**: they say a Twilio SMS adapter exists but is untested, and that sign-in codes go
  to the server log in development. Now: sign-in uses an authenticator app by default; e-mail and
  self-hosted SMS gateways can be switched on; console and Twilio were removed
  (`docs/OTP_OPTIONS.md`).
* **Test figures**: "backend 426 passed" and "end-to-end 30/30" were the 13 Nov results. Current:
  backend 435 passed, 4 skipped, 0 failed; end-to-end 44 of 44 steps on fresh native and Docker
  installs (10 Dec 2026).
* **Demo**: the live demo and demonstration portal mentioned as milestones were removed from the
  application; the synthetic documents are in `samples/`.
* **Documents**: references to `docs/deployment/` now point to `docs/` and `docs/history/`.
