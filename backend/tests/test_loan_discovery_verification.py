from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.loan_service import LoanService
from sqlalchemy import event


@pytest.fixture
def verification_app():
    """Application configured for isolated in-memory SQLite testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-loan-verification-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        # Seed standard users
        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.register_member(
            {"email": "member1@tallyo.dev", "password": "Password123!"}
        )
        AuthService.register_member(
            {"email": "member2@tallyo.dev", "password": "Password123!"}
        )

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(verification_app):
    """Test client maintaining session cookies."""
    return verification_app.test_client()


def login_user(client, email, password="Password123!"):
    """Helper to authenticate a user and establish session with CSRF sync."""
    csrf_tok = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_tok},
    )
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def seed_verification_data(verification_app):
    """Seed multi-user items and loans for security, efficiency, and boundary tests."""
    with verification_app.app_context():
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()

        now = datetime.now(UTC)

        i1 = Item(code="CAM-01", title="Secret Projector A", category="AV")
        i2 = Item(code="CAM-02", title="Secret Projector B", category="AV")
        i3 = Item(code="MIC-01", title="Microphone Kit", category="Audio")
        db.session.add_all([i1, i2, i3])
        db.session.commit()

        # Loan 1: mem1, Projector A
        l1 = Loan(
            item_id=i1.id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=5),
            issued_at=now - timedelta(days=4),
            due_date=now + timedelta(days=5),
        )
        # Loan 2: mem2, Projector B
        l2 = Loan(
            item_id=i2.id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=3),
            issued_at=now - timedelta(days=2),
            due_date=now + timedelta(days=2),
        )
        # Loan 3: mem1, Mic
        l3 = Loan(
            item_id=i3.id,
            borrower_id=mem1.id,
            status="requested",
            requested_at=now - timedelta(days=1),
        )
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        return {
            "mem1_id": mem1.id,
            "mem2_id": mem2.id,
            "l1_id": l1.id,
            "l2_id": l2.id,
            "l3_id": l3.id,
        }


# ---------------------------------------------------------------------------
# 1. Security & Ownership Boundary Verification
# ---------------------------------------------------------------------------


def test_member_search_cannot_leak_other_member_loans(verification_app, client):
    """Member search with terms matching another member's item or email never returns other loans."""
    data = seed_verification_data(verification_app)
    login_user(client, "member1@tallyo.dev")

    # Member 1 searches for "Secret Projector" (both mem1 and mem2 have one)
    res = client.get("/api/loans?search=Secret%20Projector")
    assert res.status_code == 200
    body = res.get_json()
    loans = body["loans"]
    assert len(loans) == 1
    assert loans[0]["id"] == data["l1_id"]
    assert loans[0]["borrower_id"] == data["mem1_id"]
    # Total count in pagination must be 1, NOT 2
    assert body["pagination"]["total"] == 1

    # Member 1 searches for "member2" email substring
    res_other = client.get("/api/loans?search=member2")
    assert res_other.status_code == 200
    assert res_other.get_json()["loans"] == []
    assert res_other.get_json()["pagination"]["total"] == 0


def test_sql_injection_search_terms_safely_handled(verification_app, client):
    """Search terms with SQL injection payloads match literally and execute safely."""
    seed_verification_data(verification_app)
    login_user(client, "member1@tallyo.dev")

    injection_terms = [
        "' OR 1=1 --",
        "'; DROP TABLE loans; --",
        "\" OR \"1\"=\"1",
        "' UNION SELECT * FROM users --",
    ]

    for term in injection_terms:
        res = client.get(f"/api/loans?search={term}")
        assert res.status_code == 200
        # Does not dump unauthorized records or crash the database
        assert res.get_json()["loans"] == []
        assert res.get_json()["pagination"]["total"] == 0


# ---------------------------------------------------------------------------
# 2. Query Efficiency Verification (Zero N+1 Queries)
# ---------------------------------------------------------------------------


