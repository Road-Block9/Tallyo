import os
from pathlib import Path
from urllib.parse import urlparse

import click
from flask import Flask, jsonify, request, send_from_directory
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import config_by_name

# Initialize Flask extensions
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_name=None, config_override=None):
    """Application factory for Tallyo backend."""
    if config_name is None:
        config_name = os.environ.get("FLASK_CONFIG", "development")

    # Locate frontend distribution directory for production static serving
    backend_dir = Path(__file__).resolve().parent.parent
    project_root = backend_dir.parent
    dist_dir = project_root / "frontend" / "dist"

    app = Flask(__name__)
    config_cls = config_by_name.get(config_name, config_by_name["default"])
    app.config.from_object(config_cls)
    if hasattr(config_cls, "init_app"):
        config_cls.init_app(app)
    if config_override:
        app.config.update(config_override)

    # Trust reverse-proxy headers (e.g., Render TLS terminator) when explicitly enabled
    if app.config.get("TRUST_PROXY_HEADERS"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    # Initialize extensions with application instance
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import models so SQLAlchemy metadata is registered for migrations and queries
    from flask_wtf.csrf import CSRFError

    from app import models as _models  # noqa: F401
    from app.models.user import User

    # Flask-Login user loader
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (ValueError, TypeError):
            return None

    # Flask-Login unauthorized handler returning structured JSON 401
    @login_manager.unauthorized_handler
    def unauthorized_handler():
        return (
            jsonify({"error": "Unauthorized", "message": "Authentication required."}),
            401,
        )

    # CSRF error handler ensuring CSRF errors return structured JSON 400
    @app.errorhandler(CSRFError)
    def handle_csrf_error(e):
        return (
            jsonify(
                {
                    "error": "Bad Request",
                    "message": f"CSRF validation failed: {e.description}",
                }
            ),
            400,
        )

    # Defensive baseline HTTP security response headers across all endpoints
    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Explicit origin/referrer validation for proxied HTTPS deployments (e.g., Vercel rewrite -> Render)
    @app.before_request
    def validate_trusted_origin():
        if not app.config.get("WTF_CSRF_ENABLED", True):
            return
        csrf_methods = app.config.get("WTF_CSRF_METHODS", ("POST", "PUT", "PATCH", "DELETE"))
        if request.method not in csrf_methods:
            return
        trusted_origins = app.config.get("TRUSTED_ORIGINS") or []
        if not request.is_secure or not trusted_origins:
            return

        source_url = request.headers.get("Origin") or request.referrer
        if not source_url:
            raise CSRFError("The referrer or origin header is missing.")

        parsed = urlparse(source_url)
        source_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        host_origin = f"{request.scheme}://{request.host}".rstrip("/")
        if source_origin != host_origin and source_origin not in trusted_origins:
            raise CSRFError("The referrer does not match a trusted origin.")

    # Register CLI commands for database connectivity verification
    @app.cli.command("check-db")
    def check_db_command():
        """Flask CLI command to verify database connectivity with SELECT 1."""
        from app.db_check import check_db_connection

        success, message = check_db_connection()
        if success:
            click.echo(f"OK: {message}")
        else:
            click.echo(f"ERROR: {message}", err=True)
            raise SystemExit(1)

    @app.cli.command("create-librarian")
    @click.option("--email", default=None, help="Librarian email address.")
    def create_librarian_command(email):
        """Flask CLI command to securely provision a new Librarian account."""
        from app.services.auth_service import AuthService

        if not email:
            email = click.prompt("Librarian email")

        password = click.prompt("Librarian password", hide_input=True)
        confirm_password = click.prompt("Confirm librarian password", hide_input=True)

        if password != confirm_password:
            click.echo("Error: Passwords do not match.", err=True)
            raise SystemExit(1)

        user, error_msg = AuthService.create_librarian(email=email, password=password)
        if error_msg:
            click.echo(f"Error: {error_msg}", err=True)
            raise SystemExit(1)

        click.echo(
            f"Success: Librarian account '{user.email}' created successfully (ID: {user.id})."
        )

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Flask CLI command to populate reproducible demonstration data."""
        from app.seed import seed_demonstration_data

        result = seed_demonstration_data()
        if result["status"] == "already_seeded":
            click.echo(f"Notice: {result['message']}")
        else:
            click.echo(f"Success: {result['message']}")
            click.echo("\nDemonstration accounts provisioned:")
            for acc in result["accounts"]:
                click.echo(f"  [{acc['role'].upper()}] {acc['email']} (Password: {acc['password']})")

    # Register API blueprints
    from app.routes.alerts import alerts_bp
    from app.routes.auth import auth_bp
    from app.routes.custodians import custodians_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.health import health_bp
    from app.routes.items import items_bp
    from app.routes.loans import loans_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(loans_bp)
    app.register_blueprint(custodians_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(dashboard_bp)

    # 404 handler ensuring /api routes always return JSON errors
    @app.errorhandler(404)
    def handle_not_found(e):
        if request.path.startswith("/api"):
            return (
                jsonify(
                    {
                        "error": "Not Found",
                        "message": f"API endpoint '{request.path}' does not exist.",
                    }
                ),
                404,
            )
        # For non-API routes, attempt SPA fallback
        index_file = dist_dir / "index.html"
        if index_file.is_file():
            return send_from_directory(dist_dir, "index.html")
        return (
            jsonify(
                {
                    "error": "Not Found",
                    "message": "Resource not found and frontend build is unavailable.",
                }
            ),
            404,
        )

    # Route for serving compiled frontend static assets and SPA fallback
    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path):
        # Strict protection: do not intercept /api routes with frontend HTML
        if path == "api" or path.startswith("api/"):
            return (
                jsonify(
                    {
                        "error": "Not Found",
                        "message": f"API endpoint '/{path}' does not exist.",
                    }
                ),
                404,
            )

        # Serve static file if it exists in frontend/dist (e.g. assets/*.js, assets/*.css)
        file_path = dist_dir / path
        if path != "" and file_path.is_file():
            return send_from_directory(dist_dir, path)

        # SPA fallback: serve index.html for client-side routing
        index_file = dist_dir / "index.html"
        if index_file.is_file():
            return send_from_directory(dist_dir, "index.html")

        # Graceful notice when frontend build has not been generated
        return (
            jsonify(
                {
                    "error": "Frontend build not found",
                    "message": (
                        "Frontend build not found at frontend/dist. "
                        "Run 'npm run build' in the frontend directory to compile the React SPA."
                    ),
                }
            ),
            404,
        )

    return app
