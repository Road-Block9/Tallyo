from flask import Blueprint, jsonify
from flask_login import current_user

from app.services.alert_service import AlertService
from app.utils.rbac import librarian_required

alerts_bp = Blueprint("alerts", __name__, url_prefix="/api/alerts")


@alerts_bp.route("/overdue", methods=["GET"])
@librarian_required
def get_overdue_alerts():
    """Retrieve active overdue equipment loan alerts (Librarian-only)."""
    data, error_resp, status_code = AlertService.get_overdue_alerts()
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), 200


@alerts_bp.route("/overdue/count", methods=["GET"])
@librarian_required
def get_overdue_alerts_count():
    """Retrieve total count of active overdue equipment loan alerts (Librarian-only)."""
    data, error_resp, status_code = AlertService.get_overdue_alerts_count()
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), 200


@alerts_bp.route("/overdue/<int:loan_id>/dismiss", methods=["POST"])
@librarian_required
def dismiss_overdue_alert(loan_id: int):
    """Globally dismiss an active overdue equipment loan alert (Librarian-only)."""
    data, error_resp, status_code = AlertService.dismiss_overdue_alert(
        loan_id=loan_id,
        librarian_id=current_user.id,
    )
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), status_code
