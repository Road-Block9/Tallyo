from flask import Blueprint, jsonify

from app.services.custodian_service import CustodianService
from app.utils.rbac import librarian_required

custodians_bp = Blueprint("custodians", __name__, url_prefix="/api/custodians")


@custodians_bp.route("", methods=["GET"])
@librarian_required
def list_custodians():
    """Retrieve all Librarians eligible to act as custodians with assignment counts."""
    data, error_resp, status_code = CustodianService.get_custodians()
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), status_code


@custodians_bp.route("/<int:custodian_id>/items", methods=["GET"])
@librarian_required
def get_custodian_items(custodian_id: int):
    """Retrieve all catalogue items assigned to a specific Librarian."""
    data, error_resp, status_code = CustodianService.get_custodian_items(custodian_id)
    if error_resp:
        return jsonify(error_resp), status_code
    return jsonify(data), status_code
