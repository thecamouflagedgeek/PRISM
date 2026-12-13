# Troubleshooting

Start with the health check: `scripts\verify.ps1` (Windows) or `sh scripts/verify.sh` (Linux).
It says which part is failing. Then look at the logs: `docker compose logs --tail 200 backend`
(Docker) or `backend/backend.log` (native).

## Installing and starting

**"Docker is installed but not running"**
Start Docker Desktop and wait until it reports that the engine is running, then rerun the
setup script. On Linux: `sudo systemctl start docker`.

**Docker Desktop hangs, or the build fails with "no space left on device"**
The drive holding Docker's data is full. Free space, or move Docker's data to a bigger drive
(Docker Desktop, Settings, Resources, Disk image location). Keep at least 20 GB free.
`docker system df` shows usage. `docker builder prune` removes the build cache.

**"port is already allocated" or the native start says "Port(s) 8080 already in use"**
Something else is using the port, often another PRISM (an older Docker stack, or a native run).
Find it: `docker ps` (Docker), or on Windows
`Get-NetTCPConnection -LocalPort 8080 -State Listen`. Stop it, or use another port: set
`PRISM_WEB_PORT` in `.env` (Docker) or `start_native.ps1 -WebPort 8090 -ApiPort 8010` (native).

**The backend container keeps restarting, or the native start stops with "Invalid PRISM configuration"**
The message lists what is missing (for example `PRISM_SECRET_KEY`, or the SMTP settings when
`PRISM_OTP_PROVIDER=email`). Fix `.env` / `backend/.env` and start again. The setup scripts create
these values. They only go missing if the file was edited or copied by hand.

**`/api/ready` returns 503**
* "database migration ... is not at head": migrations did not run. Docker: `docker compose restart backend`
  (it migrates on start). Native: start again with `start_native` (it migrates first).
* "artifact hash mismatch": a model file changed. Usually the code was copied with Windows line
  endings (for example downloaded as a ZIP and edited, or a Git client with `core.autocrlf` that
  ignores `.gitattributes`). Clone again with Git, or restore the files from the offline bundle.
* "database: OperationalError": PostgreSQL is not reachable. Docker: `docker compose ps` (is `db`
  healthy?). Native with an external database: check `PRISM_DATABASE_URL`.

**Native start: "PostgreSQL is recovering from an unclean stop"**
The last session was not stopped with Ctrl+C (the window was closed, or the computer lost power).
PRISM waits and continues. If it still fails, check `.local-postgres/log`.

**PowerShell: "running scripts is disabled on this system"**
Run the scripts as shown in the docs: `powershell -ExecutionPolicy Bypass -File scripts\...`.

**Native install: "Python 3.12 is required"**
Install Python 3.12 and make sure `py -3.12` or `python` runs it. Other versions are not supported.

**Native install: pip fails to download packages**
There is no internet access. Use the offline bundle (`-BundleDir`, see `INSTALL.md`).

## Signing in

**Sign-in still uses the old code ("retrieve it from the backend console"), not the authenticator app**
You are using an old copy of PRISM. Check these in order:
* The branch. The authenticator app is only in `final-handover` until it is merged into `main`.
  `git branch --show-current` must say `final-handover` (then `git pull`). A plain `git clone`
  gives `main`, which still has the old sign-in.
* Another PRISM copy on the same port. `docker ps` lists every running container; look at the
  one that publishes `8080`. If it belongs to another folder (`docker inspect <name>` shows
  `com.docker.compose.project.working_dir`), go to that folder and run `docker compose stop`.
  Old copies restart by themselves whenever Docker Desktop starts until they are stopped.
  `verify` reports "an OLDER PRISM version" in this case, and `setup_docker` refuses to start.
* The browser. Reload with Ctrl+F5, or open the address in a private window.
* `PRISM_OTP_PROVIDER` in `.env` (Docker) or `backend/.env` (native) must be `totp` or empty.
  After changing it run `docker compose up -d` (a plain restart does not re-read `.env`).

**The authenticator code is always rejected**
* The phone's clock is wrong. Codes depend on the time. Set the phone and the server to automatic
  time. A difference of more than about 30 seconds breaks sign-in.
* The code was already used. Each code works once. Wait for the next one.
* Too many wrong codes lock the attempt (5 by default). Request a new sign-in.
* The person scanned an old QR code. Reset it: `manage_users reset-authenticator --phone ...`
  (`ADMIN_GUIDE.md`).

**"This phone number is not authorized for lender access"**
The number has no lender account, or it was disabled. Add or enable it with `manage_users`.
Borrowers sign in on the main page, not the Lender page.

**"No authenticator app is set up for this account. Ask the PRISM administrator to enrol it."**
A lender account exists but has no authenticator key yet (for example a number listed only in
`PRISM_LENDER_PHONES`). Run `manage_users reset-authenticator --phone ...` and give the person the
QR code.

**"Too many ..." / HTTP 429**
Rate limits: one code per 30 seconds, 5 per number per hour, 30 per network address per hour.
Wait, or adjust the limits in `.env` (`OTP_OPTIONS.md`). On a shared network many people share
one address. Raise `PRISM_OTP_MAX_PER_IP_PER_HOUR` if needed.

**"Code delivery is not configured" or "could not be delivered" (e-mail or SMS)**
Check the provider settings (`OTP_OPTIONS.md`) and that the mail server, phone or Kannel is
reachable from the PRISM server. `verify` shows whether the settings are complete. The backend
log says why delivery failed (without the code).

**The QR code in the terminal looks broken**
The terminal cannot draw it. Use `--qr-file person.svg` and open the file, or type the printed
key into the authenticator app by hand (time-based, 6 digits, 30 seconds).

## Documents and results

**"Supported document formats are PDF, JPG, JPEG and PNG" or "The file content does not match its .pdf extension" (HTTP 415)**
Only real PDF, JPEG and PNG files are accepted. Renaming a file does not change its type. Export
or scan the document to PDF again.

**"Each statement must be between 1 byte and 15 MB" (HTTP 413)**
Each file may be up to 15 MB, with up to 12 files per document type. Split large statements by
month, or scan at a lower resolution.

**IDENTITY_CHECK_FAILED**
The names on the uploaded documents do not match (for example a salary slip in someone else's
name), or no name could be read. Upload documents for one person only.

**"Review Required" with no score**
PRISM could not read the statement reliably: an unsupported layout, a scan without OCR, or
statements that do not link up (different accounts, gaps between months). The lender reviews
these cases by hand. Check `verify` reports OCR as available.

**Scanned documents give no text**
Tesseract is missing. Docker includes it. Native: install it (`INSTALL.md`) and set
`TESSERACT_CMD` in `backend/.env` if it is not on the PATH, then restart.

**The browser shows a blank page after an update**
Reload with Ctrl+F5 to drop the old cached files.

## Backups

**Restore fails with "must contain prism.dump and documents.tar.gz"**
Point it at one backup folder (for example `backups\20261210-153000`), not at `backups`.

**Restored documents cannot be opened**
The `.env` in use does not have the same `PRISM_DOCUMENT_ENCRYPTION_KEY` as when the backup was
made. Put back the `.env` that belongs to the backup.

## Still stuck

Collect the output of `verify`, the last 200 lines of the backend log and `docker compose ps`
(Docker), with phone numbers removed, and pass them to the person maintaining PRISM.
