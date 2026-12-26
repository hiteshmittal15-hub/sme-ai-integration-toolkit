from __future__ import annotations
import csv
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

MAX_INPUT_BYTES = 5_000_000
MAX_ROWS = 20_000
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

class DataError(ValueError):
    """Invalid or unsupported source data."""

@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    date: str
    customer: str
    currency: str
    amount: str
    due_date: str = ""
    status: str = "open"

    def as_dict(self):
        return asdict(self)


def _read(path: Path) -> bytes:
    with path.open("rb") as f:
        data = f.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise DataError("Input exceeds the 5 MB limit.")
    return data


def _date(text: str, allow_empty=False) -> str:
    if not isinstance(text, str):
        raise DataError("Date must be a string.")
    text = text.strip()
    if allow_empty and not text:
        return ""
    try:
        if re.fullmatch(r"\d{8}", text):
            text = f"{text[:4]}-{text[4:6]}-{text[6:]}"
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise DataError("Date must be YYYY-MM-DD or YYYYMMDD.") from None


def _text(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise DataError(f"Missing or invalid {label}.")
    v = value.strip()
    if not v or len(v) > 240 or any(ord(c) < 32 for c in v):
        raise DataError(f"Missing or invalid {label}.")
    return v


def _amount(value: str) -> str:
    # Reject ambiguous separators, exponents, non-finite values or extreme precision.
    if not re.fullmatch(r"[+-]?\d{1,16}(\.\d{1,6})?", value.strip()):
        raise DataError("Amount must be a decimal number with up to 6 decimal places.")
    try:
        number = Decimal(value.strip())
    except InvalidOperation:
        raise DataError("Invalid amount.") from None
    if number < 0:
        raise DataError("Negative amounts are unsupported; reconcile credit notes separately.")
    return format(number, "f")


def validate(row: dict) -> Invoice:
    currency = _text(row.get("currency"), "currency").upper()
    if not CURRENCY_RE.fullmatch(currency):
        raise DataError("Currency must be a three-letter code.")
    status = _text(row.get("status") or "open", "status").lower()
    if status not in {"open", "paid", "void"}:
        raise DataError("Status must be open, paid or void.")
    due = _date(row.get("due_date") or "", True)
    invoice_date = _date(_text(row.get("date"), "date"))
    if due and due < invoice_date:
        raise DataError("Due date precedes invoice date.")
    return Invoice(
        _text(row.get("invoice_id"), "invoice ID"), invoice_date,
        _text(row.get("customer"), "customer"), currency,
        _amount(_text(row.get("amount"), "amount")), due, status,
    )


def _unique(rows):
    seen = set()
    result = []
    for r in rows:
        if len(result) >= MAX_ROWS:
            raise DataError("Input exceeds 20,000 rows.")
        if r.invoice_id in seen:
            raise DataError("Duplicate invoice ID; reconcile source data before importing.")
        seen.add(r.invoice_id)
        result.append(r)
    return result


def read_csv(path: Path) -> list[Invoice]:
    data = _read(path)
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
        required = {"invoice_id", "date", "customer", "currency", "amount"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise DataError("CSV is missing one or more required column names.")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise DataError("CSV contains duplicate header names.")
        def parsed():
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise DataError("CSV row length does not match header.")
                yield validate(row)
        return _unique(parsed())
    except (UnicodeDecodeError, csv.Error) as e:
        raise DataError("Invalid UTF-8 CSV.") from e


def read_tally_xml(path: Path, currency: str) -> list[Invoice]:
    """Read a documented, deliberately narrow Tally voucher export subset."""
    data = _read(path)
    # Require UTF-8 and reject DTD/entity declarations before XML parsing.
    try:
        xml_text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise DataError("XML must use UTF-8.") from e
    if "\x00" in xml_text or re.search(r"<!\s*(DOCTYPE|ENTITY)", xml_text, re.I):
        raise DataError("DTD/entity declarations and NUL characters are unsupported.")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise DataError("Invalid XML.") from e
    invoices = []
    for voucher in root.iter("VOUCHER"):
        typ = (voucher.findtext("VOUCHERTYPENAME") or "").strip().lower()
        if typ != "sales":
            continue
        if (voucher.findtext("ISCANCELLED") or "").strip().lower() == "yes":
            continue
        party = (voucher.findtext("PARTYLEDGERNAME") or "").strip()
        # Common export layouts use either LEDGERENTRIES.LIST or ALLLEDGERENTRIES.LIST.
        entries = [e for e in voucher if e.tag in {"LEDGERENTRIES.LIST", "ALLLEDGERENTRIES.LIST"}]
        matches = [e for e in entries if (e.findtext("LEDGERNAME") or "").strip() == party]
        if not party or len(matches) != 1:
            raise DataError("Each sales voucher needs exactly one matching party-ledger entry.")
        raw = (matches[0].findtext("AMOUNT") or "").strip()
        # Tally exports may show a signed receivable; use the absolute party balance.
        if raw.startswith("-"):
            raw = raw[1:]
        invoices.append(validate({
            "invoice_id": voucher.findtext("VOUCHERNUMBER"),
            "date": voucher.findtext("DATE"),
            "customer": party,
            "currency": currency,
            "amount": raw,
            "status": "open",
        }))
    return _unique(invoices)


def read_json(path: Path) -> list[Invoice]:
    try:
        value = json.loads(_read(path).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise DataError("Invalid UTF-8 JSON.") from e
    if not isinstance(value, list) or any(not isinstance(v, dict) for v in value):
        raise DataError("Expected a JSON array of invoice objects.")
    return _unique(validate(v) for v in value)


def anonymize(rows: list[Invoice], key: str) -> list[Invoice]:
    """Remove direct names/IDs using a keyed digest; not guaranteed anonymity."""
    import hmac
    if len(key) < 16:
        raise DataError("Pseudonymization key must be at least 16 characters.")
    def token(kind, value):
        return kind + "-" + hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()[:24]
    return [Invoice(token("inv", r.invoice_id), r.date, token("customer", r.customer),
                    r.currency, r.amount, r.due_date, r.status) for r in rows]


def report(rows: list[Invoice], as_of: str) -> dict:
    as_of = _date(as_of)
    totals = {}
    for r in rows:
        t = totals.setdefault(r.currency, {"invoiced": Decimal(0), "open": Decimal(0),
                                          "overdue": Decimal(0), "unknown_due": Decimal(0),
                                          "invoice_count": 0, "overdue_count": 0})
        if r.status == "void":
            continue
        t["invoice_count"] += 1
        amount = Decimal(r.amount)
        t["invoiced"] += amount
        if r.status == "open":
            t["open"] += amount
            if not r.due_date:
                t["unknown_due"] += amount
            elif r.due_date < as_of:
                t["overdue"] += amount
                t["overdue_count"] += 1
    return {"as_of": as_of, "currencies": {
        c: {k: format(v, "f") if isinstance(v, Decimal) else v for k, v in t.items()}
        for c, t in sorted(totals.items())
    }}


def draft_reminders(rows: list[Invoice], as_of: str, channel: str) -> list[dict]:
    as_of = _date(as_of)
    if channel not in {"email", "whatsapp"}:
        raise DataError("Unsupported draft channel.")
    drafts = []
    for r in rows:
        if r.status != "open" or not r.due_date or r.due_date >= as_of:
            continue
        subject = f"Payment follow-up: invoice {r.invoice_id}"
        message = (f"Hello {r.customer},\n\nOur records show invoice {r.invoice_id} "
                   f"({r.currency} {r.amount}) was due on {r.due_date}. "
                   "Could you please confirm the payment status? If already settled, "
                   "thank you; please share the payment reference.\n\nRegards")
        draft = {"invoice_id": r.invoice_id, "channel": channel, "body": message,
                 "requires_human_review": True}
        if channel == "email":
            draft["subject"] = subject
        drafts.append(draft)
    return drafts
