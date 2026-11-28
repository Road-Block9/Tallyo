from datetime import UTC, datetime

from app import db


class AlertDismissal(db.Model):
    """Tracks global dismissal of an overdue alert for a specific loan."""

    __tablename__ = "alert_dismissals"

    id = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    loan_id = db.Column(
        db.BigInteger,
        db.ForeignKey("loans.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    dismissed_by_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    dismissed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    # Relationships
    loan = db.relationship("Loan", back_populates="alert_dismissal")
    dismissed_by = db.relationship("User", back_populates="alert_dismissals")

    def to_dict(self):
        """Serialize alert dismissal record to dictionary."""
        dt = (
            self.dismissed_at
            if self.dismissed_at.tzinfo is not None
            else self.dismissed_at.replace(tzinfo=UTC)
        )
        return {
            "id": self.id,
            "loan_id": self.loan_id,
            "dismissed_by_id": self.dismissed_by_id,
            "dismissed_at": dt.isoformat(),
            "status": "dismissed",
            "dismissed": True,
        }

    def __repr__(self):
        return f"<AlertDismissal {self.id}: Loan {self.loan_id} dismissed by User {self.dismissed_by_id}>"
