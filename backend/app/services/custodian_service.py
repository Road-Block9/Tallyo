from datetime import UTC, datetime

from app import db
from app.models.custodian import item_custodians
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class CustodianService:
    """Service handling custodian assignments between catalogue items and librarians."""

    @staticmethod
    def get_custodians() -> tuple[dict | None, dict | None, int]:
        """Retrieve all Librarians eligible to act as custodians with assignment counts.

        - Includes all users with role == 'librarian' (excludes members).
        - Includes Librarians with 0 assigned items.
        - Assignment counts calculated via database-level aggregation (active, archived, total).
        - Deterministic ordering by user ID ascending.
        """
        active_case = case((Item.is_archived.is_(False), 1), else_=None)
        archived_case = case((Item.is_archived.is_(True), 1), else_=None)

        results = (
            db.session.query(
                User.id,
                User.email,
                func.count(active_case).label("active_items_count"),
                func.count(archived_case).label("archived_items_count"),
                func.count(item_custodians.c.item_id).label("total_items_count"),
            )
            .outerjoin(item_custodians, User.id == item_custodians.c.user_id)
            .outerjoin(Item, item_custodians.c.item_id == Item.id)
            .filter(User.role == "librarian")
            .group_by(User.id, User.email)
            .order_by(User.id.asc())
            .all()
        )

        custodians = [
            {
                "id": row.id,
                "email": row.email,
                "active_items_count": row.active_items_count,
                "archived_items_count": row.archived_items_count,
                "total_items_count": row.total_items_count,
            }
            for row in results
        ]
        return {"custodians": custodians}, None, 200

    @staticmethod
    def get_custodian_items(custodian_id: int) -> tuple[dict | None, dict | None, int]:
        """Retrieve all catalogue items assigned to a specific Librarian.

        - Verifies user exists and holds the Librarian role (404 otherwise).
        - Returns active and archived items assigned to this custodian.
        - Calculates lending availability dynamically without N+1 queries.
        - Deterministic ordering by item ID ascending.
        """
        user = db.session.get(User, custodian_id)
        if not user or user.role != "librarian":
            return None, {"error": "Not Found", "message": "Custodian not found."}, 404

        items = (
            db.session.query(Item)
            .join(item_custodians, Item.id == item_custodians.c.item_id)
            .filter(item_custodians.c.user_id == custodian_id)
            .order_by(Item.id.asc())
            .all()
        )

        if items:
            item_ids = [item.id for item in items]
            open_loan_ids = {
                row[0]
                for row in db.session.query(Loan.item_id)
                .filter(Loan.item_id.in_(item_ids), Loan.status.in_(["requested", "issued"]))
                .all()
            }
        else:
            open_loan_ids = set()

        items_data = [
            item.to_dict(is_available=(not item.is_archived and item.id not in open_loan_ids))
            for item in items
        ]
        return {"custodian_id": custodian_id, "items": items_data}, None, 200

    @staticmethod
    def get_item_custodians(item_id: int) -> tuple[dict | None, dict | None, int]:
        """Retrieve all Librarians assigned as custodians of a specific equipment item.

        - Verifies item exists (active or archived, 404 otherwise).
        - Returns empty collection if item has no assigned custodians.
        - Deterministic ordering by user ID ascending.
        - Never exposes password hashes or sensitive session info.
        """
        item = db.session.get(Item, item_id)
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        results = (
            db.session.query(User, item_custodians.c.assigned_at)
            .join(item_custodians, User.id == item_custodians.c.user_id)
            .filter(item_custodians.c.item_id == item_id)
            .order_by(User.id.asc())
            .all()
        )

        def _format_dt(dt):
            if not dt:
                return None
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt.isoformat()

        custodians_data = [
            {
                "id": u.id,
                "email": u.email,
                "role": u.role,
                "assigned_at": _format_dt(assigned_at),
            }
            for u, assigned_at in results
        ]
        return {"item_id": item_id, "custodians": custodians_data}, None, 200

    @staticmethod
    def assign_custodian(item_id: int, user_id: int) -> tuple[dict | None, dict | None, int]:
        """Assign an eligible Librarian as custodian of a catalogue item."""
        if not isinstance(user_id, int) or user_id <= 0:
            return None, {"error": "Bad Request", "message": "Valid integer user_id is required."}, 400

        item = (
            db.session.query(Item)
            .filter_by(id=item_id)
            .with_for_update()
            .first()
        )
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        user = db.session.get(User, user_id)
        if not user:
            return None, {"error": "Not Found", "message": "User not found."}, 404

        if user.role != "librarian":
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Only users with the Librarian role can be assigned as custodians.",
                },
                400,
            )

        existing = (
            db.session.query(item_custodians)
            .filter_by(item_id=item_id, user_id=user_id)
            .first()
        )
        if existing:
            return (
                None,
                {"error": "Conflict", "message": "User is already a custodian of this item."},
                409,
            )

        now = datetime.now(UTC)
        stmt = item_custodians.insert().values(
            item_id=item_id,
            user_id=user_id,
            assigned_at=now,
        )

        try:
            db.session.execute(stmt)
            db.session.commit()
            return (
                {
                    "item_id": item_id,
                    "user_id": user_id,
                    "assigned_at": now.isoformat(),
                    "custodian": {
                        "id": user.id,
                        "email": user.email,
                        "role": user.role,
                    },
                },
                None,
                201,
            )
        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {"error": "Conflict", "message": "User is already a custodian of this item."},
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to assign custodian: {exc}"},
                500,
            )

    @staticmethod
    def remove_custodian(item_id: int, custodian_id: int) -> tuple[dict | None, dict | None, int]:
        """Remove a custodian assignment from a catalogue item."""
        if not isinstance(custodian_id, int) or custodian_id <= 0:
            return None, {"error": "Bad Request", "message": "Valid integer custodian_id is required."}, 400

        item = (
            db.session.query(Item)
            .filter_by(id=item_id)
            .with_for_update()
            .first()
        )
        if not item:
            return None, {"error": "Not Found", "message": "Item not found."}, 404

        existing = (
            db.session.query(item_custodians)
            .filter_by(item_id=item_id, user_id=custodian_id)
            .first()
        )
        if not existing:
            return (
                None,
                {"error": "Not Found", "message": "Custodian assignment not found for this item."},
                404,
            )

        stmt = item_custodians.delete().where(
            item_custodians.c.item_id == item_id,
            item_custodians.c.user_id == custodian_id,
        )

        try:
            db.session.execute(stmt)
            db.session.commit()
            return None, None, 204
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to remove custodian: {exc}"},
                500,
            )
