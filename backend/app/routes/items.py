from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.services.custodian_service import CustodianService
from app.services.item_import_service import ItemImportService
from app.services.item_service import ItemService
from app.utils.rbac import librarian_required

items_bp = Blueprint("items", __name__, url_prefix="/api/items")


@items_bp.route("", methods=["POST"])
@librarian_required
def create_item():
    """Create a new catalogue equipment item (Librarian-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    item_data, error_resp, status_code = ItemService.create_item(data)
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Item created successfully.",
                "item": item_data,
            }
        ),
        201,
    )


@items_bp.route("/import", methods=["POST"])
@librarian_required
def import_items():
    """Bulk import catalogue equipment items from a CSV file (Librarian-only)."""
    if "file" not in request.files:
        return (
            jsonify(
                {
                    "error": "Bad Request",
                    "message": "No file uploaded. Form field 'file' is required.",
                }
            ),
            400,
        )

    file = request.files["file"]
    if not file or file.filename == "":
        return (
            jsonify(
                {
                    "error": "Bad Request",
                    "message": "No file selected for upload.",
                }
            ),
            400,
        )

    result, error_resp, status_code = ItemImportService.import_items(
        file, filename=file.filename
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify(result), 200


@items_bp.route("", methods=["GET"])
@login_required
def list_items():
    """List catalogue equipment items."""
    include_archived = request.args.get("include_archived", "").lower() in (
        "true",
        "1",
        "yes",
    )
    archived_only = request.args.get("archived", "").lower() in ("true", "1", "yes")

    items_list, error_resp, status_code = ItemService.get_items(
        include_archived=include_archived,
        archived_only=archived_only,
        user_role=current_user.role,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify({"items": items_list}), 200


@items_bp.route("/<int:item_id>", methods=["GET"])
@login_required
def get_item_detail(item_id: int):
    """Retrieve detailed catalogue item information."""
    item_data, error_resp, status_code = ItemService.get_item_by_id(
        item_id=item_id,
        user_role=current_user.role,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify({"item": item_data}), 200


@items_bp.route("/<int:item_id>", methods=["PATCH"])
@librarian_required
def update_item(item_id: int):
    """Partially update an existing catalogue equipment item (Librarian-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    item_data, error_resp, status_code = ItemService.update_item(item_id, data)
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": "Item updated successfully.",
                "item": item_data,
            }
        ),
        200,
    )


@items_bp.route("/<int:item_id>/archive", methods=["POST"])
@librarian_required
def archive_item(item_id: int):
    """Archive a catalogue equipment item (Librarian-only)."""
    item_data, error_resp, status_code, message = ItemService.archive_item(item_id)
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": message,
                "item": item_data,
            }
        ),
        status_code,
    )


@items_bp.route("/<int:item_id>/restore", methods=["POST"])
@librarian_required
def restore_item(item_id: int):
    """Restore an archived catalogue equipment item (Librarian-only)."""
    item_data, error_resp, status_code, message = ItemService.restore_item(item_id)
    if error_resp:
        return jsonify(error_resp), status_code

    return (
        jsonify(
            {
                "message": message,
                "item": item_data,
            }
        ),
        status_code,
    )


@items_bp.route("/<int:item_id>/loans", methods=["GET"])
@login_required
def get_item_loans(item_id: int):
    """Retrieve lending history of an equipment item."""
    loans_data, error_resp, status_code = ItemService.get_item_loans(
        item_id=item_id,
        user_id=current_user.id,
        user_role=current_user.role,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify({"item_id": item_id, "loans": loans_data}), 200


@items_bp.route("/<int:item_id>/custodians", methods=["GET"])
@librarian_required
def get_item_custodians(item_id: int):
    """Retrieve all Librarians assigned as custodians of an equipment item (Librarian-only)."""
    data, error_resp, status_code = CustodianService.get_item_custodians(item_id)
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify(data), status_code


@items_bp.route("/<int:item_id>/custodians", methods=["POST"])
@librarian_required
def assign_custodian(item_id: int):
    """Assign an eligible Librarian as custodian of an equipment item (Librarian-only)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Bad Request", "message": "JSON body required."}), 400

    user_id = data.get("user_id") if "user_id" in data else data.get("custodian_id")
    if user_id is None or not isinstance(user_id, int):
        return jsonify({"error": "Bad Request", "message": "Valid integer user_id is required."}), 400

    assigned_data, error_resp, status_code = CustodianService.assign_custodian(
        item_id=item_id,
        user_id=user_id,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return jsonify(assigned_data), status_code


@items_bp.route("/<int:item_id>/custodians/<int:custodian_id>", methods=["DELETE"])
@librarian_required
def remove_custodian(item_id: int, custodian_id: int):
    """Remove a custodian assignment from an equipment item (Librarian-only)."""
    _, error_resp, status_code = CustodianService.remove_custodian(
        item_id=item_id,
        custodian_id=custodian_id,
    )
    if error_resp:
        return jsonify(error_resp), status_code

    return "", 204


