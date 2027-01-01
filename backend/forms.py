"""Form definitions and validation. No AI here: every saved value passes through clean()."""
import json
import re
from datetime import date, datetime
from pathlib import Path

FORMS = json.loads((Path(__file__).parent / "forms.json").read_text(encoding="utf-8"))

PATTERNS = {
    "mobile": (r"[6-9]\d{9}", "must be a 10-digit Indian mobile number starting with 6, 7, 8 or 9"),
    "pincode": (r"[1-9]\d{5}", "must be a 6-digit PIN code"),
    "money": (r"\d{1,10}", "must be a whole number of rupees"),
    "count": (r"[1-9]\d?", "must be a number from 1 to 99"),
    "aadhaar": (r"[2-9]\d{11}", "must be 12 digits"),
    "account": (r"\d{9,18}", "must be 9 to 18 digits"),
    "pan": (r"[A-Z]{5}\d{4}[A-Z]", "must look like ABCDE1234F"),
    "ifsc": (r"[A-Z]{4}0[A-Z0-9]{6}", "must look like SBIN0001234"),
}


def clean(field: dict, raw: str) -> str:
    """Return the normalised value, or raise ValueError with a reason. Blank clears the field."""
    # int() understands Devanagari, Gujarati and other Indic digits
    value = "".join(str(int(c)) if c.isdecimal() else c for c in raw)
    value = " ".join(value.split())
    if not value:
        return ""
    kind = field["type"]

    if kind in PATTERNS:
        pattern, problem = PATTERNS[kind]
        value = re.sub(r"[\s,\-]", "", value).upper()
        if kind == "mobile" and len(value) > 10:
            value = re.sub(r"^(\+91|91|0)", "", value)
        if not re.fullmatch(pattern, value):
            raise ValueError(problem)
        return value

    if kind == "date":
        try:
            parsed = datetime.strptime(re.sub(r"[-.]", "/", value), "%d/%m/%Y").date()
        except ValueError:
            raise ValueError("must be a real date written as DD/MM/YYYY") from None
        if not date(1900, 1, 1) <= parsed <= date.today():
            raise ValueError("date of birth must be in the past, after 1900")
        return parsed.strftime("%d/%m/%Y")

    if kind == "choice":
        for option in field["options"]:
            if option.lower() == value.lower():
                return option
        raise ValueError("must be one of: " + ", ".join(field["options"]))

    if len(value) > 200:
        raise ValueError("is too long (200 characters at most)")
    if not value.isascii():
        raise ValueError("must be written in English letters")
    if kind == "name" and not re.fullmatch(r"[A-Za-z][A-Za-z .'\-]+", value):
        raise ValueError("must be a name containing only letters")
    return value


def missing(form: dict, values: dict) -> list[dict]:
    return [f for f in form["fields"] if f["required"] and not values.get(f["id"])]


def redact(text: str) -> str:
    """Hide Aadhaar-like numbers before anything is sent to the AI."""
    return re.sub(r"(?<!\d)\d(?:[\s\-]?\d){11}(?!\d)", "[12-digit number hidden]", text)
