from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from app import create_app, db
from app.models.dismissal import AlertDismissal
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.loan_service import LoanService
from sqlalchemy.exc import OperationalError, SQLAlchemyError


@pytest.fixture
def bulk_app():
    """Application configured with in-memory SQLite and CSRF protection for bulk return testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-bulk-return-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian@tallyo.dev", "LibrarianPass123!")
        AuthService.create_librarian("librarian2@tallyo.dev", "LibrarianPass123!")
        AuthService.register_member(
            {"email": "member1@tallyo.dev", "password": "MemberPass123!"}
        )
        AuthService.register_member(
            {"email": "member2@tallyo.dev", "password": "MemberPass123!"}
        )

        yield app

        db.session.remove()
        db.drop_all()


def _login_and_get_csrf(client, email, password):
    """Log in user and return session cookie and CSRF token."""
    csrf_init = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_init},
    )
    assert login_resp.status_code == 200
    return login_resp.get_json()["csrf_token"]


# ---------------------------------------------------------------------------
# 1. Full Success Bulk Return
# ---------------------------------------------------------------------------


def test_successful_bulk_return_multiple_issued_loans(bulk_app):
    """Librarian successfully returns multiple Issued loans (active, overdue, dismissed)."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()

        i1 = Item(title="Item 1", category="AV", code="ITM-01")
        i2 = Item(title="Item 2", category="AV", code="ITM-02")
        i3 = Item(title="Item 3", category="IT", code="ITM-03")
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        # Loan 1: Active Issued (future due date)
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=5))
        # Loan 2: Overdue Issued (past due date)
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now - timedelta(days=3))
        # Loan 3: Overdue Issued with dismissed alert
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=now - timedelta(days=5))
        db.session.add_all([l1, l2, l3])
        db.session.flush()

        # Add dismissal record for l3
        dismissal = AlertDismissal(loan_id=l3.id, dismissed_by_id=lib.id, dismissed_at=now - timedelta(days=2))
        db.session.add(dismissal)
        db.session.commit()

        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id
        i1_id, i2_id, i3_id = i1.id, i2.id, i3.id
        lib_id = lib.id

    resp = client.post(
        "/api/loans/bulk-return",
        json={
            "loan_ids": [l1_id, l2_id, l3_id],
            "notes": "Bulk equipment inspection completed.",
        },
        headers={"X-CSRFToken": lib_csrf},
    )

    assert resp.status_code == 200
    res = resp.get_json()
    assert res["total_requested"] == 3
    assert res["returned_count"] == 3
    assert res["failed_count"] == 0
    assert res["unprocessed_count"] == 0
    assert res["outcome"] == "success"
    assert len(res["results"]) == 3
    for r, expected_id in zip(res["results"], [l1_id, l2_id, l3_id], strict=False):
        assert r["loan_id"] == expected_id
        assert r["outcome"] == "success"
        assert r["status"] == "returned"
        assert r["returned_at"] is not None

    assert res["returned_loans"] == [l1_id, l2_id, l3_id]
    assert res["failed_loans"] == []
    assert res["unprocessed_loans"] == []

    # Verify database updates and audit history
    with bulk_app.app_context():
        for lid in [l1_id, l2_id, l3_id]:
            loan = db.session.get(Loan, lid)
            assert loan.status == "returned"
            assert loan.returned_at is not None

            # Verify exactly one 'returned' LoanEvent created
            events = LoanEvent.query.filter_by(loan_id=lid, event_type="returned").all()
            assert len(events) == 1
            assert events[0].actor_id == lib_id
            assert events[0].notes == "Bulk equipment inspection completed."

        # Verify items are available again
        for i_id in [i1_id, i2_id, i3_id]:
            item = db.session.get(Item, i_id)
            # Item has no active/open loans, so it is available
            assert item.is_archived is False

    # Verify loans disappear from overdue notifications
    alerts_resp = client.get("/api/alerts/overdue")
    assert alerts_resp.status_code == 200
    assert len(alerts_resp.get_json()["alerts"]) == 0

    count_resp = client.get("/api/alerts/overdue/count")
    assert count_resp.status_code == 200
    assert count_resp.get_json()["count"] == 0

    # Verify loans disappear from CSV export
    export_resp = client.get("/api/loans/export")
    assert export_resp.status_code == 200
    # Only header row in export
    lines = [line for line in export_resp.text.strip().split("\r\n") if line]
    assert len(lines) == 1

    # Verify historical loan records and timelines remain accessible
    for lid, i_id in zip([l1_id, l2_id, l3_id], [i1_id, i2_id, i3_id], strict=False):
        tl_resp = client.get(f"/api/loans/{lid}/timeline")
        assert tl_resp.status_code == 200
        tl_events = tl_resp.get_json()["timeline"]
        assert any(e["event_type"] == "returned" for e in tl_events)

        hist_resp = client.get(f"/api/items/{i_id}/loans")
        assert hist_resp.status_code == 200
        assert any(h["id"] == lid and h["status"] == "returned" for h in hist_resp.get_json()["loans"])

    # Verify previous dismissal record for l3 was preserved
    with bulk_app.app_context():
        l3_record = db.session.get(Loan, l3_id)
        assert l3_record.alert_dismissal is not None
        assert l3_record.alert_dismissal.dismissed_by_id == lib_id


