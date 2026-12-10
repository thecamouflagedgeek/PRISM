# Licences

Checked 10 Dec 2026 from the installed packages' own metadata (Python) and `package-lock.json`
(web UI). This is a summary for planning, not legal advice.

## Decisions IIT must make

1. **PRISM itself has no licence.** The repository contains no LICENSE file, so by default
   nobody outside the authors has the right to copy, change or redistribute it. IIT and the
   team should choose a licence (or decide it stays internal) before sharing it further.
2. **PyMuPDF is AGPL-3.0** (or a paid Artifex licence). PRISM uses it to read PDF text with
   coordinates, check PDF metadata and render pages for OCR. Under the AGPL, if PRISM is
   modified and offered to users over a network, those users must be able to get the complete
   source code of that version under AGPL terms. The options:
   * use PRISM internally only, or
   * license PRISM's source under AGPL-3.0 (or a compatible licence) and offer it to its users, or
   * buy an Artifex commercial licence, or
   * replace PyMuPDF (for example with `pypdfium2`, already installed, BSD-3-Clause / Apache-2.0,
     plus `pdfplumber`, MIT). That is real work: the bank-statement parser depends on PyMuPDF's
     word coordinates, and accuracy would need re-testing.
3. **The card scorecard was fitted on the UCI "default of credit card clients" dataset**
   (CC BY 4.0). CC BY requires attribution wherever the model or its results are published:
   Yeh, I-Cheng (2009). Default of Credit Card Clients [Dataset]. UCI Machine Learning
   Repository. https://doi.org/10.24432/C55S3H. The dataset itself is not in the repository.

## Software included in or installed by PRISM

### Run-time services

| Component | Licence | Where |
|---|---|---|
| PostgreSQL 16 | PostgreSQL Licence (permissive) | Docker image `postgres:16-alpine`; embedded copy in `pgserver` for the native install |
| Tesseract OCR | Apache-2.0 | Docker backend image (Debian package); installed separately for native |
| Poppler utilities (`pdftoppm`) | GPL-2.0-or-later | Docker backend image, run as a separate program (not linked into PRISM) |
| nginx | BSD-2-Clause | Docker web image |
| Python 3.12 | PSF License | Docker backend image; native install |
| Debian, Alpine base images | mixed open-source (per package) | Docker images |

### Python packages (`backend/requirements.lock`)

Copyleft or notable licences:

| Package | Version | Licence | Note |
|---|---|---|---|
| PyMuPDF (`pymupdf`) | 1.28.0 | AGPL-3.0 or Artifex commercial | see decision 2 |
| psycopg2-binary | 2.9.12 | LGPL-3.0 | used unchanged as a library; LGPL allows this |
| pikepdf | 10.10.0 | MPL-2.0 | file-level copyleft, only if pikepdf itself is modified |
| certifi | 2026.10.23 | MPL-2.0 | as above |

All other packages are permissive (MIT, BSD, Apache-2.0, PSF, ISC-style):

