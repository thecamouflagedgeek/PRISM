"""
PRISM Universal Financial Document Intelligence Pipeline
--------------------------------------------------------
Architecture: Confidence-driven extraction (no hard classifier)
Each extractor runs independently, highest confidence wins.
Backward compatible: outputs identical feature dicts to existing PRISM scoring engine.
"""

import re
import os
import hmac
import hashlib
import pandas as pd
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Tuple

from ingestion.utils.pdf_utils import extract_txt_pdfplumber, extract_txt_pymupdf
from ingestion.utils.regex_utils import clean_amount


# ---------------------------------------------------------------------------
# 1. CANONICAL SYNONYM DICTIONARIES
# ---------------------------------------------------------------------------

BANK_SYNONYMS = {
    "credit": [
        "credit", "cr", "deposit", "deposited", "received", "inflow",
        "credited", "in", "receipt", "collection", "proceeds"
    ],
    "debit": [
        "debit", "dr", "withdrawal", "withdraw", "payment", "paid",
        "debited", "out", "expense", "charge", "transfer out", "sent"
    ],
    "opening_balance": [
        "opening balance", "open bal", "op bal", "brought forward",
        "b/f", "bf", "balance b/f", "opening"
    ],
    "closing_balance": [
        "closing balance", "close bal", "cl bal", "carried forward",
        "c/f", "cf", "balance c/f", "closing", "available balance",
        "current balance", "running balance", "balance"
    ],
    "account_number": [
        "account number", "account no", "account no.", "acct no",
        "a/c no", "a/c number", "acc no", "account"
    ],
}

# Strong discriminative signals that appear in bank statements but NOT utility/salary docs
BANK_DISCRIMINATIVE = [
    "statement of account", "bank statement", "transaction history",
    "passbook", "mini statement", "account statement",
    "ifsc", "micr", "branch", "upi", "neft", "rtgs", "imps",
    "cheque", "chq", "ecs", "nach", "atm", "pos",
]

SALARY_SYNONYMS = {
    "gross_salary": [
        "gross salary", "gross pay", "gross earnings", "gross income",
        "gross wages", "monthly gross", "total earnings", "ctc",
        "cost to company", "gross amount", "total gross"
    ],
    "net_salary": [
        "net salary", "net pay", "net earnings", "take home",
        "take-home pay", "net wages", "net amount", "in hand",
        "net payable", "amount payable", "total net"
    ],
    "basic_pay": [
        "basic", "basic pay", "basic salary", "basic wage",
        "base pay", "base salary"
    ],
    "hra": [
        "hra", "house rent allowance", "housing allowance",
        "rent allowance"
    ],
    "pf": [
        "pf", "epf", "provident fund", "employee pf",
        "employee provident fund", "pf deduction", "epf contribution"
    ],
    "tax": [
        "tds", "income tax", "tax deducted", "professional tax",
        "pt", "income tax deduction"
    ],
    "deductions": [
        "deductions", "total deductions", "deduction", "less"
    ],
}

UTILITY_SYNONYMS = {
    "bill_amount": [
        "bill amount", "total amount", "amount due", "payable amount",
        "net amount payable", "current charges", "total bill",
        "amount payable", "invoice amount", "total payable"
    ],
    "due_date": [
        "due date", "payment due", "last date", "pay by",
        "due by", "last date of payment", "payment deadline"
    ],
    "units_consumed": [
        "units", "units consumed", "consumption", "kwh", "kw",
        "unit consumed", "total units", "energy consumed"
    ],
    "consumer_number": [
        "consumer no", "consumer number", "customer no", "customer number",
        "account number", "ca no", "service no", "connection no"
    ],
    "payment_status": [
        "paid", "payment received", "receipt", "cleared",
        "settled", "payment confirmed"
    ],
}

# Strong discriminative signals that only appear in utility bills
UTILITY_DISCRIMINATIVE = [
    "water bill", "electricity bill", "gas bill", "utility bill",
    "water supply", "water charges", "sewerage", "drainage",
    "municipal", "municipality", "nmc", "bmc", "mcgm", "pcmc",
    "electricity", "power bill", "energy bill", "msedcl", "bescom",
    "tpddl", "tneb", "wesco", "reliance energy",
    "gas connection", "piped gas", "mgl", "igl", "adani gas",
    "broadband bill", "telephone bill", "mobile bill", "postpaid",
    "consumer no", "consumer number", "ca no", "meter no", "meter number",
    "reading", "previous reading", "current reading",
    "units consumed", "kwh", "kilowatt",
    "bill period", "billing period", "bill date", "bill no", "bill number",
    "arrears", "current bill", "late payment",
]


# ---------------------------------------------------------------------------
# 2. DATE & AMOUNT PATTERNS (Indian + international formats)
# ---------------------------------------------------------------------------