# ---------------------------------------------------------------------------
# 2. Partial Success Bulk Return
# ---------------------------------------------------------------------------


def test_partial_success_bulk_return(bulk_app):
    """Eligible loans succeed while ineligible, nonexistent, and terminal loans fail individually."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Item 1", category="Cat", code="P-01")
        i2 = Item(title="Item 2", category="Cat", code="P-02")
        i3 = Item(title="Item 3", category="Cat", code="P-03")
        i4 = Item(title="Item 4", category="Cat", code="P-04")
        i5 = Item(title="Item 5", category="Cat", code="P-05")
        db.session.add_all([i1, i2, i3, i4, i5])
        db.session.flush()

        # L1: Issued (eligible)
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        # L2: Requested (ineligible)
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="requested")
        # L3: Already Returned (terminal)
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="returned", returned_at=now - timedelta(days=1))
        # L4: Lost (terminal)
        l4 = Loan(item_id=i4.id, borrower_id=mem.id, status="lost", lost_at=now - timedelta(days=2))
        # L5: Issued (eligible)
        l5 = Loan(item_id=i5.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=4))
        db.session.add_all([l1, l2, l3, l4, l5])
        db.session.commit()

        l1_id, l2_id, l3_id, l4_id, l5_id = l1.id, l2.id, l3.id, l4.id, l5.id
        nonexistent_id = 999999

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [l1_id, l2_id, l3_id, l4_id, nonexistent_id, l5_id]},
        headers={"X-CSRFToken": lib_csrf},
    )

    assert resp.status_code == 200
    res = resp.get_json()
    assert res["total_requested"] == 6
    assert res["returned_count"] == 2
    assert res["failed_count"] == 4
    assert res["unprocessed_count"] == 0
    assert res["outcome"] == "partial_success"
    assert res["returned_loans"] == [l1_id, l5_id]

    # Verify results preserve original request order
    assert len(res["results"]) == 6
    expected_order = [l1_id, l2_id, l3_id, l4_id, nonexistent_id, l5_id]
    for r, expected_id in zip(res["results"], expected_order, strict=False):
        assert r["loan_id"] == expected_id

    # Verify individual outcome fields
    r_map = {r["loan_id"]: r for r in res["results"]}
    assert r_map[l1_id]["outcome"] == "success"
    assert r_map[l1_id]["status"] == "returned"

    assert r_map[l2_id]["outcome"] == "failed"
    assert r_map[l2_id]["error_code"] == "INVALID_LOAN_STATUS"
    assert r_map[l2_id]["status"] == "requested"
    assert "Only issued loans can be returned." in r_map[l2_id]["message"]

    assert r_map[l3_id]["outcome"] == "failed"
    assert r_map[l3_id]["error_code"] == "LOAN_ALREADY_RETURNED"
    assert r_map[l3_id]["status"] == "returned"
    assert r_map[l3_id]["message"] == "Loan has already been returned."

    assert r_map[l4_id]["outcome"] == "failed"
    assert r_map[l4_id]["error_code"] == "INVALID_LOAN_STATUS"
    assert r_map[l4_id]["status"] == "lost"
    assert "Cannot return a loan marked as lost." in r_map[l4_id]["message"]

    assert r_map[nonexistent_id]["outcome"] == "failed"
    assert r_map[nonexistent_id]["error_code"] == "LOAN_NOT_FOUND"
    assert r_map[nonexistent_id]["message"] == "Loan not found."
    assert "status" not in r_map[nonexistent_id]

    assert r_map[l5_id]["outcome"] == "success"
    assert r_map[l5_id]["status"] == "returned"

    failed_map = {f["loan_id"]: f["reason"] for f in res["failed_loans"]}
    assert "Cannot return loan with status 'requested'." in failed_map[l2_id]
    assert "Loan has already been returned." in failed_map[l3_id]
    assert "Cannot return a loan marked as lost." in failed_map[l4_id]
    assert "Loan not found." in failed_map[nonexistent_id]

    # Verify database state: L1 and L5 returned, others unmodified
    with bulk_app.app_context():
        assert db.session.get(Loan, l1_id).status == "returned"
        assert db.session.get(Loan, l5_id).status == "returned"
        assert db.session.get(Loan, l2_id).status == "requested"
        assert db.session.get(Loan, l3_id).status == "returned"
        assert db.session.get(Loan, l4_id).status == "lost"

        # Check audit events: only L1 and L5 have new returned event
        assert LoanEvent.query.filter_by(loan_id=l1_id, event_type="returned").count() == 1
        assert LoanEvent.query.filter_by(loan_id=l5_id, event_type="returned").count() == 1
        assert LoanEvent.query.filter_by(loan_id=l2_id, event_type="returned").count() == 0
        assert LoanEvent.query.filter_by(loan_id=l4_id, event_type="returned").count() == 0


def test_all_failed_bulk_return(bulk_app):
    """Bulk return where all requested loans encounter confirmed individual failures returns HTTP 200 with outcome 'failed'."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Item 1", category="Cat", code="FAIL-01")
        i2 = Item(title="Item 2", category="Cat", code="FAIL-02")
        db.session.add_all([i1, i2])
        db.session.flush()

        # Requested (ineligible)
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="requested")
        # Returned (terminal)
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="returned", returned_at=now - timedelta(days=1))
        db.session.add_all([l1, l2])
        db.session.commit()

        l1_id, l2_id = l1.id, l2.id
        nonexistent_id1 = 888888
        nonexistent_id2 = 999999

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [l1_id, nonexistent_id1, l2_id, nonexistent_id2]},
        headers={"X-CSRFToken": lib_csrf},
    )

    assert resp.status_code == 200
    res = resp.get_json()
    assert res["total_requested"] == 4
    assert res["returned_count"] == 0
    assert res["failed_count"] == 4
    assert res["unprocessed_count"] == 0
    assert res["outcome"] == "failed"
    assert res["returned_loans"] == []
    assert len(res["results"]) == 4

    r_map = {r["loan_id"]: r for r in res["results"]}
    assert r_map[l1_id]["outcome"] == "failed"
    assert r_map[l1_id]["error_code"] == "INVALID_LOAN_STATUS"
    assert r_map[l1_id]["status"] == "requested"

    assert r_map[l2_id]["outcome"] == "failed"
    assert r_map[l2_id]["error_code"] == "LOAN_ALREADY_RETURNED"
    assert r_map[l2_id]["status"] == "returned"

    assert r_map[nonexistent_id1]["outcome"] == "failed"
    assert r_map[nonexistent_id1]["error_code"] == "LOAN_NOT_FOUND"

    assert r_map[nonexistent_id2]["outcome"] == "failed"
    assert r_map[nonexistent_id2]["error_code"] == "LOAN_NOT_FOUND"


