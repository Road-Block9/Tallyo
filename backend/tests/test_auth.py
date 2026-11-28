import pytest
from app import create_app, db
from app.models.user import User
from app.utils.security import (
    hash_password,
    normalize_email,
    validate_email,
    validate_password,
    verify_password,
)


@pytest.fixture
def auth_app():
    """Application fixture configured specifically for authentication API testing."""
    app = create_app(
        "testing",
        config_override={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": True,
            "SECRET_KEY": "test-secret-key-for-auth",
        },
    )

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(auth_app):
    """Test client preserving session cookies."""
    return auth_app.test_client()


# ---------------------------------------------------------------------------
# Security Utility Unit Tests
# ---------------------------------------------------------------------------


def test_normalize_email():
    """Verify email normalization handles casing and whitespace."""
    assert normalize_email("  User@Example.COM ") == "user@example.com"
    assert normalize_email("Librarian@Tallyo.Dev") == "librarian@tallyo.dev"
    assert normalize_email(None) == ""


def test_validate_email():
    """Verify email format validation."""
    assert validate_email("valid.member@tallyo.dev")[0] is True
    assert validate_email("")[0] is False
    assert validate_email("noatsign.com")[0] is False
    assert validate_email("@domain.com")[0] is False


def test_validate_password():
    """Verify password length restrictions."""
    assert validate_password("ValidPass123!")[0] is True
    assert validate_password("short")[0] is False
    assert validate_password("")[0] is False


def test_password_hashing_and_verification():
    """Verify password hash generation and verification."""
    password = "SuperSecretPassword123"
    p_hash = hash_password(password)

    assert p_hash != password
    assert p_hash.startswith(("scrypt:", "pbkdf2:"))
    assert verify_password(password, p_hash) is True
    assert verify_password("WrongPassword", p_hash) is False


# ---------------------------------------------------------------------------
# CSRF Token Endpoint Tests
# ---------------------------------------------------------------------------


def test_csrf_token_endpoint(client):
    """Verify GET /api/auth/csrf returns valid token with no-store cache headers."""
    response = client.get("/api/auth/csrf")
    assert response.status_code == 200
    assert response.is_json
    data = response.get_json()
    assert "csrf_token" in data
    assert len(data["csrf_token"]) > 10
    assert "no-store" in response.headers.get("Cache-Control", "")


def test_state_changing_requests_reject_missing_csrf(client):
    """Verify state-changing POST requests are rejected without CSRF token."""
    response = client.post(
        "/api/auth/register",
        json={"email": "nocsrf@tallyo.dev", "password": "Password123!"},
    )
    assert response.status_code == 400
    assert response.is_json
    data = response.get_json()
    assert data["error"] == "Bad Request"
    assert "CSRF" in data["message"]


# ---------------------------------------------------------------------------
# Registration API Tests
# ---------------------------------------------------------------------------


def test_member_registration_success(client):
    """Verify successful member registration with valid CSRF token."""
    csrf_res = client.get("/api/auth/csrf")
    csrf_token = csrf_res.get_json()["csrf_token"]

    response = client.post(
        "/api/auth/register",
        json={
            "email": "NewMember@tallyo.dev",
            "password": "SecurePassword123!",
        },
        headers={"X-CSRFToken": csrf_token},
    )
    assert response.status_code == 201
    data = response.get_json()
    assert data["message"] == "Account registered successfully. Please log in."
    assert data["user"]["email"] == "newmember@tallyo.dev"
    assert data["user"]["role"] == "member"
    assert "password" not in data["user"]
    assert "password_hash" not in data["user"]

    # Verify user exists in database and password is encrypted
    user = User.query.filter_by(email="newmember@tallyo.dev").first()
    assert user is not None
    assert user.role == "member"
    assert verify_password("SecurePassword123!", user.password_hash) is True


def test_registration_rejects_privilege_escalation(client):
    """Verify attempts to register as librarian are rejected with 403."""
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    response = client.post(
        "/api/auth/register",
        json={
            "email": "hacker@tallyo.dev",
            "password": "Password123!",
            "role": "librarian",
        },
        headers={"X-CSRFToken": csrf_token},
    )
    assert response.status_code == 403
    data = response.get_json()
    assert data["error"] == "Forbidden"
    assert "member accounts only" in data["message"]


