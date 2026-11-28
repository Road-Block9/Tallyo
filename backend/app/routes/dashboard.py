from flask import Blueprint, jsonify

from app.services.dashboard_service import DashboardService
from app.utils.rbac import librarian_required

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.route("/kpis", methods=["GET"])
@librarian_required
def get_dashboard_kpis():
    """Retrieve operational dashboard KPIs (Librarian-only)."""
    data, error_resp, status_code = DashboardService.get_kpis()
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), status_code


@dashboard_bp.route("/breakdowns", methods=["GET"])
@librarian_required
def get_dashboard_breakdowns():
    """Retrieve operational dashboard breakdown analytics (Librarian-only)."""
    data, error_resp, status_code = DashboardService.get_breakdowns()
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), status_code


@dashboard_bp.route("/return-trends", methods=["GET"])
@librarian_required
def get_dashboard_return_trends():
    """Retrieve eight-week equipment return trends (Librarian-only)."""
    data, error_resp, status_code = DashboardService.get_return_trends()
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), status_code