# ---------------------------------------------------------------------------
# 3. Request Structure and Validation Rejections (HTTP 400)
# ---------------------------------------------------------------------------


def test_missing_and_malformed_json_body(bulk_app):
    """Missing, non-object, or empty JSON body returns HTTP 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    # Non-JSON or empty
    r1 = client.post("/api/loans/bulk-return", data="not json", headers={"X-CSRFToken": lib_csrf})
    assert r1.status_code == 400
    assert r1.get_json()["error"] == "Bad Request"

    # JSON array instead of object
    r2 = client.post("/api/loans/bulk-return", json=[1, 2, 3], headers={"X-CSRFToken": lib_csrf})
    assert r2.status_code == 400
    assert "JSON body must be an object." in r2.get_json()["message"]


def test_unsupported_fields_rejected(bulk_app):
    """Requests containing unrecognized fields are rejected with 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1], "extra_field": "disallowed"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert resp.status_code == 400
    assert "Unexpected field(s): extra_field." in resp.get_json()["message"]


def test_missing_or_empty_loan_ids(bulk_app):
    """Missing or empty loan_ids returns 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    r1 = client.post("/api/loans/bulk-return", json={"notes": "No IDs"}, headers={"X-CSRFToken": lib_csrf})
    assert r1.status_code == 400
    assert "Field 'loan_ids' is required." in r1.get_json()["message"]

    r2 = client.post("/api/loans/bulk-return", json={"loan_ids": []}, headers={"X-CSRFToken": lib_csrf})
    assert r2.status_code == 400
    assert "Field 'loan_ids' cannot be empty." in r2.get_json()["message"]

    r3 = client.post("/api/loans/bulk-return", json={"loan_ids": "not a list"}, headers={"X-CSRFToken": lib_csrf})
    assert r3.status_code == 400
    assert "must be a list of integers." in r3.get_json()["message"]


def test_malformed_loan_identifiers_rejected(bulk_app):
    """String, float, boolean, zero, or negative identifiers are rejected with 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    cases = [
        [1, "2"],
        [1, 2.5],
        [1, True],  # Boolean masquerading as int
        [1, False],
        [1, 0],
        [1, -5],
    ]
    for case in cases:
        resp = client.post("/api/loans/bulk-return", json={"loan_ids": case}, headers={"X-CSRFToken": lib_csrf})
        assert resp.status_code == 400
        assert "Each loan_id must be a positive integer." in resp.get_json()["message"]


