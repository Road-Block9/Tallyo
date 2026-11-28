import os
from pathlib import Path

import click
from flask import Flask, jsonify, request, send_from_directory
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

from app.config import config_by_name

# Initialize Flask extensions
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_name=None):
    """Application factory for Tallyo backend."""
    if config_name is None:
        config_name = os.environ.get("FLASK_CONFIG", "development")

    # Locate frontend distribution directory for production static serving
    backend_dir = Path(__file__).resolve().parent.parent
    project_root = backend_dir.parent
    dist_dir = project_root / "frontend" / "dist"

    app = Flask(__name__)
    app.config.from_object(config_by_name.get(config_name, config_by_name["default"]))

    # Initialize extensions with application instance
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import models so SQLAlchemy metadata is registered for migrations and queries
    from app import models as _models  # noqa: F401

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

    # Register API blueprints
    from app.routes.health import health_bp

    app.register_blueprint(health_bp)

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
