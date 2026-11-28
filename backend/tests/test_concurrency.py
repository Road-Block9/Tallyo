import concurrent.futures
import os
import socket
import tempfile
import threading
from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.db_check import check_db_connection
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.item_service import ItemService
from app.services.loan_service import LoanService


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


requires_postgres = pytest.mark.skipif(
    not postgres_is_live(),
    reason="Live PostgreSQL testing database not currently accessible on TEST_DATABASE_URL",
)


# ---------------------------------------------------------------------------
# Offline Partial Index Storage Concurrency Tests (Runs on SQLite & PostgreSQL)
# ---------------------------------------------------------------------------


@pytest.fixture
def wal_app():
    """Application configured with a file-backed SQLite database in WAL mode."""
    temp_dir = tempfile.mkdtemp()
    temp_db_path = os.path.join(temp_dir, "wal_concurrency.db")
    db_uri = f"sqlite:///{temp_db_path}"

    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": db_uri,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-wal-concurrency-secret",
        "SQLALCHEMY_ENGINE_OPTIONS": {
            "connect_args": {"timeout": 15},
        },
    }

    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()
        with db.engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA journal_mode=WAL;")

        AuthService.create_librarian("lib1@tallyo.dev", "Password123!")
        AuthService.create_librarian("lib2@tallyo.dev", "Password123!")
        AuthService.register_member({"email": "mem1@tallyo.dev", "password": "Password123!"})
        AuthService.register_member({"email": "mem2@tallyo.dev", "password": "Password123!"})

    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    for ext in ["", "-wal", "-shm"]:
        fpath = temp_db_path + ext
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except OSError:
                pass
    try:
        os.rmdir(temp_dir)
    except OSError:
        pass


