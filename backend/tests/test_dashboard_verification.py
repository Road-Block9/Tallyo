import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService


@pytest.fixture
def session4_app():
    """Application configured with in-memory SQLite and CSRF protection for Session 4 verification."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-session4-verification-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian@tallyo.dev", "LibrarianPass123!")
        AuthService.create_librarian("custodian_alice@tallyo.dev", "LibrarianPass123!")
        AuthService.create_librarian("custodian_bob@tallyo.dev", "LibrarianPass123!")
        AuthService.register_member(
            {"email": "borrower1@tallyo.dev", "password": "MemberPass123!"}
        )
        AuthService.register_member(
            {"email": "borrower2@tallyo.dev", "password": "MemberPass123!"}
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
# Section 6: Representative 12-Step Cross-Module Workflow Verification
# ---------------------------------------------------------------------------


def test_session_4_representative_12_step_integration_workflow(session4_app):
    """
    Comprehensive verification of Session 4 across:
    CSV Import -> Catalogue -> KPIs -> Custodians -> Breakdowns -> Loan Issuance ->
    CSV Export -> Bulk Return (Partial Success) -> Availability -> Export Refresh ->
    Dashboard Analytics Refresh -> Audit Timelines.
    """
    client = session4_app.test_client()

    # Authenticate as primary Librarian
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    # Capture custodian IDs
    with session4_app.app_context():
        alice = User.query.filter_by(email="custodian_alice@tallyo.dev").first()
        alice_id = alice.id
        bob = User.query.filter_by(email="custodian_bob@tallyo.dev").first()
        bob_id = bob.id
        borrower1 = User.query.filter_by(email="borrower1@tallyo.dev").first()
        borrower1_id = borrower1.id
        borrower2 = User.query.filter_by(email="borrower2@tallyo.dev").first()
        borrower2_id = borrower2.id

    # -----------------------------------------------------------------------
    # Step 1: Import equipment through CSV, including at least one invalid row
    # -----------------------------------------------------------------------
    csv_payload = (
        "title,category,identifying_code\n"
        "Sony Cinema FX3,Cameras,S4-CAM-01\n"
        ",Lenses,S4-INV-01\n"  # Invalid row: missing title
        "Zoom H6 Audio Recorder,Audio,S4-AUD-01\n"
        "Aputure Light Storm 300d,Lighting,S4-LGT-01\n"
    )
    import_resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_payload.encode("utf-8")), "inventory.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert import_resp.status_code == 200
    import_data = import_resp.get_json()

    # -----------------------------------------------------------------------
    # Step 2: Confirm valid items are persisted
    # -----------------------------------------------------------------------
    assert import_data["total_rows"] == 4
    assert import_data["imported_count"] == 3
    assert import_data["failed_count"] == 1
    assert len(import_data["imported"]) == 3
    assert len(import_data["errors"]) == 1

    item_cam_id = import_data["imported"][0]["item_id"]
    item_aud_id = import_data["imported"][1]["item_id"]
    item_lgt_id = import_data["imported"][2]["item_id"]

    # Verify via Catalogue API
    cat_resp = client.get("/api/items")
    assert cat_resp.status_code == 200
    cat_items = cat_resp.get_json()["items"]
    assert len(cat_items) == 3
    persisted_codes = {it["code"] for it in cat_items}
    assert persisted_codes == {"S4-CAM-01", "S4-AUD-01", "S4-LGT-01"}

    # -----------------------------------------------------------------------
    # Step 3: Confirm total-items KPI reflects the imported equipment
    # -----------------------------------------------------------------------
    kpi_resp = client.get("/api/dashboard/kpis")
    assert kpi_resp.status_code == 200
    kpis = kpi_resp.get_json()
    assert kpis["total_items"] == 3
    assert kpis["items_out"] == 0
    assert kpis["overdue_items"] == 0
    assert kpis["returns_this_week"] == 0

    # -----------------------------------------------------------------------
    # Step 4: Assign custodians to imported items
    # -----------------------------------------------------------------------
    # Assign Alice to Camera and Audio
    res_assign1 = client.post(
        f"/api/items/{item_cam_id}/custodians",
        json={"user_id": alice_id},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_assign1.status_code == 201
    res_assign2 = client.post(
        f"/api/items/{item_aud_id}/custodians",
        json={"user_id": alice_id},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_assign2.status_code == 201

    # Assign Bob to Lighting
    res_assign3 = client.post(
        f"/api/items/{item_lgt_id}/custodians",
        json={"user_id": bob_id},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_assign3.status_code == 201

    # -----------------------------------------------------------------------
    # Step 5: Confirm custodian breakdown counts update
    # -----------------------------------------------------------------------
    breakdown_resp = client.get("/api/dashboard/breakdowns")
    assert breakdown_resp.status_code == 200
    breakdowns = breakdown_resp.get_json()

    custodian_map = {c["email"]: c for c in breakdowns["custodian_breakdown"]}
    assert custodian_map["custodian_alice@tallyo.dev"]["total_items"] == 2
    assert custodian_map["custodian_alice@tallyo.dev"]["active_items"] == 2
    assert custodian_map["custodian_alice@tallyo.dev"]["items_out"] == 0

    assert custodian_map["custodian_bob@tallyo.dev"]["total_items"] == 1
    assert custodian_map["custodian_bob@tallyo.dev"]["active_items"] == 1
    assert custodian_map["custodian_bob@tallyo.dev"]["items_out"] == 0

    assert custodian_map["librarian@tallyo.dev"]["total_items"] == 0
    assert breakdowns["unassigned_items"] == 0

    # -----------------------------------------------------------------------
    # Step 6: Issue multiple equipment loans
    # -----------------------------------------------------------------------
    # Issue Camera to Borrower 1 (due in 7 days)
    loan_due = datetime.now(UTC) + timedelta(days=7)
    due_str = loan_due.strftime("%Y-%m-%d")

    issue1_resp = client.post(
        "/api/loans/direct",
        json={"item_id": item_cam_id, "borrower_id": borrower1_id, "due_date": due_str, "notes": "E2E Cam Loan"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert issue1_resp.status_code == 201
    loan1_id = issue1_resp.get_json()["loan"]["id"]

    # Issue Audio to Borrower 2
    issue2_resp = client.post(
        "/api/loans/direct",
        json={"item_id": item_aud_id, "borrower_id": borrower2_id, "due_date": due_str, "notes": "E2E Audio Loan"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert issue2_resp.status_code == 201
    loan2_id = issue2_resp.get_json()["loan"]["id"]

    # -----------------------------------------------------------------------
    # Step 7: Confirm currently issued equipment appears in CSV exports and dashboard metrics
    # -----------------------------------------------------------------------
    export_resp = client.get("/api/loans/export")
    assert export_resp.status_code == 200
    assert "text/csv" in export_resp.headers["Content-Type"]
    csv_rows = list(csv.DictReader(export_resp.get_data(as_text=True).lstrip("\ufeff").splitlines()))
    assert len(csv_rows) == 2
    export_loan_ids = {int(r["loan_id"]) for r in csv_rows}
    assert export_loan_ids == {loan1_id, loan2_id}

    # Verify dashboard KPIs
    kpi_resp = client.get("/api/dashboard/kpis")
    kpis = kpi_resp.get_json()
    assert kpis["items_out"] == 2
    assert kpis["overdue_items"] == 0
    assert kpis["total_items"] == 3

    # Verify status breakdown
    breakdown_resp = client.get("/api/dashboard/breakdowns")
    status_map = {s["status"]: s["count"] for s in breakdown_resp.get_json()["loan_status_breakdown"]}
    assert status_map["issued"] == 2
    assert status_map["requested"] == 0
    assert status_map["returned"] == 0
    assert status_map["lost"] == 0

    # Verify custodian breakdown reflects items_out
    c_map = {c["email"]: c for c in breakdown_resp.get_json()["custodian_breakdown"]}
    assert c_map["custodian_alice@tallyo.dev"]["items_out"] == 2

    # -----------------------------------------------------------------------
    # Step 8: Perform a bulk return containing eligible and ineligible loans
    # -----------------------------------------------------------------------
    # Loan 1 is eligible; 99999 is non-existent
    bulk_resp = client.post(
        "/api/loans/bulk-return",
        json={"loan_ids": [loan1_id, 99999], "notes": "Bulk return verification"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert bulk_resp.status_code == 200
    bulk_data = bulk_resp.get_json()
    assert bulk_data["outcome"] == "partial_success"
    assert bulk_data["total_requested"] == 2
    assert bulk_data["returned_count"] == 1
    assert bulk_data["failed_count"] == 1

    r0 = bulk_data["results"][0]
    assert r0["loan_id"] == loan1_id
    assert r0["outcome"] == "success"
    assert r0["status"] == "returned"

    r1 = bulk_data["results"][1]
    assert r1["loan_id"] == 99999
    assert r1["outcome"] == "failed"
    assert r1["error_code"] == "LOAN_NOT_FOUND"

    # -----------------------------------------------------------------------
    # Step 9: Confirm successful returns update item availability
    # -----------------------------------------------------------------------
    # Camera should now be available
    cam_item_resp = client.get(f"/api/items/{item_cam_id}")
    assert cam_item_resp.status_code == 200
    assert cam_item_resp.get_json()["item"]["is_available"] is True

    # Audio should still be unavailable (loan 2 is still issued)
    aud_item_resp = client.get(f"/api/items/{item_aud_id}")
    assert aud_item_resp.status_code == 200
    assert aud_item_resp.get_json()["item"]["is_available"] is False

    # -----------------------------------------------------------------------
    # Step 10: Confirm returned loans disappear from currently issued CSV exports
    # -----------------------------------------------------------------------
    export_resp2 = client.get("/api/loans/export")
    assert export_resp2.status_code == 200
    csv_rows2 = list(csv.DictReader(export_resp2.get_data(as_text=True).lstrip("\ufeff").splitlines()))
    assert len(csv_rows2) == 1
    assert int(csv_rows2[0]["loan_id"]) == loan2_id

    # -----------------------------------------------------------------------
    # Step 11: Confirm dashboard KPIs, status breakdowns and weekly trends reflect successful returns
    # -----------------------------------------------------------------------
    kpi_resp2 = client.get("/api/dashboard/kpis")
    kpis2 = kpi_resp2.get_json()
    assert kpis2["items_out"] == 1  # decremented from 2 to 1
    assert kpis2["returns_this_week"] == 1  # incremented from 0 to 1
    assert kpis2["total_items"] == 3

    breakdown_resp2 = client.get("/api/dashboard/breakdowns")
    s_map2 = {s["status"]: s["count"] for s in breakdown_resp2.get_json()["loan_status_breakdown"]}
    assert s_map2["issued"] == 1
    assert s_map2["returned"] == 1

    c_map2 = {c["email"]: c for c in breakdown_resp2.get_json()["custodian_breakdown"]}
    assert c_map2["custodian_alice@tallyo.dev"]["items_out"] == 1

    trends_resp = client.get("/api/dashboard/return-trends")
    assert trends_resp.status_code == 200
    trends = trends_resp.get_json()["weekly_returns"]
    assert len(trends) == 8
    # Week 7 is current week: must reflect 1 return
    assert trends[7]["return_count"] == 1
    assert trends[7]["return_count"] == kpis2["returns_this_week"]

    # -----------------------------------------------------------------------
    # Step 12: Confirm historical records and audit events remain preserved
    # -----------------------------------------------------------------------
    timeline_resp = client.get(f"/api/loans/{loan1_id}/timeline")
    assert timeline_resp.status_code == 200
    events = timeline_resp.get_json()["timeline"]
    event_types = [e["event_type"] for e in events]
    assert event_types == ["requested", "issued", "returned"]
    assert events[-1]["notes"] == "Bulk return verification"

    history_resp = client.get(f"/api/items/{item_cam_id}/loans")
    assert history_resp.status_code == 200
    history_loans = history_resp.get_json()["loans"]
    assert len(history_loans) == 1
    assert history_loans[0]["id"] == loan1_id
    assert history_loans[0]["status"] == "returned"


# ---------------------------------------------------------------------------
# Section 7: Security, RBAC, and Read-Only Invariants
# ---------------------------------------------------------------------------


def test_dashboard_endpoints_require_librarian_role(session4_app):
    """All 3 dashboard endpoints strictly require Librarian authorization."""
    client = session4_app.test_client()

    # Unauthenticated
    for endpoint in ["/api/dashboard/kpis", "/api/dashboard/breakdowns", "/api/dashboard/return-trends"]:
        res = client.get(endpoint)
        assert res.status_code == 401

    # Member
    mem_csrf = _login_and_get_csrf(client, "borrower1@tallyo.dev", "MemberPass123!")
    for endpoint in ["/api/dashboard/kpis", "/api/dashboard/breakdowns", "/api/dashboard/return-trends"]:
        res = client.get(endpoint, headers={"X-CSRFToken": mem_csrf})
        assert res.status_code == 403


def test_dashboard_queries_are_read_only(session4_app):
    """Dashboard calls do not modify database records or add audit events."""
    client = session4_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    with session4_app.app_context():
        u_cnt_before = User.query.count()
        l_cnt_before = Loan.query.count()

    client.get("/api/dashboard/kpis", headers={"X-CSRFToken": lib_csrf})
    client.get("/api/dashboard/breakdowns", headers={"X-CSRFToken": lib_csrf})
    client.get("/api/dashboard/return-trends", headers={"X-CSRFToken": lib_csrf})

    with session4_app.app_context():
        assert User.query.count() == u_cnt_before
        assert Loan.query.count() == l_cnt_before
