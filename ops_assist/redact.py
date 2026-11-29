"""PII redaction helpers used before any content leaves the ops service."""
import re

PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
CONFIDENTIAL_TOKEN = "\u27e6CONFIDENTIAL_SECTION\u27e7"


def redact(text: str) -> tuple[str, dict]:
    """Replace phone numbers and e-mails with stable placeholders.

    Returns the redacted text plus a placeholder -> original mapping that is
    kept only inside this process (never sent to any model vendor).
    """
    mapping: dict[str, str] = {}
    counter = {"phone": 0, "email": 0}

    def sub_email(m):
        counter["email"] += 1
        tok = "\u27e6EMAIL:%d\u27e7" % counter["email"]
        mapping[tok] = m.group(0)
        return tok

    def sub_phone(m):
        counter["phone"] += 1
        tok = "\u27e6PHONE:%d\u27e7" % counter["phone"]
        mapping[tok] = m.group(0)
        return tok

    out = EMAIL_RE.sub(sub_email, text)
    out = PHONE_RE.sub(sub_phone, out)
    return out, mapping


def restore(text: str, mapping: dict) -> str:
    for tok, original in mapping.items():
        text = text.replace(tok, original)
    return text

