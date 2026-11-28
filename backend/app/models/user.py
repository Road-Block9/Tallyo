from datetime import UTC, datetime

from flask_login import UserMixin
from sqlalchemy import CheckConstraint

from app import db
from app.models.custodian import item_custodians


class User(UserMixin, db.Model):
    """User account model supporting Librarian and Member roles."""

    __tablename__ = "users"

    id = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="member")
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('librarian', 'member')",
            name="ck_users_role",
        ),
    )

    # Custodian relationship: items for which this librarian is an assigned custodian
    assigned_items = db.relationship(
        "Item",
        secondary=item_custodians,
        back_populates="custodians",
        lazy="dynamic",
    )

    # Lending relationships
    loans = db.relationship("Loan", back_populates="borrower", lazy="dynamic")
    loan_events = db.relationship("LoanEvent", back_populates="actor", lazy="dynamic")
    alert_dismissals = db.relationship(
        "AlertDismissal",
        back_populates="dismissed_by",
        lazy="dynamic",
    )

    def __init__(self, **kwargs):
        kwargs.setdefault("role", "member")
        super().__init__(**kwargs)

    @property
    def is_librarian(self):
        """Check if user holds the librarian role."""
        return self.role == "librarian"

    @property
    def is_member(self):
        """Check if user holds the member role."""
        return self.role == "member"

    def __repr__(self):
        return f"<User {self.id}: {self.email} ({self.role})>"
