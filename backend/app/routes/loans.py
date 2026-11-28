from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.services.loan_service import LoanService
from app.utils.rbac import member_required

loans_bp = Blueprint("loans", __name__, url_prefix="/api/loans")


@loans_bp.route("", methods=["POST"])
@member_required
def request_loan():
    """Request an equipment loan (Member-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    loan_data, error_resp, status_code = LoanService.request_loan(
        user_id=current_user.id,
        user_role=current_user.role,
        data=data,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Loan requested successfully.",
                "loan": loan_data,
            }
        ),
        201,
    )


@loans_bp.route("", methods=["GET"])
@login_required
def list_loans():
    """Retrieve loans list according to user role and ownership."""
    loans_list, error_resp, status_code = LoanService.get_loans(
        user_id=current_user.id,
        user_role=current_user.role,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify({"loans": loans_list}), 200


@loans_bp.route("/<int:loan_id>", methods=["GET"])
@login_required
def get_loan_detail(loan_id: int):
    """Retrieve individual loan detail by ID."""
    loan_data, error_resp, status_code = LoanService.get_loan_by_id(
        loan_id=loan_id,
        user_id=current_user.id,
        user_role=current_user.role,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify({"loan": loan_data}), 200
