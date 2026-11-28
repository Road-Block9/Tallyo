from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.dismissal import AlertDismissal
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.alert_service import AlertService
from app.services.auth_service import AuthService


@pytest.fixture
def alert_app():
    """Application configured for isolated in-memory SQLite testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-alerts-secret-key",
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
def client(alert_app):
    """Test client maintaining session cookies."""
    return alert_app.test_client()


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


def seed_alert_test_data(alert_app):
    """Seed catalog items and loans in various overdue, on-time, and dismissed states."""
    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()

        now = datetime.now(UTC)

        items = [
            Item(code=f"ITM-{i:02d}", title=f"Equipment {i}", category="AV")
            for i in range(1, 10)
        ]
        db.session.add_all(items)
        db.session.commit()

        # 1. Overdue Loan A: mem1, due 5 days ago (oldest overdue)
        l_overdue_a = Loan(
            item_id=items[0].id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=10),
            issued_at=now - timedelta(days=9),
            due_date=now - timedelta(days=5),
        )

        # 2. Overdue Loan B: mem2, due 2 days ago
        l_overdue_b = Loan(
            item_id=items[1].id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=8),
            issued_at=now - timedelta(days=7),
            due_date=now - timedelta(days=2),
        )

        # 3. Overdue Loan C (Less than 24h overdue): mem1, due 6 hours ago
        l_overdue_recent = Loan(
            item_id=items[2].id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=3),
            issued_at=now - timedelta(days=2),
            due_date=now - timedelta(hours=6),
        )

        # 4. On-time Issued Loan: mem2, due 3 days in future
        l_on_time = Loan(
            item_id=items[3].id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=2),
            issued_at=now - timedelta(days=1),
            due_date=now + timedelta(days=3),
        )

        # 5. Exact Timestamp Boundary Loan: due_date == now (tested with fixed ref_time)
        l_exact_boundary = Loan(
            item_id=items[4].id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=4),
            issued_at=now - timedelta(days=3),
            due_date=now,
        )

        # 6. Requested Loan (never generates alert): mem1, no due date
        l_requested = Loan(
            item_id=items[5].id,
            borrower_id=mem1.id,
            status="requested",
            requested_at=now - timedelta(days=1),
        )

        # 7. Returned Loan (due 4 days ago, returned 3 days ago): mem2
        l_returned = Loan(
            item_id=items[6].id,
            borrower_id=mem2.id,
            status="returned",
            requested_at=now - timedelta(days=12),
            issued_at=now - timedelta(days=11),
            due_date=now - timedelta(days=4),
            returned_at=now - timedelta(days=3),
        )

        # 8. Lost Loan (due 6 days ago, lost 5 days ago): mem1
        l_lost = Loan(
            item_id=items[7].id,
            borrower_id=mem1.id,
            status="lost",
            requested_at=now - timedelta(days=15),
            issued_at=now - timedelta(days=14),
            due_date=now - timedelta(days=6),
            lost_at=now - timedelta(days=5),
        )

        # 9. Dismissed Overdue Loan: mem2, due 4 days ago, dismissed by librarian
        l_dismissed = Loan(
            item_id=items[8].id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=9),
            issued_at=now - timedelta(days=8),
            due_date=now - timedelta(days=4),
        )

        db.session.add_all(
            [
                l_overdue_a,
                l_overdue_b,
                l_overdue_recent,
                l_on_time,
                l_exact_boundary,
                l_requested,
                l_returned,
                l_lost,
                l_dismissed,
            ]
        )
        db.session.commit()

        # Create dismissal for l_dismissed
        dismissal = AlertDismissal(
            loan_id=l_dismissed.id,
            dismissed_by_id=lib.id,
            dismissed_at=now - timedelta(days=1),
        )
        db.session.add(dismissal)
        db.session.commit()

        return {
            "lib_id": lib.id,
            "mem1_id": mem1.id,
            "mem2_id": mem2.id,
            "l_overdue_a_id": l_overdue_a.id,
            "l_overdue_b_id": l_overdue_b.id,
            "l_overdue_recent_id": l_overdue_recent.id,
            "l_on_time_id": l_on_time.id,
            "l_exact_boundary_id": l_exact_boundary.id,
            "l_requested_id": l_requested.id,
            "l_returned_id": l_returned.id,
            "l_lost_id": l_lost.id,
            "l_dismissed_id": l_dismissed.id,
            "now": now,
        }


# ---------------------------------------------------------------------------
# 1. Authorization & Role Scoping Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_requests_to_alerts_return_401(client):
    """Unauthenticated access to alert endpoints returns HTTP 401 Unauthorized."""
    res_alerts = client.get("/api/alerts/overdue")
    assert res_alerts.status_code == 401
    assert res_alerts.get_json()["error"] == "Unauthorized"

    res_count = client.get("/api/alerts/overdue/count")
    assert res_count.status_code == 401
    assert res_count.get_json()["error"] == "Unauthorized"


def test_members_cannot_access_alerts_endpoints_return_403(alert_app, client):
    """Members attempting to access alert endpoints are rejected with HTTP 403 Forbidden."""
    seed_alert_test_data(alert_app)
    login_user(client, "member1@tallyo.dev")

    res_alerts = client.get("/api/alerts/overdue")
    assert res_alerts.status_code == 403
    assert res_alerts.get_json()["error"] == "Forbidden"

    res_count = client.get("/api/alerts/overdue/count")
    assert res_count.status_code == 403
    assert res_count.get_json()["error"] == "Forbidden"


# ---------------------------------------------------------------------------
# 2. Overdue Alert Retrieval & Filtering Tests
# ---------------------------------------------------------------------------


def test_librarian_retrieves_active_overdue_alerts(alert_app, client):
    """Librarians retrieve all active, undismissed overdue loans with correct fields."""
    data = seed_alert_test_data(alert_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/alerts/overdue")
    assert res.status_code == 200
    body = res.get_json()
    assert "alerts" in body
    assert "count" in body

    alert_ids = [a["loan_id"] for a in body["alerts"]]

    # Must contain active overdue loans A, B, and Recent
    assert data["l_overdue_a_id"] in alert_ids
    assert data["l_overdue_b_id"] in alert_ids
    assert data["l_overdue_recent_id"] in alert_ids

    # Exclusions
    assert data["l_on_time_id"] not in alert_ids  # future due date
    assert data["l_requested_id"] not in alert_ids  # status == requested
    assert data["l_returned_id"] not in alert_ids  # status == returned
    assert data["l_lost_id"] not in alert_ids  # status == lost
    assert data["l_dismissed_id"] not in alert_ids  # dismissed in alert_dismissals

    # Check alert structure
    first_alert = body["alerts"][0]
    required_keys = {
        "loan_id",
        "item_id",
        "item_title",
        "item_code",
        "borrower_id",
        "borrower_email",
        "due_date",
        "issued_at",
        "days_overdue",
        "overdue_duration_seconds",
        "overdue_duration",
    }
    assert required_keys.issubset(first_alert.keys())


def test_loans_overdue_by_less_than_24_hours_appear_as_active_alerts(
    alert_app, client
):
    """A loan overdue by less than 24 hours appears with days_overdue=0 and active status."""
    data = seed_alert_test_data(alert_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/alerts/overdue")
    assert res.status_code == 200
    body = res.get_json()

    recent_alert = next(
        (a for a in body["alerts"] if a["loan_id"] == data["l_overdue_recent_id"]),
        None,
    )
    assert recent_alert is not None
    # Overdue by 6 hours: days_overdue == 0, but duration > 0
    assert recent_alert["days_overdue"] == 0
    assert recent_alert["overdue_duration_seconds"] >= 5 * 3600
    assert "hour" in recent_alert["overdue_duration"]


def test_alerts_ordered_by_due_date_ascending_longest_overdue_first(
    alert_app, client
):
    """Alerts are sorted by due_date ascending (longest overdue loans appear first)."""
    data = seed_alert_test_data(alert_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/alerts/overdue")
    assert res.status_code == 200
    body = res.get_json()
    alerts = body["alerts"]

    # Filter to the known overdue loans A (-5d), B (-2d), Recent (-6h)
    relevant_alerts = [
        a
        for a in alerts
        if a["loan_id"]
        in {
            data["l_overdue_a_id"],
            data["l_overdue_b_id"],
            data["l_overdue_recent_id"],
        }
    ]
    assert len(relevant_alerts) == 3

    # Longest overdue first: A (due -5d) < B (due -2d) < Recent (due -6h)
    expected_order = [
        data["l_overdue_a_id"],
        data["l_overdue_b_id"],
        data["l_overdue_recent_id"],
    ]
    actual_order = [a["loan_id"] for a in relevant_alerts]
    assert actual_order == expected_order


def test_alerts_deterministic_tie_breaker_on_loan_id(alert_app, client):
    """Loans with identical due dates are deterministically ordered by loan ID ascending."""
    with alert_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)
        shared_due_date = now - timedelta(days=3)

        i1 = Item(code="TIE-01", title="Tie Item 1", category="AV")
        i2 = Item(code="TIE-02", title="Tie Item 2", category="AV")
        db.session.add_all([i1, i2])
        db.session.commit()

        l1 = Loan(
            item_id=i1.id,
            borrower_id=mem.id,
            status="issued",
            requested_at=now - timedelta(days=7),
            issued_at=now - timedelta(days=6),
            due_date=shared_due_date,
        )
        l2 = Loan(
            item_id=i2.id,
            borrower_id=mem.id,
            status="issued",
            requested_at=now - timedelta(days=7),
            issued_at=now - timedelta(days=6),
            due_date=shared_due_date,
        )
        db.session.add_all([l1, l2])
        db.session.commit()
        l1_id, l2_id = l1.id, l2.id

    login_user(client, "librarian@tallyo.dev")
    res = client.get("/api/alerts/overdue")
    assert res.status_code == 200
    alerts = res.get_json()["alerts"]

    tie_alerts = [a for a in alerts if a["loan_id"] in {l1_id, l2_id}]
    assert len(tie_alerts) == 2
    # Secondary order: loan.id asc
    assert tie_alerts[0]["loan_id"] == min(l1_id, l2_id)
    assert tie_alerts[1]["loan_id"] == max(l1_id, l2_id)


# ---------------------------------------------------------------------------
# 3. Notification Count API Tests
# ---------------------------------------------------------------------------


def test_overdue_alerts_count_matches_active_alerts(alert_app, client):
    """The count endpoint returns the exact number of active undismissed alerts."""
    seed_alert_test_data(alert_app)
    login_user(client, "librarian@tallyo.dev")

    res_list = client.get("/api/alerts/overdue")
    assert res_list.status_code == 200
    list_count = len(res_list.get_json()["alerts"])

    res_count = client.get("/api/alerts/overdue/count")
    assert res_count.status_code == 200
    body_count = res_count.get_json()
    assert "count" in body_count
    assert body_count["count"] == list_count


def test_empty_alerts_count_returns_zero(alert_app, client):
    """When no overdue loans exist, both count and listing return zero / empty collection."""
    login_user(client, "librarian@tallyo.dev")

    res_list = client.get("/api/alerts/overdue")
    assert res_list.status_code == 200
    assert res_list.get_json()["alerts"] == []
    assert res_list.get_json()["count"] == 0

    res_count = client.get("/api/alerts/overdue/count")
    assert res_count.status_code == 200
    assert res_count.get_json()["count"] == 0


# ---------------------------------------------------------------------------
# 4. Lifecycle Transitions Removing Overdue Alerts
# ---------------------------------------------------------------------------


def test_returning_overdue_loan_removes_alert(alert_app, client):
    """When an overdue loan is returned, it is immediately removed from active alerts."""
    data = seed_alert_test_data(alert_app)
    login_user(client, "librarian@tallyo.dev")

    # Initial count
    initial_count = client.get("/api/alerts/overdue/count").get_json()["count"]
    assert initial_count > 0

    # Process return of overdue loan A
    csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res_ret = client.post(
        f"/api/loans/{data['l_overdue_a_id']}/return",
        json={"notes": "Returned late"},
        headers={"X-CSRFToken": csrf},
    )
    assert res_ret.status_code == 200

    # Verify alert is gone and count decremented by 1
    new_count = client.get("/api/alerts/overdue/count").get_json()["count"]
    assert new_count == initial_count - 1

    res_alerts = client.get("/api/alerts/overdue")
    alert_ids = [a["loan_id"] for a in res_alerts.get_json()["alerts"]]
    assert data["l_overdue_a_id"] not in alert_ids


def test_marking_overdue_loan_lost_removes_alert(alert_app, client):
    """When an overdue loan is marked lost, it is immediately removed from active alerts."""
    data = seed_alert_test_data(alert_app)
    login_user(client, "librarian@tallyo.dev")

    # Initial count
    initial_count = client.get("/api/alerts/overdue/count").get_json()["count"]
    assert initial_count > 0

    # Mark overdue loan B as lost
    csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res_lost = client.post(
        f"/api/loans/{data['l_overdue_b_id']}/lost",
        json={"notes": "Declared lost by patron"},
        headers={"X-CSRFToken": csrf},
    )
    assert res_lost.status_code == 200

    # Verify alert is gone and count decremented by 1
    new_count = client.get("/api/alerts/overdue/count").get_json()["count"]
    assert new_count == initial_count - 1

    res_alerts = client.get("/api/alerts/overdue")
    alert_ids = [a["loan_id"] for a in res_alerts.get_json()["alerts"]]
    assert data["l_overdue_b_id"] not in alert_ids


def test_dismissal_is_per_loan_and_does_not_suppress_subsequent_loan(
    alert_app, client
):
    """Dismissing a loan suppresses only that loan; subsequent loans for the same item alert normally."""
    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()

        now = datetime.now(UTC)

        item = Item(code="SUB-01", title="Subsequent Item", category="Lab")
        db.session.add(item)
        db.session.commit()

        # Historical Loan 1: Returned, had a dismissal
        l1 = Loan(
            item_id=item.id,
            borrower_id=mem1.id,
            status="returned",
            requested_at=now - timedelta(days=30),
            issued_at=now - timedelta(days=29),
            due_date=now - timedelta(days=20),
            returned_at=now - timedelta(days=18),
        )
        db.session.add(l1)
        db.session.commit()

        d1 = AlertDismissal(
            loan_id=l1.id, dismissed_by_id=lib.id, dismissed_at=now - timedelta(days=19)
        )
        db.session.add(d1)
        db.session.commit()

        # Subsequent Loan 2 on same item: Currently overdue, NOT dismissed
        l2 = Loan(
            item_id=item.id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=10),
            issued_at=now - timedelta(days=9),
            due_date=now - timedelta(days=3),
        )
        db.session.add(l2)
        db.session.commit()
        l2_id = l2.id

    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/alerts/overdue")
    assert res.status_code == 200
    alert_ids = [a["loan_id"] for a in res.get_json()["alerts"]]
    # l2 must appear as an active alert despite item having prior loan with dismissal
    assert l2_id in alert_ids


# ---------------------------------------------------------------------------
# 5. Direct Service Unit Tests (AlertService)
# ---------------------------------------------------------------------------


def test_alert_service_direct_invocations(alert_app):
    """Direct invocation of AlertService methods produces accurate data and counts."""
    data = seed_alert_test_data(alert_app)
    with alert_app.app_context():
        # Using exact reference_time matching seed 'now'
        ref = data["now"]

        alerts_data, err, code = AlertService.get_overdue_alerts(reference_time=ref)
        assert err is None
        assert code == 200
        alert_loan_ids = [a["loan_id"] for a in alerts_data["alerts"]]

        assert data["l_overdue_a_id"] in alert_loan_ids
        assert data["l_overdue_b_id"] in alert_loan_ids
        assert data["l_overdue_recent_id"] in alert_loan_ids
        assert data["l_on_time_id"] not in alert_loan_ids
        assert data["l_exact_boundary_id"] not in alert_loan_ids  # due == ref -> NOT overdue

        count_data, err_c, code_c = AlertService.get_overdue_alerts_count(
            reference_time=ref
        )
        assert err_c is None
        assert code_c == 200
        assert count_data["count"] == len(alerts_data["alerts"])
