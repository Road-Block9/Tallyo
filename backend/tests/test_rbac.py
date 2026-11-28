import pytest
from app import create_app, db
from app.models.user import User
from app.services.auth_service import AuthService
from app.utils.rbac import librarian_required, member_required, role_required
from app.utils.security import verify_password
from flask import Blueprint, jsonify

# ---------------------------------------------------------------------------
# Test-only Blueprint to verify RBAC decorators without polluting production
# ---------------------------------------------------------------------------

test_rbac_bp = Blueprint("test_rbac", __name__, url_prefix="/api/test-rbac")


@test_rbac_bp.route("/librarian-only", methods=["GET", "POST"])
@librarian_required
def librarian_only():
    return jsonify({"message": "Librarian access granted"}), 200


@test_rbac_bp.route("/member-only", methods=["GET"])
@member_required
def member_only():
    return jsonify({"message": "Member access granted"}), 200


@test_rbac_bp.route("/shared", methods=["GET"])
@role_required("librarian", "member")
def shared_route():
    return jsonify({"message": "Shared access granted"}), 200


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def rbac_app():
    """Application fixture with test-only RBAC routes registered."""
    app = create_app(
        "testing",
        config_override={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": True,
            "SECRET_KEY": "test-secret-key-for-rbac",
        },
    )

    # Register test-only blueprint for isolated RBAC verification
    app.register_blueprint(test_rbac_bp)

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(rbac_app):
    """Test client maintaining session cookies."""
    return rbac_app.test_client()


# ---------------------------------------------------------------------------
# RBAC Decorator Unit & Integration Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_requests_return_401(client):
    """Unauthenticated requests to any role-protected route must return HTTP 401."""
    # Librarian-only route
    res1 = client.get("/api/test-rbac/librarian-only")
    assert res1.status_code == 401
    assert res1.get_json()["error"] == "Unauthorized"
    assert res1.get_json()["message"] == "Authentication required."

    # Member-only route
    res2 = client.get("/api/test-rbac/member-only")
    assert res2.status_code == 401
    assert res2.get_json()["error"] == "Unauthorized"

    # Shared route
    res3 = client.get("/api/test-rbac/shared")
    assert res3.status_code == 401
    assert res3.get_json()["error"] == "Unauthorized"


def test_member_role_access_and_rejections(client, rbac_app):
    """Members can access member & shared routes, but are blocked (403) from librarian routes."""
    # 1. Register and log in as Member
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]
    client.post(
        "/api/auth/register",
        json={"email": "member1@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token},
    )

    login_csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_res = client.post(
        "/api/auth/login",
        json={"email": "member1@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": login_csrf},
    )
    assert login_res.status_code == 200

    # 2. Member accesses member-only route -> 200
    res_member = client.get("/api/test-rbac/member-only")
    assert res_member.status_code == 200
    assert res_member.get_json()["message"] == "Member access granted"

    # 3. Member accesses shared route -> 200
    res_shared = client.get("/api/test-rbac/shared")
    assert res_shared.status_code == 200
    assert res_shared.get_json()["message"] == "Shared access granted"

    # 4. Member attempts to access librarian-only route -> 403 Forbidden
    res_lib = client.get("/api/test-rbac/librarian-only")
    assert res_lib.status_code == 403
    assert res_lib.get_json()["error"] == "Forbidden"
    assert res_lib.get_json()["message"] == "Insufficient permissions."


def test_librarian_role_access_and_rejections(client, rbac_app):
    """Librarians can access librarian & shared routes, but are blocked (403) from member-only routes."""
    # 1. Provision and log in as Librarian
    with rbac_app.app_context():
        user, _ = AuthService.create_librarian(
            "librarian1@tallyo.dev", "Password123!"
        )
        assert user is not None
        assert user.role == "librarian"

    login_csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_res = client.post(
        "/api/auth/login",
        json={"email": "librarian1@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": login_csrf},
    )
    assert login_res.status_code == 200

    # 2. Librarian accesses librarian-only route -> 200
    res_lib = client.get("/api/test-rbac/librarian-only")
    assert res_lib.status_code == 200
    assert res_lib.get_json()["message"] == "Librarian access granted"

    # 3. Librarian accesses shared route -> 200
    res_shared = client.get("/api/test-rbac/shared")
    assert res_shared.status_code == 200
    assert res_shared.get_json()["message"] == "Shared access granted"

    # 4. Librarian attempts to access member-only route -> 403 Forbidden
    res_member = client.get("/api/test-rbac/member-only")
    assert res_member.status_code == 403
    assert res_member.get_json()["error"] == "Forbidden"
    assert res_member.get_json()["message"] == "Insufficient permissions."


def test_client_supplied_role_cannot_bypass_role_check(client, rbac_app):
    """Verify that client-supplied body fields or headers claiming 'librarian' are ignored."""
    # Register and log in as Member
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]
    client.post(
        "/api/auth/register",
        json={"email": "attacker@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": csrf_token},
    )

    login_csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    client.post(
        "/api/auth/login",
        json={"email": "attacker@tallyo.dev", "password": "Password123!"},
        headers={"X-CSRFToken": login_csrf},
    )

    # Post with spoofed body and custom spoofed headers
    action_csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    spoofed_res = client.post(
        "/api/test-rbac/librarian-only",
        json={"role": "librarian", "is_admin": True},
        headers={
            "X-CSRFToken": action_csrf,
            "X-User-Role": "librarian",
            "X-Role": "librarian",
        },
    )
    assert spoofed_res.status_code == 403
    assert spoofed_res.get_json()["error"] == "Forbidden"


