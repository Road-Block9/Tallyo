"""Initial database schema with six tables, constraints, partial index, and audit immutability trigger.

Revision ID: 001_initial_schema
Revises: None
Create Date: 2026-11-28 13:08:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # 1. users table
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), server_default="member", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('librarian', 'member')", name="ck_users_role"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    # 2. items table
    op.create_table(
        "items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_items_code"), "items", ["code"], unique=True)
    op.create_index(op.f("ix_items_title"), "items", ["title"], unique=False)
    op.create_index(op.f("ix_items_category"), "items", ["category"], unique=False)
    op.create_index(op.f("ix_items_is_archived"), "items", ["is_archived"], unique=False)

    # 3. item_custodians table
    op.create_table(
        "item_custodians",
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("item_id", "user_id"),
    )
    op.create_index(op.f("ix_item_custodians_user_id"), "item_custodians", ["user_id"], unique=False)

    # 4. loans table
    op.create_table(
        "loans",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("borrower_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="requested", nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lost_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('requested', 'issued', 'returned', 'lost')", name="ck_loans_status"),
        sa.ForeignKeyConstraint(["borrower_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_loans_borrower_id"), "loans", ["borrower_id"], unique=False)
    op.create_index(op.f("ix_loans_item_id"), "loans", ["item_id"], unique=False)
    op.create_index(op.f("ix_loans_status"), "loans", ["status"], unique=False)
    op.create_index(op.f("ix_loans_due_date"), "loans", ["due_date"], unique=False)

    # PostgreSQL partial unique index: maximum one open loan per item
    op.create_index(
        "uq_loans_one_open_per_item",
        "loans",
        ["item_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('requested', 'issued')"),
    )

    # 5. loan_events table
    op.create_table(
        "loan_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("loan_id", sa.BigInteger(), nullable=False),
        sa.Column("actor_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("event_type IN ('requested', 'issued', 'returned', 'lost')", name="ck_loan_events_event_type"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["loan_id"], ["loans.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_loan_events_actor_id"), "loan_events", ["actor_id"], unique=False)
    op.create_index(op.f("ix_loan_events_loan_id"), "loan_events", ["loan_id"], unique=False)
    op.create_index("ix_loan_events_timeline", "loan_events", ["loan_id", "created_at"], unique=False)

    # Database-level immutability: trigger preventing UPDATE and DELETE on loan_events
    op.execute("""
        CREATE OR REPLACE FUNCTION prevent_loan_events_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'loan_events table is immutable; updates and deletes are prohibited';
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        CREATE TRIGGER trg_loan_events_immutable
        BEFORE UPDATE OR DELETE ON loan_events
        FOR EACH ROW
        EXECUTE FUNCTION prevent_loan_events_modification();
    """)

    # 6. alert_dismissals table
    op.create_table(
        "alert_dismissals",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("loan_id", sa.BigInteger(), nullable=False),
        sa.Column("dismissed_by_id", sa.BigInteger(), nullable=False),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dismissed_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["loan_id"], ["loans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("loan_id", name="uq_alert_dismissals_loan_id"),
    )
    op.create_index(op.f("ix_alert_dismissals_dismissed_by_id"), "alert_dismissals", ["dismissed_by_id"], unique=False)
    op.create_index(op.f("ix_alert_dismissals_loan_id"), "alert_dismissals", ["loan_id"], unique=True)


def downgrade():
    # 1. Remove audit immutability trigger and function
    op.execute("DROP TRIGGER IF EXISTS trg_loan_events_immutable ON loan_events;")
    op.execute("DROP FUNCTION IF EXISTS prevent_loan_events_modification();")

    # 2. Drop alert_dismissals
    op.drop_index(op.f("ix_alert_dismissals_loan_id"), table_name="alert_dismissals")
    op.drop_index(op.f("ix_alert_dismissals_dismissed_by_id"), table_name="alert_dismissals")
    op.drop_table("alert_dismissals")

    # 3. Drop loan_events
    op.drop_index("ix_loan_events_timeline", table_name="loan_events")
    op.drop_index(op.f("ix_loan_events_loan_id"), table_name="loan_events")
    op.drop_index(op.f("ix_loan_events_actor_id"), table_name="loan_events")
    op.drop_table("loan_events")

    # 4. Drop loans
    op.drop_index("uq_loans_one_open_per_item", table_name="loans", postgresql_where=sa.text("status IN ('requested', 'issued')"))
    op.drop_index(op.f("ix_loans_due_date"), table_name="loans")
    op.drop_index(op.f("ix_loans_status"), table_name="loans")
    op.drop_index(op.f("ix_loans_item_id"), table_name="loans")
    op.drop_index(op.f("ix_loans_borrower_id"), table_name="loans")
    op.drop_table("loans")

    # 5. Drop item_custodians
    op.drop_index(op.f("ix_item_custodians_user_id"), table_name="item_custodians")
    op.drop_table("item_custodians")

    # 6. Drop items
    op.drop_index(op.f("ix_items_is_archived"), table_name="items")
    op.drop_index(op.f("ix_items_category"), table_name="items")
    op.drop_index(op.f("ix_items_title"), table_name="items")
    op.drop_index(op.f("ix_items_code"), table_name="items")
    op.drop_table("items")

    # 7. Drop users
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
