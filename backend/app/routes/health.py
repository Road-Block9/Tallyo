from flask import Blueprint, jsonify

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.route("/health", methods=["GET"])
def health_check():
    """Basic health-check endpoint confirming the backend service is operational."""
    return (
        jsonify(
            {
                "status": "ok",
                "service": "tallyo-backend",
            }
        ),
        200,
    )
