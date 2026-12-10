"""End-to-end test of a RUNNING PRISM stack, using only the synthetic documents in samples/.

It drives the real HTTP API the same way the web UI does:

  sign-in with a one-time code -> consent -> upload bank statements, salary slips and
  utility bills -> extraction preview -> validation and cross-document identity check ->
  fraud-review and cross-applicant flags -> card scorecard PD, score and reason codes ->
  lender review -> audit trail -> consent withdrawal and sign-out.

Sign-in codes
  * PRISM_OTP_PROVIDER=totp (default): the script acts as the borrower's authenticator app,
    using the QR-code secret returned at first sign-in. For the lender it needs that
    account's authenticator key: pass --lender-secret, or --lender-setup-command, a
    command that creates the lender and prints "Key : <secret>" (scripts/manage_users.py
    does), for example
      --lender-setup-command "docker compose exec -T backend python -m scripts.manage_users add --phone {phone} --role lender --name E2E"
  * email / SMS providers: pass --interactive and type the codes you receive.

    python scripts/e2e_smoke.py --base-url http://localhost:8080/api --lender-setup-command "..."

Exit status 0 only if every required step passed. A JSON summary is printed at the end.
Needs: pip install httpx pyotp
"""
import argparse
import json
import re
import shlex
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples" / "borrower_dossier"
MISMATCH = ROOT / "samples" / "identity_mismatch" / "Salary_Slip_2026-03_other_person.pdf"
results = []
_last_codes = {}


def step(name, ok, detail="", required=True):
    results.append({"step": name, "ok": bool(ok), "required": required, "detail": str(detail)[:300]})
    print(("PASS " if ok else ("FAIL " if required else "WARN ")) + name + (f" - {detail}" if detail else ""), flush=True)
    return ok


def files(field, paths):
    return [(field, (p.name, p.read_bytes(), "application/pdf")) for p in paths]


def new_phone():
    return f"+9199{uuid.uuid4().int % 10**8:08d}"


def totp_now(secret):
    import pyotp
    totp = pyotp.TOTP(secret)
    code = totp.now()
    while code == _last_codes.get(secret):  # the same 30-second code is never accepted twice
        time.sleep(2)
        code = totp.now()
    _last_codes[secret] = code
    return code


def sign_in(client, method, phone, role, secret=None, interactive=False):
    body = {"phone_number": phone, "role": role}
    if method["requires_email"] and role == "borrower":
        body["email"] = f"e2e.{phone[-6:]}@example.org"
    r = client.post("/auth/signup", json=body)
    if not step(f"{role}: request sign-in ({method['channel']})", r.status_code == 200, r.text[:160]):
        return None
    payload = r.json()
    if method["channel"] == "authenticator":
        if payload.get("enrollment"):
            secret = payload["enrollment"]["secret"]
            step(f"{role}: first sign-in returns a QR code for the authenticator app",
                 payload["enrollment"]["qr_svg_data_uri"].startswith("data:image/svg+xml"))
        if not secret:
            step(f"{role}: authenticator key available", False, "pass --lender-secret or --lender-setup-command")
            return None
        code = totp_now(secret)
    elif interactive:
        code = input(f"Enter the code sent for {role} {phone}: ").strip()
    else:
        step(f"{role}: code entry", False, "use --interactive with email or SMS providers")
        return None
    r = client.post("/auth/verify", json={"phone_number": phone, "otp": code, "role": role})
    step(f"{role}: verify code and create session", r.status_code == 200, "" if r.status_code == 200 else r.text[:160])
    return r.json() if r.status_code == 200 else None


