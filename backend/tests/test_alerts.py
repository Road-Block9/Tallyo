from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from app import create_app, db
from app.models.dismissal import AlertDismissal
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.alert_service import AlertService
from app.services.auth_service import AuthService
from app.services.loan_service import LoanService
from sqlalchemy.exc import IntegrityError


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


# ---------------------------------------------------------------------------
# 6. Alert Dismissal Authorization & CSRF Tests (Batch 9.2)
# ---------------------------------------------------------------------------


def test_unauthenticated_dismissal_returns_401(client, alert_app):
    """Unauthenticated requests with CSRF token return HTTP 401 Unauthorized."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_a_id"]

    csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 401
    assert res.get_json()["error"] == "Unauthorized"


def test_member_cannot_dismiss_alert_returns_403(client, alert_app):
    """Members cannot dismiss alerts, including for their own overdue loans (HTTP 403)."""
    data = seed_alert_test_data(alert_app)
    # l_overdue_a is borrowed by member1
    loan_id = data["l_overdue_a_id"]

    csrf = login_user(client, "member1@tallyo.dev")
    res = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"


def test_csrf_protection_on_dismissal(client, alert_app):
    """Dismissal requests without valid CSRF tokens are rejected with HTTP 400."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_a_id"]

    login_user(client, "librarian@tallyo.dev")
    # Make POST without X-CSRFToken header
    res = client.post(f"/api/alerts/overdue/{loan_id}/dismiss")
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# 7. Alert Dismissal Functional & Idempotency Tests (Batch 9.2)
# ---------------------------------------------------------------------------


def test_librarian_dismisses_overdue_loan_successfully(client, alert_app):
    """Librarian successfully dismisses an active overdue loan alert (HTTP 200)."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_a_id"]

    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id

    csrf = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 200
    body = res.get_json()

    # Verify structured response attributes
    assert body["loan_id"] == loan_id
    assert body["status"] == "dismissed"
    assert body["dismissed"] is True
    assert body["dismissed_by_id"] == lib_id
    assert "dismissed_at" in body
    assert body["dismissal"]["loan_id"] == loan_id
    assert body["dismissal"]["dismissed_by_id"] == lib_id

    # Verify database persistence
    with alert_app.app_context():
        d_records = AlertDismissal.query.filter_by(loan_id=loan_id).all()
        assert len(d_records) == 1
        d = d_records[0]
        assert d.loan_id == loan_id
        assert d.dismissed_by_id == lib_id
        assert d.dismissed_at is not None


def test_idempotent_repeated_dismissal_preserves_original_record(client, alert_app):
    """Repeated dismissal requests are idempotent and preserve original librarian & timestamp."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_b_id"]

    # Provision a second librarian
    with alert_app.app_context():
        AuthService.create_librarian("librarian2@tallyo.dev", "Password123!")
        lib1 = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib1_id = lib1.id

    # First dismissal by Librarian 1
    csrf1 = login_user(client, "librarian@tallyo.dev")
    res1 = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf1},
    )
    assert res1.status_code == 200
    body1 = res1.get_json()
    orig_timestamp = body1["dismissed_at"]
    orig_librarian_id = body1["dismissed_by_id"]
    assert orig_librarian_id == lib1_id

    # Second dismissal by Librarian 2 (repeated request)
    csrf2 = login_user(client, "librarian2@tallyo.dev")
    res2 = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf2},
    )
    assert res2.status_code == 200
    body2 = res2.get_json()

    # Original dismissal metadata must be strictly preserved
    assert body2["loan_id"] == loan_id
    assert body2["dismissed_at"] == orig_timestamp
    assert body2["dismissed_by_id"] == orig_librarian_id  # Still Librarian 1!
    assert body2["dismissed"] is True

    # Database must contain exactly one record
    with alert_app.app_context():
        assert AlertDismissal.query.filter_by(loan_id=loan_id).count() == 1


