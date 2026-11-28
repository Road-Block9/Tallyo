from datetime import UTC, datetime

from app import db
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload


class LoanService:
    """Equipment loan lifecycle and business rules service."""

    @staticmethod
    def record_event(
        loan_id: int,
        actor_id: int,
        event_type: str,
        notes: str | None = None,
    ) -> LoanEvent:
        """Create an immutable audit event for a loan transition."""
        event = LoanEvent(
            loan_id=loan_id,
            actor_id=actor_id,
            event_type=event_type,
            notes=notes,
            created_at=datetime.now(UTC),
        )
        db.session.add(event)
        return event

    @staticmethod
    def request_loan(
        user_id: int,
        user_role: str,
        data: dict,
    ) -> tuple[dict | None, dict | None, int]:
        """Process a member equipment loan request.

        - Only members can request equipment loans.
        - Validates item_id in request body.
        - Concurrency defense: acquires exclusive row lock on Item with SELECT FOR UPDATE.
        - Rejects requests for nonexistent items (404).
        - Rejects requests for archived items (400).
        - Rejects requests if item currently has an open loan (requested or issued) (409).
        - Creates Loan record with status 'requested' and server-generated requested_at.
        - Creates corresponding immutable LoanEvent with event_type 'requested'.
        - Atomically commits both loan and event within the same database transaction.
        """
        if user_role != "member":
            return (
                None,
                {"error": "Forbidden", "message": "Only members can request equipment loans."},
                403,
            )

        if not isinstance(data, dict):
            return (
                None,
                {"error": "Bad Request", "message": "JSON body required."},
                400,
            )

        item_id = data.get("item_id")
        if (
            item_id is None
            or isinstance(item_id, bool)
            or not isinstance(item_id, int)
            or item_id <= 0
        ):
            return (
                None,
                {"error": "Bad Request", "message": "Valid positive integer item_id is required."},
                400,
            )

        try:
            # Acquire row-level lock on the item record (pessimistic locking)
            item = (
                db.session.query(Item)
                .filter_by(id=item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return (
                    None,
                    {"error": "Not Found", "message": "Item not found."},
                    404,
                )

            if item.is_archived:
                return (
                    None,
                    {"error": "Bad Request", "message": "Cannot request an archived item."},
                    400,
                )

            # Check for existing open loan (requested or issued)
            open_loan = (
                db.session.query(Loan)
                .filter(
                    Loan.item_id == item_id,
                    Loan.status.in_(["requested", "issued"]),
                )
                .first()
            )
            if open_loan:
                return (
                    None,
                    {
                        "error": "Conflict",
                        "message": "Item currently has an open loan and is unavailable.",
                    },
                    409,
                )

            now = datetime.now(UTC)
            loan = Loan(
                item_id=item_id,
                borrower_id=user_id,
                status="requested",
                requested_at=now,
                issued_at=None,
                due_date=None,
                returned_at=None,
                lost_at=None,
            )
            db.session.add(loan)
            db.session.flush()  # Generates loan.id for audit event foreign key

            LoanService.record_event(
                loan_id=loan.id,
                actor_id=user_id,
                event_type="requested",
                notes=None,
            )
            db.session.commit()

            return loan.to_dict(), None, 201

        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Conflict",
                    "message": "Item currently has an open loan and is unavailable.",
                },
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to request loan: {exc}"},
                500,
            )

    @staticmethod
    def get_loans(
        user_id: int,
        user_role: str,
    ) -> tuple[list[dict] | None, dict | None, int]:
        """Retrieve loans list based on user role and ownership.

        - Librarians can view all loans.
        - Members can view only their own loans (ownership applied directly in SQL).
        - Uses eager loading (joinedload) to eliminate N+1 queries.
        - Deterministic ordering by created_at DESC, id DESC.
        """
        query = db.session.query(Loan).options(
            joinedload(Loan.item),
            joinedload(Loan.borrower),
        )

        if user_role != "librarian":
            query = query.filter(Loan.borrower_id == user_id)

        loans = query.order_by(Loan.created_at.desc(), Loan.id.desc()).all()
        return [loan.to_dict() for loan in loans], None, 200

    @staticmethod
    def get_loan_by_id(
        loan_id: int,
        user_id: int,
        user_role: str,
    ) -> tuple[dict | None, dict | None, int]:
        """Retrieve single loan by ID with role-based access control.

        - Librarians can view any loan.
        - Members can view only their own loans.
        - Inaccessible loans return 404 (Not Found) to prevent resource ID enumeration.
        - Members retain access to their loans even if the item was subsequently archived.
        """
        loan = (
            db.session.query(Loan)
            .options(
                joinedload(Loan.item),
                joinedload(Loan.borrower),
            )
            .filter_by(id=loan_id)
            .first()
        )
        if not loan:
            return (
                None,
                {"error": "Not Found", "message": "Loan not found."},
                404,
            )

        if user_role != "librarian" and loan.borrower_id != user_id:
            return (
                None,
                {"error": "Not Found", "message": "Loan not found."},
                404,
            )

        return loan.to_dict(), None, 200