def test_registration_rejects_duplicate_email(client):
    """Verify duplicate email registration is rejected with 409 Conflict."""
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    payload = {"email": "duplicate@tallyo.dev", "password": "Password123!"}

    res1 = client.post(
        "/api/auth/register",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 201

    # Attempt second registration with same email (different casing)
    csrf_token2 = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res2 = client.post(
        "/api/auth/register",
        json={"email": "DUPLICATE@Tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token2},
    )
    assert res2.status_code == 409
    data = res2.get_json()
    assert data["error"] == "Conflict"


def test_registration_rejects_invalid_inputs(client):
    """Verify validation on empty email or weak password."""
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    # Short password
    res = client.post(
        "/api/auth/register",
        json={"email": "short@tallyo.dev", "password": "123"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "at least 8 characters" in res.get_json()["message"]


# ---------------------------------------------------------------------------
# Login, Session & Current User API Tests
# ---------------------------------------------------------------------------


def test_login_and_current_user_flow(client):
    """Verify login, session persistence, GET /api/auth/me, and logout."""
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    # 1. Register a user
    client.post(
        "/api/auth/register",
        json={"email": "session_user@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token},
    )

    # 2. Check /me before login -> 401 Unauthorized
    unauth_res = client.get("/api/auth/me")
    assert unauth_res.status_code == 401
    assert unauth_res.get_json()["error"] == "Unauthorized"

    # 3. Log in
    csrf_token_login = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_res = client.post(
        "/api/auth/login",
        json={"email": "SESSION_USER@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token_login},
    )
    assert login_res.status_code == 200
    login_data = login_res.get_json()
    assert login_data["message"] == "Login successful."
    assert login_data["user"]["email"] == "session_user@tallyo.dev"
    assert "csrf_token" in login_data

    # 4. Check /me with authenticated session -> 200
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    me_data = me_res.get_json()
    assert me_data["user"]["email"] == "session_user@tallyo.dev"
    assert me_data["user"]["role"] == "member"

    # 5. Log out using the fresh CSRF token issued upon login
    csrf_token_logout = login_data["csrf_token"]
    logout_res = client.post(
        "/api/auth/logout",
        headers={"X-CSRFToken": csrf_token_logout},
    )
    assert logout_res.status_code == 200
    assert "Logged out successfully." in logout_res.get_json()["message"]

    # 6. Check /me after logout -> 401 Unauthorized
    post_logout_res = client.get("/api/auth/me")
    assert post_logout_res.status_code == 401


def test_login_rejects_invalid_credentials_generically(client):
    """Verify login failure uses generic message without disclosing account existence."""
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    # Nonexistent user
    res1 = client.post(
        "/api/auth/login",
        json={"email": "nonexistent@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 401
    assert res1.get_json()["message"] == "Invalid email or password."

    # Register user, then try wrong password
    csrf_token2 = client.get("/api/auth/csrf").get_json()["csrf_token"]
    client.post(
        "/api/auth/register",
        json={"email": "realuser@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token2},
    )

    csrf_token3 = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res2 = client.post(
        "/api/auth/login",
        json={"email": "realuser@tallyo.dev", "password": "WrongPassword!"},
        headers={"X-CSRFToken": csrf_token3},
    )
    assert res2.status_code == 401
    assert res2.get_json()["message"] == "Invalid email or password."


# ---------------------------------------------------------------------------
# Batch 3.4 Security & Regression Tests
# ---------------------------------------------------------------------------


def test_auth_endpoints_enforce_no_cache_headers(client):
    """Verify that all auth responses include no-store and no-cache headers."""
    # 1. CSRF
    res_csrf = client.get("/api/auth/csrf")
    assert "no-store" in res_csrf.headers.get("Cache-Control", "")
    assert res_csrf.headers.get("Pragma") == "no-cache"

    csrf_token = res_csrf.get_json()["csrf_token"]

    # 2. Register
    res_reg = client.post(
        "/api/auth/register",
        json={"email": "nocache@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert "no-store" in res_reg.headers.get("Cache-Control", "")
    assert res_reg.headers.get("Pragma") == "no-cache"

    # 3. Login
    csrf_token2 = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res_login = client.post(
        "/api/auth/login",
        json={"email": "nocache@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token2},
    )
    assert "no-store" in res_login.headers.get("Cache-Control", "")
    assert res_login.headers.get("Pragma") == "no-cache"

    # 4. Current user /me
    res_me = client.get("/api/auth/me")
    assert "no-store" in res_me.headers.get("Cache-Control", "")
    assert res_me.headers.get("Pragma") == "no-cache"


def test_production_config_fails_without_secret_key(monkeypatch):
    """Verify that production mode strictly enforces SECRET_KEY and DATABASE_URL presence."""
    from app.config import ProductionConfig

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(AssertionError, match="SECRET_KEY environment variable must be set"):
        ProductionConfig.init_app(None)