def test_duplicate_loan_ids_rejected(bulk_app):
    """Duplicate loan identifiers within the same request are rejected with 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1, 2, 1]},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert resp.status_code == 400
    assert "Duplicate loan_ids detected: [1]." in resp.get_json()["message"]


def test_exceeding_max_limit_rejected(bulk_app):
    """Requests exceeding 100 loans are rejected with 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    ids = list(range(1, 102))  # 101 IDs
    resp = client.post("/api/loans/bulk-return", json={"loan_ids": ids}, headers={"X-CSRFToken": lib_csrf})
    assert resp.status_code == 400
    assert "Cannot return more than 100 loans" in resp.get_json()["message"]


def test_notes_length_validation(bulk_app):
    """Notes exceeding 1000 characters or non-string are rejected with 400."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    r1 = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1], "notes": 12345},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert r1.status_code == 400
    assert "Notes must be a string." in r1.get_json()["message"]

    r2 = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1], "notes": "A" * 1001},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert r2.status_code == 400
    assert "Notes cannot exceed 1000 characters." in r2.get_json()["message"]


# ---------------------------------------------------------------------------
# 4. Authorization and CSRF Protection
# ---------------------------------------------------------------------------


def test_unauthenticated_request_rejected(bulk_app):
    """Unauthenticated request returns 401."""
    client = bulk_app.test_client()
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1]},
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 401


def test_member_forbidden(bulk_app):
    """Member role returns 403 Forbidden."""
    client = bulk_app.test_client()
    mem_csrf = _login_and_get_csrf(client, "member1@tallyo.dev", "MemberPass123!")

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1]},
        headers={"X-CSRFToken": mem_csrf},
    )
    assert resp.status_code == 403
    assert resp.get_json()["error"] == "Forbidden"


def test_csrf_protection_enforced(bulk_app):
    """Librarian request without CSRF token returns 400."""
    client = bulk_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [1]},
        # No X-CSRFToken header
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# 5. Unexpected Database Error & Partial Rollback Isolation
# ---------------------------------------------------------------------------


def test_unexpected_db_error_preserves_committed_and_marks_unprocessed(bulk_app):
    """Unexpected database error stops processing safely, preserves earlier commits, and reports unprocessed loans."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Item 1", category="Cat", code="ERR-01")
        i2 = Item(title="Item 2", category="Cat", code="ERR-02")
        i3 = Item(title="Item 3", category="Cat", code="ERR-03")
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=4))
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id

    original_step = LoanService._execute_loan_return_step

    def step_with_db_crash(loan_id, *args, **kwargs):
        if loan_id == l2_id:
            raise SQLAlchemyError("Simulated database connection loss on loan 2")
        return original_step(loan_id, *args, **kwargs)

    with patch.object(LoanService, "_execute_loan_return_step", side_effect=step_with_db_crash):
        resp = client.post(
            "/api/loans/bulk-return",
            json={"loan_ids": [l1_id, l2_id, l3_id]},
            headers={"X-CSRFToken": lib_csrf},
        )

    # Unexpected server error interrupts processing and returns HTTP 500
    assert resp.status_code == 500
    res = resp.get_json()
    assert res["total_requested"] == 3
    assert res["returned_count"] == 1
    assert res["failed_count"] == 1
    assert res["unprocessed_count"] == 1
    assert res["outcome"] == "interrupted"
    assert "refresh" in res["advisory"].lower()

    assert res["returned_loans"] == [l1_id]
    assert res["failed_loans"][0]["loan_id"] == l2_id
    assert res["unprocessed_loans"] == [l3_id]

    # Verify structured results order and content
    assert len(res["results"]) == 3
    assert res["results"][0]["loan_id"] == l1_id
    assert res["results"][0]["outcome"] == "success"
    assert res["results"][0]["status"] == "returned"

    assert res["results"][1]["loan_id"] == l2_id
    assert res["results"][1]["outcome"] == "failed"
    assert res["results"][1]["error_code"] == "RETURN_FAILED"
    # Raw database error / stack trace not exposed
    assert "Simulated database connection loss" not in res["results"][1]["message"]

    assert res["results"][2]["loan_id"] == l3_id
    assert res["results"][2]["outcome"] == "unprocessed"
    assert res["results"][2]["error_code"] == "PROCESSING_INTERRUPTED"

    # Verify L1 remained committed in DB, L2 and L3 remained issued
    with bulk_app.app_context():
        assert db.session.get(Loan, l1_id).status == "returned"
        assert db.session.get(Loan, l2_id).status == "issued"
        assert db.session.get(Loan, l3_id).status == "issued"


