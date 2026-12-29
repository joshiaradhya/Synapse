"""Canonical account email normalization shared by auth and Google linking."""

from pydantic import EmailStr, TypeAdapter, ValidationError

ASCII_EDGE_WHITESPACE = " \t\n\r\f\v"
_EMAIL_ADAPTER = TypeAdapter(EmailStr)


def normalize_email(email: str) -> str:
    """Trim ASCII edge whitespace, lowercase, then validate the address."""
    if not isinstance(email, str):
        raise ValueError("Invalid email address")
    normalized = email.strip(ASCII_EDGE_WHITESPACE).lower()
    if any(char.isspace() and char not in ASCII_EDGE_WHITESPACE for char in normalized):
        raise ValueError("Invalid email address")
    try:
        return str(_EMAIL_ADAPTER.validate_python(normalized)).lower()
    except ValidationError as exc:
        raise ValueError("Invalid email address") from exc