DATE_PATTERNS = [
    # DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY
    re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4}\b"),
    # DD/MM/YY, DD-MM-YY
    re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2}\b"),
    # DD Mon YYYY  (01 Jan 2025)
    re.compile(r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{2,4}\b",
               re.IGNORECASE),
    # DD-Mon-YY  (01-JAN-25)
    re.compile(r"\b\d{1,2}-(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*-\d{2,4}\b",
               re.IGNORECASE),
    # YYYY-MM-DD  (ISO)
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    # Mon DD, YYYY  (Jan 01, 2025)
    re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b",
               re.IGNORECASE),
]

# Matches Indian lakh notation (1,00,000) and standard (10,000) with optional decimals
AMOUNT_PATTERN = re.compile(
    r"(?<![\w,.])(?:\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+\.\d{1,2})(?![\w,.])"
)


def find_date(text: str) -> Optional[str]:
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group()
    return None


def find_all_amounts(text: str) -> List[float]:
    """Return all parseable amounts from a string, largest to smallest."""
    raw = AMOUNT_PATTERN.findall(text)
    results = []
    for r in raw:
        try:
            results.append(float(r.replace(",", "")))
        except ValueError:
            pass
    return results


def find_amount(text: str) -> Optional[float]:
    amounts = find_all_amounts(text)
    return max(amounts) if amounts else None


def synonym_present(text_lower: str, synonyms: List[str]) -> bool:
    return any(s in text_lower for s in synonyms)


def synonym_score(text_lower: str, synonyms: List[str]) -> int:
    return sum(1 for s in synonyms if s in text_lower)


# Masked account numbers as some banks print them, e.g. 1234XXXXXXX5678.
MASKED_ACCOUNT = re.compile(r"\b(?=[\dXx*]{9,18}\b)\d{3,}[Xx*]{3,}\d{3,}\b")
ACCOUNT_NUMBER_LABEL = re.compile(r"^\s*(?:account|a/c|acct|acc)\.?\s*(?:number|no)\.?\s*[:\-]?\s*$", re.I)
LONE_AMOUNT = re.compile(r"^\s*(-?[\d,]+\.\d{2})\s*(cr|dr)?\.?\s*$", re.I)


def _next_value_line(lines, index):
    """First non-empty line after a label, for PDFs that print the value below it."""
    for following in lines[index + 1:index + 3]:
        if following.strip():
            return following.strip()
    return None


def _labelled_balance(lines, label_pattern):
    for index, line in enumerate(lines):
        if not re.search(label_pattern, line, re.I):
            continue
        amounts = find_all_amounts(line)
        if amounts:
            return clean_amount(amounts[-1])
        match = LONE_AMOUNT.match(_next_value_line(lines, index) or "")
        if match:
            value = float(match.group(1).replace(",", ""))
            return -value if (match.group(2) or "").lower() == "dr" else value
    return None


# ---------------------------------------------------------------------------
# 3. TEXT EXTRACTOR
# ---------------------------------------------------------------------------

