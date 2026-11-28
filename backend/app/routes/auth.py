from flask import Blueprint, g, jsonify, request, session
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf.csrf import generate_csrf

from app.services.auth_service import AuthService

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.after_request
def add_security_headers(response):
    """Enforce no-cache and anti-storage headers on all authentication responses."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@auth_bp.route("/csrf", methods=["GET"])
def get_csrf_token():
    """Returns a valid CSRF token.

    Sets headers to prevent caching so clients always obtain a fresh token.
    """
    token = generate_csrf()
    response = jsonify({"csrf_token": token})
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response, 200


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new Member account."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    user_data, error_resp, status_code = AuthService.register_member(data)
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Account registered successfully. Please log in.",
                "user": user_data,
            }
        ),
        201,
    )


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate user and establish session."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    email = data.get("email")
    password = data.get("password")

    user, error_msg = AuthService.authenticate_user(email, password)
    if error_msg or not user:
        return jsonify({"error": "Unauthorized", "message": "Invalid email or password."}), 401

    # Session fixation defense: clear old session before establishing new login
    session.clear()
    g.pop("csrf_token", None)

    # Establish session
    login_user(user, remember=False)

    # Return safe user profile and fresh CSRF token
    fresh_csrf = generate_csrf()
    response = jsonify(
        {
            "message": "Login successful.",
            "user": {
                "id": user.id,
                "email": user.email,
                "role": user.role,
            },
            "csrf_token": fresh_csrf,
        }
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response, 200


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """Terminate the authenticated session."""
    logout_user()
    session.clear()
    g.pop("csrf_token", None)

    # Provide a fresh CSRF token for subsequent guest requests
    fresh_csrf = generate_csrf()
    response = jsonify(
        {
            "message": "Logged out successfully.",
            "csrf_token": fresh_csrf,
        }
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response, 200


@auth_bp.route("/me", methods=["GET"])
@login_required
def get_current_user():
    """Returns the currently authenticated user profile."""
    response = jsonify(
        {
            "user": {
                "id": current_user.id,
                "email": current_user.email,
                "role": current_user.role,
            }
        }
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response, 200
