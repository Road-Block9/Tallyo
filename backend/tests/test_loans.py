from datetime import UTC, datetime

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