class TextExtractor:
    def __init__(self, ocr_engine=None, poppler_path=None, tesseract_cmd=None):
        self.ocr_engine = ocr_engine
        self.poppler_path = poppler_path
        self.tesseract_cmd = tesseract_cmd
        self.last_metadata = {"method": "none", "text_length": 0, "ocr_used": False}

    def extract(self, file_path: str, password: str = None) -> str:
        if file_path.lower().endswith((".jpg", ".jpeg", ".png")):
            from PIL import Image
            import pytesseract
            with Image.open(file_path) as image:
                text = pytesseract.image_to_string(image)
                data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
            confidences = []
            for value in data.get("conf", []):
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    continue
                if number >= 0:
                    confidences.append(number)
            self.last_metadata = self._safe_source_metadata(text, "ocr_image", True, file_path)
            self.last_metadata["ocr_confidence"] = sum(confidences) / len(confidences) / 100 if confidences else 0.0
            return re.sub(r"\n+", "\n", re.sub(r" +", " ", text)).strip()

        text = ""
        ocr_used = False

        try:
            text = extract_txt_pdfplumber(file_path)
            if not text:
                text = extract_txt_pymupdf(file_path)
                print("PDFPLUMBER TEXT LENGTH:", len(text))
                print("PYMUPDF TEXT LENGTH:", len(text))
        except Exception:
            pass

        if len(text.strip()) < 50:
            try:
                text = extract_txt_pymupdf(file_path)
            except Exception:
                pass

        if len(text.strip()) < 50 and self.ocr_engine:
            try:
                confidence = None
                if hasattr(self.ocr_engine, "extract_text_with_metadata"):
                    try:
                        text, confidence = self.ocr_engine.extract_text_with_metadata(file_path, password=password)
                    except TypeError:
                        text, confidence = self.ocr_engine.extract_text_with_metadata(file_path)
                elif hasattr(self.ocr_engine, "ocr_pdf"):
                    pages, confidence = self.ocr_engine.ocr_pdf(file_path)
                    text = "\n".join(pages)
                elif hasattr(self.ocr_engine, "extract_text_from_pdf"):
                    try:
                        text = self.ocr_engine.extract_text_from_pdf(file_path, password=password)
                    except TypeError:
                        text = self.ocr_engine.extract_text_from_pdf(file_path)
                else:
                    text = self.ocr_engine.extract_text(file_path)
                if isinstance(text, tuple):
                    text = text[0]
                ocr_used = True
            except Exception:
                pass

        # OCR output skips normalize() stripping — just clean whitespace
        if ocr_used:
            self.last_metadata = self._safe_source_metadata(text, "ocr", True, file_path)
            self.last_metadata["ocr_confidence"] = float(confidence) if "confidence" in locals() and confidence is not None else 0.0
            text = re.sub(r" +", " ", text)
            text = re.sub(r"\n+", "\n", text)
            return text.strip()

        normalized = self.normalize(text)
        self.last_metadata = self._safe_source_metadata(text, "native_text" if normalized else "none", False, file_path)
        return normalized

    @staticmethod
    def _safe_source_metadata(text: str, method: str, ocr_used: bool, file_path: str | None = None) -> dict:
        """Record only non-reversible account tokens and explicit source metadata."""
        account_token = None
        account_reference_salt = os.getenv("PRISM_ACCOUNT_REFERENCE_SALT")
        references = re.findall(r"^\s*Account reference:\s*([A-Za-z0-9-]+)\s*$", text, re.I | re.M)
        if len(set(references)) == 1 and account_reference_salt:
            account_token = hmac.new(account_reference_salt.encode(), references[0].encode(), hashlib.sha256).hexdigest()
        numeric_references = set()
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if synonym_present(line.lower(), BANK_SYNONYMS["account_number"]):
                numbers = re.findall(r"\b\d{9,18}\b", line) + [m.upper() for m in MASKED_ACCOUNT.findall(line)]
                if not numbers and ACCOUNT_NUMBER_LABEL.match(line):
                    # Many PDFs put the value on the line after "Account Number :".
                    value = _next_value_line(lines, index)
                    if value and (re.fullmatch(r"\d{9,18}", value) or MASKED_ACCOUNT.fullmatch(value)):
                        numbers = [value.upper()]
                numeric_references.update(numbers)
        if len(numeric_references) == 1 and account_reference_salt:
            account_token = hmac.new(account_reference_salt.encode(), next(iter(numeric_references)).encode(), hashlib.sha256).hexdigest()
        if len(numeric_references) > 1 or len(set(references)) > 1:
            account_token = None
        currencies = set()
        if re.search(r"\bINR\b|\bRs\.?\s?|₹", text, re.I): currencies.add("INR")
        # Native Indian payment rails are an explicit currency-context signal
        # when statement exports omit a printed currency symbol/code.
        if re.search(r"\b(?:UPI|NEFT|IMPS|RTGS|IFSC)\b", text, re.I): currencies.add("INR")
        for code in ("USD", "EUR", "GBP"):
            if re.search(rf"\b{code}\b", text, re.I): currencies.add(code)
        page_count = max(1, text.count("\f") + 1)
        if file_path and file_path.lower().endswith(".pdf"):
            try:
                import fitz
                with fitz.open(file_path) as document:
                    page_count = len(document)
            except Exception:
                pass
        page_texts = text.split("\f")
        pages_with_text = sum(bool(page.strip()) for page in page_texts)
        statement_period = None
        for line in text.splitlines():
            if not re.search(r"statement.*?period|period\s*(?:from|:)|from\s+.*\bto\b", line, re.I):
                continue
            matches = []
            for pattern in DATE_PATTERNS:
                matches.extend((m.start(), m.end(), m.group(0)) for m in pattern.finditer(line))
            # Two-digit patterns also match prefixes of four-digit dates.
            selected = []
            for start_at, end_at, value in sorted(matches, key=lambda item:(item[0], -(item[1]-item[0]))):
                if not any(start_at < right and end_at > left for left,right,_ in selected):
                    selected.append((start_at,end_at,value))
            matches = [value for _,_,value in selected]
            if len(matches) >= 2:
                start = pd.to_datetime(matches[0], errors="coerce", format="%Y-%m-%d" if re.match(r"^\d{4}-\d{2}-\d{2}$", matches[0]) else None, dayfirst=True)
                end = pd.to_datetime(matches[1], errors="coerce", format="%Y-%m-%d" if re.match(r"^\d{4}-\d{2}-\d{2}$", matches[1]) else None, dayfirst=True)
                if pd.notna(start) and pd.notna(end) and start <= end:
                    statement_period = {"start": start.date().isoformat(), "end": end.date().isoformat()}
                    break
        opening_balance = _labelled_balance(lines, r"\b(?:opening\s+balance|open\s+bal|op\s+bal|brought\s+forward|balance\s+b/f)\b")
        statement_closing_balance = _labelled_balance(lines, r"\b(?:closing\s+balance|close\s+bal|cl\s+bal|carried\s+forward|balance\s+c/f)\b")
        declared_pages = []
        for page_no, total in re.findall(r"\b(?:page|pg)\s*(\d+)\s*(?:of|/)\s*(\d+)\b", text, re.I):
            declared_pages.append((int(page_no), int(total)))
        pages_complete = None
        if declared_pages:
            totals = {total for _, total in declared_pages}
            pages_complete = (len(totals) == 1 and len(page_texts) == next(iter(totals))
                and {page for page, _ in declared_pages} == set(range(1, next(iter(totals)) + 1)))
        bank_label = re.search(r'^\s*(State Bank of India|HDFC Bank|ICICI Bank|Axis Bank|Kotak Mahindra Bank|Bank of Maharashtra)\b', text, re.I | re.M)
        result = {"detected_bank":bank_label.group(1) if bank_label else None,
                  "method": method, "text_length": len(text.strip()), "ocr_used": ocr_used,
                  "page_count": page_count, "currency": next(iter(currencies)) if len(currencies) == 1 else None,
                  "currency_ambiguous": len(currencies) > 1,
                  "account_reference_token": account_token,
                  "pages_with_text": pages_with_text, "statement_period": statement_period,
                  "opening_balance": float(opening_balance) if opening_balance is not None else None,
                  "statement_closing_balance": float(statement_closing_balance) if statement_closing_balance is not None else None,
                  "declared_page_sequence_complete": pages_complete,
                  "declared_page_count": next(iter({total for _, total in declared_pages})) if declared_pages and len({total for _, total in declared_pages}) == 1 else None}
        return result

    def normalize(self, text: str) -> str:
        if not text:
            return ""
        # Preserve ₹ % ° and Indian financial characters; only strip true garbage
        text = re.sub(r"[^\x00-\x7F₹%°]", " ", text)
        # Normalize currency markers to empty (amounts handled separately)
        text = re.sub(r"\b(?:Rs\.?|INR)[ \t]*|₹[ \t]*", "", text, flags=re.IGNORECASE)
        # Normalize spaces and newlines
        text = re.sub(r" +", " ", text)
        text = re.sub(r"\n+", "\n", text)
        # Repair common OCR splits: "clos ing" → "closing"
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
        return text.strip()


