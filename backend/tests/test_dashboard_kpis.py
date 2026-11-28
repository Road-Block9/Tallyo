from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.dismissal import AlertDismissal
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.dashboard_service import DashboardService


@pytest.fixture
def dashboard_app():
    """Application configured with in-memory SQLite and CSRF for dashboard KPI testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-dashboard-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian@tallyo.dev", "LibrarianPass123!")
        AuthService.register_member(
            {"email": "member@tallyo.dev", "password": "MemberPass123!"}
        )

        yield app

        db.session.remove()


def _login_and_get_csrf(client, email, password):
    """Log in user with CSRF token and return authenticated session with CSRF token."""
    csrf_init = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_init},
    )
    assert login_resp.status_code == 200
    return login_resp.get_json()["csrf_token"]


def test_empty_database_returns_four_zeros(dashboard_app):
    """Empty database returns all four KPIs as zero with HTTP 200."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.get("/api/dashboard/kpis")
    assert resp.status_code == 200
    res = resp.get_json()

    assert res == {
        "items_out": 0,
        "overdue_items": 0,
        "returns_this_week": 0,
        "total_items": 0,
    }


def test_unauthenticated_and_member_forbidden(dashboard_app):
    """Dashboard KPIs are strictly restricted to Librarians."""
    client = dashboard_app.test_client()

    # Unauthenticated -> 401
    r1 = client.get("/api/dashboard/kpis")
    assert r1.status_code == 401
    assert r1.get_json()["error"] == "Unauthorized"

    # Member -> 403
    _login_and_get_csrf(client, "member@tallyo.dev", "MemberPass123!")
    r2 = client.get("/api/dashboard/kpis")
    assert r2.status_code == 403
    assert r2.get_json()["error"] == "Forbidden"


def test_items_out_counts_issued_loans_and_excludes_others(dashboard_app):
    """'items_out' counts only loans with status 'issued', excluding requested, returned, and lost."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()

        i1 = Item(title="Item 1", category="IT", code="IT-01")
        i2 = Item(title="Item 2", category="IT", code="IT-02")
        i3 = Item(title="Item 3", category="IT", code="IT-03")
        i4 = Item(title="Item 4", category="IT", code="IT-04")
        db.session.add_all([i1, i2, i3, i4])
        db.session.flush()

        # 1 requested, 1 issued, 1 returned, 1 lost
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="requested")
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="returned", returned_at=now - timedelta(days=1))
        l4 = Loan(item_id=i4.id, borrower_id=mem.id, status="lost", lost_at=now - timedelta(days=2))
        db.session.add_all([l1, l2, l3, l4])
        db.session.commit()

    resp = client.get("/api/dashboard/kpis")
    assert resp.status_code == 200
    res = resp.get_json()
    assert res["items_out"] == 1
    assert res["total_items"] == 4


def test_overdue_items_calculation_and_dismissal_independence(dashboard_app):
    """Overdue items count loans past due date; alert dismissal does not reduce the KPI."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()

        i1 = Item(title="Item 1", category="AV", code="AV-01")
        i2 = Item(title="Item 2", category="AV", code="AV-02")
        i3 = Item(title="Item 3", category="AV", code="AV-03")
        i4 = Item(title="Item 4", category="AV", code="AV-04")
        db.session.add_all([i1, i2, i3, i4])
        db.session.flush()

        # l1: Active issued (future due date) -> not overdue
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=4))
        # l2: Overdue issued (past due date) -> overdue
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now - timedelta(days=2))
        # l3: Overdue issued with dismissed alert -> overdue
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=now - timedelta(days=5))
        # l4: Returned loan whose due date was in the past -> excluded from items_out & overdue
        l4 = Loan(item_id=i4.id, borrower_id=mem.id, status="returned", due_date=now - timedelta(days=1), returned_at=now)
        db.session.add_all([l1, l2, l3, l4])
        db.session.flush()

        # Add dismissal record for l3
        dismissal = AlertDismissal(loan_id=l3.id, dismissed_by_id=lib.id, dismissed_at=now - timedelta(days=1))
        db.session.add(dismissal)
        db.session.commit()

    resp = client.get("/api/dashboard/kpis")
    assert resp.status_code == 200
    res = resp.get_json()

    assert res["items_out"] == 3
    assert res["overdue_items"] == 2  # l2 and l3 (dismissal does not affect KPI)
    assert res["total_items"] == 4


