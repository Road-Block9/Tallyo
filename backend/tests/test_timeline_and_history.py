from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService


@pytest.fixture
def timeline_app():
    """Application configured for isolated timeline and item history testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-timeline-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.register_member({"email": "member1@tallyo.dev", "password": "Password123!"})
        AuthService.register_member({"email": "member2@tallyo.dev", "password": "Password123!"})

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(timeline_app):
    return timeline_app.test_client()


def login_user(client, email, password="Password123!"):
    csrf_res = client.get("/api/auth/csrf")
    csrf_token = csrf_res.get_json()["csrf_token"]
    res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def create_test_item(code, title="Test Item", category="AV", is_archived=False):
    item = Item(
        title=title,
        category=category,
        code=code,
        is_archived=is_archived,
        archived_at=datetime.now(UTC) if is_archived else None,
    )
    db.session.add(item)
    db.session.commit()
    return item


# ---------------------------------------------------------------------------
# Loan Timeline API Tests (GET /api/loans/<loan_id>/timeline)
# ---------------------------------------------------------------------------


def test_timeline_unauthenticated_returns_401(client, timeline_app):
    """Unauthenticated request to loan timeline returns HTTP 401."""
    with timeline_app.app_context():
        item = create_test_item("TL-UNAUTH-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    res = client.get(f"/api/loans/{loan_id}/timeline")
    assert res.status_code == 401


def test_timeline_nonexistent_loan_returns_404(client):
    """Querying timeline for nonexistent loan ID returns HTTP 404."""
    login_user(client, "librarian@tallyo.dev")
    res = client.get("/api/loans/999999/timeline")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_member_can_retrieve_own_loan_timeline(client, timeline_app):
    """Member can retrieve the timeline of their own loan."""
    with timeline_app.app_context():
        item = create_test_item("TL-MEM-OWN-01", "Projector", "AV")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan_id = res_req.get_json()["loan"]["id"]

    res_tl = client.get(f"/api/loans/{loan_id}/timeline")
    assert res_tl.status_code == 200
    data = res_tl.get_json()
    assert data["loan_id"] == loan_id
    assert len(data["timeline"]) == 1
    event = data["timeline"][0]
    assert event["event_type"] == "requested"
    assert event["loan_id"] == loan_id
    assert event["actor"]["role"] == "member"
    assert event["notes"] is None


def test_member_cannot_retrieve_other_member_loan_timeline_returns_404(client, timeline_app):
    """Direct ID manipulation by a Member to access another Member's timeline returns 404."""
    with timeline_app.app_context():
        item = create_test_item("TL-FORBID-01")
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m2.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    # Member 1 attempts to access Member 2's loan timeline
    login_user(client, "member1@tallyo.dev")
    res = client.get(f"/api/loans/{loan_id}/timeline")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_librarian_can_retrieve_any_loan_timeline_with_full_details(client, timeline_app):
    """Librarian retrieves complete timeline with actor email and recorded librarian notes."""
    with timeline_app.app_context():
        item = create_test_item("TL-LIB-VIEW-01")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan_id = res_req.get_json()["loan"]["id"]

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/loans/{loan_id}/issue",
        json={
            "due_date": "2030-12-31T00:00:00Z",
            "notes": "Internal check: battery health 98%.",
        },
        headers={"X-CSRFToken": lib_csrf},
    )
    client.post(
        f"/api/loans/{loan_id}/return",
        json={"notes": "Returned intact at service desk."},
        headers={"X-CSRFToken": lib_csrf},
    )

    # Librarian queries timeline
    res_tl = client.get(f"/api/loans/{loan_id}/timeline")
    assert res_tl.status_code == 200
    timeline = res_tl.get_json()["timeline"]
    assert len(timeline) == 3
    assert [e["event_type"] for e in timeline] == ["requested", "issued", "returned"]

    # Librarian sees actor emails and librarian notes
    assert timeline[0]["actor"]["email"] == "member1@tallyo.dev"
    assert timeline[1]["actor"]["email"] == "librarian@tallyo.dev"
    assert timeline[1]["notes"] == "Internal check: battery health 98%."
    assert timeline[2]["notes"] == "Returned intact at service desk."

    # Strict chronological ordering
    assert timeline[0]["id"] < timeline[1]["id"] < timeline[2]["id"]


def test_member_timeline_view_redacts_librarian_email_and_notes(client, timeline_app):
    """Member timeline view exposes actor roles but redacts internal librarian emails and notes."""
    with timeline_app.app_context():
        item = create_test_item("TL-REDACT-01")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan_id = res_req.get_json()["loan"]["id"]

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/loans/{loan_id}/issue",
        json={
            "due_date": "2030-12-31T00:00:00Z",
            "notes": "Confidential staff observation.",
        },
        headers={"X-CSRFToken": lib_csrf},
    )

    # Member 1 queries their own loan timeline
    login_user(client, "member1@tallyo.dev")
    res_tl = client.get(f"/api/loans/{loan_id}/timeline")
    assert res_tl.status_code == 200
    timeline = res_tl.get_json()["timeline"]
    assert len(timeline) == 2

    # Event 0: Requested
    assert timeline[0]["actor"]["role"] == "member"

    # Event 1: Issued by Librarian -> notes must be None, email must not be present
    assert timeline[1]["actor"]["role"] == "librarian"
    assert "email" not in timeline[1]["actor"]
    assert timeline[1]["notes"] is None


