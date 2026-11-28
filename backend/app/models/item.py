from datetime import UTC, datetime

from app import db
from app.models.custodian import item_custodians


class Item(db.Model):
    """Catalogue equipment item model."""

    __tablename__ = "items"

    id = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    title = db.Column(db.String(255), nullable=False, index=True)
    category = db.Column(db.String(100), nullable=False, index=True)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, index=True)
    archived_at = db.Column(db.DateTime(timezone=True), nullable=True)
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

    # Custodian relationship: librarians assigned as custodians of this item
    custodians = db.relationship(
        "User",
        secondary=item_custodians,
        back_populates="assigned_items",
        lazy="dynamic",
    )

    # Loan history relationship (preserves historical loan records upon archival)
    loans = db.relationship("Loan", back_populates="item", lazy="dynamic")

    def __init__(self, **kwargs):
        kwargs.setdefault("is_archived", False)
        super().__init__(**kwargs)

    def archive(self):
        """Marks the catalogue item as archived with timestamp."""
        self.is_archived = True
        self.archived_at = datetime.now(UTC)

    def restore(self):
        """Restores an archived catalogue item."""
        self.is_archived = False
        self.archived_at = None

    def __repr__(self):
        status = "archived" if self.is_archived else "active"
        return f"<Item {self.id}: {self.code} - {self.title} ({status})>"