def test_previously_dismissed_loan_retry_after_return_or_lost(client, alert_app):
    """Previously dismissed loans support successful retries even after being returned or marked lost."""
    data = seed_alert_test_data(alert_app)
    loan_a_id = data["l_overdue_a_id"]
    loan_b_id = data["l_overdue_b_id"]

    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id

    # 1. Dismiss Loan A and Loan B
    csrf = login_user(client, "librarian@tallyo.dev")
    res_a = client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_a.status_code == 200
    res_b = client.post(
        f"/api/alerts/overdue/{loan_b_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_b.status_code == 200

    # 2. Return Loan A via LoanService
    with alert_app.app_context():
        _ret_data, err, code = LoanService.return_loan(loan_id=loan_a_id, librarian_id=lib_id)
        assert err is None
        assert code == 200

    # 3. Mark Loan B lost via LoanService
    with alert_app.app_context():
        _lost_data, err, code = LoanService.mark_loan_lost(loan_id=loan_b_id, librarian_id=lib_id)
        assert err is None
        assert code == 200

    # 4. Retry dismissal on returned Loan A -> Must succeed (200) idempotently
    res_a_retry = client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_a_retry.status_code == 200
    assert res_a_retry.get_json()["loan_id"] == loan_a_id
    assert res_a_retry.get_json()["status"] == "dismissed"

    # 5. Retry dismissal on lost Loan B -> Must succeed (200) idempotently
    res_b_retry = client.post(
        f"/api/alerts/overdue/{loan_b_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_b_retry.status_code == 200
    assert res_b_retry.get_json()["loan_id"] == loan_b_id
    assert res_b_retry.get_json()["status"] == "dismissed"


def test_ineligible_loans_rejected_with_409(client, alert_app):
    """Ineligible loans (requested, future due dates, exact boundary, returned, lost without dismissal) return 409."""
    data = seed_alert_test_data(alert_app)
    csrf = login_user(client, "librarian@tallyo.dev")

    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id

    # 1. Requested loan (not issued) -> 409
    res_req = client.post(
        f"/api/alerts/overdue/{data['l_requested_id']}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_req.status_code == 409
    assert res_req.get_json()["error"] == "Conflict"

    # 2. Issued on-time loan with future due date -> 409
    res_ontime = client.post(
        f"/api/alerts/overdue/{data['l_on_time_id']}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_ontime.status_code == 409

    # 3. Issued loan with due date exactly now/boundary evaluated against reference_time -> 409
    with alert_app.app_context():
        _data_b, err_b, code_b = AlertService.dismiss_overdue_alert(
            loan_id=data["l_exact_boundary_id"],
            librarian_id=lib_id,
            reference_time=data["now"],
        )
        assert code_b == 409
        assert err_b["error"] == "Conflict"

    # 4. Returned loan without prior dismissal -> 409
    res_ret = client.post(
        f"/api/alerts/overdue/{data['l_returned_id']}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_ret.status_code == 409

    # 5. Lost loan without prior dismissal -> 409
    res_lost = client.post(
        f"/api/alerts/overdue/{data['l_lost_id']}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_lost.status_code == 409


def test_nonexistent_and_invalid_loan_id(client, alert_app):
    """Nonexistent loans return 404, invalid loan IDs return 400."""
    csrf = login_user(client, "librarian@tallyo.dev")

    # Nonexistent loan -> 404
    res_404 = client.post(
        "/api/alerts/overdue/999999/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_404.status_code == 404
    assert res_404.get_json()["error"] == "Not Found"

    # Direct service test with non-positive integer -> 400
    with alert_app.app_context():
        _data, err, code = AlertService.dismiss_overdue_alert(loan_id=0, librarian_id=1)
        assert code == 400
        assert err["error"] == "Bad Request"

        _data2, err2, code2 = AlertService.dismiss_overdue_alert(loan_id=-5, librarian_id=1)
        assert code2 == 400
        assert err2["error"] == "Bad Request"


# ---------------------------------------------------------------------------
# 8. Alert List & Count Integration Tests (Batch 9.2)
# ---------------------------------------------------------------------------


def test_dismissal_immediately_affects_alert_list_and_count(client, alert_app):
    """Dismissing an overdue loan immediately removes it from active alerts and decrements count."""
    data = seed_alert_test_data(alert_app)
    loan_a_id = data["l_overdue_a_id"]
    loan_b_id = data["l_overdue_b_id"]
    loan_rec_id = data["l_overdue_recent_id"]

    csrf = login_user(client, "librarian@tallyo.dev")

    # Initial count
    res_cnt0 = client.get("/api/alerts/overdue/count")
    init_cnt = res_cnt0.get_json()["count"]
    assert init_cnt >= 3

    # Dismiss Loan A
    res_dismiss = client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_dismiss.status_code == 200

    # Count must immediately decrement by 1
    res_cnt1 = client.get("/api/alerts/overdue/count")
    assert res_cnt1.get_json()["count"] == init_cnt - 1

    # Active alerts list must contain Loan B and Loan Recent, but NOT Loan A
    res_list1 = client.get("/api/alerts/overdue")
    assert res_list1.status_code == 200
    active_ids = [a["loan_id"] for a in res_list1.get_json()["alerts"]]
    assert loan_a_id not in active_ids
    assert loan_b_id in active_ids
    assert loan_rec_id in active_ids


def test_all_librarians_observe_same_dismissal_state_across_sessions(client, alert_app):
    """All librarians observe the exact same dismissal state across logout/login sessions."""
    data = seed_alert_test_data(alert_app)
    loan_a_id = data["l_overdue_a_id"]

    with alert_app.app_context():
        AuthService.create_librarian("librarian_observer@tallyo.dev", "Password123!")

    # Check initial count
    csrf1 = login_user(client, "librarian@tallyo.dev")
    init_cnt = client.get("/api/alerts/overdue/count").get_json()["count"]

    # Librarian 1 dismisses Loan A
    client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf1},
    )
    expected_count = init_cnt - 1

    # Log out
    client.post("/api/auth/logout", headers={"X-CSRFToken": csrf1})

    # Log in as Librarian Observer
    login_user(client, "librarian_observer@tallyo.dev")
    res_cnt = client.get("/api/alerts/overdue/count")
    assert res_cnt.get_json()["count"] == expected_count

    res_list = client.get("/api/alerts/overdue")
    active_ids = [a["loan_id"] for a in res_list.get_json()["alerts"]]
    assert loan_a_id not in active_ids


# ---------------------------------------------------------------------------
# 9. Preservation of Loan Properties & Audit Events (Batch 9.2)
# ---------------------------------------------------------------------------


def test_dismissal_preserves_loan_properties_and_search_filtering(client, alert_app):
    """Dismissing an alert does not change loan status, due date, audit events, or loan discovery."""
    data = seed_alert_test_data(alert_app)
    loan_a_id = data["l_overdue_a_id"]

    with alert_app.app_context():
        l_before = db.session.get(Loan, loan_a_id)
        orig_status = l_before.status
        orig_due_date = l_before.due_date
        orig_events_count = LoanEvent.query.filter_by(loan_id=loan_a_id).count()

    csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )

    # Verify loan properties in database are completely unchanged
    with alert_app.app_context():
        l_after = db.session.get(Loan, loan_a_id)
        assert l_after.status == orig_status  # Still 'issued'
        assert l_after.due_date == orig_due_date
        assert l_after.is_overdue is True
        # Audit events must remain unchanged (no dismissal event in loan_events)
        assert LoanEvent.query.filter_by(loan_id=loan_a_id).count() == orig_events_count

    # Verify loan discovery API: loan still appears in overdue loan search and general loan list
    res_overdue_search = client.get("/api/loans?status=overdue")
    assert res_overdue_search.status_code == 200
    overdue_loan_ids = [l["id"] for l in res_overdue_search.get_json()["loans"]]
    assert loan_a_id in overdue_loan_ids

    res_all_loans = client.get("/api/loans")
    assert res_all_loans.status_code == 200
    all_loan_ids = [l["id"] for l in res_all_loans.get_json()["loans"]]
    assert loan_a_id in all_loan_ids


# ---------------------------------------------------------------------------
# 10. Subsequent Loan Alert Lifecycle Verification (Batch 9.2)
# ---------------------------------------------------------------------------


def test_subsequent_overdue_loan_on_same_item_generates_new_alert_after_dismissal(
    client, alert_app
):
    """Subsequent overdue loans on the same item generate fresh alerts despite prior loan dismissal."""
    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem1_id = mem1.id
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()
        mem2_id = mem2.id
        now = datetime.now(UTC)

        item = Item(code="CYCLE-ITEM-01", title="Recycled Camera", category="AV")
        db.session.add(item)
        db.session.commit()

        # Step 1: Loan A issued and becomes overdue
        loan_a = Loan(
            item_id=item.id,
            borrower_id=mem1_id,
            status="issued",
            requested_at=now - timedelta(days=10),
            issued_at=now - timedelta(days=9),
            due_date=now - timedelta(days=3),
        )
        db.session.add(loan_a)
        db.session.commit()
        loan_a_id = loan_a.id
        item_id = item.id

    csrf = login_user(client, "librarian@tallyo.dev")

    # Step 2: Loan A appears as active alert
    res1 = client.get("/api/alerts/overdue")
    assert loan_a_id in [a["loan_id"] for a in res1.get_json()["alerts"]]

    # Step 3: Dismiss Loan A
    res_dismiss_a = client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_dismiss_a.status_code == 200

    # Step 4: Loan A disappears from active alerts
    res2 = client.get("/api/alerts/overdue")
    assert loan_a_id not in [a["loan_id"] for a in res2.get_json()["alerts"]]

    # Step 5: Loan A is returned
    with alert_app.app_context():
        _, err, code = LoanService.return_loan(loan_id=loan_a_id, librarian_id=lib_id)
        assert err is None
        assert code == 200

    # Step 6: Loan B issued for same item and becomes overdue
    with alert_app.app_context():
        loan_b = Loan(
            item_id=item_id,
            borrower_id=mem2_id,
            status="issued",
            requested_at=now - timedelta(days=2),
            issued_at=now - timedelta(days=2),
            due_date=now - timedelta(hours=2),
        )
        db.session.add(loan_b)
        db.session.commit()
        loan_b_id = loan_b.id

    # Step 7: Loan B must appear in active overdue alerts (Loan A's dismissal does NOT suppress Loan B)
    res3 = client.get("/api/alerts/overdue")
    alert_ids = [a["loan_id"] for a in res3.get_json()["alerts"]]
    assert loan_b_id in alert_ids

    # Step 8: Dismiss Loan B -> succeeds and creates its own independent dismissal record
    res_dismiss_b = client.post(
        f"/api/alerts/overdue/{loan_b_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_dismiss_b.status_code == 200

    with alert_app.app_context():
        assert AlertDismissal.query.filter_by(loan_id=loan_a_id).count() == 1
        assert AlertDismissal.query.filter_by(loan_id=loan_b_id).count() == 1


# ---------------------------------------------------------------------------
# 11. Security, Payload Immunity & Concurrency Tests (Batch 9.2)
# ---------------------------------------------------------------------------


def test_client_supplied_body_cannot_override_librarian_or_timestamp(client, alert_app):
    """Client-supplied identity or timestamps in JSON body are completely ignored."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_b_id"]

    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id

    csrf = login_user(client, "librarian@tallyo.dev")
    spoofed_payload = {
        "dismissed_by_id": 99999,
        "dismissed_at": "2015-01-01T00:00:00+00:00",
        "loan_id": 88888,
    }
    res = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        json=spoofed_payload,
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 200
    body = res.get_json()

    # Identity and timestamp must be server-derived
    assert body["dismissed_by_id"] == lib_id
    assert body["loan_id"] == loan_id
    assert not body["dismissed_at"].startswith("2015")

    with alert_app.app_context():
        d = AlertDismissal.query.filter_by(loan_id=loan_id).first()
        assert d.dismissed_by_id == lib_id
        assert d.dismissed_at.year >= 2026


def test_concurrency_integrity_error_recovery(alert_app):
    """Direct AlertService catches IntegrityError and recovers existing record idempotently."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_a_id"]

    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id

        # First call succeeds
        res1, err1, code1 = AlertService.dismiss_overdue_alert(loan_id=loan_id, librarian_id=lib_id)
        assert err1 is None
        assert code1 == 200
        assert res1["status"] == "dismissed"

        # Simulate a race condition where db.session.commit() raises IntegrityError
        with patch.object(db.session, "commit", side_effect=IntegrityError("stmt", "params", "orig")):
            res2, err2, code2 = AlertService.dismiss_overdue_alert(
                loan_id=loan_id, librarian_id=lib_id
            )
            # Must catch IntegrityError, rollback, retrieve existing record and return 200
            assert err2 is None
            assert code2 == 200
            assert res2["loan_id"] == loan_id
            assert res2["dismissed_by_id"] == lib_id


def test_dismissal_versus_return_concurrency_order(alert_app):
    """Verifies lock ordering behavior between dismissal and return operations."""
    data = seed_alert_test_data(alert_app)
    loan_id = data["l_overdue_b_id"]

    with alert_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id

        # When return completes first, the loan status transitions to 'returned'
        _ret_data, err_ret, code_ret = LoanService.return_loan(
            loan_id=loan_id, librarian_id=lib_id
        )
        assert err_ret is None
        assert code_ret == 200

        # Subsequent dismissal attempt on returned (undismissed) loan must return 409 Conflict
        _d_data, err_d, code_d = AlertService.dismiss_overdue_alert(
            loan_id=loan_id, librarian_id=lib_id
        )
        assert code_d == 409
        assert err_d["error"] == "Conflict"
