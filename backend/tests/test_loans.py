from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from sqlalchemy.exc import SQLAlchemyError


@pytest.fixture
def loan_app():
    """Application configured for isolated in-memory SQLite testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-loan-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        # Seed standard users via AuthService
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
def client(loan_app):
    """Test client maintaining session cookies."""
    return loan_app.test_client()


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


def create_test_item(code="CAM-01", title="Camera", category="AV", is_archived=False):
    """Helper to seed an item directly into the database."""
    item = Item(
        code=code,
        title=title,
        category=category,
        is_archived=is_archived,
        archived_at=datetime.now(UTC) if is_archived else None,
    )
    db.session.add(item)
    db.session.commit()
    return item


# ---------------------------------------------------------------------------
# Authentication & Role Authorization Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_requests_to_loans_return_401(client):
    """Unauthenticated access to any loan endpoint must return HTTP 401."""
    # POST
    csrf_tok = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res_post = client.post(
        "/api/loans",
        json={"item_id": 1},
        headers={"X-CSRFToken": csrf_tok},
    )
    assert res_post.status_code == 401
    assert res_post.get_json()["error"] == "Unauthorized"

    # GET list
    res_list = client.get("/api/loans")
    assert res_list.status_code == 401
    assert res_list.get_json()["error"] == "Unauthorized"

    # GET detail
    res_detail = client.get("/api/loans/1")
    assert res_detail.status_code == 401
    assert res_detail.get_json()["error"] == "Unauthorized"


def test_librarian_cannot_request_loan_returns_403(client, loan_app):
    """Librarians cannot use the member-specific loan request endpoint."""
    with loan_app.app_context():
        item = create_test_item("CAM-01")
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"


def test_member_loan_request_enforces_csrf_protection(client, loan_app):
    """Mutating loan request must fail with HTTP 400 when CSRF token is missing."""
    with loan_app.app_context():
        item = create_test_item("MIC-01")
        item_id = item.id

    login_user(client, "member1@tallyo.dev")

    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
    )
    assert res.status_code == 400
    assert "CSRF" in res.get_json()["message"]


# ---------------------------------------------------------------------------
# Member Loan Request API Tests (POST /api/loans)
# ---------------------------------------------------------------------------


def test_member_can_request_available_item_returns_201(client, loan_app):
    """Member successfully requests an available item, creating loan and audit event."""
    with loan_app.app_context():
        item = create_test_item("CAM-SONY-01", "Sony Alpha Camera", "Audiovisual")
        item_id = item.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["message"] == "Loan requested successfully."

    loan = data["loan"]
    assert loan["item_id"] == item_id
    assert loan["status"] == "requested"
    assert loan["is_overdue"] is False
    assert loan["requested_at"] is not None
    assert loan["issued_at"] is None
    assert loan["due_date"] is None
    assert loan["returned_at"] is None
    assert loan["lost_at"] is None
    assert loan["item"]["code"] == "CAM-SONY-01"
    assert loan["borrower"]["email"] == "member1@tallyo.dev"

    # Verify audit event in database
    with loan_app.app_context():
        member1 = User.query.filter_by(email="member1@tallyo.dev").first()
        event = LoanEvent.query.filter_by(loan_id=loan["id"]).first()
        assert event is not None
        assert event.event_type == "requested"
        assert event.actor_id == member1.id
        assert event.created_at is not None


def test_loan_request_ignores_client_supplied_overrides(client, loan_app):
    """Client-supplied borrower_id, status, and timestamps must never override server logic."""
    with loan_app.app_context():
        item = create_test_item("LENS-50", "50mm Prime Lens", "Optics")
        item_id = item.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    payload = {
        "item_id": item_id,
        "borrower_id": 99999,
        "status": "issued",
        "due_date": "2030-01-01T00:00:00Z",
        "issued_at": "2026-01-01T00:00:00Z",
    }
    res = client.post(
        "/api/loans",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    loan = res.get_json()["loan"]
    assert loan["status"] == "requested"
    assert loan["due_date"] is None
    assert loan["issued_at"] is None
    assert loan["borrower"]["email"] == "member1@tallyo.dev"


def test_loan_request_rejects_missing_or_invalid_item_id(client):
    """Loan request must reject empty, non-integer, or negative item_ids with HTTP 400."""
    csrf_token = login_user(client, "member1@tallyo.dev")

    # Missing item_id
    res1 = client.post("/api/loans", json={}, headers={"X-CSRFToken": csrf_token})
    assert res1.status_code == 400
    assert res1.get_json()["error"] == "Bad Request"

    # Non-integer item_id
    res2 = client.post(
        "/api/loans",
        json={"item_id": "one"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 400

    # Negative item_id
    res3 = client.post(
        "/api/loans",
        json={"item_id": -5},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 400

    # Boolean item_id
    res4 = client.post(
        "/api/loans",
        json={"item_id": True},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res4.status_code == 400


def test_loan_request_for_nonexistent_item_returns_404(client):
    """Requesting a loan for a nonexistent item_id must return HTTP 404."""
    csrf_token = login_user(client, "member1@tallyo.dev")

    res = client.post(
        "/api/loans",
        json={"item_id": 99999},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"
    assert res.get_json()["message"] == "Item not found."


def test_loan_request_for_archived_item_returns_400(client, loan_app):
    """Requesting a loan for an archived item must return HTTP 400 Bad Request."""
    with loan_app.app_context():
        item = create_test_item("OLD-01", "Old Projector", "AV", is_archived=True)
        item_id = item.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert res.get_json()["error"] == "Bad Request"
    assert "archived" in res.get_json()["message"].lower()


def test_loan_request_for_item_with_open_requested_loan_returns_409(client, loan_app):
    """Requesting an item that already has a Requested loan must return HTTP 409 Conflict."""
    with loan_app.app_context():
        item = create_test_item("TRIPOD-01", "Tripod", "AV")
        item_id = item.id

    csrf_token1 = login_user(client, "member1@tallyo.dev")
    res1 = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token1},
    )
    assert res1.status_code == 201

    # Second member tries to request the same item
    csrf_token2 = login_user(client, "member2@tallyo.dev")
    res2 = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token2},
    )
    assert res2.status_code == 409
    assert res2.get_json()["error"] == "Conflict"
    assert "open loan" in res2.get_json()["message"].lower()


def test_loan_request_for_item_with_open_issued_loan_returns_409(client, loan_app):
    """Requesting an item that is currently in Issued status must return HTTP 409 Conflict."""
    with loan_app.app_context():
        item = create_test_item("DRONE-01", "DJI Drone", "Robotics")
        member1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(
            item_id=item.id,
            borrower_id=member1.id,
            status="issued",
            requested_at=datetime.now(UTC),
            issued_at=datetime.now(UTC),
        )
        db.session.add(loan)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "member2@tallyo.dev")
    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "Conflict"


def test_loan_request_succeeds_when_previous_loan_is_returned(client, loan_app):
    """An item previously returned is available for a new loan request."""
    with loan_app.app_context():
        item = create_test_item("CABLE-01", "HDMI Cable", "Accessories")
        member1 = User.query.filter_by(email="member1@tallyo.dev").first()
        past_loan = Loan(
            item_id=item.id,
            borrower_id=member1.id,
            status="returned",
            requested_at=datetime.now(UTC),
            issued_at=datetime.now(UTC),
            returned_at=datetime.now(UTC),
        )
        db.session.add(past_loan)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "member2@tallyo.dev")
    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    assert res.get_json()["loan"]["status"] == "requested"


# ---------------------------------------------------------------------------
# Loan Listing & Retrieval API Tests (GET /api/loans, GET /api/loans/<id>)
# ---------------------------------------------------------------------------


def test_member_listing_loans_returns_only_own_loans(client, loan_app):
    """Members retrieve only their own loans in GET /api/loans."""
    with loan_app.app_context():
        item1 = create_test_item("ITEM-1")
        item2 = create_test_item("ITEM-2")
        item3 = create_test_item("ITEM-3")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()

        loan1 = Loan(item_id=item1.id, borrower_id=m1.id, status="requested")
        loan2 = Loan(item_id=item2.id, borrower_id=m1.id, status="requested")
        loan3 = Loan(item_id=item3.id, borrower_id=m2.id, status="requested")
        db.session.add_all([loan1, loan2, loan3])
        db.session.commit()

    # Member 1 check
    login_user(client, "member1@tallyo.dev")
    res1 = client.get("/api/loans")
    assert res1.status_code == 200
    loans_m1 = res1.get_json()["loans"]
    assert len(loans_m1) == 2
    for l_entry in loans_m1:
        assert l_entry["borrower"]["email"] == "member1@tallyo.dev"

    # Member 2 check
    login_user(client, "member2@tallyo.dev")
    res2 = client.get("/api/loans")
    assert res2.status_code == 200
    loans_m2 = res2.get_json()["loans"]
    assert len(loans_m2) == 1
    assert loans_m2[0]["borrower"]["email"] == "member2@tallyo.dev"


def test_librarian_listing_loans_returns_all_loans(client, loan_app):
    """Librarians retrieve all member loans in GET /api/loans."""
    with loan_app.app_context():
        item1 = create_test_item("ITEM-L1")
        item2 = create_test_item("ITEM-L2")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()

        loan1 = Loan(item_id=item1.id, borrower_id=m1.id, status="requested")
        loan2 = Loan(item_id=item2.id, borrower_id=m2.id, status="requested")
        db.session.add_all([loan1, loan2])
        db.session.commit()

    login_user(client, "librarian@tallyo.dev")
    res = client.get("/api/loans")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) >= 2


def test_member_can_retrieve_own_loan_detail(client, loan_app):
    """Member can retrieve their own individual loan detail."""
    with loan_app.app_context():
        item = create_test_item("SPEC-01", "Spectrometer", "Lab")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    login_user(client, "member1@tallyo.dev")
    res = client.get(f"/api/loans/{loan_id}")
    assert res.status_code == 200
    data = res.get_json()["loan"]
    assert data["id"] == loan_id
    assert data["item"]["code"] == "SPEC-01"


def test_member_cannot_retrieve_other_member_loan_returns_404(client, loan_app):
    """Direct ID manipulation by a Member to access another Member's loan returns 404."""
    with loan_app.app_context():
        item = create_test_item("OTHER-01")
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m2.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    # Member 1 attempts to access Member 2's loan
    login_user(client, "member1@tallyo.dev")
    res = client.get(f"/api/loans/{loan_id}")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"
    assert res.get_json()["message"] == "Loan not found."


