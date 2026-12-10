"""Phone-number normalisation to E.164 so '+91 98xxxxxxx', '98xxxxxxx' and '091...' are one identity."""
import re


class InvalidPhoneNumber(ValueError):
    pass


def normalize_phone(raw: str, default_country_code: str = "+91") -> str:
    if not isinstance(raw, str):
        raise InvalidPhoneNumber("Phone number is required")
    value = re.sub(r"[\s\-().]", "", raw.strip())
    if value.startswith("00"):
        value = "+" + value[2:]
    if not value.startswith("+"):
        digits = value.lstrip("0")
        cc = default_country_code if default_country_code.startswith("+") else "+" + default_country_code
        value = cc + digits
    if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
        raise InvalidPhoneNumber("Enter a valid mobile number")
    return value


def mask_phone(phone: str | None) -> str | None:
    """Show only the last four digits, e.g. '+91******3210'."""
    if not phone:
        return phone
    head = phone[:3] if phone.startswith("+") else ""
    return head + "*" * max(0, len(phone) - len(head) - 4) + phone[-4:]
