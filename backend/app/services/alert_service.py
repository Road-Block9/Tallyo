from datetime import UTC, datetime

from app import db
from app.models.loan import Loan
from sqlalchemy import distinct, func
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
