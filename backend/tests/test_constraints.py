import socket
from datetime import UTC, datetime

import pytest
from app import create_app, db
from app.db_check import check_db_connection
from app.models import AlertDismissal, Item, Loan, LoanEvent, User, item_custodians
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError


def postgres_is_live(host="127.0.0.1", port=5432):
    """Fast check whether PostgreSQL port is open and responsive."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            app = create_app("testing")
            with app.app_context():
                success, _ = check_db_connection()
                return success
    except OSError:
        return False


# Mark for tests requiring live PostgreSQL database connection
requires_postgres = pytest.mark.skipif(
    not postgres_is_live(),
    reason="Live PostgreSQL testing database not currently accessible on TEST_DATABASE_URL",
)


@pytest.fixture(scope="module")
def app():
    """Application configured for testing."""
    app = create_app("testing")
    with app.app_context():
        yield app


@pytest.fixture
def db_session(app):
    """Provides a transactional database session rolled back after each test."""
    if not postgres_is_live():
        pytest.skip("PostgreSQL test database is offline")

    connection = db.engine.connect()
    transaction = connection.begin()
    session = db.create_scoped_session(options={"bind": connection, "binds": {}})

    yield session

    session.close()
    transaction.rollback()
    connection.close()


# ---------------------------------------------------------------------------
# Declarative Schema & Constraint Unit Tests (Runs Offline & In-Memory)
# ---------------------------------------------------------------------------


def test_schema_user_constraints_defined(app):
    """Verify check and unique constraints on users table."""
    table = User.__table__
    constraints = {c.name: c for c in table.constraints if hasattr(c, "name") and c.name}
    assert "ck_users_role" in constraints
    assert "role IN ('librarian', 'member')" in str(constraints["ck_users_role"].sqltext)

    email_col = table.columns["email"]
    assert email_col.unique is True or any(
        idx.unique and "email" in [col.name for col in idx.columns]
        for idx in table.indexes
    )


def test_schema_item_constraints_defined(app):
    """Verify unique constraint on items code."""
    table = Item.__table__
    code_col = table.columns["code"]
    assert code_col.unique is True or any(
        idx.unique and "code" in [col.name for col in idx.columns]
        for idx in table.indexes
    )


def test_schema_custodians_composite_pk(app):
    """Verify composite primary key on item_custodians."""
    pk_cols = [c.name for c in item_custodians.primary_key.columns]
    assert set(pk_cols) == {"item_id", "user_id"}


def test_schema_loan_partial_unique_index(app):
    """Verify partial unique index preventing concurrent open loans."""
    table = Loan.__table__
    partial_idx = next(
        (idx for idx in table.indexes if idx.name == "uq_loans_one_open_per_item"),
        None,
    )
    assert partial_idx is not None
    assert partial_idx.unique is True
    assert [col.name for col in partial_idx.columns] == ["item_id"]
    where_sql = str(partial_idx.dialect_options["postgresql"]["where"])
    assert "requested" in where_sql
    assert "issued" in where_sql


def test_schema_loan_events_check_constraint(app):
    """Verify check constraint on loan_events event_type."""
    table = LoanEvent.__table__
    constraints = {c.name: c for c in table.constraints if hasattr(c, "name") and c.name}
    assert "ck_loan_events_event_type" in constraints
    assert "event_type IN ('requested', 'issued', 'returned', 'lost')" in str(
        constraints["ck_loan_events_event_type"].sqltext
    )


def test_schema_alert_dismissals_unique_loan(app):
    """Verify loan_id uniqueness on alert_dismissals."""
    table = AlertDismissal.__table__
    loan_col = table.columns["loan_id"]
    assert loan_col.unique is True


# ---------------------------------------------------------------------------
# Live Database Constraint Verification Tests (Requires PostgreSQL)
# ---------------------------------------------------------------------------


@requires_postgres
def test_live_valid_record_creation(db_session):
    """Verify successful creation of valid records across all six tables."""
    now = datetime.now(UTC)

    # 1. Create librarian and member
    librarian = User(email="lib_valid@tallyo.dev", password_hash="hash1", role="librarian")
    member = User(email="mem_valid@tallyo.dev", password_hash="hash2", role="member")
    db_session.add_all([librarian, member])
    db_session.flush()

    # 2. Create item
    item = Item(title="Projector HD", category="AV", code="PRJ-101")
    db_session.add(item)
    db_session.flush()

    # 3. Assign custodian
    db_session.execute(
        item_custodians.insert().values(item_id=item.id, user_id=librarian.id, assigned_at=now)
    )

    # 4. Create loan
    loan = Loan(item_id=item.id, borrower_id=member.id, status="requested")
    db_session.add(loan)
    db_session.flush()

    # 5. Create loan event
    event = LoanEvent(
        loan_id=loan.id,
        actor_id=member.id,
        event_type="requested",
        notes="Requested for club meeting",
    )
    db_session.add(event)
    db_session.flush()

    # 6. Create alert dismissal
    dismissal = AlertDismissal(loan_id=loan.id, dismissed_by_id=librarian.id)
    db_session.add(dismissal)
    db_session.flush()

    assert loan.id is not None
    assert event.id is not None
    assert dismissal.id is not None


@requires_postgres
def test_live_reject_duplicate_email(db_session):
    """Database rejects duplicate user email addresses."""
    u1 = User(email="dup@tallyo.dev", password_hash="h1", role="member")
    u2 = User(email="dup@tallyo.dev", password_hash="h2", role="librarian")

    db_session.add(u1)
    db_session.flush()

    db_session.add(u2)
    with pytest.raises(IntegrityError):
        db_session.flush()


@requires_postgres
def test_live_reject_invalid_user_role(db_session):
    """Database rejects roles not in ('librarian', 'member')."""
    invalid_user = User(email="invalid_role@tallyo.dev", password_hash="h", role="admin")
    db_session.add(invalid_user)
    with pytest.raises(IntegrityError):
        db_session.flush()


@requires_postgres
def test_live_reject_duplicate_item_code(db_session):
    """Database rejects duplicate item identifying codes, even for different titles."""
    i1 = Item(title="Camera 1", category="Photo", code="CAM-DUP")
    i2 = Item(title="Camera 2", category="Photo", code="CAM-DUP")

    db_session.add(i1)
    db_session.flush()

    db_session.add(i2)
    with pytest.raises(IntegrityError):
        db_session.flush()


@requires_postgres
def test_live_reject_duplicate_custodian(db_session):
    """Database rejects assigning the same custodian twice to the same item."""
    now = datetime.now(UTC)
    u = User(email="lib_cust@tallyo.dev", password_hash="h", role="librarian")
    i = Item(title="Tripod", category="Photo", code="TRP-001")
    db_session.add_all([u, i])
    db_session.flush()

    db_session.execute(
        item_custodians.insert().values(item_id=i.id, user_id=u.id, assigned_at=now)
    )
    with pytest.raises(IntegrityError):
        db_session.execute(
            item_custodians.insert().values(item_id=i.id, user_id=u.id, assigned_at=now)
        )


@requires_postgres
def test_live_reject_multiple_open_loans_partial_index(db_session):
    """Partial unique index rejects two open loans (requested or issued) for the same item."""
    u = User(email="borrower_open@tallyo.dev", password_hash="h", role="member")
    i = Item(title="Audio Kit", category="Audio", code="AUD-OPEN")
    db_session.add_all([u, i])
    db_session.flush()

    # Loan 1: open (requested)
    loan1 = Loan(item_id=i.id, borrower_id=u.id, status="requested")
    db_session.add(loan1)
    db_session.flush()

    # Loan 2: conflicting open loan (requested or issued) -> MUST FAIL
    loan2 = Loan(item_id=i.id, borrower_id=u.id, status="issued")
    db_session.add(loan2)
    with pytest.raises(IntegrityError):
        db_session.flush()


@requires_postgres
def test_live_accept_new_loan_after_terminal_status(db_session):
    """After a previous loan reaches a terminal status (returned/lost), a new loan succeeds."""
    u = User(email="borrower_term@tallyo.dev", password_hash="h", role="member")
    i = Item(title="Lighting Kit", category="Lighting", code="LGT-TERM")
    db_session.add_all([u, i])
    db_session.flush()

    # Loan 1: reaches terminal status (returned)
    loan1 = Loan(item_id=i.id, borrower_id=u.id, status="returned")
    db_session.add(loan1)
    db_session.flush()

    # Loan 2: new open loan on the same item -> MUST SUCCEED
    loan2 = Loan(item_id=i.id, borrower_id=u.id, status="requested")
    db_session.add(loan2)
    db_session.flush()

    assert loan2.id is not None
    assert loan2.status == "requested"


@requires_postgres
def test_live_reject_invalid_loan_status(db_session):
    """Database rejects invalid loan status values."""
    u = User(email="borrower_stat@tallyo.dev", password_hash="h", role="member")
    i = Item(title="Drone", category="Aerial", code="DRN-001")
    db_session.add_all([u, i])
    db_session.flush()

    invalid_loan = Loan(item_id=i.id, borrower_id=u.id, status="borrowed")
    db_session.add(invalid_loan)
    with pytest.raises(IntegrityError):
        db_session.flush()


@requires_postgres
def test_live_reject_duplicate_alert_dismissal(db_session):
    """Database rejects multiple alert dismissals for the same loan."""
    lib = User(email="lib_dism@tallyo.dev", password_hash="h", role="librarian")
    mem = User(email="mem_dism@tallyo.dev", password_hash="h", role="member")
    item = Item(title="Lens 50mm", category="Photo", code="LNS-50")
    db_session.add_all([lib, mem, item])
    db_session.flush()

    loan = Loan(item_id=item.id, borrower_id=mem.id, status="issued")
    db_session.add(loan)
    db_session.flush()

    d1 = AlertDismissal(loan_id=loan.id, dismissed_by_id=lib.id)
    db_session.add(d1)
    db_session.flush()

    d2 = AlertDismissal(loan_id=loan.id, dismissed_by_id=lib.id)
    db_session.add(d2)
    with pytest.raises(IntegrityError):
        db_session.flush()


@requires_postgres
def test_live_audit_event_immutability(db_session):
    """Database trigger prohibits UPDATE and DELETE operations on loan_events."""
    lib = User(email="lib_audit@tallyo.dev", password_hash="h", role="librarian")
    mem = User(email="mem_audit@tallyo.dev", password_hash="h", role="member")
    item = Item(title="Microphone", category="Audio", code="MIC-001")
    db_session.add_all([lib, mem, item])
    db_session.flush()

    loan = Loan(item_id=item.id, borrower_id=mem.id, status="requested")
    db_session.add(loan)
    db_session.flush()

    event = LoanEvent(
        loan_id=loan.id,
        actor_id=mem.id,
        event_type="requested",
        notes="Original audit note",
    )
    db_session.add(event)
    db_session.flush()

    event_id = event.id

    # Attempt 1: UPDATE must be rejected by PostgreSQL trigger
    with pytest.raises(DBAPIError) as exc_update:
        db_session.execute(
            text("UPDATE loan_events SET notes = 'tampered note' WHERE id = :id"),
            {"id": event_id},
        )
    assert "loan_events table is immutable" in str(exc_update.value)

    # Attempt 2: DELETE must be rejected by PostgreSQL trigger
    with pytest.raises(DBAPIError) as exc_delete:
        db_session.execute(
            text("DELETE FROM loan_events WHERE id = :id"),
            {"id": event_id},
        )
    assert "loan_events table is immutable" in str(exc_delete.value)
