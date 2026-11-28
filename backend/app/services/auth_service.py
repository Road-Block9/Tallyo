from app import db
from app.models.user import User
from app.utils.security import (
    hash_password,
    normalize_email,
    validate_email,
    validate_password,
    verify_password,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

# Constant-time dummy hash used to equalize execution timing when verifying non-existent accounts
_DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-sidechannel-prevention")


class AuthService:
    """Authentication and user account management service."""

    @staticmethod
    def register_member(data: dict) -> tuple[dict | None, dict | None, int]:
        """Register a new Member account.

        Librarian roles and unexpected administrative fields are strictly rejected.
        """
        if not isinstance(data, dict):
            return None, {"error": "Bad Request", "message": "JSON payload required."}, 400

        # Disallow privilege escalation attempts
        if "role" in data:
            requested_role = str(data["role"]).strip().lower()
            if requested_role != "member":
                return (
                    None,
                    {
                        "error": "Forbidden",
                        "message": "Public registration is permitted for member accounts only.",
                    },
                    403,
                )

        raw_email = data.get("email")
        raw_password = data.get("password")

        # Input validation
        is_valid_email, email_err = validate_email(raw_email)
        if not is_valid_email:
            return None, {"error": "Bad Request", "message": email_err}, 400

        is_valid_pwd, pwd_err = validate_password(raw_password)
        if not is_valid_pwd:
            return None, {"error": "Bad Request", "message": pwd_err}, 400

        normalized_email = normalize_email(raw_email)

        # Check existing account
        existing_user = User.query.filter_by(email=normalized_email).first()
        if existing_user:
            return (
                None,
                {
                    "error": "Conflict",
                    "message": "An account with this email address already exists.",
                },
                409,
            )

        # Create Member user
        user = User(
            email=normalized_email,
            password_hash=hash_password(raw_password),
            role="member",
        )

        try:
            db.session.add(user)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Conflict",
                    "message": "An account with this email address already exists.",
                },
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Internal Server Error",
                    "message": f"Account creation failed: {exc}",
                },
                500,
            )

        user_data = {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }
        return user_data, None, 201

    @staticmethod
    def create_librarian(email: str, password: str) -> tuple[User | None, str | None]:
        """Provision a new Librarian account securely.

        Validates email format and password strength, verifies uniqueness,
        and assigns the 'librarian' role explicitly on the server.
        """
        is_valid_email, email_err = validate_email(email)
        if not is_valid_email:
            return None, email_err

        is_valid_pwd, pwd_err = validate_password(password)
        if not is_valid_pwd:
            return None, pwd_err

        normalized_email = normalize_email(email)

        existing_user = User.query.filter_by(email=normalized_email).first()
        if existing_user:
            return None, f"An account with email '{normalized_email}' already exists."

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            role="librarian",
        )

        try:
            db.session.add(user)
            db.session.commit()
            return user, None
        except IntegrityError:
            db.session.rollback()
            return None, f"An account with email '{normalized_email}' already exists."
        except SQLAlchemyError as exc:
            db.session.rollback()
            return None, f"Database transaction failed: {exc}"

    @staticmethod
    def authenticate_user(email: str, password: str) -> tuple[User | None, str | None]:
        """Authenticate user credentials.

        Returns generic error for invalid credentials without distinguishing non-existent accounts.
        """
        if not email or not password:
            return None, "Invalid email or password."

        normalized_email = normalize_email(email)
        user = User.query.filter_by(email=normalized_email).first()

        if not user:
            # Execute constant-time dummy verification to mitigate timing side-channel enumeration
            verify_password(password, _DUMMY_PASSWORD_HASH)
            return None, "Invalid email or password."

        if not verify_password(password, user.password_hash):
            return None, "Invalid email or password."

        return user, None
