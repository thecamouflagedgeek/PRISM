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
limitations and template structure are unchanged (see `docs/deployment/TESTING_AND_VALIDATION_REPORT.md` §8).

Technical handover documents are in [`../deployment/`](../deployment/): architecture, deployment
manual, database, testing and validation report, known limitations and future work, and the
Original vs PRISM-Deployment comparison report.

Sources used for project facts: `docs/PRISM - Chanakya Fellowship PPT.pptx.pdf` (team, mentor,
affiliation, objectives), `docs/Prism PlanBook.xlsx` (milestones, responsibilities),
`docs/TIH-CFP *.pptx` (TRL, timeline), and the repository itself (implementation status, tests).

Please review before submission: the documents could not be rendered on the preparation machine
(no LibreOffice/PowerPoint), so check layout in Word and PowerPoint.