# ---------------------------------------------------------------------------
# CLI Librarian Provisioning Tests
# ---------------------------------------------------------------------------


def test_cli_create_librarian_success(rbac_app):
    """Verify flask create-librarian provisions a librarian securely."""
    runner = rbac_app.test_cli_runner()
    result = runner.invoke(
        args=["create-librarian"],
        input="librarian_cli@tallyo.dev\nSuperSecret123!\nSuperSecret123!\n",
    )
    assert result.exit_code == 0
    assert "Success: Librarian account 'librarian_cli@tallyo.dev' created" in result.output

    # Verify user in database
    with rbac_app.app_context():
        user = User.query.filter_by(email="librarian_cli@tallyo.dev").first()
        assert user is not None
        assert user.role == "librarian"
        assert user.password_hash != "SuperSecret123!"
        assert verify_password("SuperSecret123!", user.password_hash) is True


def test_cli_create_librarian_password_mismatch(rbac_app):
    """Verify password mismatch aborts provisioning."""
    runner = rbac_app.test_cli_runner()
    result = runner.invoke(
        args=["create-librarian"],
        input="mismatch@tallyo.dev\nSuperSecret123!\nWrongConfirmation123!\n",
    )
    assert result.exit_code != 0
    assert "Error: Passwords do not match." in result.output

    with rbac_app.app_context():
        user = User.query.filter_by(email="mismatch@tallyo.dev").first()
        assert user is None


def test_cli_create_librarian_short_password(rbac_app):
    """Verify short passwords (< 8 characters) are rejected."""
    runner = rbac_app.test_cli_runner()
    result = runner.invoke(
        args=["create-librarian"],
        input="short@tallyo.dev\nshort\nshort\n",
    )
    assert result.exit_code != 0
    assert "Password must be at least 8 characters long." in result.output

    with rbac_app.app_context():
        user = User.query.filter_by(email="short@tallyo.dev").first()
        assert user is None


def test_cli_create_librarian_duplicate_email(rbac_app):
    """Verify duplicate email rejection during CLI provisioning."""
    runner = rbac_app.test_cli_runner()
    # 1. First creation succeeds
    res1 = runner.invoke(
        args=["create-librarian"],
        input="duplicate_cli@tallyo.dev\nSecret12345!\nSecret12345!\n",
    )
    assert res1.exit_code == 0

    # 2. Second creation fails
    res2 = runner.invoke(
        args=["create-librarian"],
        input="DUPLICATE_CLI@tallyo.dev\nSecret12345!\nSecret12345!\n",
    )
    assert res2.exit_code != 0
    assert "already exists" in res2.output


def test_provisioned_librarian_can_login_via_auth_api(client, rbac_app):
    """Verify a CLI-provisioned librarian can log in and access librarian routes."""
    runner = rbac_app.test_cli_runner()
    runner.invoke(
        args=["create-librarian"],
        input="operational_lib@tallyo.dev\nValidPassword123!\nValidPassword123!\n",
    )

    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_res = client.post(
        "/api/auth/login",
        json={"email": "operational_lib@tallyo.dev", "password": "ValidPassword123!"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert login_res.status_code == 200
    user_data = login_res.get_json()["user"]
    assert user_data["email"] == "operational_lib@tallyo.dev"
    assert user_data["role"] == "librarian"

    # Verify /me reflects librarian role
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["role"] == "librarian"

    # Verify can access librarian-only endpoint
    lib_route_res = client.get("/api/test-rbac/librarian-only")
    assert lib_route_res.status_code == 200
    assert lib_route_res.get_json()["message"] == "Librarian access granted"