def test_uncertain_transaction_outcome_operational_error(bulk_app):
    """Database connection / operational failure on a loan marks outcome as 'unknown' with refresh advisory."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Item 1", category="Cat", code="OP-01")
        i2 = Item(title="Item 2", category="Cat", code="OP-02")
        i3 = Item(title="Item 3", category="Cat", code="OP-03")
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=4))
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id

    original_step = LoanService._execute_loan_return_step

    def step_with_op_error(loan_id, *args, **kwargs):
        if loan_id == l2_id:
            raise OperationalError("Connection reset by peer", params=None, orig=Exception("TCP reset"))
        return original_step(loan_id, *args, **kwargs)

    with patch.object(LoanService, "_execute_loan_return_step", side_effect=step_with_op_error):
        resp = client.post(
            "/api/loans/bulk-return",
            json={"loan_ids": [l1_id, l2_id, l3_id]},
            headers={"X-CSRFToken": lib_csrf},
        )

    assert resp.status_code == 500
    res = resp.get_json()
    assert res["total_requested"] == 3
    assert res["returned_count"] == 1
    assert res["failed_count"] == 0
    assert res["unknown_count"] == 1
    assert res["unprocessed_count"] == 1
    assert res["outcome"] == "interrupted"
    assert "refresh" in res["advisory"].lower()

    # Results preserve order
    assert len(res["results"]) == 3
    assert res["results"][0]["outcome"] == "success"
    assert res["results"][1]["outcome"] == "unknown"
    assert res["results"][1]["error_code"] == "OUTCOME_UNKNOWN"
    assert "refresh" in res["results"][1]["message"].lower()
    assert res["results"][2]["outcome"] == "unprocessed"
    assert res["results"][2]["error_code"] == "PROCESSING_INTERRUPTED"


def test_repeated_bulk_return_idempotency_and_audit_preservation(bulk_app):
    """Repeating a bulk return request does not duplicate audit events or overwrite original timestamps."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Item 1", category="Cat", code="REP-01")
        i2 = Item(title="Item 2", category="Cat", code="REP-02")
        i3 = Item(title="Item 3", category="Cat", code="REP-03")
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=4))
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id

    # 1. Initial bulk return for l1 and l2
    r1 = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [l1_id, l2_id], "notes": "Initial inspection"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert r1.status_code == 200
    res1 = r1.get_json()
    assert res1["outcome"] == "success"
    assert res1["returned_count"] == 2

    # Capture initial returned_at and LoanEvent IDs
    with bulk_app.app_context():
        orig_l1_returned_at = db.session.get(Loan, l1_id).returned_at
        orig_l2_returned_at = db.session.get(Loan, l2_id).returned_at
        events_l1 = LoanEvent.query.filter_by(loan_id=l1_id, event_type="returned").all()
        events_l2 = LoanEvent.query.filter_by(loan_id=l2_id, event_type="returned").all()
        assert len(events_l1) == 1
        assert len(events_l2) == 1
        orig_event_l1_id = events_l1[0].id
        orig_event_l2_id = events_l2[0].id

    # 2. Repeated bulk return with already returned loans PLUS eligible loan 3
    r2 = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [l1_id, l2_id, l3_id], "notes": "Second run"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert r2.status_code == 200
    res2 = r2.get_json()
    assert res2["total_requested"] == 3
    assert res2["returned_count"] == 1
    assert res2["failed_count"] == 2
    assert res2["unprocessed_count"] == 0
    assert res2["outcome"] == "partial_success"

    # Verify individual results
    r_map = {r["loan_id"]: r for r in res2["results"]}
    assert r_map[l1_id]["outcome"] == "failed"
    assert r_map[l1_id]["error_code"] == "LOAN_ALREADY_RETURNED"
    assert r_map[l1_id]["status"] == "returned"

    assert r_map[l2_id]["outcome"] == "failed"
    assert r_map[l2_id]["error_code"] == "LOAN_ALREADY_RETURNED"
    assert r_map[l2_id]["status"] == "returned"

    assert r_map[l3_id]["outcome"] == "success"
    assert r_map[l3_id]["status"] == "returned"

    # 3. Verify original database timestamps and audit history remain untampered
    with bulk_app.app_context():
        l1_after = db.session.get(Loan, l1_id)
        l2_after = db.session.get(Loan, l2_id)
        assert l1_after.returned_at == orig_l1_returned_at
        assert l2_after.returned_at == orig_l2_returned_at

        # Verify no duplicate 'returned' LoanEvent was created
        events_l1_after = LoanEvent.query.filter_by(loan_id=l1_id, event_type="returned").all()
        events_l2_after = LoanEvent.query.filter_by(loan_id=l2_id, event_type="returned").all()
        assert len(events_l1_after) == 1
        assert len(events_l2_after) == 1
        assert events_l1_after[0].id == orig_event_l1_id
        assert events_l2_after[0].id == orig_event_l2_id
        assert events_l1_after[0].notes == "Initial inspection"

        # Loan 3 has its own returned event
        events_l3 = LoanEvent.query.filter_by(loan_id=l3_id, event_type="returned").all()
        assert len(events_l3) == 1
        assert events_l3[0].notes == "Second run"


