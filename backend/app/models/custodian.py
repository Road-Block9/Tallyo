from datetime import UTC, datetime

from app import db

# Association table for many-to-many relationship between items and librarian users
item_custodians = db.Table(
    "item_custodians",
    db.Column(
        "item_id",
        db.BigInteger,
        db.ForeignKey("items.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
    db.Column(
        "user_id",
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        index=True,  # Supabase best practice: index FK column for fast reverse lookups and joins
    ),
    db.Column(
        "assigned_at",
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    ),
)
