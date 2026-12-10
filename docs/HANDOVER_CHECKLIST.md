# Handover checklist

## 1. Decisions IIT needs to make

| # | Decision | Why it matters | Where to read |
|---|---|---|---|
| 1 | Which computer runs PRISM, and Docker or native | Docker needs admin rights and virtualisation; native needs neither | `INSTALL.md` |
| 2 | Who is the PRISM administrator (name, mobile number) | The setup script creates this account; it adds lenders later | `ADMIN_GUIDE.md` |
| 3 | Who the lenders/reviewers are | Each needs an account and an authenticator app | `ADMIN_GUIDE.md` |
| 4 | Sign-in method: keep the authenticator app, or e-mail, or SMS | E-mail needs an IIT SMTP relay account; SMS needs a phone or modem with a SIM, and possibly DLT registration | `OTP_OPTIONS.md` |
| 5 | Network address and HTTPS | Lab-only use can stay on plain HTTP; anything wider needs HTTPS (for example behind IIT's reverse proxy) | `ADMIN_GUIDE.md` |
| 6 | Licence for PRISM, and how to handle PyMuPDF (AGPL-3.0) | PRISM has no licence; AGPL has obligations if offered to users over a network | `LICENSES.md` |
| 7 | Whether to rewrite git history before sharing the repository | History holds files of unknown origin (possibly real documents) and an old database password | `KNOWN_LIMITATIONS.md` §8 |
| 8 | Backup location and schedule | Nothing is scheduled by default | `ADMIN_GUIDE.md` |
| 9 | What PRISM may be used for | Results are not validated for lending decisions | `KNOWN_LIMITATIONS.md` §1 |

## 2. Hardware and accounts needed

* One computer: 4+ cores, 16 GB RAM, 20 GB free disk (more for documents and backups), Windows 10/11
  or Ubuntu 22.04/24.04. Admin rights on it if Docker is used.
* A smartphone with an authenticator app for the administrator and for each lender. Borrowers need
  one too (FreeOTP, Aegis, Google or Microsoft Authenticator all work).
* Only if e-mail sign-in is chosen: SMTP host, port, user name, password and sender address from
  IIT's mail team.
* Only if SMS is chosen: an Android phone (5.0+) with a SIM and SMS pack on the same network
  (SMS Gateway for Android), or a Linux machine with Kannel and a USB GSM modem with a SIM, or an
  SMPP account from an operator.
* A USB disk (at least 16 GB) for the offline bundle and a second one, or a network share, for
  backups.

## 3. What to carry on installation day

* [ ] **Laptop or USB disk with the offline bundle** (`D:\PRISM_offline_bundle`, about 1.1 GB): container
      images, Python packages for Windows and Linux, built web UI, source code (`source\prism.bundle`),
      `SHA256SUMS.txt`.
* [ ] **Installers** (not in git; download beforehand and put them in the bundle's `installers` folder):
  * [ ] Docker Desktop for Windows (if the Docker path is used), and the WSL 2 kernel update if the
        target is Windows 10
  * [ ] Python 3.12 for Windows (native path)
  * [ ] Git for Windows
  * [ ] Tesseract OCR for Windows (UB Mannheim build) (native path; Docker already includes it)
  * [ ] For Linux targets: `.deb` packages, or a local mirror, for docker.io, docker-compose-plugin,
        python3.12, python3.12-venv, tesseract-ocr, poppler-utils, if the server has no internet
* [ ] A printed or offline copy of `INSTALL.md`, `ADMIN_GUIDE.md` and `TROUBLESHOOTING.md`
* [ ] A phone with an authenticator app, for testing sign-in
* [ ] The synthetic sample documents (`samples/`, also in the source bundle) for the acceptance test
* [ ] The administrator's mobile number, and the network address PRISM will use
* [ ] If e-mail or SMS sign-in: the SMTP details, or the phone/modem with SIM

## 4. Installation-day steps

1. [ ] Check `SHA256SUMS.txt` on the bundle copy (PowerShell: `Get-FileHash -Algorithm SHA256 <file>`).
2. [ ] Install prerequisites (Docker Desktop, or Python 3.12 + Tesseract).
3. [ ] Get the code: `git clone <bundle>\source\prism.bundle PRISM`, then
       `cd PRISM` and `git checkout final-handover`.
4. [ ] Run `setup_docker` (or `install_native`) with `-AdminPhone` and `-PublicUrl`, the bundle next to
       the PRISM folder (`INSTALL.md`).
5. [ ] Scan the administrator QR code printed by the script.
6. [ ] Copy `.env` (or `backend\.env`) to a safe, private place.
7. [ ] Run `verify`: all OK.
8. [ ] Acceptance test: `python scripts/e2e_smoke.py ...` (`README.md`, Tests), or by hand in the browser:
       sign in as a borrower, consent, upload the `samples/borrower_dossier` files, see the results;
       sign in as the administrator on the Lender page, open the case, assign it, check the audit
       events.
9. [ ] Create the lender accounts (`manage_users add`) and hand over their QR codes privately.
10. [ ] Run a backup, and schedule backups and the retention job.
11. [ ] If not using the authenticator app: configure e-mail or SMS (`OTP_OPTIONS.md`), restart,
        `verify`, test a real sign-in.

## 5. Open items handed over

From `AUDIT.md` (status Open) and `KNOWN_LIMITATIONS.md`:

* Model validation on Indian repayment data (index and scorecard).
* Extraction accuracy and fraud-flag detection rates on labelled real documents.
* SMS and e-mail delivery tested only against local stand-ins, not real hardware or IIT's mail server.
* Linux scripts run in CI, not on a real Linux server.
* No admin web page; no lender organisations.
* HTTPS, backup scheduling and retention scheduling are left to the installing team.
* Licence decisions and git-history clean-up (section 1).
* The Office reports in `docs/handover/` need updating by the PI (list in `docs/handover/README.md`).

## 6. Before pushing the branch

The branch `final-handover` exists only on the local machine. To publish it (from `D:\PRISM`):
```
git push -u origin final-handover
```
Then open a pull request into `main` for review. Do not push to `main` directly.