def test_concurrent_member_loan_requests_partial_index(wal_app):
    """Storage-level partial unique index independently serializes concurrent loan requests."""
    with wal_app.app_context():
        item = Item(title="DSLR Camera", category="AV", code="WAL-REQ-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        m1 = User.query.filter_by(email="mem1@tallyo.dev").first().id
        m2 = User.query.filter_by(email="mem2@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = []

    def make_request(user_id):
        with wal_app.app_context():
            barrier.wait(timeout=5)
            loan_dict, err_dict, status_code = LoanService.request_loan(
                user_id=user_id,
                user_role="member",
                data={"item_id": item_id},
            )
            results.append((status_code, loan_dict, err_dict))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(make_request, m1)
        f2 = executor.submit(make_request, m2)
        concurrent.futures.wait([f1, f2], timeout=10)

    status_codes = sorted([r[0] for r in results])
    assert status_codes == [201, 409]

    with wal_app.app_context():
        loans = Loan.query.filter_by(item_id=item_id).all()
        assert len(loans) == 1
        assert loans[0].status == "requested"

        events = LoanEvent.query.filter_by(loan_id=loans[0].id).all()
        assert len(events) == 1
        assert events[0].event_type == "requested"


def test_concurrent_direct_loan_creation_partial_index(wal_app):
    """Storage-level partial unique index prevents duplicate direct loan issuances."""
    with wal_app.app_context():
        item = Item(title="Audio Mixer", category="Audio", code="WAL-DIR-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id
        m1_id = User.query.filter_by(email="mem1@tallyo.dev").first().id
        m2_id = User.query.filter_by(email="mem2@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = []

    def create_direct(lib_id, borrower_id):
        with wal_app.app_context():
            barrier.wait(timeout=5)
            payload = {
                "item_id": item_id,
                "borrower_id": borrower_id,
                "due_date": "2030-12-31T18:00:00Z",
                "notes": f"Issued by librarian {lib_id}",
            }
            loan_dict, err_dict, status_code = LoanService.create_direct_loan(
                librarian_id=lib_id,
                data=payload,
            )
            results.append((status_code, loan_dict, err_dict))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(create_direct, lib1_id, m1_id)
        f2 = executor.submit(create_direct, lib2_id, m2_id)
        concurrent.futures.wait([f1, f2], timeout=10)

    status_codes = sorted([r[0] for r in results])
    assert status_codes == [201, 409]

    with wal_app.app_context():
        loans = Loan.query.filter_by(item_id=item_id).all()
        assert len(loans) == 1
        assert loans[0].status == "issued"

        events = LoanEvent.query.filter_by(loan_id=loans[0].id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 2
        assert events[0].event_type == "requested"
        assert events[1].event_type == "issued"


# ---------------------------------------------------------------------------
# Dedicated Live PostgreSQL Concurrency Test Suite
# ---------------------------------------------------------------------------


@pytest.fixture
def postgres_app():
    """Application configured with the dedicated PostgreSQL testing database."""
    if not postgres_is_live():
        pytest.skip("PostgreSQL test database is offline")

    app = create_app("testing")
    with app.app_context():
        # Seed standard users if not already present
        if not User.query.filter_by(email="live_lib1@tallyo.dev").first():
            AuthService.create_librarian("live_lib1@tallyo.dev", "Password123!")
            AuthService.create_librarian("live_lib2@tallyo.dev", "Password123!")
            AuthService.register_member({"email": "live_mem1@tallyo.dev", "password": "Password123!"})
            AuthService.register_member({"email": "live_mem2@tallyo.dev", "password": "Password123!"})
    yield app


@requires_postgres
def test_live_concurrent_member_loan_requests(postgres_app):
    """Scenario 1: Two Members simultaneously request the same available item on PostgreSQL.

    Expected Outcome:
    - Row-level lock (SELECT FOR UPDATE) on Item serializes the transactions.
    - Exactly one request succeeds with HTTP 201 Created.
    - The other request is rejected with HTTP 409 Conflict.
    - Exactly one open loan exists for the item.
    - Exactly one 'requested' LoanEvent audit record exists.
    """
    with postgres_app.app_context():
        item = Item(title="Live Camera", category="AV", code="LIVE-REQ-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        m1_id = User.query.filter_by(email="live_mem1@tallyo.dev").first().id
        m2_id = User.query.filter_by(email="live_mem2@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = []

    def make_request(user_id):
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            loan_dict, err_dict, status_code = LoanService.request_loan(
                user_id=user_id,
                user_role="member",
                data={"item_id": item_id},
            )
            results.append((status_code, loan_dict, err_dict))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(make_request, m1_id)
        f2 = executor.submit(make_request, m2_id)
        concurrent.futures.wait([f1, f2], timeout=10)

    status_codes = sorted([r[0] for r in results])
    assert status_codes == [201, 409]

    with postgres_app.app_context():
        loans = Loan.query.filter_by(item_id=item_id).all()
        assert len(loans) == 1
        assert loans[0].status == "requested"

        events = LoanEvent.query.filter_by(loan_id=loans[0].id).all()
        assert len(events) == 1
        assert events[0].event_type == "requested"


@requires_postgres
def test_live_concurrent_direct_loan_creation(postgres_app):
    """Scenario 2: Two Librarians simultaneously create directly issued loans on PostgreSQL.

    Expected Outcome:
    - Row-level lock on Item serializes the operations.
    - Exactly one operation succeeds with HTTP 201 Created.
    - The other operation is rejected with HTTP 409 Conflict.
    - No duplicate open loans exist.
    - Only the successful operation produces audit events (exactly 2 events: requested & issued).
    """
    with postgres_app.app_context():
        item = Item(title="Live Audio Mixer", category="Audio", code="LIVE-DIR-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        lib1_id = User.query.filter_by(email="live_lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="live_lib2@tallyo.dev").first().id
        m1_id = User.query.filter_by(email="live_mem1@tallyo.dev").first().id
        m2_id = User.query.filter_by(email="live_mem2@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = []

    def create_direct(lib_id, borrower_id):
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            payload = {
                "item_id": item_id,
                "borrower_id": borrower_id,
                "due_date": "2030-12-31T18:00:00Z",
                "notes": f"Issued by librarian {lib_id}",
            }
            loan_dict, err_dict, status_code = LoanService.create_direct_loan(
                librarian_id=lib_id,
                data=payload,
            )
            results.append((status_code, loan_dict, err_dict))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(create_direct, lib1_id, m1_id)
        f2 = executor.submit(create_direct, lib2_id, m2_id)
        concurrent.futures.wait([f1, f2], timeout=10)

    status_codes = sorted([r[0] for r in results])
    assert status_codes == [201, 409]

    with postgres_app.app_context():
        loans = Loan.query.filter_by(item_id=item_id).all()
        assert len(loans) == 1
        assert loans[0].status == "issued"

        events = LoanEvent.query.filter_by(loan_id=loans[0].id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 2
        assert events[0].event_type == "requested"
        assert events[1].event_type == "issued"


@requires_postgres
def test_live_concurrent_loan_issuance(postgres_app):
    """Scenario 3: Two Librarians simultaneously attempt to issue the same Requested loan on PostgreSQL.

    Expected Outcome:
    - Hierarchical row lock (Item then Loan) serializes the transactions.
    - Exactly one issuance succeeds with HTTP 200 OK.
    - The other fails with HTTP 409 Conflict ('already been issued').
    - The final loan status is 'issued'.
    - Exactly one 'issued' LoanEvent audit record exists.
    """
    with postgres_app.app_context():
        item = Item(title="Live Light", category="Lighting", code="LIVE-ISS-01")
        m1 = User.query.filter_by(email="live_mem1@tallyo.dev").first()
        db.session.add(item)
        db.session.commit()

        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="requested",
            requested_at=datetime.now(UTC),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

        lib1_id = User.query.filter_by(email="live_lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="live_lib2@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = []

    def issue(lib_id):
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            payload = {
                "due_date": "2030-12-31T18:00:00Z",
                "notes": f"Issued by {lib_id}",
            }
            loan_dict, err_dict, status_code = LoanService.issue_loan(
                loan_id=loan_id,
                librarian_id=lib_id,
                data=payload,
            )
            results.append((status_code, loan_dict, err_dict))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(issue, lib1_id)
        f2 = executor.submit(issue, lib2_id)
        concurrent.futures.wait([f1, f2], timeout=10)

    status_codes = sorted([r[0] for r in results])
    assert status_codes == [200, 409]

    with postgres_app.app_context():
        checked_loan = db.session.get(Loan, loan_id)
        assert checked_loan.status == "issued"

        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 1
        assert events[0].event_type == "issued"


@requires_postgres
def test_live_concurrent_return_and_lost_operations(postgres_app):
    """Scenario 4: Two Librarians simultaneously return and mark Lost on PostgreSQL.

    Expected Outcome:
    - Row-level locking on Item then Loan serializes the transitions.
    - Exactly one terminal transition succeeds with HTTP 200 OK.
    - The other fails with HTTP 400 Bad Request.
    - The final loan status is consistent with the successful operation.
    - Item archival status strictly matches the winning transition.
    - No conflicting terminal audit events exist.
    """
    with postgres_app.app_context():
        item = Item(title="Live Tripod", category="Photo", code="LIVE-TERM-01")
        m1 = User.query.filter_by(email="live_mem1@tallyo.dev").first()
        db.session.add(item)
        db.session.commit()

        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=now,
            issued_at=now,
            due_date=now + timedelta(days=7),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id
        item_id = item.id

        lib1_id = User.query.filter_by(email="live_lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="live_lib2@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = {}

    def do_return():
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            loan_dict, err_dict, code = LoanService.return_loan(
                loan_id=loan_id,
                librarian_id=lib1_id,
                data={"notes": "Returned on time."},
            )
            results["return"] = (code, loan_dict, err_dict)

    def do_lost():
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            loan_dict, err_dict, code = LoanService.mark_loan_lost(
                loan_id=loan_id,
                librarian_id=lib2_id,
                data={"notes": "Reported lost in field."},
            )
            results["lost"] = (code, loan_dict, err_dict)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(do_return)
        f2 = executor.submit(do_lost)
        concurrent.futures.wait([f1, f2], timeout=10)

    return_code = results["return"][0]
    lost_code = results["lost"][0]

    assert (return_code == 200 and lost_code == 400) or (return_code == 400 and lost_code == 200)

    with postgres_app.app_context():
        final_loan = db.session.get(Loan, loan_id)
        final_item = db.session.get(Item, item_id)
        events = LoanEvent.query.filter_by(loan_id=loan_id).all()

        if return_code == 200:
            assert final_loan.status == "returned"
            assert final_item.is_archived is False
            assert len(events) == 1
            assert events[0].event_type == "returned"
        else:
            assert final_loan.status == "lost"
            assert final_item.is_archived is True
            assert len(events) == 1
            assert events[0].event_type == "lost"


@requires_postgres
def test_live_concurrent_archive_and_loan_request(postgres_app):
    """Scenario 5: A Librarian archives an item while a Member requests it on PostgreSQL.

    Expected Outcome:
    - Consistent Item lock ordering serializes the operations.
    - If loan request succeeds first (201), manual archival is rejected (400).
    - If archival succeeds first (200), loan request is rejected (400).
    - In neither case can an archived item acquire an open loan.
    """
    with postgres_app.app_context():
        item = Item(title="Live Monitor", category="AV", code="LIVE-ARCH-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        m1_id = User.query.filter_by(email="live_mem1@tallyo.dev").first().id

    barrier = threading.Barrier(2)
    results = {}

    def do_archive():
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            item_dict, err_dict, code, _ = ItemService.archive_item(item_id=item_id)
            results["archive"] = (code, item_dict, err_dict)

    def do_request():
        with postgres_app.app_context():
            barrier.wait(timeout=5)
            loan_dict, err_dict, code = LoanService.request_loan(
                user_id=m1_id,
                user_role="member",
                data={"item_id": item_id},
            )
            results["request"] = (code, loan_dict, err_dict)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(do_archive)
        f2 = executor.submit(do_request)
        concurrent.futures.wait([f1, f2], timeout=10)

    arch_code = results["archive"][0]
    req_code = results["request"][0]

    with postgres_app.app_context():
        final_item = db.session.get(Item, item_id)
        open_loans = (
            Loan.query.filter(
                Loan.item_id == item_id,
                Loan.status.in_(["requested", "issued"]),
            ).all()
        )

        if arch_code == 200:
            assert req_code == 400
            assert final_item.is_archived is True
            assert len(open_loans) == 0
        else:
            assert req_code == 201
            assert arch_code == 400
            assert final_item.is_archived is False
            assert len(open_loans) == 1
