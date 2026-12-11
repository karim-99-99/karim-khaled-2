"""Normalize Saudi (+966) and legacy Egypt (+20) phone numbers for lookup/storage."""

import re


def normalize_phone(value: str) -> str:
    """Return a local 05… (SA) or 01… (EG) digit string for matching."""
    if value is None:
        return ""
    digits = re.sub(r"\D", "", str(value).strip())
    # Saudi
    if digits.startswith("00966"):
        digits = digits[5:]
    elif digits.startswith("966") and len(digits) >= 12:
        digits = digits[3:]
    # Egypt (legacy accounts)
    elif digits.startswith("0020"):
        digits = digits[4:]
    elif digits.startswith("20") and len(digits) >= 12:
        digits = digits[2:]
    # Local SA mobile without leading 0: 5XXXXXXXX
    if digits.startswith("5") and len(digits) == 9:
        digits = "0" + digits
    # Local EG without leading 0
    if digits and not digits.startswith("0") and len(digits) in (10, 11):
        digits = "0" + digits
    return digits


def to_e164(value: str) -> str:
    """Canonical storage: +9665… for Saudi, +20… for Egypt legacy."""
    n = normalize_phone(value)
    if not n:
        return ""
    if n.startswith("05") and len(n) == 10:
        return "+966" + n[1:]
    if n.startswith("01") and len(n) >= 10:
        return "+20" + n[1:]
    if n.startswith("0") and len(n) >= 10:
        # Prefer Saudi for 05… already handled; other 0-prefixes keep Egypt-style
        return "+966" + n[1:] if n.startswith("05") else "+20" + n[1:]
    return n


def phones_match_query(phone: str):
    n = normalize_phone(phone)
    if not n:
        return []
    variants = {n, phone.strip(), to_e164(phone)}
    if n.startswith("05") and len(n) == 10:
        variants.update(
            {
                "966" + n[1:],
                "+966" + n[1:],
                "00966" + n[1:],
                n[1:],  # without leading 0
            }
        )
    if n.startswith("0"):
        variants.update(
            {
                "20" + n[1:],
                "+20" + n[1:],
                "0020" + n[1:],
                "966" + n[1:],
                "+966" + n[1:],
            }
        )
    return [v for v in variants if v]
