from datetime import UTC, datetime

from app import db
from app.models.dismissal import AlertDismissal
from app.models.item import Item
from app.models.loan import Loan
from app.services.loan_service import LoanService
from sqlalchemy import distinct, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload


class AlertService:
    """Overdue equipment loan alert and notification management service."""

    @staticmethod
    def build_active_alerts_query(reference_time: datetime | None = None):
        """Construct database query for active, undismissed overdue loan alerts.

        Eligibility Criteria:
        - Stored loan status must be 'issued' (Requested, Returned, Lost never generate alerts).
        - Due date must be strictly earlier than reference_time (UTC).
        - No dismissal record exists in alert_dismissals for the loan (NOT EXISTS anti-join).
        """
        ref = reference_time or datetime.now(UTC)
        query = db.session.query(Loan).filter(
            Loan.status == "issued",
            Loan.due_date < ref,
            ~Loan.alert_dismissal.has(),
        )
        return query, ref

    @staticmethod
    def get_overdue_alerts(
        reference_time: datetime | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Retrieve all active overdue alerts ordered by due date ascending (longest overdue first).

        - Restricts to Librarians (enforced at route layer).
        - Slices and formats active, undismissed overdue loans.
        - Eager loads Item and Borrower relationships to prevent N+1 queries.
        - Applies deterministic sorting (due_date ASC, id ASC).
        - Computes dynamic overdue duration and days overdue using consistent UTC reference time.
        """
        query, ref = AlertService.build_active_alerts_query(reference_time)
        eager_query = (
            query.options(
                joinedload(Loan.item),
                joinedload(Loan.borrower),
            )
            .order_by(Loan.due_date.asc(), Loan.id.asc())
        )
        loans = eager_query.all()

        alerts = []
        for loan in loans:
            due_dt = (
                loan.due_date
                if loan.due_date.tzinfo is not None
                else loan.due_date.replace(tzinfo=UTC)
            )
            issued_dt = None
            if loan.issued_at:
                issued_dt = (
                    loan.issued_at
                    if loan.issued_at.tzinfo is not None
                    else loan.issued_at.replace(tzinfo=UTC)
                )

            delta = ref - due_dt
            overdue_secs = max(0, int(delta.total_seconds()))
            days_overdue = max(0, delta.days)

            # Human-readable formatted overdue duration
            if days_overdue > 0:
                unit = "day" if days_overdue == 1 else "days"
                duration_str = f"{days_overdue} {unit} overdue"
            else:
                hours = overdue_secs // 3600
                if hours > 0:
                    unit = "hour" if hours == 1 else "hours"
                    duration_str = f"{hours} {unit} overdue"
                else:
                    duration_str = "less than 1 hour overdue"

            alerts.append(
                {
                    "loan_id": loan.id,
                    "item_id": loan.item.id if loan.item else loan.item_id,
                    "item_title": loan.item.title if loan.item else None,
                    "item_code": loan.item.code if loan.item else None,
                    "borrower_id": loan.borrower.id if loan.borrower else loan.borrower_id,
                    "borrower_email": loan.borrower.email if loan.borrower else None,
                    "due_date": due_dt.isoformat(),
                    "issued_at": issued_dt.isoformat() if issued_dt else None,
                    "days_overdue": days_overdue,
                    "overdue_duration_seconds": overdue_secs,
                    "overdue_duration": duration_str,
                }
            )

        return {"alerts": alerts, "count": len(alerts)}, None, 200

    @staticmethod
    def get_overdue_alerts_count(
        reference_time: datetime | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Compute the total count of active, undismissed overdue alerts directly in PostgreSQL.

        - Executes a lightweight database scalar count query without loading model instances.
        - Strips sorting and eager relationship joins.
        """
        query, _ = AlertService.build_active_alerts_query(reference_time)
        count = (
            db.session.scalar(
                query.order_by(None).statement.with_only_columns(func.count(distinct(Loan.id)))
            )
            or 0
        )
        return {"count": count}, None, 200

    @staticmethod
    def _serialize_dismissal(dismissal: AlertDismissal, is_new: bool = True) -> dict:
        """Serialize an alert dismissal record into a consistent API response."""
        d = dismissal.to_dict()
        return {
            "message": (
                "Overdue alert dismissed successfully."
                if is_new
                else "Overdue alert is already dismissed."
            ),
            "loan_id": d["loan_id"],
            "status": d["status"],
            "dismissed": d["dismissed"],
            "dismissed_at": d["dismissed_at"],
            "dismissed_by_id": d["dismissed_by_id"],
            "dismissal": d,
        }

    @staticmethod
    def dismiss_overdue_alert(
        loan_id: int,
        librarian_id: int,
        reference_time: datetime | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Globally dismiss an active overdue equipment loan alert (Librarian-only).

        - Idempotent: repeated requests return the existing dismissal record (200).
        - Concurrency defense: acquires exclusive row locks on Item first, then Loan.
        - Verifies that loan exists (404).
        - Verifies that loan is currently Issued and overdue at server UTC now (409 if not eligible).
        - Generates dismissal timestamp on server in UTC.
        - Assigns dismissing librarian strictly from authenticated session.
        - Handles race conditions gracefully by catching IntegrityError and recovering existing dismissal.
        """
        if not isinstance(loan_id, int) or loan_id <= 0:
            return (
                None,
                {"error": "Bad Request", "message": "Valid positive integer loan_id is required."},
                400,
            )

        # 1. Fast-path check: if already dismissed, return existing dismissal record idempotently.
        # A retry must remain successful even if the previously dismissed loan has subsequently
        # been Returned or marked Lost.
        existing = db.session.query(AlertDismissal).filter_by(loan_id=loan_id).first()
        if existing:
            return AlertService._serialize_dismissal(existing, is_new=False), None, 200

        # 2. Check if loan exists before acquiring locks
        loan = db.session.get(Loan, loan_id)
        if not loan:
            return None, {"error": "Not Found", "message": "Loan not found."}, 404

        try:
            # 3. Pessimistic locking adhering to Tallyo's lock order: Item first, then Loan
            item = (
                db.session.query(Item)
                .filter_by(id=loan.item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return None, {"error": "Not Found", "message": "Item not found."}, 404

            locked_loan = (
                db.session.query(Loan)
                .filter_by(id=loan_id)
                .with_for_update()
                .first()
            )
            if not locked_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            # 4. Re-check dismissal under lock in case a concurrent request inserted it while waiting
            existing = db.session.query(AlertDismissal).filter_by(loan_id=loan_id).first()
            if existing:
                db.session.commit()
                return AlertService._serialize_dismissal(existing, is_new=False), None, 200

            # 5. Check overdue eligibility under lock
            now = reference_time or datetime.now(UTC)
            if not LoanService.compute_is_overdue(locked_loan, reference_time=now):
                return (
                    None,
                    {
                        "error": "Conflict",
                        "message": "Loan is not currently eligible for overdue alert dismissal.",
                    },
                    409,
                )

            # 6. Create AlertDismissal record
            dismissal = AlertDismissal(
                loan_id=locked_loan.id,
                dismissed_by_id=librarian_id,
                dismissed_at=now,
            )
            db.session.add(dismissal)
            db.session.commit()

            return AlertService._serialize_dismissal(dismissal, is_new=True), None, 200

        except IntegrityError:
            db.session.rollback()
            # If concurrent transaction inserted AlertDismissal, retrieve it and return idempotent success
            existing = db.session.query(AlertDismissal).filter_by(loan_id=loan_id).first()
            if existing:
                return AlertService._serialize_dismissal(existing, is_new=False), None, 200
            return (
                None,
                {"error": "Conflict", "message": "Database integrity conflict occurred."},
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Database error: {exc}"},
                500,
            )
