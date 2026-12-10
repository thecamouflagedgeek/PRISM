"""End-to-end smoke test against a RUNNING PRISM stack, using only labelled synthetic documents.

Exercises the real HTTP API exactly as the web UI does: health/readiness, borrower
OTP login, consent, extraction preview, multi-statement bank assessment with
supporting documents, history/detail/what-if/PDF report, tenure comparison,
credit-card statements (experimental route), lender login, case list/detail/
update/audit, logout and consent withdrawal.

OTP: with PRISM_OTP_PROVIDER=console the code is read from the backend log
(--otp-log FILE, or --otp-command "docker compose logs backend"). With a real
SMS provider, pass --interactive to type the codes.

    python scripts/e2e_smoke.py --base-url http://127.0.0.1:8000 --otp-log backend.log \
        --lender-phone +919000000001

Exit status 0 only if every required step passed. Results are printed as JSON.
"""
import argparse
import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "prism_demo_validated"
OTP_RE = re.compile(r"DEVELOPMENT-ONLY OTP: (\d{6})")
results = []


def step(name, ok, detail="", required=True):
    results.append({"step": name, "ok": bool(ok), "required": required, "detail": detail})
    print(("PASS " if ok else ("FAIL " if required else "WARN ")) + name + (f" — {detail}" if detail else ""), flush=True)
    return ok


def read_otp(args, seen):
    if args.interactive:
        return input("Enter the OTP you received: ").strip()
    for _ in range(40):
        text = (Path(args.otp_log).read_text(errors="ignore") if args.otp_log else
                subprocess.run(args.otp_command, shell=True, capture_output=True, text=True).stdout)
        codes = OTP_RE.findall(text)
        if len(codes) > seen:
            return codes[-1]
        time.sleep(0.5)
    raise RuntimeError("OTP not found in backend log")


def files(field, paths):
    return [(field, (p.name, p.read_bytes(), "application/pdf")) for p in paths]