| Package | Version | Licence |
|---|---|---|
| absl-py | 2.5.1 | Apache-2.0 |
| aiosmtpd (tests only) | 1.4.6 | Apache-2.0 |
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.6 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| atpublic | 9.0.0 | Apache-2.0 |
| attrs | 26.1.0 | MIT |
| boolean.py | 5.0 | BSD-2-Clause |
| CacheControl | 0.14.4 | Apache-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.2 | MIT |
| clarabel | 0.11.1 | Apache-2.0 |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | BSD |
| contourpy | 1.4.0 | BSD-3-Clause |
| cryptography | 50.0.0 | Apache-2.0 or BSD-3-Clause |
| cvxpy | 1.9.3 | Apache-2.0 |
| cycler | 0.12.1 | BSD |
| cyclonedx-python-lib | 11.14.0 | Apache-2.0 |
| defusedxml | 0.7.1 | PSF |
| fastapi | 0.140.7 | MIT |
| fasteners | 0.20 | Apache-2.0 |
| filelock | 4.4.2 | MIT |
| fonttools | 4.68.0 | MIT |
| greenlet | 3.5.6 | MIT and PSF-2.0 |
| h11 | 0.16.0 | MIT |
| highspy | 1.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD |
| idna | 3.20 | BSD-3-Clause |
| immutabledict | 4.3.1 | MIT |
| iniconfig | 2.3.1 | MIT |
| Jinja2 | 3.1.6 | BSD |
| joblib | 1.5.3 | BSD-3-Clause |
| kiwisolver | 1.5.1 | BSD |
| license-expression | 30.4.4 | Apache-2.0 |
| lxml | 6.1.3 | BSD-3-Clause |
| Mako | 1.4.3 | MIT |
| markdown-it-py | 4.3.0 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| matplotlib | 3.11.2 | PSF-based (matplotlib licence) |
| mdurl | 0.1.2 | MIT |
| msgpack | 1.2.4 | Apache-2.0 |
| narwhals | 2.28.0 | MIT |
| numpy | 2.5.1 | BSD-3-Clause (with 0BSD, MIT, Zlib, CC0 parts) |
| optbinning | 0.20.1 | Apache-2.0 |
| ortools | 9.11.4210 | Apache-2.0 |
| osqp | 1.1.3 | Apache-2.0 |
| packageurl-python | 0.17.6 | MIT |
| packaging | 26.3 | Apache-2.0 or BSD-2-Clause |
| pandas | 3.0.5 | BSD-3-Clause |
| pdf2image | 1.17.0 | MIT |
| pdfminer.six | 20260107 | MIT |
| pdfplumber | 0.11.10 | MIT |
| pgserver | 0.1.4 | Apache-2.0 (bundles PostgreSQL, PostgreSQL Licence) |
| pillow | 13.0.0 | MIT-CMU |
| pip-requirements-parser | 32.0.1 | MIT |
| pip_api | 0.0.35 | Apache-2.0 |
| pip_audit (tests only) | 2.10.1 | Apache-2.0 |
| platformdirs | 4.14.10 | MIT |
| pluggy | 1.7.0 | MIT |
| protobuf | 5.26.1 | BSD-3-Clause |
| psutil | 7.2.2 | BSD-3-Clause |
| py-serializable | 2.2.0 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.13.4 | MIT |
| pydantic_core | 2.46.4 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| PyOTP | 2.12.4 | MIT |
| pyparsing | 3.3.3 | MIT |
| pypdfium2 | 5.15.2 | BSD-3-Clause / Apache-2.0 (bundles PDFium) |
| pytesseract | 0.3.13 | Apache-2.0 |
| pytest (tests only) | 9.1.1 | MIT |
| python-dateutil | 2.9.0.post0 | BSD / Apache-2.0 |
| python-dotenv | 1.2.2 | BSD-3-Clause |
| python-multipart | 0.0.32 | Apache-2.0 |
| qdldl | 0.1.9.post1 | Apache-2.0 |
| reportlab | 5.0.1 | BSD |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| ropwr | 1.2.0 | Apache-2.0 |
| scikit-learn | 1.9.0 | BSD-3-Clause |
| scipy | 1.18.0 | BSD-3-Clause |
| scs | 3.3.1 | MIT |
| segno | 1.6.6 | BSD-3-Clause |
| setuptools | 84.2.1 | MIT |
| six | 1.17.0 | MIT |
| sortedcontainers | 2.4.0 | Apache-2.0 |
| sparsediffpy | 0.6.1 | Apache-2.0 |
| SQLAlchemy | 2.0.51 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| threadpoolctl | 3.8.0 | BSD-3-Clause |
| tomli | 2.5.0 | MIT |
| tomli_w | 1.2.0 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.51.0 | BSD-3-Clause |

### Web UI (`prism-frontend/package.json`)

Shipped to the browser (the whole production dependency tree: 8 MIT, 2 OFL-1.1):

| Package | Version | Licence |
|---|---|---|
| react, react-dom | 19.2.4 | MIT |
| i18next | 26.3.6 | MIT |
| react-i18next | 17.0.11 | MIT |
| @fontsource/syne (Syne font) | 5.3.1 | OFL-1.1 |
| @fontsource/instrument-sans (Instrument Sans font) | 5.3.1 | OFL-1.1 |

Build and lint tools only (not shipped): vite, @vitejs/plugin-react, eslint and plugins,
tailwindcss, postcss, autoprefixer, @types/react: all MIT.

## Sign-in options that run outside PRISM

| Software | Licence | Note |
|---|---|---|
| SMS Gateway for Android (capcom6) | Apache-2.0 | runs on a separate Android phone; only with `PRISM_OTP_PROVIDER=android_sms_gateway` |
| Kannel | Kannel Software License 1.0 (BSD-style) | separate server; only with `PRISM_OTP_PROVIDER=kannel` |
| Authenticator apps | each app's own licence (FreeOTP: Apache-2.0; Aegis: GPL-3.0; Google and Microsoft apps are free but proprietary) | installed by users on their phones |

## Data

| Data | Licence | In the repository? |
|---|---|---|
| UCI "default of credit card clients" | CC BY 4.0 | No. The derived scorecard and test predictions are. Attribution required (decision 3). |
| Berka / PKDD'99 financial dataset (research tests) | distributed for research by the PKDD'99 challenge; terms not recorded in the project | No |
| `samples/` and `tests/fixtures/` documents | written for this project, synthetic | Yes |
| Portfolio sentiment 20-row CSV | unknown source | Yes, but not used for any result (see `KNOWN_LIMITATIONS.md`) |
