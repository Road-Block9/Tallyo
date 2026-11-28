from flask import Blueprint, Response, jsonify, request
from flask_login import current_user, login_required

from app.services.loan_export_service import LoanExportService
from app.services.loan_service import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    MIN_PAGE_SIZE,
    LoanService,
)
from app.utils.rbac import librarian_required, member_required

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


@loans_bp.route("/<int:loan_id>/issue", methods=["POST"])
@librarian_required
def issue_loan(loan_id: int):
    """Issue a requested equipment loan with a due date (Librarian-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    loan_data, error_resp, status_code = LoanService.issue_loan(
        loan_id=loan_id,
        librarian_id=current_user.id,
        data=data,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Loan issued successfully.",
                "loan": loan_data,
            }
        ),
        200,
    )


@loans_bp.route("/<int:loan_id>/return", methods=["POST"])
@librarian_required
def return_loan(loan_id: int):
    """Process return of an issued equipment loan (Librarian-only)."""
    data = request.get_json(silent=True)
    # Body is optional for returns, but if supplied must be a valid JSON object
    if request.data and data is None:
        return jsonify({"error": "Bad Request", "message": "Invalid JSON body."}), 400

    loan_data, error_resp, status_code = LoanService.return_loan(
        loan_id=loan_id,
        librarian_id=current_user.id,
        data=data,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Loan returned successfully.",
                "loan": loan_data,
            }
        ),
        200,
    )


@loans_bp.route("/<int:loan_id>/lost", methods=["POST"])
@librarian_required
def mark_loan_lost(loan_id: int):
    """Mark an issued equipment loan as lost and auto-archive the item (Librarian-only)."""
    data = request.get_json(silent=True)
    # Body is optional for lost-item reports, but if supplied must be a valid JSON object
    if request.data and data is None:
        return jsonify({"error": "Bad Request", "message": "Invalid JSON body."}), 400

    loan_data, error_resp, status_code = LoanService.mark_loan_lost(
        loan_id=loan_id,
        librarian_id=current_user.id,
        data=data,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Loan marked as lost and item archived successfully.",
                "loan": loan_data,
            }
        ),
        200,
    )


@loans_bp.route("/direct", methods=["POST"])
@librarian_required
def create_direct_loan():
    """Create and directly issue a loan to a member (Librarian-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    loan_data, error_resp, status_code = LoanService.create_direct_loan(
        librarian_id=current_user.id,
        data=data,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Direct loan created and issued successfully.",
                "loan": loan_data,
            }
        ),
        201,
    )


@loans_bp.route("/bulk-return", methods=["POST"])
@librarian_required
def bulk_return_loans():
    """Bulk return multiple issued equipment loans (Librarian-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body must be an object."}), 400

    result, error_resp, status_code = LoanService.bulk_return_loans(
        librarian_id=current_user.id,
        data=data,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify(result), status_code


@loans_bp.route("", methods=["GET"])
@login_required
def list_loans():
    """Retrieve loans list according to user role and ownership with optional search, filters, sorting and pagination."""
    search = request.args.get("search")
    status = request.args.get("status")
    item_id_raw = request.args.get("item_id")
    borrower_id_raw = request.args.get("borrower_id")
    sort_by = request.args.get("sort_by")
    sort_order = request.args.get("sort_order")
    page_raw = request.args.get("page")
    page_size_raw = request.args.get("page_size")

    item_id = None
    if item_id_raw is not None and item_id_raw.strip() != "":
        try:
            item_id = int(item_id_raw.strip())
            if item_id <= 0:
                raise ValueError()
        except (ValueError, TypeError):
            return (
                jsonify(
                    {
                        "error": "Bad Request",
                        "message": "Invalid item_id filter. Must be a positive integer.",
                    }
                ),
                400,
            )

    borrower_id = None
    if borrower_id_raw is not None and borrower_id_raw.strip() != "":
        try:
            borrower_id = int(borrower_id_raw.strip())
            if borrower_id <= 0:
                raise ValueError()
        except (ValueError, TypeError):
            return (
                jsonify(
                    {
                        "error": "Bad Request",
                        "message": "Invalid borrower_id filter. Must be a positive integer.",
                    }
                ),
                400,
            )

    page = DEFAULT_PAGE
    if page_raw is not None and page_raw.strip() != "":
        try:
            page = int(page_raw.strip())
            if page < 1:
                raise ValueError()
        except (ValueError, TypeError):
            return (
                jsonify(
                    {
                        "error": "Bad Request",
                        "message": "Invalid page parameter. Must be an integer greater than or equal to 1.",
                    }
                ),
                400,
            )

    page_size = DEFAULT_PAGE_SIZE
    if page_size_raw is not None and page_size_raw.strip() != "":
        try:
            page_size = int(page_size_raw.strip())
            if page_size < MIN_PAGE_SIZE or page_size > MAX_PAGE_SIZE:
                raise ValueError()
        except (ValueError, TypeError):
            return (
                jsonify(
                    {
                        "error": "Bad Request",
                        "message": f"Invalid page_size parameter. Must be an integer between {MIN_PAGE_SIZE} and {MAX_PAGE_SIZE}.",
                    }
                ),
                400,
            )

    result_data, error_resp, status_code = LoanService.get_loans(
        user_id=current_user.id,
        user_role=current_user.role,
        search=search,
        status=status,
        item_id=item_id,
        borrower_id=borrower_id,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify(result_data), 200


@loans_bp.route("/export", methods=["GET"])
@librarian_required
def export_issued_loans():
    """Export currently issued equipment loans to a CSV spreadsheet (Librarian-only)."""
    csv_content, filename = LoanExportService.export_issued_loans_csv()

    response = Response(csv_content, mimetype="text/csv")
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response, 200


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


@loans_bp.route("/<int:loan_id>/timeline", methods=["GET"])
@login_required
def get_loan_timeline(loan_id: int):
    """Retrieve chronological audit timeline for a loan."""
    timeline_data, error_resp, status_code = LoanService.get_loan_timeline(
        loan_id=loan_id,
        user_id=current_user.id,
        user_role=current_user.role,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify({"loan_id": loan_id, "timeline": timeline_data}), 200