def login(client, args, phone, role, counter):
    r = client.post("/auth/signup", json={"phone_number": phone, "role": role})
    if not step(f"{role}: request OTP", r.status_code == 200, r.text[:160]):
        return None
    otp = read_otp(args, counter[0]); counter[0] += 1
    r = client.post("/auth/verify", json={"phone_number": phone, "otp": otp, "role": role})
    step(f"{role}: verify OTP and create session", r.status_code == 200, r.text[:120] if r.status_code != 200 else "")
    return r.json() if r.status_code == 200 else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--otp-log"); p.add_argument("--otp-command"); p.add_argument("--interactive", action="store_true")
    p.add_argument("--lender-phone", default="+919000000001")
    args = p.parse_args()
    if not (args.otp_log or args.otp_command or args.interactive):
        p.error("give --otp-log, --otp-command or --interactive")
    seen = [len(OTP_RE.findall(Path(args.otp_log).read_text(errors="ignore")))] if args.otp_log and Path(args.otp_log).exists() else [0]
    c = httpx.Client(base_url=args.base_url.rstrip("/"), timeout=300)

    step("GET /health", c.get("/health").status_code == 200)
    r = c.get("/ready"); step("GET /ready (DB at migration head, artefacts verified)", r.status_code == 200, r.text[:200])

    phone = f"+9199{uuid.uuid4().int % 10**8:08d}"
    borrower = login(c, args, phone, "borrower", seen)
    if not borrower:
        return finish()
    h = {"session-id": borrower["session_id"]}
    step("consent absent before recording (404)", c.get("/consent", headers=h).status_code == 404)
    r = c.post("/consent", json={"session_id": borrower["session_id"], "consent_bank": True, "consent_dpdpa": True,
                                 "consent_salary": True, "consent_utility": True})
    step("record explicit consent", r.status_code == 200, r.text[:120])

    banks = sorted(FIXTURES.glob("Bank_Statement_*.pdf"))
    r = c.post("/assess/bank-cashflow/preview", headers=h, files=files("statement_files", banks[:1]))
    ok = r.status_code == 200 and r.json()["documents"][0]["transaction_count"] > 0
    step("bank statement extraction preview", ok, r.text[:160] if not ok else f"{r.json()['documents'][0]['transaction_count']} transactions")

    upload = (files("statement_files", banks) + files("salary_files", sorted(FIXTURES.glob("Salary_Slip_*.pdf")))
              + files("utility_files", sorted(FIXTURES.glob("Utility_Bill_*.pdf"))))
    r = c.post("/assess/bank-cashflow", headers=h, data={"assessment_profile": "auto"}, files=upload)
    bank = r.json() if r.status_code == 200 else {}
    step("bank cash-flow assessment (6 statements + 12 supporting docs)", r.status_code == 200 and bank.get("score") is not None,
         f"score={bank.get('score')} model={bank.get('model_version')} status={bank.get('assessment_status')}" if bank else r.text[:200])
    if bank:
        step("explainability: factor contributions present", bool(bank.get("feature_contributions")))
        step("fraud findings attached", "fraud_findings" in bank)
        step("loan-obligation review attached", "loan_obligation_review" in bank)
        step("cross-applicant review attached", bank.get("cross_application_review", {}).get("rule_version") == "CROSS_APPLICATION_REVIEW_V1")
        step("document metadata review attached", len(bank.get("document_authenticity_review") or []) == len(banks))
        step("labelled NOT_FOR_CREDIT_DECISION", bank.get("decision_use") == "NOT_FOR_CREDIT_DECISION")
        aid = bank["assessment_id"]
        step("GET latest", c.get("/assess/bank-cashflow/latest", headers=h).json().get("assessment_id") == aid)
        step("GET history", c.get("/assess/bank-cashflow/history", headers=h).status_code == 200)
        w = c.post(f"/assess/bank-cashflow/{aid}/what-if", headers=h, json={"monthly_expenses": 40000})
        step("what-if simulation (non-persistent)", w.status_code == 200, w.text[:120] if w.status_code != 200 else "")
        pdf = c.get(f"/assess/bank-cashflow/{aid}/report.pdf", headers=h)
        step("PDF report", pdf.status_code == 200 and pdf.content[:4] == b"%PDF")
        t = c.post("/assess/bank-cashflow/tenure-comparison", headers=h, json={"principal": 200000,
            "annual_interest_rate_percent": 14, "fees": 2000, "monthly_income": 90000, "monthly_expenses": 40000,
            "existing_monthly_obligations": 5000, "max_debt_to_income_ratio": 0.5, "tenures_months": [12, 24, 36]})
        step("repayment-tenure comparison", t.status_code == 200, t.text[:120] if t.status_code != 200 else "")

    r = c.post("/assess/credit-card-statements", headers=h, data={"credit_card_consent": "true", "prediction_cutoff_month": "2026-09"},
               files=files("statement_files", sorted(FIXTURES.glob("Credit_Card_*.pdf"))))
    card = r.json() if r.status_code == 200 else {}
    step("credit-card statements (experimental frozen scorecard)", r.status_code == 200,
         f"status={card.get('assessment_status')} score={card.get('score')} shap={'yes' if card.get('shap_explanation') else 'no'}"
         if card else r.text[:200], required=False)

    lender = login(c, args, args.lender_phone, "lender", seen)
    if lender:
        lh = {"session-id": lender["session_id"]}
        apps = c.get("/lender/applications", headers=lh).json().get("applications", [])
        mine = next((a for a in apps if a["application_id"] == borrower["application_id"]), None)
        step("lender sees the application (phone masked)", bool(mine) and "*" in (mine or {}).get("borrower_phone", ""))
        d = c.get(f"/lender/applications/{borrower['application_id']}", headers=lh)
        step("lender application detail with bank assessment", d.status_code == 200 and d.json().get("bank_cashflow_assessment"))
        u = c.post(f"/lender/applications/{borrower['application_id']}/case-updates", headers=lh, json={"action": "assign_to_me"})
        step("lender assigns case", u.status_code == 200 and u.json()["review"]["assigned_to_me"] is True)
        step("lender audit events", c.get("/lender/audit-events", headers=lh).status_code == 200)
        step("borrower session cannot use lender API", c.get("/lender/applications", headers=h).status_code == 403)
        c.post("/auth/logout", headers=lh)

    r = c.post("/consent/withdraw", headers=h)
    step("consent withdrawal deletes stored documents", r.status_code == 200 and r.json()["documents_deleted"] > 0, r.text[:120])
    step("processing blocked after withdrawal", c.post("/assess/bank-cashflow/preview", headers=h,
         files=files("statement_files", banks[:1])).status_code == 403)
    c.post("/auth/logout", headers=h)
    step("logged-out session rejected", c.get("/assess/bank-cashflow/latest", headers=h).status_code == 401)
    return finish()


def finish():
    failed = [r for r in results if r["required"] and not r["ok"]]
    print(json.dumps({"passed": sum(r["ok"] for r in results), "failed": len(failed), "steps": results}, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
