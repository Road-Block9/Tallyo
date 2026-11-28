from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.loan_service import LoanService


@pytest.fixture
def search_app():
    """Application configured for isolated in-memory SQLite testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-loan-search-secret-key",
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
        AuthService.register_member(
            {"email": "special_user@tallyo.dev", "password": "Password123!"}
        )

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(search_app):
    """Test client maintaining session cookies."""
    return search_app.test_client()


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


def seed_test_data(search_app):
    """Seed catalog items and loans across various states."""
    with search_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()
        mem_special = User.query.filter_by(email="special_user@tallyo.dev").first()

        # Items
        item_sony = Item(code="CAM-01", title="Sony Alpha A7 IV", category="AV")
        item_canon = Item(code="CAM-02", title="Canon EOS R5", category="AV")
        item_mic = Item(code="MIC-01", title="Rode Wireless Pro", category="Audio")
        item_special = Item(code="SPE-01", title="100% Special_Kit [Rare]", category="Misc")
        item_archived = Item(
            code="ARC-01",
            title="Old Projector",
            category="AV",
            is_archived=True,
            archived_at=datetime.now(UTC),
        )

        db.session.add_all([item_sony, item_canon, item_mic, item_special, item_archived])
        db.session.commit()

        now = datetime.now(UTC)
        past_due = now - timedelta(days=2)
        future_due = now + timedelta(days=5)

        # Loan 1: Member 1, Sony Camera, Requested
        l1 = Loan(
            item_id=item_sony.id,
            borrower_id=mem1.id,
            status="requested",
            requested_at=now - timedelta(days=10),
        )
        # Loan 2: Member 1, Canon Camera, Issued (Active, not overdue)
        l2 = Loan(
            item_id=item_canon.id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=5),
            issued_at=now - timedelta(days=4),
            due_date=future_due,
        )
        # Loan 3: Member 2, Mic, Issued (Overdue)
        l3 = Loan(
            item_id=item_mic.id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=8),
            issued_at=now - timedelta(days=7),
            due_date=past_due,
        )
        # Loan 4: Member 2, Archived Projector, Returned
        l4 = Loan(
            item_id=item_archived.id,
            borrower_id=mem2.id,
            status="returned",
            requested_at=now - timedelta(days=20),
            issued_at=now - timedelta(days=19),
            due_date=now - timedelta(days=12),
            returned_at=now - timedelta(days=13),
        )
        # Loan 5: Member 1, Special Item, Lost
        l5 = Loan(
            item_id=item_special.id,
            borrower_id=mem_special.id,
            status="lost",
            requested_at=now - timedelta(days=15),
            issued_at=now - timedelta(days=14),
            due_date=now - timedelta(days=7),
            lost_at=now - timedelta(days=6),
        )

        db.session.add_all([l1, l2, l3, l4, l5])
        db.session.commit()

        return {
            "lib_id": lib.id,
            "mem1_id": mem1.id,
            "mem2_id": mem2.id,
            "mem_special_id": mem_special.id,
            "item_sony_id": item_sony.id,
            "item_canon_id": item_canon.id,
            "item_mic_id": item_mic.id,
            "item_special_id": item_special.id,
            "item_archived_id": item_archived.id,
            "l1_id": l1.id,
            "l2_id": l2.id,
            "l3_id": l3.id,
            "l4_id": l4.id,
            "l5_id": l5.id,
        }


# ---------------------------------------------------------------------------
# Unauthenticated and Authorization Scoping Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_loan_listing_returns_401(client):
    """Unauthenticated access to GET /api/loans with query parameters returns 401."""
    res = client.get("/api/loans?search=camera&status=issued")
    assert res.status_code == 401
    assert res.get_json()["error"] == "Unauthorized"


def test_member_only_sees_own_loans_in_search(search_app, client):
    """Members can only see their own loans regardless of search parameter."""
    data = seed_test_data(search_app)
    login_user(client, "member1@tallyo.dev")

    # Member 1 searches without filter -> only sees their loans (l1, l2)
    res = client.get("/api/loans")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 2
    loan_ids = {l["id"] for l in loans}
    assert loan_ids == {data["l1_id"], data["l2_id"]}


def test_librarian_sees_all_loans(search_app, client):
    """Librarians see all loans across all members by default."""
    data = seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 5
    loan_ids = {l["id"] for l in loans}
    assert loan_ids == {data["l1_id"], data["l2_id"], data["l3_id"], data["l4_id"], data["l5_id"]}


# ---------------------------------------------------------------------------
# Search Parameter Tests
# ---------------------------------------------------------------------------


def test_search_by_item_title_case_insensitive(search_app, client):
    """Search by item title matches partial, case-insensitive strings."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    # Lowercase search
    res = client.get("/api/loans?search=sony")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert "Sony" in loans[0]["item"]["title"]

    # Uppercase search
    res = client.get("/api/loans?search=ALPHA")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert "Sony Alpha" in loans[0]["item"]["title"]