def test_query_count_is_constant_regardless_of_page_size(verification_app):
    """Query count is exactly 2 queries ($O(1)$) regardless of page size (zero N+1 queries)."""
    with verification_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        mem_id = mem.id

        # Seed 25 items and loans
        for i in range(10, 35):
            it = Item(code=f"EFF-{i}", title=f"Equipment {i}", category="Test")
            db.session.add(it)
            db.session.commit()
            db.session.add(
                Loan(item_id=it.id, borrower_id=mem_id, status="requested")
            )
        db.session.commit()

        # Listen to queries on database engine
        queries = []

        def count_queries(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        event.listen(db.engine, "before_cursor_execute", count_queries)

        # 1. Page size = 5
        db.session.expire_all()
        queries.clear()
        res5, err5, code5 = LoanService.get_loans(
            user_id=mem_id, user_role="member", page=1, page_size=5
        )
        assert err5 is None
        assert code5 == 200
        assert len(res5["loans"]) == 5
        count_for_5 = len(queries)
        assert count_for_5 == 2  # Exactly 1 count query + 1 paginated select query

        # 2. Page size = 20
        db.session.expire_all()
        queries.clear()
        res20, err20, code20 = LoanService.get_loans(
            user_id=mem_id, user_role="member", page=1, page_size=20
        )
        assert err20 is None
        assert code20 == 200
        assert len(res20["loans"]) == 20
        count_for_20 = len(queries)
        assert count_for_20 == 2  # Still exactly 2 queries!

        event.remove(db.engine, "before_cursor_execute", count_queries)


# ---------------------------------------------------------------------------
# 3. Dynamic Overdue Date Boundary Verification
# ---------------------------------------------------------------------------


def test_overdue_filtering_exact_timestamp_boundary(verification_app):
    """Loans due at reference_time are NOT overdue; loans due at reference_time - 1s ARE overdue."""
    with verification_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        item_on_time = Item(code="BND-01", title="Boundary Item 1", category="AV")
        item_overdue = Item(code="BND-02", title="Boundary Item 2", category="AV")
        db.session.add_all([item_on_time, item_overdue])
        db.session.commit()

        ref_time = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)

        # Loan on time: due_date == ref_time
        l_on_time = Loan(
            item_id=item_on_time.id,
            borrower_id=mem.id,
            status="issued",
            requested_at=ref_time - timedelta(days=5),
            issued_at=ref_time - timedelta(days=4),
            due_date=ref_time,
        )
        # Loan overdue: due_date == ref_time - 1 second
        l_overdue = Loan(
            item_id=item_overdue.id,
            borrower_id=mem.id,
            status="issued",
            requested_at=ref_time - timedelta(days=5),
            issued_at=ref_time - timedelta(days=4),
            due_date=ref_time - timedelta(seconds=1),
        )
        db.session.add_all([l_on_time, l_overdue])
        db.session.commit()

        # Query with status='overdue' using fixed reference_time
        res, err, code = LoanService.get_loans(
            user_id=mem.id,
            user_role="member",
            status="overdue",
            reference_time=ref_time,
        )
        assert err is None
        assert code == 200
        loans = res["loans"]
        loan_ids = [l["id"] for l in loans]
        assert l_overdue.id in loan_ids
        assert l_on_time.id not in loan_ids


# ---------------------------------------------------------------------------
# 4. Out-of-Range Pagination Boundary Verification
# ---------------------------------------------------------------------------


def test_extreme_page_number_handled_safely(verification_app, client):
    """Extreme page number (e.g. 1000000) returns 200 with empty loans list without numeric overflow."""
    seed_verification_data(verification_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?page=1000000&page_size=20")
    assert res.status_code == 200
    body = res.get_json()
    assert body["loans"] == []
    meta = body["pagination"]
    assert meta["page"] == 1000000
    assert meta["page_size"] == 20
    assert meta["total"] == 3
    assert meta["total_pages"] == 1
    assert meta["has_next"] is False
    assert meta["has_previous"] is True