def test_timeline_for_direct_loan_shows_both_events_in_order(client, timeline_app):
    """Direct walk-in loan timeline contains requested and issued events in strict chronological order."""
    with timeline_app.app_context():
        item = create_test_item("TL-DIRECT-01")
        item_id = item.id
        m1_id = User.query.filter_by(email="member1@tallyo.dev").first().id

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    res_dir = client.post(
        "/api/loans/direct",
        json={
            "item_id": item_id,
            "borrower_id": m1_id,
            "due_date": "2030-12-31T18:00:00Z",
            "notes": "Direct counter checkout.",
        },
        headers={"X-CSRFToken": lib_csrf},
    )
    loan_id = res_dir.get_json()["loan"]["id"]

    res_tl = client.get(f"/api/loans/{loan_id}/timeline")
    assert res_tl.status_code == 200
    timeline = res_tl.get_json()["timeline"]
    assert len(timeline) == 2
    assert timeline[0]["event_type"] == "requested"
    assert timeline[0]["notes"] is None
    assert timeline[1]["event_type"] == "issued"
    assert timeline[1]["notes"] == "Direct counter checkout."
    assert timeline[0]["id"] < timeline[1]["id"]


def test_member_retains_timeline_access_after_item_is_archived_or_lost(client, timeline_app):
    """Member can still view the timeline of a loan even if the equipment was marked lost/archived."""
    with timeline_app.app_context():
        item = create_test_item("TL-ARCH-HIST-01")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan_id = res_req.get_json()["loan"]["id"]

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": lib_csrf},
    )
    # Marking lost automatically archives the item
    client.post(
        f"/api/loans/{loan_id}/lost",
        json={"notes": "Lost in field expedition."},
        headers={"X-CSRFToken": lib_csrf},
    )

    # Member accesses timeline
    login_user(client, "member1@tallyo.dev")
    res_tl = client.get(f"/api/loans/{loan_id}/timeline")
    assert res_tl.status_code == 200
    timeline = res_tl.get_json()["timeline"]
    assert len(timeline) == 3
    assert [e["event_type"] for e in timeline] == ["requested", "issued", "lost"]


# ---------------------------------------------------------------------------
# Item Loan History API Tests (GET /api/items/<item_id>/loans)
# ---------------------------------------------------------------------------


def test_item_loans_unauthenticated_returns_401(client, timeline_app):
    """Unauthenticated request to item loans history returns HTTP 401."""
    with timeline_app.app_context():
        item = create_test_item("ITEM-UNAUTH-01")
        item_id = item.id

    res = client.get(f"/api/items/{item_id}/loans")
    assert res.status_code == 401


def test_item_loans_nonexistent_item_returns_404(client):
    """Querying loan history for nonexistent item returns HTTP 404."""
    login_user(client, "librarian@tallyo.dev")
    res = client.get("/api/items/999999/loans")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


def test_item_loans_empty_history_returns_200_empty_list(client, timeline_app):
    """Accessible item with no loan history returns HTTP 200 with empty list."""
    with timeline_app.app_context():
        item = create_test_item("ITEM-EMPTY-01")
        item_id = item.id

    # Librarian check
    login_user(client, "librarian@tallyo.dev")
    res_lib = client.get(f"/api/items/{item_id}/loans")
    assert res_lib.status_code == 200
    assert res_lib.get_json() == {"item_id": item_id, "loans": []}

    # Member check on active item
    login_user(client, "member1@tallyo.dev")
    res_mem = client.get(f"/api/items/{item_id}/loans")
    assert res_mem.status_code == 200
    assert res_mem.get_json() == {"item_id": item_id, "loans": []}


def test_librarian_retrieves_complete_item_loan_history_reverse_chronological(client, timeline_app):
    """Librarian retrieves complete loan history for an item across all borrowers in reverse chronological order."""
    with timeline_app.app_context():
        item = create_test_item("ITEM-HIST-FULL-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()

        t1 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
        t2 = datetime(2026, 2, 1, 10, 0, 0, tzinfo=UTC)
        t3 = datetime(2026, 3, 1, 10, 0, 0, tzinfo=UTC)

        # Loan 1: completed
        l1 = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="returned",
            requested_at=t1,
            issued_at=t1,
            returned_at=t1 + timedelta(days=5),
        )
        # Loan 2: completed
        l2 = Loan(
            item_id=item.id,
            borrower_id=m2.id,
            status="returned",
            requested_at=t2,
            issued_at=t2,
            returned_at=t2 + timedelta(days=5),
        )
        # Loan 3: active issued
        l3 = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="issued",
            requested_at=t3,
            issued_at=t3,
            due_date=t3 + timedelta(days=7),
        )
        db.session.add_all([l1, l2, l3])
        db.session.commit()
        item_id = item.id
        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id

    login_user(client, "librarian@tallyo.dev")
    res = client.get(f"/api/items/{item_id}/loans")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 3

    # Reverse chronological order: Loan 3 (March), Loan 2 (Feb), Loan 1 (Jan)
    assert loans[0]["id"] == l3_id
    assert loans[1]["id"] == l2_id
    assert loans[2]["id"] == l1_id

    # Verify fields present
    assert loans[0]["status"] == "issued"
    assert loans[0]["borrower"]["email"] == "member1@tallyo.dev"
    assert loans[1]["borrower"]["email"] == "member2@tallyo.dev"
    assert loans[0]["is_overdue"] is True  # past due date