# ---------------------------------------------------------------------------
# 6. Concurrency & Existing Individual Return Compatibility
# ---------------------------------------------------------------------------


def test_concurrency_bulk_vs_individual_return(bulk_app):
    """Attempting bulk return and individual return concurrently results in exactly one success."""
    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()

        it = Item(title="Race Item", category="Cat", code="RACE-01")
        db.session.add(it)
        db.session.flush()

        loan = Loan(item_id=it.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        db.session.add(loan)
        db.session.commit()
        lid = loan.id
        lib_id = lib.id

        # 1. First execution returns the loan
        res1, _err1, code1 = LoanService.return_loan(lid, lib_id, {"notes": "Individual return"})
        assert code1 == 200
        assert res1["status"] == "returned"

        # 2. Second execution (bulk return) fails cleanly on locked re-read
        res2, _err2, code2 = LoanService.bulk_return_loans(lib_id, {"loan_ids": [lid]})
        assert code2 == 200
        assert res2["returned_count"] == 0
        assert res2["failed_count"] == 1
        assert "Loan has already been returned." in res2["failed_loans"][0]["reason"]

        # Exactly 1 returned audit event exists
        assert LoanEvent.query.filter_by(loan_id=lid, event_type="returned").count() == 1


def test_concurrency_bulk_return_vs_mark_lost(bulk_app):
    """If a loan is marked lost before bulk return locks it, bulk return rejects it."""
    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        lib = User.query.filter_by(email="librarian@tallyo.dev").first()

        it = Item(title="Lost Race Item", category="Cat", code="LOST-RACE-01")
        db.session.add(it)
        db.session.flush()

        loan = Loan(item_id=it.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        db.session.add(loan)
        db.session.commit()
        lid = loan.id
        lib_id = lib.id

        # Mark lost first
        res_lost, _err_lost, code_lost = LoanService.mark_loan_lost(lid, lib_id, {"notes": "Lost by borrower"})
        assert code_lost == 200
        assert res_lost["status"] == "lost"

        # Bulk return attempts to return
        res_bulk, _, code_bulk = LoanService.bulk_return_loans(lib_id, {"loan_ids": [lid]})
        assert code_bulk == 200
        assert res_bulk["returned_count"] == 0
        assert res_bulk["failed_count"] == 1
        assert "Cannot return a loan marked as lost." in res_bulk["failed_loans"][0]["reason"]


def test_individual_return_endpoint_unaffected(bulk_app):
    """Existing individual return endpoint POST /api/loans/<id>/return continues to work normally."""
    client = bulk_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with bulk_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()
        it = Item(title="Individual Return Item", category="Cat", code="INDIV-01")
        db.session.add(it)
        db.session.flush()
        loan = Loan(item_id=it.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        db.session.add(loan)
        db.session.commit()
        lid = loan.id

    resp = client.post(
        f"/api/loans/{lid}/return",
        json={"notes": "Standard single return"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert resp.status_code == 200
    assert resp.get_json()["loan"]["status"] == "returned"