def test_search_by_borrower_email_case_insensitive(search_app, client):
    """Search by borrower email matches partial, case-insensitive strings."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    # Search for member2
    res = client.get("/api/loans?search=MEMBER2")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 2  # l3 (Mic) and l4 (Projector)
    for l in loans:
        assert l["borrower"]["email"] == "member2@tallyo.dev"


def test_search_whitespace_trimming_and_empty_query(search_app, client):
    """Whitespace in search query is trimmed, and empty string acts as no search filter."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    # Whitespace padded
    res = client.get("/api/loans?search=%20%20Canon%20%20")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert "Canon" in loans[0]["item"]["title"]

    # All whitespace
    res_empty = client.get("/api/loans?search=%20%20%20")
    assert res_empty.status_code == 200
    assert len(res_empty.get_json()["loans"]) == 5


def test_search_length_limit_exceeded_returns_400(client):
    """Search query exceeding 100 characters returns 400 Bad Request."""
    login_user(client, "librarian@tallyo.dev")
    long_term = "a" * 101
    res = client.get(f"/api/loans?search={long_term}")
    assert res.status_code == 400
    data = res.get_json()
    assert data["error"] == "Bad Request"
    assert "100 characters" in data["message"]


def test_search_sql_wildcard_escaping(search_app, client):
    """Search queries with % and _ are escaped and match literally, not as wildcard patterns."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    # Search for "100%" (should match "100% Special_Kit", but not every title)
    res = client.get("/api/loans?search=100%")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert loans[0]["item"]["title"] == "100% Special_Kit [Rare]"

    # Search for "Special_" (should match "Special_Kit", underscore as literal)
    res_under = client.get("/api/loans?search=Special_")
    assert res_under.status_code == 200
    loans_under = res_under.get_json()["loans"]
    assert len(loans_under) == 1
    assert loans_under[0]["item"]["title"] == "100% Special_Kit [Rare]"

    # Search for "_user@" in borrower email (escaped underscore should match "special_user@")
    res_email = client.get("/api/loans?search=_user@")
    assert res_email.status_code == 200
    loans_email = res_email.get_json()["loans"]
    assert len(loans_email) == 1
    assert loans_email[0]["borrower"]["email"] == "special_user@tallyo.dev"


# ---------------------------------------------------------------------------
# Status Parameter Tests
# ---------------------------------------------------------------------------


def test_filter_by_stored_statuses(search_app, client):
    """Filter by valid stored statuses (requested, issued, returned, lost)."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    # requested
    res_req = client.get("/api/loans?status=REQUESTED")
    assert res_req.status_code == 200
    loans_req = res_req.get_json()["loans"]
    assert len(loans_req) == 1
    assert loans_req[0]["status"] == "requested"

    # returned
    res_ret = client.get("/api/loans?status=returned")
    assert res_ret.status_code == 200
    loans_ret = res_ret.get_json()["loans"]
    assert len(loans_ret) == 1
    assert loans_ret[0]["status"] == "returned"

    # lost
    res_lost = client.get("/api/loans?status=lost")
    assert res_lost.status_code == 200
    loans_lost = res_lost.get_json()["loans"]
    assert len(loans_lost) == 1
    assert loans_lost[0]["status"] == "lost"


