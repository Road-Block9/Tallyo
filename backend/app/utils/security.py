import re

from werkzeug.security import check_password_hash, generate_password_hash

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def normalize_email(email: str) -> str:
    """Normalize email address to lowercase stripped format."""
    if not isinstance(email, str):
        return ""
    return email.strip().lower()


def validate_email(email: str) -> tuple[bool, str | None]:
    """Validate email format and length."""
    normalized = normalize_email(email)
    if not normalized:
        return False, "Email address is required."
    if len(normalized) > 255:
        return False, "Email address cannot exceed 255 characters."
    if not EMAIL_REGEX.match(normalized):
        return False, "Invalid email address format."
    return True, None


def validate_password(password: str) -> tuple[bool, str | None]:
    """Validate password length and character safety."""
    if not isinstance(password, str) or not password:
        return False, "Password is required."
    if len(password) < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
    if len(password) > MAX_PASSWORD_LENGTH:
        return False, f"Password cannot exceed {MAX_PASSWORD_LENGTH} characters."
    return True, None


def hash_password(password: str) -> str:
    """Hash plaintext password using Werkzeug's secure hashing (scrypt / pbkdf2)."""
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored hash."""
    if not password or not password_hash:
        return False
    return check_password_hash(password_hash, password)