# ---------------------------------------------------------------------------
# 4. EXTRACTION RESULT DATACLASS
# ---------------------------------------------------------------------------

@dataclass
class ExtractionResult:
    doc_type: str
    data: Any                          # pd.DataFrame or dict
    confidence: float                  # 0.0 – 1.0
    entities_found: List[str] = field(default_factory=list)
    missing_entities: List[str] = field(default_factory=list)
    quality_score: float = 0.0
    diagnostics: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 5. BASE EXTRACTOR
# ---------------------------------------------------------------------------

class BaseExtractor:
    doc_type: str = "UNKNOWN"
    required_entities: List[str] = []
    optional_entities: List[str] = []

    def extract(self, text: str) -> ExtractionResult:
        raise NotImplementedError

    def _score_result(self, found: List[str], missing: List[str]) -> Tuple[float, float]:
        """
        Returns (confidence, quality_score).
        Confidence = weighted hit rate on required entities.
        Quality   = overall entity coverage including optional.
        """
        req = self.required_entities
        opt = self.optional_entities

        req_found = [e for e in found if e in req]
        req_score = len(req_found) / max(len(req), 1)

        opt_found = [e for e in found if e in opt]
        opt_score = len(opt_found) / max(len(opt), 1)

        confidence = req_score * 0.8 + opt_score * 0.2
        quality = (len(req_found) + len(opt_found)) / max(len(req) + len(opt), 1)
        return round(confidence, 3), round(quality, 3)


# ---------------------------------------------------------------------------
# 6. BANK EXTRACTOR
# ---------------------------------------------------------------------------

