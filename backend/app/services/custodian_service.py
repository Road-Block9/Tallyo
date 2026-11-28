from datetime import UTC, datetime

from app import db
from app.models.custodian import item_custodians
from app.models.item import Item
from app.models.user import User
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class CustodianService:
    """Service handling custodian assignments between catalogue items and librarians."""

    @staticmethod
    def assign_custodian(item_id: int, user_id: int) -> tuple[dict | None, dict | None, int]:
        """Assign an eligible Librarian as custodian of a catalogue item.

        Business Rules:
        - Item must exist (active or archived).
        - User must exist.
        - User must hold the Librarian role (Members cannot be custodians).
        - Duplicate assignments are rejected with 409 Conflict.
        - Row-level lock placed on Item to serialize concurrent modifications.
        - Preserves existing item and user records.
        """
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

        # Check existing assignment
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
        """Remove a custodian assignment from a catalogue item.

        Business Rules:
        - Item must exist (active or archived).
        - Association between specified item and custodian must exist.
        - Deletes only the association record; preserves Item, User, Loans, and Audit events.
        - Removing a custodian does not affect assignments to other items.
        - Items can have zero custodians (no minimum retention requirement).
        """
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