def test_filter_by_issued_includes_overdue_loans(search_app, client):
    """Filtering by status=issued includes both regular issued loans and overdue loans."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?status=issued")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 2  # l2 (active) and l3 (overdue)
    for l in loans:
        assert l["status"] == "issued"
    overdue_flags = {l["is_overdue"] for l in loans}
    assert overdue_flags == {True, False}


def test_filter_by_derived_overdue_status(search_app, client):
    """Filtering by status=overdue returns only loans where status='issued' and due_date < now."""
    data = seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?status=OVERDUE")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    overdue_loan = loans[0]
    assert overdue_loan["id"] == data["l3_id"]
    # Stored status remains 'issued', but is_overdue is True
    assert overdue_loan["status"] == "issued"
    assert overdue_loan["is_overdue"] is True


def test_filter_by_invalid_status_returns_400(client):
    """Filtering by an unknown or invalid status returns 400 Bad Request."""
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?status=pending")
    assert res.status_code == 400
    data = res.get_json()
    assert data["error"] == "Bad Request"
    assert "Invalid status filter" in data["message"]
    assert "requested, issued, returned, lost, overdue" in data["message"]


# ---------------------------------------------------------------------------
# Item ID Parameter Tests
# ---------------------------------------------------------------------------


def test_filter_by_valid_item_id(search_app, client):
    """Filter by valid item_id returns only loans for that specific item."""
    data = seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get(f"/api/loans?item_id={data['item_sony_id']}")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert loans[0]["item_id"] == data["item_sony_id"]


def test_filter_by_archived_item_id(search_app, client):
    """Filtering by an archived item_id returns its loan history."""
    data = seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get(f"/api/loans?item_id={data['item_archived_id']}")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert loans[0]["id"] == data["l4_id"]


def test_filter_by_nonexistent_item_id_returns_empty_list(client):
    """Filtering by a nonexistent item_id returns an empty loans list with 200 OK."""
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?item_id=999999")
    assert res.status_code == 200
    assert res.get_json()["loans"] == []


def test_filter_by_invalid_item_id_returns_400(client):
    """Non-integer, negative, or zero item_id returns 400 Bad Request."""
    login_user(client, "librarian@tallyo.dev")

    for bad_id in ["abc", "-1", "0", "1.5"]:
        res = client.get(f"/api/loans?item_id={bad_id}")
        assert res.status_code == 400
        assert res.get_json()["error"] == "Bad Request"
        assert "Invalid item_id filter" in res.get_json()["message"]


# ---------------------------------------------------------------------------
# Borrower ID Parameter Tests
# ---------------------------------------------------------------------------


def test_librarian_filter_by_borrower_id(search_app, client):
    """Librarian can filter loans for any borrower_id."""
    data = seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get(f"/api/loans?borrower_id={data['mem2_id']}")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 2
    for l in loans:
        assert l["borrower_id"] == data["mem2_id"]


def test_member_filter_by_own_borrower_id(search_app, client):
    """Member passing their own borrower_id succeeds normally."""
    data = seed_test_data(search_app)
    login_user(client, "member1@tallyo.dev")

    res = client.get(f"/api/loans?borrower_id={data['mem1_id']}")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 2
    for l in loans:
        assert l["borrower_id"] == data["mem1_id"]


def test_member_filter_by_other_borrower_id_returns_empty_without_leak(search_app, client):
    """Member passing another member's borrower_id returns empty list without leaking existence."""
    data = seed_test_data(search_app)
    login_user(client, "member1@tallyo.dev")

    res = client.get(f"/api/loans?borrower_id={data['mem2_id']}")
    assert res.status_code == 200
    assert res.get_json()["loans"] == []


def test_filter_by_invalid_borrower_id_returns_400(client):
    """Non-integer, negative, or zero borrower_id returns 400 Bad Request."""
    login_user(client, "librarian@tallyo.dev")

    for bad_id in ["xyz", "-2", "0", "3.14"]:
        res = client.get(f"/api/loans?borrower_id={bad_id}")
        assert res.status_code == 400
        assert res.get_json()["error"] == "Bad Request"
        assert "Invalid borrower_id filter" in res.get_json()["message"]


# ---------------------------------------------------------------------------
# Combined Search & Filter Tests
# ---------------------------------------------------------------------------


def test_combined_search_and_status(search_app, client):
    """Combining search and status filters works as logical AND."""
    seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    # Search "Canon" with status "issued" -> only Canon
    res = client.get("/api/loans?search=Canon&status=issued")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert "Canon" in loans[0]["item"]["title"]
    assert loans[0]["status"] == "issued"


def test_combined_search_status_item_and_borrower(search_app, client):
    """Combining search, status, item_id, and borrower_id correctly narrows the query."""
    data = seed_test_data(search_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get(
        f"/api/loans?search=Wireless&status=overdue&item_id={data['item_mic_id']}&borrower_id={data['mem2_id']}"
    )
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert loans[0]["id"] == data["l3_id"]

    # If status is mismatched, 0 results returned
    res_mismatch = client.get(
        f"/api/loans?search=Wireless&status=returned&item_id={data['item_mic_id']}&borrower_id={data['mem2_id']}"
    )
    assert res_mismatch.status_code == 200
    assert res_mismatch.get_json()["loans"] == []


# ---------------------------------------------------------------------------
# Direct Service Unit Tests (build_loans_query & get_loans)
# ---------------------------------------------------------------------------


def test_build_loans_query_validation(search_app):
    """Unit test for build_loans_query validation rules."""
    with search_app.app_context():
        # Invalid status
        q, err, code = LoanService.build_loans_query(
            user_id=1, user_role="librarian", status="nonexistent"
        )
        assert q is None
        assert code == 400
        assert "Invalid status filter" in err["message"]

        # Long search term
        q, err, code = LoanService.build_loans_query(
            user_id=1, user_role="librarian", search="x" * 105
        )
        assert q is None
        assert code == 400
        assert "exceeds maximum length" in err["message"]

        # Valid build
        q, err, code = LoanService.build_loans_query(
            user_id=1, user_role="librarian", search="Sony", status="requested"
        )
        assert err is None
        assert code == 200
        assert q is not None