class BankExtractor(BaseExtractor):
    doc_type = "BANK"
    required_entities = ["transactions", "closing_balance"]
    optional_entities = ["opening_balance", "account_number", "ifsc"]

    def extract(self, text: str) -> ExtractionResult:
        lines = text.split("\n")
        found, missing, diagnostics = [], [], []
        text_lower = text.lower()

        header = next((i for i, line in enumerate(lines) if re.match(
            r"^Date\s+Narration\s+Debit\s+Credit\s+Balance\b", line, re.I)), None)
        if header is not None:
            # Preserve explicit column roles and '-' placeholders; narration is
            # never used to guess the direction or value of a transaction.
            rows = []
            continuation = re.sub(r"^Date\s+Narration\s+Debit\s+Credit\s+Balance\s*", "", lines[header], flags=re.I)
            amount = r"(?:\d[\d,]*\.\d{2}|-)"
            row_pattern = re.compile(rf"^(\d{{2}}/\d{{2}}/\d{{4}})\s+(.+?)\s+({amount})\s+({amount})\s+({amount})$")
            for line_no, line in enumerate(lines[header + 1:], start=header + 2):
                match = row_pattern.fullmatch(line.strip())
                if match:
                    date, narration, debit, credit, balance = match.groups()
                    if balance == '-' or (debit == '-') == (credit == '-'):
                        raise ValueError("Ambiguous debit/credit table row")
                    rows.append({"date": date, "narration": (continuation + ' ' + narration).strip(),
                        "debit": None if debit == '-' else float(debit.replace(',', '')),
                        "credit": None if credit == '-' else float(credit.replace(',', '')),
                        "closing_balance": float(balance.replace(',', '')),
                        "source_page": 1 + sum(s.count('\f') for s in lines[:line_no-1]),
                        "source_line": line_no})
                    continuation = ""
                elif re.match(r"^\d{2}/\d{2}/\d{4}\b", line):
                    raise ValueError("Malformed explicit transaction row")
                else:
                    continuation = (continuation + ' ' + line.strip()).strip()
            declared = re.search(r"Transaction count:\s*(\d+)", text, re.I)
            if declared and int(declared[1]) != len(rows):
                raise ValueError("Declared transaction count does not match extracted rows")
            if rows:
                required = ["transactions", "closing_balance", "opening_balance", "account_reference"]
                found = ["transactions", "closing_balance"]
                if re.search(r"Opening balance:\s*[\d,]+\.\d{2}", text, re.I): found.append("opening_balance")
                if re.search(r"Account reference:\s*\S+", text, re.I): found.append("account_reference")
                coverage = len(found) / len(required)
                return ExtractionResult(doc_type="BANK", data=self._build_df(rows), confidence=coverage,
                    quality_score=coverage, entities_found=found,
                    missing_entities=[k for k in required if k not in found],
                    diagnostics=["Explicit debit/credit/balance table; required field coverage measured"])

        # --- Early exit: if strong utility signals are present, yield low confidence ---
        utility_signal_count = synonym_score(text_lower, UTILITY_DISCRIMINATIVE)
        if utility_signal_count >= 2:
            diagnostics.append(
                f"Suppressed BANK confidence: {utility_signal_count} utility-specific "
                f"signals detected in document."
            )
            return ExtractionResult(
                doc_type=self.doc_type,
                data=pd.DataFrame(columns=["date", "amount", "type", "narration", "closing_balance"]),
                confidence=0.05,
                entities_found=[],
                missing_entities=self.required_entities + self.optional_entities,
                quality_score=0.0,
                diagnostics=diagnostics,
            )

        # --- Detect column order from header line ---
        cr_col_pos, dr_col_pos = None, None
        for line in lines[:40]:
            lower = line.lower()
            has_cr = synonym_present(lower, ["credit", "cr ", "deposit"])
            has_dr = synonym_present(lower, ["debit", "dr ", "withdrawal"])
            if has_cr and has_dr:
                cr_col_pos = min(
                    (lower.index(s) for s in ["credit", "cr ", "deposit"] if s in lower),
                    default=None
                )
                dr_col_pos = min(
                    (lower.index(s) for s in ["debit", "dr ", "withdrawal"] if s in lower),
                    default=None
                )
                break

        # --- Parse transactions ---
        rows = []
        source_page = 1
        for source_line, line in enumerate(lines, start=1):
            if "\f" in line:
                source_page += line.count("\f")
                line = line.replace("\f", " ")
            date = find_date(line)
            if not date:
                continue

            amounts = find_all_amounts(line)
            if not amounts:
                continue

            line_upper = line.upper()
            line_lower = line.lower()

            # Determine CR / DR using column position, then inline markers, then position
            debit, credit = None, None

            if cr_col_pos is not None and dr_col_pos is not None:
                split = max(cr_col_pos, dr_col_pos)
                left_amt = find_all_amounts(line[:split])
                right_amt = find_all_amounts(line[split:])
                if dr_col_pos < cr_col_pos:
                    debit = left_amt[0] if left_amt else None
                    credit = right_amt[0] if right_amt else None
                else:
                    credit = left_amt[0] if left_amt else None
                    debit = right_amt[0] if right_amt else None
            elif "CR" in line_upper or synonym_present(line_lower, BANK_SYNONYMS["credit"]):
                credit = amounts[0] if amounts else None
            elif "DR" in line_upper or synonym_present(line_lower, BANK_SYNONYMS["debit"]):
                debit = amounts[0] if amounts else None
            else:
                # Fallback: if 2+ amounts, first=debit, last=balance; if 1, treat as balance only
                if len(amounts) >= 2:
                    debit = amounts[0]

            balance = amounts[-1]  # last amount on a transaction line is almost always balance
            narration = line.replace(date, "").strip()
            narration = re.sub(r"\b[\d,]+(?:\.\d{1,2})?\b", "", narration).strip()

            rows.append({
                "date": date,
                "narration": narration,
                "debit": debit,
                "credit": credit,
                "closing_balance": balance,
                "source_page": source_page,
                "source_line": source_line,
            })

        if rows:
            found.append("transactions")
            found.append("closing_balance")
        else:
            missing.append("transactions")
            diagnostics.append("No date-anchored transaction rows detected.")

        if not rows:
            diagnostics.append(
                "Unable to locate transaction lines. "
                "Possible causes: scanned image, non-standard layout, or wrong document type."
            )

        # --- Account number ---
        for line in lines:
            if synonym_present(line.lower(), BANK_SYNONYMS["account_number"]):
                nums = re.findall(r"\b\d{9,18}\b", line)
                if nums:
                    found.append("account_number")
                    break
        if "account_number" not in found:
            missing.append("account_number")

        # --- Build DataFrame ---
        df = self._build_df(rows)
        confidence, quality = self._score_result(found, missing)

        # Boost confidence ONLY when strong bank-discriminative signals are present.
        # Avoids boosting on utility/salary docs that also have dates + amounts.
        bank_signal_count = synonym_score(text_lower, BANK_DISCRIMINATIVE)
        if len(rows) >= 5 and bank_signal_count >= 2:
            confidence = min(confidence + 0.15, 1.0)
        elif len(rows) >= 5:
            # Rows alone aren't enough — modest boost only
            confidence = min(confidence + 0.05, 1.0)

        return ExtractionResult(
            doc_type=self.doc_type,
            data=df,
            confidence=confidence,
            entities_found=found,
            missing_entities=missing,
            quality_score=quality,
            diagnostics=diagnostics,
        )

    def _build_df(self, rows: List[dict]) -> pd.DataFrame:
        if not rows:
            return pd.DataFrame(columns=["date", "amount", "type", "narration", "closing_balance"])

        df = pd.DataFrame(rows)

        # Ensure all columns exist safely
        for col in ["date", "narration", "debit", "credit", "closing_balance"]:
            if col not in df.columns:
                df[col] = None

        df["debit"] = df["debit"].apply(clean_amount)
        df["credit"] = df["credit"].apply(clean_amount)
        df["closing_balance"] = df["closing_balance"].apply(clean_amount)

        df["amount"] = df.apply(
            lambda r: r["credit"] if pd.notna(r.get("credit")) and r.get("credit", 0) > 0
            else (r["debit"] if pd.notna(r.get("debit")) else None),
            axis=1
        )

        def detect_type(row):
            if pd.notna(row.get("credit")) and row.get("credit", 0) > 0:
                return "CR"
            if pd.notna(row.get("debit")) and row.get("debit", 0) > 0:
                return "DR"
            return None

        df["type"] = df.apply(detect_type, axis=1)

        final = df[["date", "amount", "type", "narration", "closing_balance", "source_page", "source_line"]].copy()
        final = final.dropna(subset=["date"]).reset_index(drop=True)
        return final


