# Installing PRISM

There are two ways to install PRISM. Both give the same application.

| | **A. Docker Compose (recommended)** | **B. Native (no Docker)** |
|---|---|---|
| Use when | Docker Desktop (Windows) or Docker Engine (Linux) is allowed | Docker is not allowed, or virtualisation is switched off |
| Includes | PostgreSQL 16, backend, OCR (Tesseract and Poppler), web server | embedded PostgreSQL, backend, web server; Tesseract installed separately |
| Admin rights | needed once, to install Docker | not needed (Python and Tesseract can be installed for one user) |
| Tested on | Windows 11 + Docker Desktop (WSL 2), from a fresh clone | Windows 11, from a fresh clone |

The Linux scripts (`*.sh`) do the same steps. They run in the project's GitHub Actions
workflow on Ubuntu, but have not been run on a real Linux server (see `KNOWN_LIMITATIONS.md`).

## Hardware

Tested on one laptop: Intel Core i7-1165G7 (4 cores), 16 GB RAM, Windows 11. Smaller machines
were not tried and memory use was not measured. Recommended: 4 or more cores, 16 GB RAM, and
**at least 20 GB free** on the drive Docker stores its data on (the images are about 2 GB;
build cache and data grow from there). Do not let that drive fill up: Docker Desktop stops
working when it does.

## A. Docker Compose

### 1. Prerequisites

* **Windows**: Docker Desktop with the WSL 2 engine (needs administrator rights and
  virtualisation enabled in the BIOS). Start Docker Desktop and wait until it says it is running.
  If drive C: is small, move Docker's data to another drive first: Docker Desktop, Settings,
  Resources, Disk image location.
* **Linux** (Ubuntu 22.04 or 24.04): Docker Engine and the Compose plugin
  (`sudo apt install docker.io docker-compose-plugin`, or Docker's own packages), and add
  yourself to the `docker` group (`sudo usermod -aG docker $USER`, then log in again).
* Git, to get the code (or unpack the source from the offline bundle, below).

### 2. Get the code

```
git clone <repository address> PRISM
cd PRISM
git checkout final-handover      # until it is merged into main
```

### 3. Run the setup script

Windows (PowerShell):
```
powershell -ExecutionPolicy Bypass -File scripts\setup_docker.ps1 -AdminPhone 98XXXXXXXX -PublicUrl http://<server-address>:8080
```
Linux:
```
sh scripts/setup_docker.sh --admin-phone 98XXXXXXXX --public-url http://<server-address>:8080
```

* `AdminPhone`: mobile number of the first administrator (the person installing, usually).
* `PublicUrl`: the address people will type in their browser. Use `http://localhost:8080` if
  PRISM is only used on this computer. It is printed at the end and used as the allowed
  browser origin; PRISM still works if people use another address for the same server.
* Optional: `-AdminEmail` / `--admin-email` (needed if you switch to e-mail sign-in),
  `-BundleDir` / `--bundle-dir` (offline install, below).

The script checks Docker, writes `.env` with new random secrets, builds (or loads) the images,
starts the database, backend and web server, waits until all three are healthy, creates the
administrator and prints the address. The first build downloads about 1.5 GB and takes 5 to
15 minutes. Later starts take seconds.

**At the end it prints a QR code and a key for the administrator.** Scan the QR code with an
authenticator app on the administrator's phone (Google Authenticator, Microsoft Authenticator,
FreeOTP, Aegis...) straight away. It is shown only once. If it is missed, run
`docker compose exec backend python -m scripts.manage_users reset-authenticator --phone 98XXXXXXXX`.

**Keep a copy of `.env` somewhere safe and private.** It holds the keys that encrypt documents
and authenticator secrets. A backup of the database is useless without it.

### 4. Check it

```
powershell -ExecutionPolicy Bypass -File scripts\verify.ps1      # Windows
sh scripts/verify.sh                                             # Linux
```
All lines should say OK. Then open the address, go to **Lender sign-in**, enter the
administrator's number and the code from the authenticator app.

## B. Native install (no Docker)

### 1. Prerequisites

* **Python 3.12** (exactly 3.12; other versions are not tested).
  Windows: python.org installer; "Install for me only" needs no admin rights.
  Ubuntu: `sudo apt install python3.12 python3.12-venv`.
* **Tesseract OCR**, for scanned documents and photos (digital PDFs work without it).
  Windows: the UB Mannheim installer (github.com/UB-Mannheim/tesseract/wiki), or the copy in the
  offline bundle's `installers` folder. Linux: `sudo apt install tesseract-ocr poppler-utils`.
* **Node.js 22**, only if you are not using the offline bundle (it builds the web UI).

### 2. Install

Windows (PowerShell, from the PRISM folder):
```
powershell -ExecutionPolicy Bypass -File scripts\install_native.ps1 -AdminPhone 98XXXXXXXX
```
Linux:
```
sh scripts/install_native.sh --admin-phone 98XXXXXXXX
```

The installer creates `.venv`, installs the Python packages, builds or copies the web UI,
writes `backend/.env` with new random secrets, creates the database and the administrator,
and prints the administrator's QR code (scan it now, as above). By default the database is an
embedded PostgreSQL stored in `.local-postgres/`. To use an existing PostgreSQL server instead,
add `-DatabaseUrl postgresql://user:password@host:5432/prism`.

### 3. Start

```
powershell -ExecutionPolicy Bypass -File scripts\start_native.ps1     # Windows
sh scripts/start_native.sh                                            # Linux
```
Keep the window open while PRISM is in use. Ctrl+C stops it. Open `http://localhost:8080`.
Other computers can use `http://<this computer's address>:8080` if the firewall allows it.
Use `-WebPort` / `--web-port` if port 8080 is taken, and `-LocalOnly` / `--local-only` to
allow this computer only. Check with `scripts\verify.ps1 -Url http://localhost:8080`.

## Offline installation (no internet on the day)

Build the bundle beforehand on a computer with internet, Docker Desktop, Python 3.12 and
Node.js 22:
```
powershell -ExecutionPolicy Bypass -File scripts\build_offline_bundle.ps1 -Out D:\PRISM_offline_bundle -TesseractInstaller <path to tesseract installer .exe>
```
It contains the container images, every Python package for Windows and Linux, the built web UI,
the source code as a git bundle and checksums (`SHA256SUMS.txt`). Copy the folder to a USB
disk.

On the target computer:

1. Copy the bundle folder next to the PRISM folder (the scripts look for `..\PRISM_offline_bundle`)
   or pass `-BundleDir` / `--bundle-dir`.
2. If there is no PRISM folder yet: `git clone PRISM_offline_bundle\source\prism.bundle PRISM`,
   then `cd PRISM` and `git checkout final-handover`.
3. Run `setup_docker` (loads the images instead of building them) or `install_native`
   (installs Python packages from the bundle with no internet access) exactly as above.

Docker Desktop, Python, Git and Tesseract installers are not in the bundle unless you add them.
Bring them separately (see `HANDOVER_CHECKLIST.md`).

## Choosing how codes are sent

By default people sign in with an authenticator app, which needs nothing more. To send codes by
e-mail or SMS instead, see `OTP_OPTIONS.md`.

## Something went wrong?

See `TROUBLESHOOTING.md`.
