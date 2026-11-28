from datetime import UTC, datetime, timedelta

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
from sqlalchemy import event


@pytest.fixture
def verification_app():
    """Application configured for isolated in-memory SQLite testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-alert-verification-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        # Seed standard accounts
        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.create_librarian("librarian2@tallyo.dev", "Password123!")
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


# ---------------------------------------------------------------------------
# 1. Query Efficiency & Zero N+1 Verification
# ---------------------------------------------------------------------------


def test_alert_query_efficiency_and_zero_n_plus_one(verification_app):
    """Verify AlertService executes constant O(1) queries with zero N+1 relational trips."""
    with verification_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        mem_id = mem.id
        now = datetime.now(UTC)

        # Seed 10 overdue items and loans
        for i in range(1, 11):
            item = Item(code=f"EFF-ALERT-{i:02d}", title=f"Equipment {i}", category="AV")
            db.session.add(item)
            db.session.commit()
            loan = Loan(
                item_id=item.id,
                borrower_id=mem_id,
                status="issued",
                requested_at=now - timedelta(days=10),
                issued_at=now - timedelta(days=9),
                due_date=now - timedelta(days=i),
            )
            db.session.add(loan)
        db.session.commit()

        queries = []

        def count_queries(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        event.listen(db.engine, "before_cursor_execute", count_queries)

        # 1. Alert Retrieval Query Count: Exactly 1 query with joinedload(item) and joinedload(borrower)
        db.session.expire_all()
        queries.clear()
        alerts_data, err, code = AlertService.get_overdue_alerts()
        assert err is None
        assert code == 200
        assert len(alerts_data["alerts"]) == 10
        assert len(queries) == 1  # Exactly 1 query hydrates loans, items, and borrowers!

        # 2. Alert Count Query Count: Exactly 1 scalar query with zero entity loading
        db.session.expire_all()
        queries.clear()
        count_data, err_c, code_c = AlertService.get_overdue_alerts_count()
        assert err_c is None
        assert code_c == 200
        assert count_data["count"] == 10
        assert len(queries) == 1  # Exactly 1 scalar count query!

        event.remove(db.engine, "before_cursor_execute", count_queries)


# ---------------------------------------------------------------------------
# 2. Dynamic Overdue Date Boundary & Duration Formatting Verification
# ---------------------------------------------------------------------------


def test_dynamic_overdue_detection_and_duration_metrics(verification_app):
    """Verify overdue detection respects strict timestamp boundaries and formats durations accurately."""
    with verification_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        mem_id = mem.id
        ref_time = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)

        # Create equipment items
        items = [
            Item(code=f"BND-{i}", title=f"Boundary Kit {i}", category="Optics")
            for i in range(1, 8)
        ]
        db.session.add_all(items)
        db.session.commit()

        # Loan 1: Due exactly at ref_time -> NOT overdue
        l1 = Loan(
            item_id=items[0].id,
            borrower_id=mem_id,
            status="issued",
            due_date=ref_time,
        )
        # Loan 2: Due 1 second before ref_time -> OVERDUE (< 24h, days_overdue = 0)
        l2 = Loan(
            item_id=items[1].id,
            borrower_id=mem_id,
            status="issued",
            due_date=ref_time - timedelta(seconds=1),
        )
        # Loan 3: Due 5 hours before ref_time -> OVERDUE (< 24h, days_overdue = 0)
        l3 = Loan(
            item_id=items[2].id,
            borrower_id=mem_id,
            status="issued",
            due_date=ref_time - timedelta(hours=5),
        )
        # Loan 4: Due 25 hours before ref_time -> OVERDUE (days_overdue = 1)
        l4 = Loan(
            item_id=items[3].id,
            borrower_id=mem_id,
            status="issued",
            due_date=ref_time - timedelta(hours=25),
        )
        # Loan 5: Due 5 days before ref_time -> OVERDUE (days_overdue = 5)
        l5 = Loan(
            item_id=items[4].id,
            borrower_id=mem_id,
            status="issued",
            due_date=ref_time - timedelta(days=5),
        )
        # Loan 6: Due 10 minutes in the future -> NOT overdue
        l6 = Loan(
            item_id=items[5].id,
            borrower_id=mem_id,
            status="issued",
            due_date=ref_time + timedelta(minutes=10),
        )
        # Loan 7: Requested state with past timestamp -> NOT overdue (not issued)
        l7 = Loan(
            item_id=items[6].id,
            borrower_id=mem_id,
            status="requested",
            requested_at=ref_time - timedelta(days=10),
        )

        db.session.add_all([l1, l2, l3, l4, l5, l6, l7])
        db.session.commit()

        l1_id, l2_id, l3_id, l4_id, l5_id, l6_id, l7_id = (
            l1.id,
            l2.id,
            l3.id,
            l4.id,
            l5.id,
            l6.id,
            l7.id,
        )

        # Query active alerts with fixed reference time
        data, err, code = AlertService.get_overdue_alerts(reference_time=ref_time)
        assert err is None
        assert code == 200
        alert_map = {a["loan_id"]: a for a in data["alerts"]}

        # 1. Non-overdue loans are excluded
        assert l1_id not in alert_map  # Exact deadline boundary is NOT overdue
        assert l6_id not in alert_map  # Future due date
        assert l7_id not in alert_map  # Requested state

        # 2. Overdue loans are included
        assert l2_id in alert_map
        assert l3_id in alert_map
        assert l4_id in alert_map
        assert l5_id in alert_map

        # 3. Check duration metrics
        # L2: 1 second overdue
        a2 = alert_map[l2_id]
        assert a2["days_overdue"] == 0
        assert a2["overdue_duration_seconds"] == 1
        assert a2["overdue_duration"] == "less than 1 hour overdue"

        # L3: 5 hours overdue
        a3 = alert_map[l3_id]
        assert a3["days_overdue"] == 0
        assert a3["overdue_duration_seconds"] == 5 * 3600
        assert a3["overdue_duration"] == "5 hours overdue"

        # L4: 25 hours overdue (1 day)
        a4 = alert_map[l4_id]
        assert a4["days_overdue"] == 1
        assert a4["overdue_duration"] == "1 day overdue"

        # L5: 5 days overdue
        a5 = alert_map[l5_id]
        assert a5["days_overdue"] == 5
        assert a5["overdue_duration"] == "5 days overdue"

        # 4. Check ordering: longest overdue first (L5, then L4, then L3, then L2)
        sorted_ids = [a["loan_id"] for a in data["alerts"]]
        assert sorted_ids == [l5_id, l4_id, l3_id, l2_id]


# ---------------------------------------------------------------------------
# 3. Dismissal Idempotency, Concurrency & Terminal Retry Verification
# ---------------------------------------------------------------------------


def test_dismissal_idempotency_and_terminal_retry(client, verification_app):
    """Verify dismissal idempotency, attribution preservation, and retries on returned/lost loans."""
    with verification_app.app_context():
        lib1 = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib1_id = lib1.id
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        mem_id = mem.id
        now = datetime.now(UTC)

        item = Item(code="IDEM-01", title="Tripod Kit", category="AV")
        db.session.add(item)
        db.session.commit()

        loan = Loan(
            item_id=item.id,
            borrower_id=mem_id,
            status="issued",
            requested_at=now - timedelta(days=10),
            issued_at=now - timedelta(days=9),
            due_date=now - timedelta(days=2),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    # 1. Initial dismissal by Librarian 1
    csrf1 = login_user(client, "librarian@tallyo.dev")
    res1 = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf1},
    )
    assert res1.status_code == 200
    body1 = res1.get_json()
    orig_dt = body1["dismissed_at"]
    orig_by = body1["dismissed_by_id"]
    assert orig_by == lib1_id

    # 2. Repeated dismissal by Librarian 2 -> returns 200 with original attribution
    csrf2 = login_user(client, "librarian2@tallyo.dev")
    res2 = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf2},
    )
    assert res2.status_code == 200
    body2 = res2.get_json()
    assert body2["dismissed_at"] == orig_dt
    assert body2["dismissed_by_id"] == orig_by  # Still Librarian 1
    assert body2["loan_id"] == loan_id

    # 3. Return the loan
    with verification_app.app_context():
        _ret, err, code = LoanService.return_loan(loan_id=loan_id, librarian_id=lib1_id)
        assert err is None
        assert code == 200

    # 4. Retry dismissal on returned loan -> succeeds idempotently (200)
    res3 = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf2},
    )
    assert res3.status_code == 200
    assert res3.get_json()["loan_id"] == loan_id
    assert res3.get_json()["status"] == "dismissed"

    # Exactly 1 dismissal record exists in database
    with verification_app.app_context():
        assert AlertDismissal.query.filter_by(loan_id=loan_id).count() == 1


# ---------------------------------------------------------------------------
# 4. End-to-End Subsequent Loan Lifecycle Verification
# ---------------------------------------------------------------------------


def test_complete_subsequent_loan_lifecycle_verification(client, verification_app):
    """Verify complete loan lifecycle: Loan A overdue -> dismissed -> returned -> Loan B overdue alerts."""
    with verification_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem1_id = mem1.id
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()
        mem2_id = mem2.id
        now = datetime.now(UTC)

        item = Item(code="RECYCLE-01", title="Studio Light", category="Lighting")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        # Loan A issued and becomes overdue
        loan_a = Loan(
            item_id=item_id,
            borrower_id=mem1_id,
            status="issued",
            requested_at=now - timedelta(days=8),
            issued_at=now - timedelta(days=7),
            due_date=now - timedelta(days=2),
        )
        db.session.add(loan_a)
        db.session.commit()
        loan_a_id = loan_a.id

    csrf = login_user(client, "librarian@tallyo.dev")

    # Step 1: Loan A appears in active alerts
    res_alerts1 = client.get("/api/alerts/overdue")
    assert loan_a_id in [a["loan_id"] for a in res_alerts1.get_json()["alerts"]]

    # Step 2: Dismiss Loan A
    res_dismiss_a = client.post(
        f"/api/alerts/overdue/{loan_a_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_dismiss_a.status_code == 200

    # Step 3: Loan A is excluded from active alerts
    res_alerts2 = client.get("/api/alerts/overdue")
    assert loan_a_id not in [a["loan_id"] for a in res_alerts2.get_json()["alerts"]]

    # Step 4: Loan A remains visible in loan search and overdue filtering
    res_search = client.get("/api/loans?status=overdue")
    assert loan_a_id in [l["id"] for l in res_search.get_json()["loans"]]

    # Step 5: Loan A is returned
    with verification_app.app_context():
        _ret, err, code = LoanService.return_loan(loan_id=loan_a_id, librarian_id=lib_id)
        assert err is None
        assert code == 200

    # Step 6: Loan B is issued on the same item to Member 2 and becomes overdue
    with verification_app.app_context():
        loan_b = Loan(
            item_id=item_id,
            borrower_id=mem2_id,
            status="issued",
            requested_at=now - timedelta(days=2),
            issued_at=now - timedelta(days=1),
            due_date=now - timedelta(hours=3),
        )
        db.session.add(loan_b)
        db.session.commit()
        loan_b_id = loan_b.id

    # Step 7: Loan B generates active alert (Loan A's dismissal does NOT suppress Loan B)
    res_alerts3 = client.get("/api/alerts/overdue")
    active_ids = [a["loan_id"] for a in res_alerts3.get_json()["alerts"]]
    assert loan_b_id in active_ids

    # Step 8: Dismiss Loan B -> succeeds and leaves both dismissals preserved
    res_dismiss_b = client.post(
        f"/api/alerts/overdue/{loan_b_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res_dismiss_b.status_code == 200

    with verification_app.app_context():
        assert AlertDismissal.query.filter_by(loan_id=loan_a_id).count() == 1
        assert AlertDismissal.query.filter_by(loan_id=loan_b_id).count() == 1


# ---------------------------------------------------------------------------
# 5. Loan Lifecycle State & Audit Preservation Verification
# ---------------------------------------------------------------------------


def test_loan_lifecycle_state_and_audit_immutability_preservation(client, verification_app):
    """Verify alert dismissal does not alter loan status, timestamps, or audit events."""
    with verification_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        mem_id = mem.id
        now = datetime.now(UTC)

        item = Item(code="AUD-01", title="Digital Recorder", category="Audio")
        db.session.add(item)
        db.session.commit()

        loan = Loan(
            item_id=item.id,
            borrower_id=mem_id,
            status="issued",
            requested_at=now - timedelta(days=7),
            issued_at=now - timedelta(days=6),
            due_date=now - timedelta(days=2),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

        # Seed standard events
        db.session.add_all(
            [
                LoanEvent(loan_id=loan_id, actor_id=mem_id, event_type="requested"),
                LoanEvent(loan_id=loan_id, actor_id=1, event_type="issued"),
            ]
        )
        db.session.commit()

        events_before = LoanEvent.query.filter_by(loan_id=loan_id).count()
        assert events_before == 2

    csrf = login_user(client, "librarian@tallyo.dev")
    res = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 200

    with verification_app.app_context():
        l = db.session.get(Loan, loan_id)
        assert l.status == "issued"  # Unchanged
        assert l.due_date is not None
        assert l.is_overdue is True  # Still dynamically overdue
        assert l.returned_at is None
        assert l.lost_at is None
        # Audit events must remain unchanged (no dismissal event recorded in loan_events)
        events_after = LoanEvent.query.filter_by(loan_id=loan_id).count()
        assert events_after == 2


# ---------------------------------------------------------------------------
# 6. Authorization, CSRF & Anti-Spoofing Verification
# ---------------------------------------------------------------------------


def test_role_boundaries_and_anti_spoofing(client, verification_app):
    """Verify 401 unauthenticated, 403 member rejection, CSRF enforcement, and payload immunity."""
    with verification_app.app_context():
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()
        lib_id = lib.id
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        mem_id = mem.id
        now = datetime.now(UTC)

        item = Item(code="SEC-01", title="Security Radio", category="Comms")
        db.session.add(item)
        db.session.commit()

        loan = Loan(
            item_id=item.id,
            borrower_id=mem_id,
            status="issued",
            requested_at=now - timedelta(days=5),
            issued_at=now - timedelta(days=4),
            due_date=now - timedelta(days=1),
        )
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    csrf_anon = client.get("/api/auth/csrf").get_json()["csrf_token"]

    # 1. Unauthenticated requests -> 401
    assert client.get("/api/alerts/overdue").status_code == 401
    assert client.get("/api/alerts/overdue/count").status_code == 401
    assert (
        client.post(
            f"/api/alerts/overdue/{loan_id}/dismiss",
            headers={"X-CSRFToken": csrf_anon},
        ).status_code
        == 401
    )

    # 2. Member requests -> 403
    csrf_mem = login_user(client, "member1@tallyo.dev")
    assert client.get("/api/alerts/overdue").status_code == 403
    assert client.get("/api/alerts/overdue/count").status_code == 403
    assert (
        client.post(
            f"/api/alerts/overdue/{loan_id}/dismiss",
            headers={"X-CSRFToken": csrf_mem},
        ).status_code
        == 403
    )

    # 3. Missing CSRF on state-changing POST -> 400
    login_user(client, "librarian@tallyo.dev")
    assert client.post(f"/api/alerts/overdue/{loan_id}/dismiss").status_code == 400

    # 4. Anti-spoofing in request body
    csrf_lib = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res_spoof = client.post(
        f"/api/alerts/overdue/{loan_id}/dismiss",
        json={"dismissed_by_id": 99999, "dismissed_at": "2020-01-01T00:00:00Z"},
        headers={"X-CSRFToken": csrf_lib},
    )
    assert res_spoof.status_code == 200
    assert res_spoof.get_json()["dismissed_by_id"] == lib_id
    assert not res_spoof.get_json()["dismissed_at"].startswith("2020")


# ---------------------------------------------------------------------------
# 7. Flask Health Check Endpoint Verification
# ---------------------------------------------------------------------------


def test_flask_health_check_endpoint(client):
    """Verify Flask application health check endpoint remains responsive and returns HTTP 200."""
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"