# ---------------------------------------------------------------------------
# 7. SALARY EXTRACTOR
# ---------------------------------------------------------------------------

class SalaryExtractor(BaseExtractor):
    doc_type = "SALARY"
    required_entities = ["net_salary"]
    optional_entities = ["gross_salary", "basic_pay", "hra", "pf", "tax", "deductions", "pay_period"]

    def extract(self, text: str) -> ExtractionResult:
        lines = text.split("\n")
        found, missing, diagnostics = [], [], []
        entities: Dict[str, Any] = {}

        for line in lines:
            lower = line.lower()

            if "gross_salary" not in entities and synonym_present(lower, SALARY_SYNONYMS["gross_salary"]):
                amt = find_amount(line)
                if amt:
                    entities["gross_salary"] = amt
                    found.append("gross_salary")

            if "net_salary" not in entities and synonym_present(lower, SALARY_SYNONYMS["net_salary"]):
                amt = find_amount(line)
                if amt:
                    entities["net_salary"] = amt
                    found.append("net_salary")

            if "basic_pay" not in entities and synonym_present(lower, SALARY_SYNONYMS["basic_pay"]):
                amt = find_amount(line)
                if amt:
                    entities["basic_pay"] = amt
                    found.append("basic_pay")

            if "hra" not in entities and synonym_present(lower, SALARY_SYNONYMS["hra"]):
                amt = find_amount(line)
                if amt:
                    entities["hra"] = amt
                    found.append("hra")

            if synonym_present(lower, SALARY_SYNONYMS["pf"]):
                entities["pf_contribution_flag"] = True
                if "pf" not in found:
                    found.append("pf")

            if synonym_present(lower, SALARY_SYNONYMS["tax"]):
                entities["tax_deduction_flag"] = True

            # Pay period detection
            if "pay_period" not in entities:
                date = find_date(line)
                if date and synonym_present(lower, ["period", "month", "for the month", "pay date", "salary for"]):
                    entities["pay_period"] = date
                    found.append("pay_period")

        if "pf_contribution_flag" not in entities:
            entities["pf_contribution_flag"] = False

        # net_salary fallback: if gross found but not net, try computing
        if "net_salary" not in entities and "gross_salary" in entities:
            diagnostics.append("net_salary not explicitly found; gross_salary detected.")
            missing.append("net_salary")
        elif "net_salary" not in entities:
            missing.append("net_salary")
            diagnostics.append(
                "Unable to locate salary amount. "
                "Document may not be a salary slip, or keywords differ from known synonyms."
            )

        entities.update({
            "gross_salary": entities.get("gross_salary"),
            "net_salary": entities.get("net_salary"),
        })

        confidence, quality = self._score_result(found, missing)

        # Confidence boost: salary docs often have both earnings and deductions tables
        if synonym_score(text.lower(), SALARY_SYNONYMS["gross_salary"]) >= 2:
            confidence = min(confidence + 0.1, 1.0)

        return ExtractionResult(
            doc_type=self.doc_type,
            data=pd.DataFrame([entities]) if entities else pd.DataFrame(),
            confidence=confidence,
            entities_found=found,
            missing_entities=missing,
            quality_score=quality,
            diagnostics=diagnostics,
        )