def lender_secret(args, phone):
    if args.lender_secret:
        return args.lender_secret
    if not args.lender_setup_command:
        return None
    command = args.lender_setup_command.replace("{phone}", phone)
    run = subprocess.run(command if sys.platform == "win32" else shlex.split(command), shell=sys.platform == "win32",
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    match = re.search(r"Key\s*:\s*([A-Z2-7]{16,})", run.stdout)
    step("create lender account with the admin command", run.returncode == 0 and bool(match),
         run.stderr[-200:] if run.returncode else "")
    return match.group(1) if match else None


def main():
    p = argparse.ArgumentParser(description="PRISM end-to-end test (synthetic documents only)")
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--lender-phone", help="existing lender number (default: a new one, created with the setup command)")
    p.add_argument("--lender-secret", help="authenticator key of --lender-phone (TOTP provider)")
    p.add_argument("--lender-setup-command", help="command that creates a lender; {phone} is replaced")
    p.add_argument("--interactive", action="store_true", help="type codes by hand (email / SMS providers)")
    args = p.parse_args()
    c = httpx.Client(base_url=args.base_url.rstrip("/"), timeout=300)

    # ---- service health -------------------------------------------------------------
    step("GET /health", c.get("/health").status_code == 200)
    r = c.get("/ready")
    step("GET /ready (database at migration head, model files verified)", r.status_code == 200, r.text[:200])
    method = c.get("/auth/method").json()
    step("sign-in method reported", method.get("channel") in {"authenticator", "email", "sms"}, method.get("provider"))

    # ---- borrower: sign-in and consent ------------------------------------------------
    borrower = sign_in(c, method, new_phone(), "borrower", interactive=args.interactive)
    if not borrower:
        return finish()
    h = {"session-id": borrower["session_id"]}
    banks = sorted(SAMPLES.glob("Bank_Statement_*.pdf"))
    salaries = sorted(SAMPLES.glob("Salary_Slip_*.pdf"))
    utilities = sorted(SAMPLES.glob("Utility_Bill_*.pdf"))
    step("consent absent before it is given (404)", c.get("/consent", headers=h).status_code == 404)
    r = c.post("/assess/bank-cashflow/preview", headers=h, files=files("statement_files", banks[:1]))
    step("upload refused before consent (403)", r.status_code == 403)
    r = c.post("/consent", json={"session_id": borrower["session_id"], "consent_bank": True, "consent_dpdpa": True,
                                 "consent_salary": True, "consent_utility": True})
    step("record explicit consent", r.status_code == 200, r.text[:120])

    # ---- upload, extraction and validation ----------------------------------------------
    r = c.post("/assess/bank-cashflow/preview", headers=h, files=files("statement_files", banks[:1]))
    doc = (r.json().get("documents") or [{}])[0] if r.status_code == 200 else {}
    step("extraction preview reads transactions", doc.get("transaction_count", 0) > 0, f"{doc.get('transaction_count')} transactions")
    bad = c.post("/assess/bank-cashflow/preview", headers=h,
                 files=[("statement_files", ("not-a-pdf.pdf", b"MZ fake executable", "application/pdf"))])
    step("validation: a file that is not really a PDF is refused (415)", bad.status_code == 415)

    upload = files("statement_files", banks) + files("salary_files", salaries) + files("utility_files", utilities)
    r = c.post("/assess/bank-cashflow", headers=h, data={"assessment_profile": "auto"}, files=upload)
    bank = r.json() if r.status_code == 200 else {}
    step(f"bank cash-flow assessment ({len(banks)} statements, {len(salaries)} salary slips, {len(utilities)} utility bills)",
         r.status_code == 200 and bank.get("score") is not None,
         f"index score={bank.get('score')} (no risk tier: the index is not validated)" if bank else r.text[:200])
    if bank:
        coverage = (bank.get("fraud_findings") or {}).get("coverage") or {}
        step("cross-document identity check passed (names match on all documents)",
             "name check: MATCHED" in str(coverage.get("identity_and_loan_stacking", "")),
             coverage.get("identity_and_loan_stacking", ""))
        step("supporting documents extracted", len(bank.get("supporting_documents") or []) == len(salaries) + len(utilities),
             len(bank.get("supporting_documents") or []))
        step("factor contributions present", bool(bank.get("feature_contributions")))
        step("reason codes present", bool(bank.get("reason_codes")), bank.get("reason_codes"))
        step("fraud-review findings attached", "fraud_findings" in bank,
             f"{len((bank.get('fraud_findings') or {}).get('flags') or [])} flag(s)")
        step("loan-obligation review attached", "loan_obligation_review" in bank)
        step("cross-applicant review ran", (bank.get("cross_application_review") or {}).get("rule_version") == "CROSS_APPLICATION_REVIEW_V1")
        step("PDF metadata review for every statement", len(bank.get("document_authenticity_review") or []) == len(banks))
        step("result labelled NOT_FOR_CREDIT_DECISION", bank.get("decision_use") == "NOT_FOR_CREDIT_DECISION")
        aid = bank["assessment_id"]
        step("latest assessment can be read back", c.get("/assess/bank-cashflow/latest", headers=h).json().get("assessment_id") == aid)
        w = c.post(f"/assess/bank-cashflow/{aid}/what-if", headers=h, json={"monthly_expenses": 40000})
        step("what-if simulation (not saved)", w.status_code == 200, "" if w.status_code == 200 else w.text[:120])
        pdf = c.get(f"/assess/bank-cashflow/{aid}/report.pdf", headers=h)
        step("PDF report", pdf.status_code == 200 and pdf.content[:4] == b"%PDF")

    # ---- scorecard PD, score and reason codes ---------------------------------------------
    r = c.post("/assess/credit-card-statements", headers=h,
               data={"credit_card_consent": "true", "prediction_cutoff_month": "2026-09"},
               files=files("statement_files", sorted(SAMPLES.glob("Credit_Card_*.pdf"))))
    card = r.json() if r.status_code == 200 else {}
    pd_value = card.get("probability_of_default")
    step("card scorecard: PD in (0, 1) and a score",
         r.status_code == 200 and pd_value is not None and 0 < float(pd_value) < 1 and card.get("score") is not None,
         f"PD={pd_value} score={card.get('score')} status={card.get('assessment_status')}" if card else r.text[:200])
    reasons = card.get("reason_codes") or []
    step("card scorecard: reason codes", bool(reasons), [x.get("code", x) if isinstance(x, dict) else x for x in reasons][:4])
    step("card scorecard: exact SHAP explanation", bool(card.get("shap_explanation")))

    # ---- cross-checks that must raise review flags ----------------------------------------
    other = sign_in(c, method, new_phone(), "borrower", interactive=args.interactive)
    if other:
        oh = {"session-id": other["session_id"]}
        c.post("/consent", json={"session_id": other["session_id"], "consent_bank": True, "consent_dpdpa": True,
                                 "consent_salary": True})
        r = c.post("/assess/bank-cashflow", headers=oh, data={"assessment_profile": "auto"},
                   files=files("statement_files", banks) + files("salary_files", [MISMATCH]))
        step("identity cross-check: salary slip in another name is refused (422 IDENTITY_CHECK_FAILED)",
             r.status_code == 422 and "IDENTITY_CHECK_FAILED" in r.text, r.text[:160])
        r = c.post("/assess/bank-cashflow", headers=oh, data={"assessment_profile": "auto"}, files=files("statement_files", banks))
        flags = ((r.json().get("cross_application_review") or {}).get("flags") or []) if r.status_code == 200 else []
        codes = sorted({f.get("code") for f in flags})
        step("fraud review: the same statements from a second borrower are flagged",
             "DOCUMENT_SUBMITTED_BY_OTHER_BORROWER" in codes, codes or r.text[:160])
        c.post("/auth/logout", headers=oh)

    # ---- lender review and audit trail ---------------------------------------------------
    lphone = args.lender_phone or new_phone()
    secret = lender_secret(args, lphone) if method["channel"] == "authenticator" else None
    lender = sign_in(c, method, lphone, "lender", secret, interactive=args.interactive)
    if lender:
        lh = {"session-id": lender["session_id"]}
        apps = c.get("/lender/applications", headers=lh).json().get("applications", [])
        mine = next((a for a in apps if a["application_id"] == borrower["application_id"]), None)
        step("lender sees the application with the phone number masked", bool(mine) and "*" in (mine or {}).get("borrower_phone", ""))
        d = c.get(f"/lender/applications/{borrower['application_id']}", headers=lh)
        detail = d.json() if d.status_code == 200 else {}
        step("lender detail includes the bank assessment", bool(detail.get("bank_cashflow_assessment")))
        step("lender detail includes the card scorecard result", bool(detail.get("experimental_assessment")))
        u = c.post(f"/lender/applications/{borrower['application_id']}/case-updates", headers=lh,
                   json={"action": "assign_to_me"})
        step("lender assigns the case to themselves", u.status_code == 200 and u.json()["review"]["assigned_to_me"] is True)
        events = c.get("/lender/audit-events", headers=lh).json()
        items = events.get("events", []) if isinstance(events, dict) else events
        actions = {e.get("action") for e in items if e.get("application_id") == borrower["application_id"]}
        needed = {"consent_recorded", "bank_cashflow_assessment_created", "experimental_assessment_created",
                  "lender_application_viewed", "lender_case_updated"}
        step("audit trail records consent, assessments and lender actions", needed <= actions, sorted(actions))
        step("borrower session cannot use the lender API (403)", c.get("/lender/applications", headers=h).status_code == 403)
        c.post("/auth/logout", headers=lh)

    # ---- withdrawal and sign-out ---------------------------------------------------------
    r = c.post("/consent/withdraw", headers=h)
    step("consent withdrawal deletes stored documents", r.status_code == 200 and r.json().get("documents_deleted", 0) > 0, r.text[:120])
    step("processing blocked after withdrawal", c.post("/assess/bank-cashflow/preview", headers=h,
         files=files("statement_files", banks[:1])).status_code == 403)
    c.post("/auth/logout", headers=h)
    step("signed-out session is rejected", c.get("/assess/bank-cashflow/latest", headers=h).status_code == 401)
    return finish()


def finish():
    failed = [r for r in results if r["required"] and not r["ok"]]
    print(json.dumps({"passed": sum(r["ok"] for r in results), "failed": len(failed),
                      "failed_steps": [r["step"] for r in failed]}, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