def test_returns_this_week_calendar_boundaries(dashboard_app):
    """Returns this week uses Monday 00:00:00 UTC inclusive to next Monday 00:00:00 UTC exclusive."""
    # Choose a fixed reference Wednesday at 15:00 UTC
    ref_time = datetime(2026, 11, 25, 15, 0, 0, tzinfo=UTC)  # Wednesday
    # Monday of this week: 2026-11-23 00:00:00 UTC
    week_start = datetime(2026, 11, 23, 0, 0, 0, tzinfo=UTC)
    # Next Monday: 2026-11-30 00:00:00 UTC
    next_week_start = datetime(2026, 11, 30, 0, 0, 0, tzinfo=UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()

        items = [Item(title=f"Item {k}", category="Cat", code=f"WK-{k}") for k in range(1, 7)]
        db.session.add_all(items)
        db.session.flush()

        # 1. Exactly at week_start (Monday 00:00:00 UTC) -> INCLUDED (inclusive)
        l1 = Loan(item_id=items[0].id, borrower_id=mem.id, status="returned", returned_at=week_start)
        # 2. Midweek (Wednesday 12:00:00 UTC) -> INCLUDED
        l2 = Loan(item_id=items[1].id, borrower_id=mem.id, status="returned", returned_at=week_start + timedelta(days=2, hours=12))
        # 3. Sunday night (2026-11-29 23:59:59 UTC) -> INCLUDED
        l3 = Loan(item_id=items[2].id, borrower_id=mem.id, status="returned", returned_at=next_week_start - timedelta(seconds=1))
        # 4. Previous Sunday (2026-11-22 23:59:59 UTC) -> EXCLUDED (too early)
        l4 = Loan(item_id=items[3].id, borrower_id=mem.id, status="returned", returned_at=week_start - timedelta(seconds=1))
        # 5. Exactly at next_week_start (2026-11-30 00:00:00 UTC) -> EXCLUDED (exclusive upper bound)
        l5 = Loan(item_id=items[4].id, borrower_id=mem.id, status="returned", returned_at=next_week_start)
        # 6. Next week Tuesday -> EXCLUDED
        l6 = Loan(item_id=items[5].id, borrower_id=mem.id, status="returned", returned_at=next_week_start + timedelta(days=1))

        db.session.add_all([l1, l2, l3, l4, l5, l6])
        db.session.commit()

        # Call service directly with fixed reference time
        data, err, code = DashboardService.get_kpis(reference_time=ref_time)
        assert code == 200
        assert err is None
        assert data["returns_this_week"] == 3  # l1, l2, l3
        assert data["total_items"] == 6


def test_total_items_includes_active_and_archived(dashboard_app):
    """Total items counts all inventory records including archived equipment."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        i1 = Item(title="Active 1", category="IT", code="ACT-01", is_archived=False)
        i2 = Item(title="Active 2", category="IT", code="ACT-02", is_archived=False)
        i3 = Item(title="Archived 1", category="IT", code="ARC-01", is_archived=True, archived_at=now)
        i4 = Item(title="Archived 2", category="IT", code="ARC-02", is_archived=True, archived_at=now)
        db.session.add_all([i1, i2, i3, i4])
        db.session.commit()

    resp = client.get("/api/dashboard/kpis")
    assert resp.status_code == 200
    res = resp.get_json()

    assert res["total_items"] == 4
    assert res["items_out"] == 0
    assert res["overdue_items"] == 0
    assert res["returns_this_week"] == 0


def test_integration_dynamic_kpi_lifecycle(dashboard_app):
    """KPIs update dynamically across complete lifecycle operations."""
    client = dashboard_app.test_client()
    csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()

        i1 = Item(title="Laptop", category="IT", code="DYN-01")
        i2 = Item(title="Projector", category="AV", code="DYN-02")
        i3 = Item(title="Camera", category="AV", code="DYN-03")
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=5))
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id

    # Initial state: 3 items out, 0 overdue, 0 returns this week, 3 total items
    r0 = client.get("/api/dashboard/kpis")
    assert r0.get_json() == {"items_out": 3, "overdue_items": 0, "returns_this_week": 0, "total_items": 3}

    # 1. Return l1 individually
    ret_res = client.post(f"/api/loans/{l1_id}/return", headers={"X-CSRFToken": csrf})
    assert ret_res.status_code == 200

    r1 = client.get("/api/dashboard/kpis")
    assert r1.get_json()["items_out"] == 2
    assert r1.get_json()["returns_this_week"] == 1

    # 2. Bulk return l2
    bulk_res = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [l2_id]},
        headers={"X-CSRFToken": csrf},
    )
    assert bulk_res.status_code == 200

    r2 = client.get("/api/dashboard/kpis")
    assert r2.get_json()["items_out"] == 1
    assert r2.get_json()["returns_this_week"] == 2

    # 3. Mark l3 lost (item auto-archives, items_out decrements, total_items remains 3)
    lost_res = client.post(f"/api/loans/{l3_id}/lost", headers={"X-CSRFToken": csrf})
    assert lost_res.status_code == 200

    r3 = client.get("/api/dashboard/kpis")
    assert r3.get_json()["items_out"] == 0
    assert r3.get_json()["total_items"] == 3

    # 4. Add a new item
    with dashboard_app.app_context():
        new_item = Item(title="Microphone", category="AV", code="DYN-04")
        db.session.add(new_item)
        db.session.commit()

    r4 = client.get("/api/dashboard/kpis")
    assert r4.get_json()["total_items"] == 4