# ---------------------------------------------------------------------------
# 8. UTILITY EXTRACTOR
# ---------------------------------------------------------------------------

class UtilityExtractor(BaseExtractor):
    doc_type = "UTILITY"
    required_entities = ["bill_amount", "payment_discipline_flag"]
    optional_entities = ["due_date", "units_consumed", "consumer_number", "billing_period"]

    def extract(self, text: str) -> ExtractionResult:
        lines = text.split("\n")
        found, missing, diagnostics = [], [], []
        entities: Dict[str, Any] = {}
        text_lower = text.lower()

        for line in lines:
            lower = line.lower()

            if "bill_amount" not in entities and synonym_present(lower, UTILITY_SYNONYMS["bill_amount"]):
                amt = find_amount(line)
                if amt:
                    entities["bill_amount"] = amt
                    found.append("bill_amount")

            if "due_date" not in entities and synonym_present(lower, UTILITY_SYNONYMS["due_date"]):
                date = find_date(line)
                if date:
                    entities["due_date"] = date
                    found.append("due_date")

            if "units_consumed" not in entities and synonym_present(lower, UTILITY_SYNONYMS["units_consumed"]):
                amt = find_amount(line)
                if amt:
                    entities["units_consumed"] = amt
                    found.append("units_consumed")

            if "consumer_number" not in entities and synonym_present(lower, UTILITY_SYNONYMS["consumer_number"]):
                nums = re.findall(r"\b\d{6,15}\b", line)
                if nums:
                    entities["consumer_number"] = nums[0]
                    found.append("consumer_number")

        # Payment discipline: look for paid/receipt markers
        entities["payment_discipline_flag"] = synonym_present(
            text_lower, UTILITY_SYNONYMS["payment_status"]
        )
        found.append("payment_discipline_flag")

        if "bill_amount" not in entities:
            missing.append("bill_amount")
            diagnostics.append(
                "Bill amount not detected. "
                "Possible causes: amount on image layer, non-standard label, or wrong document type."
            )
        if "due_date" not in entities:
            missing.append("due_date")

        confidence, quality = self._score_result(found, missing)

        # Boost confidence when utility-discriminative keywords are present.
        # This is the primary fix for utility bills being misclassified as BANK.
        utility_signal_count = synonym_score(text_lower, UTILITY_DISCRIMINATIVE)
        if utility_signal_count >= 3:
            confidence = min(confidence + 0.40, 1.0)
        elif utility_signal_count >= 1:
            confidence = min(confidence + 0.20, 1.0)

        if utility_signal_count > 0:
            diagnostics.append(
                f"Utility classification boosted: {utility_signal_count} utility-specific signals found."
            )

        return ExtractionResult(
            doc_type=self.doc_type,
            data=pd.DataFrame([entities]) if entities else pd.DataFrame(),
            confidence=confidence,
            entities_found=found,
            missing_entities=missing,
            quality_score=quality,
            diagnostics=diagnostics,
        )