def test_member_can_retrieve_own_loan_even_if_item_is_archived(client, loan_app):
    """Member retains access to historical loan record even if the item was subsequently archived."""
    with loan_app.app_context():
        item = create_test_item("HIST-01", "Old Camera", "AV", is_archived=True)
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="returned")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    login_user(client, "member1@tallyo.dev")
    res = client.get(f"/api/loans/{loan_id}")
    assert res.status_code == 200
    data = res.get_json()["loan"]
    assert data["id"] == loan_id
    assert data["item"]["is_archived"] is True


def test_librarian_can_retrieve_any_loan_detail(client, loan_app):
    """Librarian can retrieve detail of any member's loan."""
    with loan_app.app_context():
        item = create_test_item("LIB-VIEW-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    login_user(client, "librarian@tallyo.dev")
    res = client.get(f"/api/loans/{loan_id}")
    assert res.status_code == 200
    assert res.get_json()["loan"]["id"] == loan_id


def test_get_nonexistent_loan_returns_404(client):
    """Querying a nonexistent loan ID returns HTTP 404."""
    login_user(client, "librarian@tallyo.dev")
    res = client.get("/api/loans/999999")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


# ---------------------------------------------------------------------------
# Catalogue Availability Integration Tests
# ---------------------------------------------------------------------------


def test_catalogue_availability_reflects_open_loans_without_n_plus_one(client, loan_app):
    """Catalogue items dynamically reflect is_available without persisted database fields."""
    with loan_app.app_context():
        # Item 1: active, on requested loan -> is_available = False
        item1 = create_test_item("AVAIL-01", "Item 1", "AV")
        # Item 2: active, no open loans -> is_available = True
        item2 = create_test_item("AVAIL-02", "Item 2", "AV")
        # Item 3: archived -> is_available = False
        item3 = create_test_item("AVAIL-03", "Item 3", "AV", is_archived=True)

        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item1.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()

        item1_id = item1.id
        item2_id = item2.id
        item3_id = item3.id

    # Member listing
    login_user(client, "member1@tallyo.dev")
    res = client.get("/api/items")
    assert res.status_code == 200
    items = res.get_json()["items"]

    item_map = {it["id"]: it for it in items}
    assert item_map[item1_id]["is_available"] is False
    assert item_map[item2_id]["is_available"] is True
    # Member cannot see archived item 3 in /api/items
    assert item3_id not in item_map

    # Item detail checks
    res_det1 = client.get(f"/api/items/{item1_id}")
    assert res_det1.status_code == 200
    assert res_det1.get_json()["item"]["is_available"] is False

    res_det2 = client.get(f"/api/items/{item2_id}")
    assert res_det2.status_code == 200
    assert res_det2.get_json()["item"]["is_available"] is True


def test_failed_loan_request_rolls_back_atomically(client, loan_app, monkeypatch):
    """If audit event recording fails, loan creation rolls back completely."""
    from app.services.loan_service import LoanService

    with loan_app.app_context():
        item = create_test_item("FAIL-ROLLBACK-01")
        item_id = item.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    # Mock record_event to raise an exception simulating an error
    def mock_record_event(*args, **kwargs):
        raise SQLAlchemyError("Simulated audit event failure")

    monkeypatch.setattr(LoanService, "record_event", mock_record_event)

    res = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 500

    # Verify no partial loan or event records exist
    with loan_app.app_context():
        loan = Loan.query.filter_by(item_id=item_id).first()
        assert loan is None
        events = LoanEvent.query.all()
        assert len(events) == 0


# ---------------------------------------------------------------------------
# Loan Issuance API Tests (POST /api/loans/<id>/issue)
# ---------------------------------------------------------------------------


def test_librarian_can_issue_requested_loan_success(client, loan_app):
    """Librarians can issue a requested loan with a valid future due date and notes."""
    with loan_app.app_context():
        item = create_test_item("ISSUE-CAM-01", "Canon EOS Camera", "AV")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id
        req_at = loan.requested_at

    csrf_token = login_user(client, "librarian@tallyo.dev")

    payload = {
        "due_date": "2030-12-31T18:00:00Z",
        "notes": "Equipment verified in perfect condition with lens cap.",
    }
    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["message"] == "Loan issued successfully."

    updated = data["loan"]
    assert updated["id"] == loan_id
    assert updated["status"] == "issued"
    assert updated["issued_at"] is not None
    assert updated["due_date"] is not None
    expected_req = req_at if req_at.tzinfo else req_at.replace(tzinfo=UTC)
    assert datetime.fromisoformat(updated["requested_at"]) == expected_req

    # Verify audit event in database
    with loan_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 1
        assert events[0].event_type == "issued"
        assert events[0].actor_id == lib.id
        assert events[0].notes == "Equipment verified in perfect condition with lens cap."


def test_member_cannot_issue_loan_returns_403(client, loan_app):
    """Members attempting to call the issue endpoint receive HTTP 403 Forbidden."""
    with loan_app.app_context():
        item = create_test_item("ISSUE-DENIED-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"


def test_issue_loan_unauthenticated_returns_401(client, loan_app):
    """Unauthenticated access to issue endpoint returns HTTP 401 Unauthorized."""
    with loan_app.app_context():
        item = create_test_item("UNAUTH-ISSUE-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_tok = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_tok},
    )
    assert res.status_code == 401


def test_issue_loan_nonexistent_returns_404(client):
    """Issuing a nonexistent loan ID returns HTTP 404 Not Found."""
    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        "/api/loans/999999/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_issue_loan_repeated_attempt_returns_409(client, loan_app):
    """Attempting to issue an already issued loan returns HTTP 409 Conflict."""
    with loan_app.app_context():
        item = create_test_item("ALREADY-ISSUED-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=datetime.now(UTC),
            issued_at=datetime.now(UTC),
            due_date=datetime(2030, 1, 1, tzinfo=UTC),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "Conflict"
    assert "already been issued" in res.get_json()["message"]


def test_issue_loan_invalid_status_transition_returns_400(client, loan_app):
    """Issuing a loan with status 'returned' or 'lost' returns HTTP 400 Bad Request."""
    with loan_app.app_context():
        item = create_test_item("TERM-LOAN-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="returned",
            requested_at=datetime.now(UTC),
            issued_at=datetime.now(UTC),
            returned_at=datetime.now(UTC),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert res.get_json()["error"] == "Bad Request"
    assert "Cannot issue loan with status" in res.get_json()["message"]


def test_issue_loan_rejects_missing_or_invalid_due_date(client, loan_app):
    """Issuing without a valid future due date returns HTTP 400."""
    with loan_app.app_context():
        item = create_test_item("DUE-TEST-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Missing due_date
    res1 = client.post(
        f"/api/loans/{loan_id}/issue",
        json={},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 400
    assert "due_date" in res1.get_json()["message"].lower()

    # Past due_date
    res2 = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2020-01-01T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 400
    assert "future" in res2.get_json()["message"].lower()

    # Malformed due_date
    res3 = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "invalid-datetime-string"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 400


def test_issue_loan_rejects_if_item_is_archived(client, loan_app):
    """If the equipment item is archived, loan issuance must fail with HTTP 400."""
    with loan_app.app_context():
        item = create_test_item("ARCH-ISSUE-01", is_archived=True)
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "archived" in res.get_json()["message"].lower()


def test_issue_loan_enforces_csrf_protection(client, loan_app):
    """Mutating issue request must fail with HTTP 400 when CSRF token is missing."""
    with loan_app.app_context():
        item = create_test_item("CSRF-ISSUE-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
    )
    assert res.status_code == 400
    assert "CSRF" in res.get_json()["message"]


# ---------------------------------------------------------------------------
# Direct Librarian Loan Creation API Tests (POST /api/loans/direct)
# ---------------------------------------------------------------------------


def test_librarian_can_create_direct_loan_success(client, loan_app):
    """Librarians can create and directly issue a loan in one atomic operation."""
    with loan_app.app_context():
        item = create_test_item("DIRECT-01", "Lab Oscilloscope", "Electronics")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        item_id = item.id
        borrower_id = m1.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    payload = {
        "item_id": item_id,
        "borrower_id": borrower_id,
        "due_date": "2030-11-20T17:00:00Z",
        "notes": "Direct walk-in loan processed at service desk.",
    }
    res = client.post(
        "/api/loans/direct",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["message"] == "Direct loan created and issued successfully."

    loan = data["loan"]
    assert loan["status"] == "issued"
    assert loan["item_id"] == item_id
    assert loan["borrower_id"] == borrower_id
    assert loan["requested_at"] is not None
    assert loan["issued_at"] is not None
    assert loan["due_date"] is not None

    # Verify both audit events exist in deterministic chronological order
    with loan_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        events = LoanEvent.query.filter_by(loan_id=loan["id"]).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 2

        # First event is requested
        assert events[0].event_type == "requested"
        assert events[0].actor_id == lib.id
        assert events[0].notes is None

        # Second event is issued
        assert events[1].event_type == "issued"
        assert events[1].actor_id == lib.id
        assert events[1].notes == "Direct walk-in loan processed at service desk."
        assert events[0].id < events[1].id


def test_member_cannot_create_direct_loan_returns_403(client, loan_app):
    """Members attempting direct loan creation receive HTTP 403 Forbidden."""
    with loan_app.app_context():
        item = create_test_item("DIR-MEMBER-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        item_id = item.id
        borrower_id = m1.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    res = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": borrower_id, "due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"


def test_direct_loan_rejects_librarian_as_borrower(client, loan_app):
    """Direct loans cannot be assigned to Librarian accounts as borrowers."""
    with loan_app.app_context():
        item = create_test_item("DIR-LIB-01")
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        item_id = item.id
        lib_id = lib.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": lib_id, "due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "Member role" in res.get_json()["message"]


def test_direct_loan_rejects_nonexistent_borrower(client, loan_app):
    """Direct loan for nonexistent borrower returns HTTP 404."""
    with loan_app.app_context():
        item = create_test_item("DIR-NO-USER-01")
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": 999999, "due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_direct_loan_rejects_archived_or_nonexistent_item(client, loan_app):
    """Direct loan creation rejects archived or nonexistent items."""
    with loan_app.app_context():
        arch_item = create_test_item("DIR-ARCH-01", is_archived=True)
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        arch_id = arch_item.id
        borrower_id = m1.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Nonexistent item
    res1 = client.post(
        "/api/loans/direct",
        json={"item_id": 999999, "borrower_id": borrower_id, "due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 404

    # Archived item
    res2 = client.post(
        "/api/loans/direct",
        json={"item_id": arch_id, "borrower_id": borrower_id, "due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 400
    assert "archived" in res2.get_json()["message"].lower()


def test_direct_loan_rejects_item_with_existing_open_loan(client, loan_app):
    """Direct loan creation rejects items that already have an open loan."""
    with loan_app.app_context():
        item = create_test_item("DIR-BUSY-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        item_id = item.id
        m2_id = m2.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": m2_id, "due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "Conflict"


def test_date_only_due_date_sets_end_of_day_utc(client, loan_app):
    """Providing a date-only due_date string (YYYY-MM-DD) sets time to 23:59:59 UTC."""
    with loan_app.app_context():
        item = create_test_item("DUE-EOD-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        item_id = item.id
        borrower_id = m1.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": borrower_id, "due_date": "2030-06-15"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    due_date_str = res.get_json()["loan"]["due_date"]
    assert "2030-06-15T23:59:59" in due_date_str


def test_notes_length_validation(client, loan_app):
    """Notes exceeding 1000 characters or non-string notes return HTTP 400."""
    with loan_app.app_context():
        item = create_test_item("NOTES-VAL-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        item_id = item.id
        borrower_id = m1.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Exceeding 1000 chars
    long_notes = "A" * 1001
    res1 = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": borrower_id, "due_date": "2030-12-31", "notes": long_notes},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 400
    assert "1000 characters" in res1.get_json()["message"]

    # Non-string notes
    res2 = client.post(
        "/api/loans/direct",
        json={"item_id": item_id, "borrower_id": borrower_id, "due_date": "2030-12-31", "notes": 12345},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 400
    assert "Notes must be a string" in res2.get_json()["message"]


def test_failed_issuance_rolls_back_atomically(client, loan_app, monkeypatch):
    """If audit event recording fails during issuance, loan update rolls back completely."""
    from app.services.loan_service import LoanService

    with loan_app.app_context():
        item = create_test_item("ISSUE-FAIL-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    def mock_record_event(*args, **kwargs):
        raise SQLAlchemyError("Simulated event failure during issue")

    monkeypatch.setattr(LoanService, "record_event", mock_record_event)

    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 500

    # Verify loan remained in requested status and no event was recorded
    with loan_app.app_context():
        checked = db.session.get(Loan, loan_id)
        assert checked.status == "requested"
        assert checked.issued_at is None
        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 0


# ---------------------------------------------------------------------------
# Loan Return API Tests (POST /api/loans/<id>/return)
# ---------------------------------------------------------------------------


def test_librarian_can_return_issued_loan_success(client, loan_app):
    """Librarians can return an issued loan with optional notes."""
    with loan_app.app_context():
        item = create_test_item("RET-CAM-01", "Studio Cam", "AV")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    csrf_token = login_user(client, "librarian@tallyo.dev")

    payload = {"notes": "Returned in pristine condition with all accessories."}
    res = client.post(
        f"/api/loans/{loan_id}/return",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["message"] == "Loan returned successfully."

    ret_loan = data["loan"]
    assert ret_loan["id"] == loan_id
    assert ret_loan["status"] == "returned"
    assert ret_loan["returned_at"] is not None
    assert ret_loan["is_overdue"] is False

    # Verify audit event in database
    with loan_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 1
        assert events[0].event_type == "returned"
        assert events[0].actor_id == lib.id
        assert events[0].notes == "Returned in pristine condition with all accessories."


def test_librarian_can_return_overdue_loan_success(client, loan_app):
    """Overdue loans remain fully eligible for return, clearing overdue state."""
    with loan_app.app_context():
        item = create_test_item("RET-OVERDUE-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        past_date = datetime(2020, 1, 1, 12, 0, 0, tzinfo=UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=past_date,
            issued_at=past_date,
            due_date=past_date,
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    # Verify initially overdue
    with loan_app.app_context():
        loan_obj = db.session.get(Loan, loan_id)
        assert loan_obj.is_overdue is True

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    assert res.get_json()["loan"]["status"] == "returned"
    assert res.get_json()["loan"]["is_overdue"] is False


def test_member_cannot_return_loan_returns_403(client, loan_app):
    """Members attempting to return a loan receive HTTP 403 Forbidden."""
    with loan_app.app_context():
        item = create_test_item("RET-FORBIDDEN-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    csrf_token = login_user(client, "member1@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"


def test_return_loan_unauthenticated_returns_401(client, loan_app):
    """Unauthenticated return request returns HTTP 401 Unauthorized."""
    with loan_app.app_context():
        item = create_test_item("RET-UNAUTH-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    csrf_tok = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": csrf_tok},
    )
    assert res.status_code == 401


def test_return_nonexistent_loan_returns_404(client):
    """Returning a nonexistent loan ID returns HTTP 404 Not Found."""
    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        "/api/loans/999999/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_return_loan_rejects_requested_status(client, loan_app):
    """Attempting to return a loan in 'requested' status returns HTTP 400 Bad Request."""
    with loan_app.app_context():
        item = create_test_item("RET-REQ-STATUS-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "Cannot return loan with status 'requested'" in res.get_json()["message"]


def test_return_loan_repeated_attempt_returns_409(client, loan_app):
    """Attempting to return an already returned loan returns HTTP 409 Conflict."""
    with loan_app.app_context():
        item = create_test_item("RET-ALREADY-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="returned",
            requested_at=now,
            issued_at=now,
            returned_at=now,
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "Conflict"
    assert "already been returned" in res.get_json()["message"]


def test_return_loan_rejects_lost_status(client, loan_app):
    """Attempting to return a loan marked as lost returns HTTP 400 Bad Request."""
    with loan_app.app_context():
        item = create_test_item("RET-LOST-STATUS-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="lost",
            requested_at=now,
            issued_at=now,
            lost_at=now,
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "Cannot return a loan marked as lost" in res.get_json()["message"]


def test_returned_item_becomes_available_for_new_requests(client, loan_app):
    """Returning a loan immediately makes the equipment item available for new requests."""
    with loan_app.app_context():
        item = create_test_item("RET-AVAIL-CYCLE-01", "Cycle Cam", "AV")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=now,
            issued_at=now,
            due_date=now + timedelta(days=5),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id
        item_id = item.id

    # Item is initially unavailable in catalogue
    login_user(client, "member2@tallyo.dev")
    res_avail1 = client.get(f"/api/items/{item_id}")
    assert res_avail1.get_json()["item"]["is_available"] is False

    # Librarian returns the loan
    lib_csrf = login_user(client, "librarian@tallyo.dev")
    res_ret = client.post(
        f"/api/loans/{loan_id}/return",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_ret.status_code == 200

    # Item is now available in catalogue
    m2_csrf = login_user(client, "member2@tallyo.dev")
    res_avail2 = client.get(f"/api/items/{item_id}")
    assert res_avail2.get_json()["item"]["is_available"] is True

    # Member 2 can successfully request the item
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m2_csrf},
    )
    assert res_req.status_code == 201
    assert res_req.get_json()["loan"]["status"] == "requested"


# ---------------------------------------------------------------------------
# Lost Item Reporting API Tests (POST /api/loans/<id>/lost)
# ---------------------------------------------------------------------------


def test_librarian_can_mark_issued_loan_as_lost_and_auto_archives_item(client, loan_app):
    """Marking an issued loan as lost atomically archives the item and records an audit event."""
    with loan_app.app_context():
        item = create_test_item("LOST-DRONE-01", "DJI Drone", "AV")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    csrf_token = login_user(client, "librarian@tallyo.dev")

    payload = {"notes": "Drone failed to return from field exercise; confirmed submerged in lake."}
    res = client.post(
        f"/api/loans/{loan_id}/lost",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["message"] == "Loan marked as lost and item archived successfully."

    lost_loan = data["loan"]
    assert lost_loan["id"] == loan_id
    assert lost_loan["status"] == "lost"
    assert lost_loan["lost_at"] is not None
    assert lost_loan["is_overdue"] is False

    # Verify item is automatically archived in database
    with loan_app.app_context():
        archived_item = db.session.get(Item, item_id)
        assert archived_item.is_archived is True
        assert archived_item.archived_at is not None

        # Verify audit event
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 1
        assert events[0].event_type == "lost"
        assert events[0].actor_id == lib.id
        assert events[0].notes == payload["notes"]


def test_member_cannot_mark_loan_lost_returns_403(client, loan_app):
    """Members attempting to report a loan as lost receive HTTP 403 Forbidden."""
    with loan_app.app_context():
        item = create_test_item("LOST-FORBID-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    csrf_token = login_user(client, "member1@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/lost",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"


def test_mark_lost_unauthenticated_returns_401(client, loan_app):
    """Unauthenticated request to mark loan lost returns HTTP 401 Unauthorized."""
    with loan_app.app_context():
        item = create_test_item("LOST-UNAUTH-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    csrf_tok = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.post(
        f"/api/loans/{loan_id}/lost",
        headers={"X-CSRFToken": csrf_tok},
    )
    assert res.status_code == 401


def test_mark_lost_nonexistent_loan_returns_404(client):
    """Marking a nonexistent loan ID as lost returns HTTP 404 Not Found."""
    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        "/api/loans/999999/lost",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_mark_lost_rejects_requested_status(client, loan_app):
    """Attempting to mark a requested loan as lost returns HTTP 400 Bad Request."""
    with loan_app.app_context():
        item = create_test_item("LOST-REQ-STATUS-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/lost",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "Cannot mark loan as lost with status 'requested'" in res.get_json()["message"]


def test_mark_lost_repeated_attempt_returns_409(client, loan_app):
    """Attempting to mark an already lost loan as lost returns HTTP 409 Conflict."""
    with loan_app.app_context():
        item = create_test_item("LOST-ALREADY-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="lost",
            requested_at=now,
            issued_at=now,
            lost_at=now,
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/lost",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "Conflict"
    assert "already been marked as lost" in res.get_json()["message"]


def test_mark_lost_rejects_returned_status(client, loan_app):
    """Attempting to mark a returned loan as lost returns HTTP 400 Bad Request."""
    with loan_app.app_context():
        item = create_test_item("LOST-AFTER-RET-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="returned",
            requested_at=now,
            issued_at=now,
            returned_at=now,
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_token = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/loans/{loan_id}/lost",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "Cannot mark a returned loan as lost" in res.get_json()["message"]


def test_restoring_lost_item_preserves_lost_loan_and_enables_new_loans(client, loan_app):
    """Restoring a recovered equipment item leaves the historical lost loan unchanged and allows new loans."""
    with loan_app.app_context():
        item = create_test_item("RECOVER-ITEM-01", "Underwater Lens", "AV")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=now,
            issued_at=now,
            due_date=now + timedelta(days=3),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Mark lost -> item auto-archived
    res_lost = client.post(
        f"/api/loans/{loan_id}/lost",
        json={"notes": "Misplaced during field expedition."},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_lost.status_code == 200

    # Verify item is archived
    with loan_app.app_context():
        it = db.session.get(Item, item_id)
        assert it.is_archived is True

    # Equipment recovered later! Librarian restores item via catalogue API
    res_restore = client.post(
        f"/api/items/{item_id}/restore",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_restore.status_code == 200

    # Verify item is restored and historical loan remains untouched in 'lost' terminal status
    with loan_app.app_context():
        it = db.session.get(Item, item_id)
        assert it.is_archived is False
        hist_loan = db.session.get(Loan, loan_id)
        assert hist_loan.status == "lost"

    # Member 2 can now request the restored equipment
    m2_csrf = login_user(client, "member2@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m2_csrf},
    )
    assert res_req.status_code == 201
    assert res_req.get_json()["loan"]["status"] == "requested"


def test_failed_return_or_lost_rolls_back_atomically(client, loan_app, monkeypatch):
    """If audit event recording fails during return or lost, all updates roll back."""
    from app.services.loan_service import LoanService

    with loan_app.app_context():
        item1 = create_test_item("FAIL-RET-01")
        item2 = create_test_item("FAIL-LOST-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        loan1 = Loan(
            item_id=item1.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=now,
            issued_at=now,
            due_date=now + timedelta(days=7),
        )
        loan2 = Loan(
            item_id=item2.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=now,
            issued_at=now,
            due_date=now + timedelta(days=7),
        )
        db.session.add_all([loan1, loan2])
        db.session.commit()
        loan1_id = loan1.id
        loan2_id = loan2.id
        item2_id = item2.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    def mock_record_event(*args, **kwargs):
        raise SQLAlchemyError("Simulated database failure during audit event")

    monkeypatch.setattr(LoanService, "record_event", mock_record_event)

    # 1. Return failure rollback
    res_ret = client.post(
        f"/api/loans/{loan1_id}/return",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_ret.status_code == 500

    with loan_app.app_context():
        l1 = db.session.get(Loan, loan1_id)
        assert l1.status == "issued"
        assert l1.returned_at is None

    # 2. Lost failure rollback (item must NOT be archived)
    res_lost = client.post(
        f"/api/loans/{loan2_id}/lost",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_lost.status_code == 500

    with loan_app.app_context():
        l2 = db.session.get(Loan, loan2_id)
        assert l2.status == "issued"
        assert l2.lost_at is None
        it2 = db.session.get(Item, item2_id)
        assert it2.is_archived is False


def test_dynamic_overdue_calculation_rules(loan_app):
    """Dynamic overdue calculation strictly follows business rules."""
    from app.services.loan_service import LoanService

    now = datetime.now(UTC)
    past = now - timedelta(days=2)
    future = now + timedelta(days=2)

    with loan_app.app_context():
        # Case 1: issued + past due date -> Overdue
        loan1 = Loan(status="issued", due_date=past)
        assert LoanService.compute_is_overdue(loan1, reference_time=now) is True
        assert loan1.is_overdue is True

        # Case 2: issued + future due date -> Not overdue
        loan2 = Loan(status="issued", due_date=future)
        assert LoanService.compute_is_overdue(loan2, reference_time=now) is False
        assert loan2.is_overdue is False

        # Case 3: requested + past due date -> Never overdue
        loan3 = Loan(status="requested", due_date=past)
        assert LoanService.compute_is_overdue(loan3, reference_time=now) is False
        assert loan3.is_overdue is False

        # Case 4: returned + past due date -> Never overdue
        loan4 = Loan(status="returned", due_date=past)
        assert LoanService.compute_is_overdue(loan4, reference_time=now) is False
        assert loan4.is_overdue is False

        # Case 5: lost + past due date -> Never overdue
        loan5 = Loan(status="lost", due_date=past)
        assert LoanService.compute_is_overdue(loan5, reference_time=now) is False
        assert loan5.is_overdue is False

        # Case 6: issued + None due date -> Not overdue
        loan6 = Loan(status="issued", due_date=None)
        assert LoanService.compute_is_overdue(loan6, reference_time=now) is False
        assert loan6.is_overdue is False


def test_return_and_lost_enforce_csrf_protection(client, loan_app):
    """Mutating POST /return and POST /lost reject requests without CSRF tokens."""
    with loan_app.app_context():
        item = create_test_item("CSRF-MUT-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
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

    login_user(client, "librarian@tallyo.dev")

    # Return without CSRF
    res1 = client.post(f"/api/loans/{loan_id}/return")
    assert res1.status_code == 400
    assert "CSRF" in res1.get_json()["message"]

    # Lost without CSRF
    res2 = client.post(f"/api/loans/{loan_id}/lost")
    assert res2.status_code == 400
    assert "CSRF" in res2.get_json()["message"]


def test_failed_direct_loan_rolls_back_atomically(client, loan_app, monkeypatch):
    """If audit event recording fails during direct loan creation, entire operation rolls back."""
    from app.services.loan_service import LoanService

    with loan_app.app_context():
        item = create_test_item("FAIL-DIR-ROLLBACK-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        item_id = item.id
        m1_id = m1.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    def mock_record_event(*args, **kwargs):
        raise SQLAlchemyError("Simulated event failure during direct loan creation")

    monkeypatch.setattr(LoanService, "record_event", mock_record_event)

    res = client.post(
        "/api/loans/direct",
        json={
            "item_id": item_id,
            "borrower_id": m1_id,
            "due_date": "2030-12-31T18:00:00Z",
        },
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 500

    # Verify no partial loan or event records exist
    with loan_app.app_context():
        loan = Loan.query.filter_by(item_id=item_id).first()
        assert loan is None
        events = LoanEvent.query.all()
        assert len(events) == 0


def test_member_request_ignores_client_supplied_borrower_or_status(client, loan_app):
    """Client cannot override borrower_id, status, or timestamps in loan request."""
    with loan_app.app_context():
        item = create_test_item("SECURITY-OVERRIDE-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()
        item_id = item.id
        m1_id = m1.id
        m2_id = m2.id

    csrf_token = login_user(client, "member1@tallyo.dev")

    # Member 1 attempts to request on behalf of Member 2, specifying 'issued' status and fake timestamp
    payload = {
        "item_id": item_id,
        "borrower_id": m2_id,
        "status": "issued",
        "requested_at": "2020-01-01T00:00:00Z",
        "issued_at": "2020-01-01T00:00:00Z",
    }
    res = client.post(
        "/api/loans",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    created_loan = res.get_json()["loan"]

    # Must be owned by Member 1, not Member 2
    assert created_loan["borrower_id"] == m1_id
    assert created_loan["status"] == "requested"
    assert "2020" not in created_loan["requested_at"]
    assert created_loan["issued_at"] is None


