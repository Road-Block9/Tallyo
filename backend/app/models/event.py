from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, Index

from app import db


class LoanEvent(db.Model):
    """Immutable audit trail event for loan lifecycle transitions."""

    __tablename__ = "loan_events"

    id = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    loan_id = db.Column(
        db.BigInteger,
        db.ForeignKey("loans.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    actor_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    event_type = db.Column(
        db.String(20),
        nullable=False,
    )
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('requested', 'issued', 'returned', 'lost')",
            name="ck_loan_events_event_type",
        ),
        # Composite index for fast chronological timeline retrieval per loan
        Index(
            "ix_loan_events_timeline",
            "loan_id",
            "created_at",
        ),
    )

    # Relationships
    loan = db.relationship("Loan", back_populates="events")
    actor = db.relationship("User", back_populates="loan_events")

    def __repr__(self):
        return f"<LoanEvent {self.id}: Loan {self.loan_id} - {self.event_type} by User {self.actor_id}>"