def test_member_sees_only_own_loans_in_item_history(client, timeline_app):
    """Member querying item loans receives only their own loans; never sees other members' records."""
    with timeline_app.app_context():
        item = create_test_item("ITEM-PRIVACY-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        m2 = User.query.filter_by(email="member2@tallyo.dev").first()

        now = datetime.now(UTC)
        l1 = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="returned",
            requested_at=now - timedelta(days=10),
            issued_at=now - timedelta(days=10),
            returned_at=now - timedelta(days=5),
        )
        l2 = Loan(
            item_id=item.id,
            borrower_id=m2.id,
            status="returned",
            requested_at=now - timedelta(days=4),
            issued_at=now - timedelta(days=4),
            returned_at=now - timedelta(days=1),
        )
        db.session.add_all([l1, l2])
        db.session.commit()
        item_id = item.id
        l1_id = l1.id
        m1_id = m1.id

    # Member 1 queries item history
    login_user(client, "member1@tallyo.dev")
    res = client.get(f"/api/items/{item_id}/loans")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 1
    assert loans[0]["id"] == l1_id
    assert loans[0]["borrower_id"] == m1_id
    assert loans[0]["borrower"]["email"] == "member1@tallyo.dev"


def test_archived_item_loan_history_access_rules(client, timeline_app):
    """Member can access their own loan history on an archived item, but gets 404 if no history exists."""
    with timeline_app.app_context():
        # Archived item
        item = create_test_item("ITEM-ARCH-RULE-01", is_archived=True)
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()

        now = datetime.now(UTC)
        loan = Loan(
            item_id=item.id,
            borrower_id=m1.id,
            status="returned",
            requested_at=now - timedelta(days=10),
            issued_at=now - timedelta(days=10),
            returned_at=now - timedelta(days=5),
        )
        db.session.add(loan)
        db.session.commit()
        item_id = item.id
        loan_id = loan.id

    # 1. Member 1 (has borrowing history) can access their historical loans on archived item
    login_user(client, "member1@tallyo.dev")
    res_m1 = client.get(f"/api/items/{item_id}/loans")
    assert res_m1.status_code == 200
    assert len(res_m1.get_json()["loans"]) == 1
    assert res_m1.get_json()["loans"][0]["id"] == loan_id

    # 2. Member 2 (no borrowing history on this archived item) receives 404 Not Found
    login_user(client, "member2@tallyo.dev")
    res_m2 = client.get(f"/api/items/{item_id}/loans")
    assert res_m2.status_code == 404
    assert res_m2.get_json()["error"] == "Not Found"

    # 3. Librarian can access all historical loans on archived item
    login_user(client, "librarian@tallyo.dev")
    res_lib = client.get(f"/api/items/{item_id}/loans")
    assert res_lib.status_code == 200
    assert len(res_lib.get_json()["loans"]) == 1


def test_restored_lost_item_preserves_historical_loan_in_item_history(client, timeline_app):
    """Restoring a lost item keeps the terminal 'lost' loan in item history and adds new loans."""
    with timeline_app.app_context():
        item = create_test_item("ITEM-LOST-RESTORE-01")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req1 = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan1_id = res_req1.get_json()["loan"]["id"]

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/loans/{loan1_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": lib_csrf},
    )
    # Marked lost -> auto-archived
    client.post(
        f"/api/loans/{loan1_id}/lost",
        json={"notes": "Misplaced during field exercise."},
        headers={"X-CSRFToken": lib_csrf},
    )

    # Librarian restores equipment
    client.post(
        f"/api/items/{item_id}/restore",
        headers={"X-CSRFToken": lib_csrf},
    )

    # Member 2 requests the restored equipment
    m2_csrf = login_user(client, "member2@tallyo.dev")
    res_req2 = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m2_csrf},
    )
    loan2_id = res_req2.get_json()["loan"]["id"]

    # Librarian queries item history
    login_user(client, "librarian@tallyo.dev")
    res_hist = client.get(f"/api/items/{item_id}/loans")
    assert res_hist.status_code == 200
    loans = res_hist.get_json()["loans"]
    assert len(loans) == 2

    # Most recent first
    assert loans[0]["id"] == loan2_id
    assert loans[0]["status"] == "requested"
    assert loans[1]["id"] == loan1_id
    assert loans[1]["status"] == "lost"
