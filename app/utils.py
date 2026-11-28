"""Text clean-up helpers. Plain functions, no FastAPI or database imports."""

import hashlib
import unicodedata
from datetime import UTC, datetime


def collapse_whitespace(value: str) -> str:
    """Strip the ends and collapse any run of whitespace to a single space."""
    return " ".join(value.split())


def normalise_identifier(value: str) -> str:
    """Canonical form for identifiers such as usernames: NFKC, collapsed, casefolded."""
    return collapse_whitespace(unicodedata.normalize("NFKC", value)).casefold()


def normalise_email(value: str) -> str:
    """Canonical form for email addresses: stripped and lowercased."""
    return value.strip().lower()


def as_utc(value: datetime) -> datetime:
    """SQLite returns datetimes without a timezone; treat those as UTC so comparisons work."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def hash_token(raw_token: str) -> str:
    """SHA-256 of a random token. Fine for high-entropy tokens (not for passwords)."""
    return hashlib.sha256(raw_token.encode()).hexdigest()