# ---------------------------------------------------------------------------
# 9. CONFIDENCE EVALUATOR — runs all extractors, picks best
# ---------------------------------------------------------------------------

class ConfidenceEvaluator:
    CONFIDENCE_THRESHOLD = 0.25

    def __init__(self):
        self.extractors = [
            BankExtractor(),
            SalaryExtractor(),
            UtilityExtractor(),
        ]

    def evaluate(self, text: str) -> ExtractionResult:
        results: List[ExtractionResult] = []

        for extractor in self.extractors:
            try:
                result = extractor.extract(text)
                results.append(result)
            except Exception as e:
                results.append(ExtractionResult(
                    doc_type=extractor.doc_type,
                    data=None,
                    confidence=0.0,
                    diagnostics=[f"Extractor error: {str(e)}"],
                ))

        best = max(results, key=lambda r: r.confidence)

        if best.confidence < self.CONFIDENCE_THRESHOLD:
            all_diags = [d for r in results for d in r.diagnostics]
            raise ValueError(
                f"Document does not appear to contain recoverable financial information. "
                f"Best confidence: {best.confidence:.0%}. "
                f"Diagnostics: {'; '.join(all_diags) or 'No specific diagnostics available.'}"
            )

        return best


# ---------------------------------------------------------------------------
# 10. VALIDATION PIPELINE (progressive, descriptive errors)
# ---------------------------------------------------------------------------

class ValidationPipeline:
    def validate(self, result: ExtractionResult) -> None:
        # Level 1: doc type resolved
        if result.doc_type == "UNKNOWN":
            raise ValueError("Document classification failed: no extractor reached confidence threshold.")

        # Level 2: data exists
        if result.data is None:
            raise ValueError(f"[{result.doc_type}] Extraction produced no data structure.")

        # Level 3: not empty
        if isinstance(result.data, pd.DataFrame) and result.data.empty:
            missing = ", ".join(result.missing_entities) or "unknown entities"
            diag = "; ".join(result.diagnostics) or "No diagnostics available."
            raise ValueError(
                f"[{result.doc_type}] Required financial entities missing: {missing}. {diag}"
            )

        # Level 4: type-specific required columns
        if result.doc_type == "BANK":
            self._check_columns(
                result.data,
                ["date", "amount", "type", "narration", "closing_balance"],
                result.doc_type,
            )
        elif result.doc_type == "SALARY":
            if "net_salary" not in result.data.columns and "gross_salary" not in result.data.columns:
                raise ValueError(
                    "[SALARY] Missing critical entities: neither net_salary nor gross_salary detected."
                )
        elif result.doc_type == "UTILITY":
            if "payment_discipline_flag" not in result.data.columns:
                raise ValueError("[UTILITY] Could not determine utility payment discipline status.")

    def _check_columns(self, df: pd.DataFrame, cols: List[str], doc_type: str) -> None:
        for col in cols:
            if col not in df.columns:
                raise ValueError(f"[{doc_type}] Missing standardized entity column: '{col}'")


# ---------------------------------------------------------------------------
# 11. UNIVERSAL PARSER — public entry point
# ---------------------------------------------------------------------------

class UniversalParser:
    def __init__(self, ocr_engine=None, poppler_path=None, tesseract_cmd=None):
        self.extractor = TextExtractor(ocr_engine, poppler_path=poppler_path, tesseract_cmd=tesseract_cmd)
        self.evaluator = ConfidenceEvaluator()
        self.validator = ValidationPipeline()

    def process(self, file_path: str, password: str = None) -> Tuple[str, Any]:
        """
        Returns (doc_type, mapped_data) where mapped_data is a DataFrame
        compatible with the existing PRISM feature engineering layer.
        """
        # Stage A: Extract & normalize text
        text = self.extractor.extract(file_path, password=password)

        # Only reject if ALL extraction strategies (including OCR) produced nothing
        if not text.strip():
            raise ValueError(
                "Text extraction failed: no readable content recovered from document. "
                "The file may be corrupted, password-protected, or an unsupported format."
            )

        # Stage B–D: Run all extractors, evaluate confidence, pick best
        result = self.evaluator.evaluate(text)

        # Stage E: Validate
        self.validator.validate(result)

        self.last_metadata = {
            **self.extractor.last_metadata,
            "document_type": result.doc_type,
            "extraction_confidence": float(result.confidence),
            "quality_score": float(result.quality_score),
            "entities_found": list(result.entities_found),
            "missing_entities": list(result.missing_entities),
            "diagnostics": list(result.diagnostics),
        }

        return result.doc_type, result.data
