from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, Index, text

from app import db


class Loan(db.Model):
    """Loan model tracking equipment lending lifecycle."""

    __tablename__ = "loans"

    id = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    item_id = db.Column(
        db.BigInteger,
        db.ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    borrower_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status = db.Column(
        db.String(20),
        nullable=False,
        default="requested",
        index=True,
    )
    requested_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    issued_at = db.Column(db.DateTime(timezone=True), nullable=True)
    due_date = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    returned_at = db.Column(db.DateTime(timezone=True), nullable=True)
    lost_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('requested', 'issued', 'returned', 'lost')",
            name="ck_loans_status",
        ),
        # Partial unique index enforcing max 1 open loan per item in PostgreSQL
        Index(
            "uq_loans_one_open_per_item",
            "item_id",
            unique=True,
            postgresql_where=text("status IN ('requested', 'issued')"),
        ),
    )

    # Relationships
    item = db.relationship("Item", back_populates="loans")
    borrower = db.relationship("User", back_populates="loans")
    events = db.relationship(
        "LoanEvent",
        back_populates="loan",
        lazy="dynamic",
        order_by="LoanEvent.created_at.asc()",
    )
    alert_dismissal = db.relationship(
        "AlertDismissal",
        back_populates="loan",
        uselist=False,
    )

    def __init__(self, **kwargs):
        kwargs.setdefault("status", "requested")
        super().__init__(**kwargs)

    @property
    def is_overdue(self):
        """Computed overdue condition: True when Issued and due_date has passed."""
        if self.status != "issued" or not self.due_date:
            return False
        return self.due_date < datetime.now(UTC)

    @property
    def is_open(self):
        """True if the loan is in an active non-terminal state (requested or issued)."""
        return self.status in ("requested", "issued")

    def __repr__(self):
        return f"<Loan {self.id}: Item {self.item_id} -> User {self.borrower_id} ({self.status})>"
