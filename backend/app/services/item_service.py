from collections import defaultdict
from datetime import UTC, datetime

from app import db
from app.models.custodian import item_custodians
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload

MAX_TITLE_LENGTH = 255
MAX_CATEGORY_LENGTH = 100
MAX_CODE_LENGTH = 50


class ItemService:
    """Catalogue equipment item business logic service."""

    @staticmethod
    def create_item(data: dict) -> tuple[dict | None, dict | None, int]:
        """Validate input and create a new catalogue equipment item."""
        if not isinstance(data, dict):
            return (
                None,
                {"error": "Bad Request", "message": "JSON body required."},
                400,
            )

        raw_title = data.get("title")
        raw_category = data.get("category")
        raw_code = data.get("code")

        # Type checks
        if (
            not isinstance(raw_title, str)
            or not isinstance(raw_category, str)
            or not isinstance(raw_code, str)
        ):
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Fields 'title', 'category', and 'code' must be strings.",
                },
                400,
            )

        title = raw_title.strip()
        category = raw_category.strip()
        code = raw_code.strip()

        if not title:
            return None, {"error": "Bad Request", "message": "Title cannot be empty."}, 400
        if not category:
            return None, {"error": "Bad Request", "message": "Category cannot be empty."}, 400
        if not code:
            return None, {"error": "Bad Request", "message": "Code cannot be empty."}, 400

        if len(title) > MAX_TITLE_LENGTH:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Title cannot exceed {MAX_TITLE_LENGTH} characters.",
                },
                400,
            )
        if len(category) > MAX_CATEGORY_LENGTH:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Category cannot exceed {MAX_CATEGORY_LENGTH} characters.",
                },
                400,
            )
        if len(code) > MAX_CODE_LENGTH:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Code cannot exceed {MAX_CODE_LENGTH} characters.",
                },
                400,
            )

        # Check existing code (globally unique across active and archived items)
        existing = Item.query.filter_by(code=code).first()
        if existing:
            return (
                None,
                {"error": "Conflict", "message": f"An item with code '{code}' already exists."},
                409,
            )

        # Instantiate item, strictly disregarding client-supplied IDs, timestamps, or archive state
        item = Item(
            title=title,
            category=category,
            code=code,
            is_archived=False,
            archived_at=None,
        )

        try:
            db.session.add(item)
            db.session.commit()
            return item.to_dict(is_available=True), None, 201
        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {"error": "Conflict", "message": f"An item with code '{code}' already exists."},
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to create item: {exc}"},
                500,
            )

    @staticmethod
    def get_items(
        include_archived: bool = False,
        archived_only: bool = False,
        user_role: str = "member",
    ) -> tuple[list[dict] | None, dict | None, int]:
        """Retrieve items from the catalogue with role-based archive filtering."""
        # Members cannot access archived items
        if user_role != "librarian" and (include_archived or archived_only):
            return (
                None,
                {"error": "Forbidden", "message": "Members are not permitted to view archived items."},
                403,
            )

        query = Item.query

        if user_role != "librarian":
            query = query.filter_by(is_archived=False)
        else:
            if archived_only:
                query = query.filter_by(is_archived=True)
            elif not include_archived:
                query = query.filter_by(is_archived=False)

        # Deterministic ordering by ID ascending
        items = query.order_by(Item.id.asc()).all()

        # Efficient single query to identify all items currently on open loan (avoids N+1)
        open_loan_item_ids = {
            row[0]
            for row in db.session.query(Loan.item_id)
            .filter(Loan.status.in_(["requested", "issued"]))
            .all()
        }

        # Single batch query to load custodians for all items when requested by Librarians (avoids N+1)
        custodians_by_item = defaultdict(list)
        if user_role == "librarian" and items:
            item_ids = [item.id for item in items]
            custodian_rows = (
                db.session.query(
                    item_custodians.c.item_id,
                    User.id,
                    User.email,
                )
                .join(User, User.id == item_custodians.c.user_id)
                .filter(item_custodians.c.item_id.in_(item_ids))
                .order_by(User.id.asc())
                .all()
            )
            for i_id, u_id, u_email in custodian_rows:
                custodians_by_item[i_id].append({"id": u_id, "email": u_email})

        items_data = []
        for item in items:
            d = item.to_dict(
                is_available=(not item.is_archived and item.id not in open_loan_item_ids)
            )
            if user_role == "librarian":
                d["custodians"] = custodians_by_item.get(item.id, [])
            items_data.append(d)

        return items_data, None, 200

    @staticmethod
    def get_item_by_id(
        item_id: int, user_role: str = "member"
    ) -> tuple[dict | None, dict | None, int]:
        """Retrieve single item by primary key with role-based archive filtering."""
        item = db.session.get(Item, item_id)
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        # Inaccessible item: Members cannot view archived items (return 404 to avoid enumeration)
        if item.is_archived and user_role != "librarian":
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        has_open_loan = (
            db.session.query(Loan.id)
            .filter(Loan.item_id == item.id, Loan.status.in_(["requested", "issued"]))
            .first()
            is not None
        )
        d = item.to_dict(is_available=(not item.is_archived and not has_open_loan))
        if user_role == "librarian":
            custodian_rows = (
                db.session.query(User.id, User.email)
                .join(item_custodians, item_custodians.c.user_id == User.id)
                .filter(item_custodians.c.item_id == item.id)
                .order_by(User.id.asc())
                .all()
            )
            d["custodians"] = [{"id": r[0], "email": r[1]} for r in custodian_rows]
        return d, None, 200

    @staticmethod
    def update_item(item_id: int, data: dict) -> tuple[dict | None, dict | None, int]:
        """Update an existing catalogue item's title, category, or code."""
        if not isinstance(data, dict):
            return None, {"error": "Bad Request", "message": "JSON body required."}, 400

        item = (
            db.session.query(Item)
            .filter_by(id=item_id)
            .with_for_update()
            .first()
        )
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        allowed_fields = {"title", "category", "code"}
        unauthorized = set(data.keys()) - allowed_fields
        if unauthorized:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Unauthorized field(s) cannot be modified: {', '.join(sorted(unauthorized))}.",
                },
                400,
            )

        if not any(field in data for field in allowed_fields):
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "At least one updatable field ('title', 'category', 'code') must be provided.",
                },
                400,
            )

        # Validate provided fields
        if "title" in data:
            raw_title = data["title"]
            if not isinstance(raw_title, str):
                return (
                    None,
                    {"error": "Bad Request", "message": "Field 'title' must be a string."},
                    400,
                )
            title = raw_title.strip()
            if not title:
                return None, {"error": "Bad Request", "message": "Title cannot be empty."}, 400
            if len(title) > MAX_TITLE_LENGTH:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Title cannot exceed {MAX_TITLE_LENGTH} characters.",
                    },
                    400,
                )
            item.title = title

        if "category" in data:
            raw_category = data["category"]
            if not isinstance(raw_category, str):
                return (
                    None,
                    {"error": "Bad Request", "message": "Field 'category' must be a string."},
                    400,
                )
            category = raw_category.strip()
            if not category:
                return (
                    None,
                    {"error": "Bad Request", "message": "Category cannot be empty."},
                    400,
                )
            if len(category) > MAX_CATEGORY_LENGTH:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Category cannot exceed {MAX_CATEGORY_LENGTH} characters.",
                    },
                    400,
                )
            item.category = category

        if "code" in data:
            raw_code = data["code"]
            if not isinstance(raw_code, str):
                return (
                    None,
                    {"error": "Bad Request", "message": "Field 'code' must be a string."},
                    400,
                )
            code = raw_code.strip()
            if not code:
                return None, {"error": "Bad Request", "message": "Code cannot be empty."}, 400
            if len(code) > MAX_CODE_LENGTH:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Code cannot exceed {MAX_CODE_LENGTH} characters.",
                    },
                    400,
                )

            # If code is changing, check uniqueness across active and archived items
            if code != item.code:
                existing = Item.query.filter(Item.code == code, Item.id != item_id).first()
                if existing:
                    return (
                        None,
                        {"error": "Conflict", "message": f"An item with code '{code}' already exists."},
                        409,
                    )
                item.code = code

        item.updated_at = datetime.now(UTC)

        try:
            db.session.commit()
            has_open_loan = (
                db.session.query(Loan.id)
                .filter(Loan.item_id == item.id, Loan.status.in_(["requested", "issued"]))
                .first()
                is not None
            )
            return item.to_dict(is_available=(not item.is_archived and not has_open_loan)), None, 200
        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {"error": "Conflict", "message": "Identifying code conflicts with an existing item."},
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to update item: {exc}"},
                500,
            )

    @staticmethod
    def archive_item(item_id: int) -> tuple[dict | None, dict | None, int, str | None]:
        """Archive a catalogue item if it has no active or requested loans."""
        item = (
            db.session.query(Item)
            .filter_by(id=item_id)
            .with_for_update()
            .first()
        )
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404, None

        if item.is_archived:
            return item.to_dict(is_available=False), None, 200, "Item is already archived."

        # Check for open loans (requested or issued)
        open_loan = Loan.query.filter(
            Loan.item_id == item_id,
            Loan.status.in_(["requested", "issued"]),
        ).first()
        if open_loan:
            return (
                None,
                {
                    "error": "Conflict",
                    "message": f"Cannot archive item '{item.code}' because it has an active or requested loan (Loan ID: {open_loan.id}, Status: {open_loan.status}).",
                },
                409,
                None,
            )

        item.archive()

        try:
            db.session.commit()
            has_open_loan = (
                db.session.query(Loan.id)
                .filter(Loan.item_id == item.id, Loan.status.in_(["requested", "issued"]))
                .first()
                is not None
            )
            return item.to_dict(is_available=(not item.is_archived and not has_open_loan)), None, 200, "Item archived successfully."
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to archive item: {exc}"},
                500,
                None,
            )

    @staticmethod
    def restore_item(item_id: int) -> tuple[dict | None, dict | None, int, str | None]:
        """Restore an archived catalogue item to active status."""
        item = (
            db.session.query(Item)
            .filter_by(id=item_id)
            .with_for_update()
            .first()
        )
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404, None

        if not item.is_archived:
            return item.to_dict(is_available=True), None, 200, "Item is already active."

        item.restore()

        try:
            db.session.commit()
            has_open_loan = (
                db.session.query(Loan.id)
                .filter(Loan.item_id == item.id, Loan.status.in_(["requested", "issued"]))
                .first()
                is not None
            )
            return item.to_dict(is_available=(not item.is_archived and not has_open_loan)), None, 200, "Item restored successfully."
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to restore item: {exc}"},
                500,
                None,
            )

    @staticmethod
    def get_item_loans(
        item_id: int,
        user_id: int,
        user_role: str,
    ) -> tuple[list[dict] | None, dict | None, int]:
        """Retrieve lending history of an equipment item with role-based filtering.

        - Librarians can view complete item loan history (active & completed, active & archived items).
        - Members can view only their own loans on the item.
        - Members can access their historical loans on archived items, but archived items with
          zero member loans return 404 (Not Found) to avoid leaking catalogue existence.
        - Nonexistent items return 404.
        - Reverse chronological ordering: requested_at DESC, id DESC.
        - Eager loads borrower and item to eliminate N+1 queries.
        - Reuses Loan.to_dict() serialization.
        """
        item = db.session.get(Item, item_id)
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        query = (
            db.session.query(Loan)
            .options(
                joinedload(Loan.item),
                joinedload(Loan.borrower),
            )
            .filter(Loan.item_id == item_id)
        )

        if user_role != "librarian":
            query = query.filter(Loan.borrower_id == user_id)
            if item.is_archived:
                # If item is archived, member can only access it if they have historical loans on it
                has_history = query.first() is not None
                if not has_history:
                    return None, {"error": "Not Found", "message": "Item not found."}, 404

        loans = query.order_by(Loan.requested_at.desc(), Loan.id.desc()).all()
        return [loan.to_dict() for loan in loans], None, 200
