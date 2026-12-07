import re

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
_PHONE_RE = re.compile(r"9[78]\d{8}")


def normalize_email(value: str) -> str | None:
    cleaned = value.strip().lower()
    if len(cleaned) <= 254 and _EMAIL_RE.match(cleaned):
        return cleaned
    return None


def normalize_phone(value: str) -> str | None:
    """नेपाली मोबाइल: 97/98 बाट सुरु हुने १० अङ्क; +977 स्वीकार्य।"""
    digits = re.sub(r"[\s\-]", "", value.strip())
    if digits.startswith("+977"):
        digits = digits[4:]
    elif digits.startswith("977") and len(digits) == 13:
        digits = digits[3:]
    return digits if _PHONE_RE.fullmatch(digits) else None


def mask_identifier(value: str) -> str:
    """Audit Log मा पूरा पहिचान नराख्न।"""
    value = value.strip()
    if "@" in value:
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    return f"{value[:2]}******{value[-2:]}" if len(value) > 4 else "***"
