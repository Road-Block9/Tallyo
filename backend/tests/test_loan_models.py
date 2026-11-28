from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models import AlertDismissal, Item, Loan, LoanEvent, User


@pytest.fixture(scope="module")
def app():
    """Application fixture configured for testing."""
    app = create_app("testing")
    with app.app_context():
        yield app


def test_all_six_tables_registered_in_metadata(app):
    """Verify all six application tables are registered in SQLAlchemy metadata."""
    table_names = db.metadata.tables.keys()
    assert "users" in table_names
    assert "items" in table_names
    assert "item_custodians" in table_names
    assert "loans" in table_names
    assert "loan_events" in table_names
    assert "alert_dismissals" in table_names


def test_loan_model_attributes_and_defaults(app):
    """Verify Loan model columns, default status, and helper properties."""
    loan = Loan(item_id=1, borrower_id=2)

    assert loan.status == "requested"
    assert loan.is_open is True
    assert loan.is_overdue is False
    assert loan.item_id == 1
    assert loan.borrower_id == 2


def test_loan_computed_overdue_logic(app):
    """Verify computed is_overdue property behaves according to business rules."""
    now = datetime.now(UTC)
    future_date = now + timedelta(days=7)
    past_date = now - timedelta(days=1)

    # 1. Requested loan with past date (should not happen, but not overdue)
    loan_req = Loan(item_id=1, borrower_id=1, status="requested", due_date=past_date)
    assert loan_req.is_overdue is False

    # 2. Issued loan with future due date -> not overdue
    loan_issued_future = Loan(
        item_id=1, borrower_id=1, status="issued", due_date=future_date
    )
    assert loan_issued_future.is_overdue is False

    # 3. Issued loan with past due date -> IS OVERDUE
    loan_overdue = Loan(item_id=1, borrower_id=1, status="issued", due_date=past_date)
    assert loan_overdue.is_overdue is True

    # 4. Returned loan with past due date -> not overdue
    loan_returned = Loan(
        item_id=1, borrower_id=1, status="returned", due_date=past_date
    )
    assert loan_returned.is_overdue is False

    # 5. Lost loan with past due date -> not overdue
    loan_lost = Loan(item_id=1, borrower_id=1, status="lost", due_date=past_date)
    assert loan_lost.is_overdue is False


def test_loan_partial_unique_index_configuration(app):
    """Verify the partial unique index on loans(item_id) WHERE status IN ('requested', 'issued')."""
    table = Loan.__table__
    index_names = [idx.name for idx in table.indexes]
    assert "uq_loans_one_open_per_item" in index_names

    partial_idx = next(
        idx for idx in table.indexes if idx.name == "uq_loans_one_open_per_item"
    )
    assert partial_idx.unique is True
    assert [col.name for col in partial_idx.columns] == ["item_id"]
    # Check that postgresql_where clause exists and covers requested/issued
    where_clause = str(partial_idx.dialect_options["postgresql"]["where"])
    assert "requested" in where_clause
    assert "issued" in where_clause


def test_loan_event_attributes_and_timeline_index(app):
    """Verify LoanEvent model schema, check constraint, and composite timeline index."""
    table = LoanEvent.__table__

    # Check constraints
    constraint_names = [c.name for c in table.constraints if hasattr(c, "name")]
    assert "ck_loan_events_event_type" in constraint_names

    # Check composite timeline index: (loan_id, created_at)
    index_names = [idx.name for idx in table.indexes]
    assert "ix_loan_events_timeline" in index_names

    timeline_idx = next(
        idx for idx in table.indexes if idx.name == "ix_loan_events_timeline"
    )
    col_names = [col.name for col in timeline_idx.columns]
    assert col_names == ["loan_id", "created_at"]


def test_alert_dismissal_uniqueness_on_loan(app):
    """Verify AlertDismissal table enforces uniqueness on loan_id."""
    table = AlertDismissal.__table__
    loan_col = table.columns["loan_id"]

    assert loan_col.unique is True
    assert loan_col.nullable is False


def test_all_relationships_configured(app):
    """Verify relationship navigation across all domain models."""
    assert hasattr(Item, "loans")
    assert hasattr(User, "loans")
    assert hasattr(User, "loan_events")
    assert hasattr(User, "alert_dismissals")
    assert hasattr(Loan, "item")
    assert hasattr(Loan, "borrower")
    assert hasattr(Loan, "events")
    assert hasattr(Loan, "alert_dismissal")
    assert hasattr(LoanEvent, "loan")
    assert hasattr(LoanEvent, "actor")
    assert hasattr(AlertDismissal, "loan")
    assert hasattr(AlertDismissal, "dismissed_by")
