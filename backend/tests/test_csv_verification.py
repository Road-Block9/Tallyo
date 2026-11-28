import csv
import io
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from app import create_app, db
from app.models.item import Item
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.item_import_service import ItemImportService


@pytest.fixture
def verification_app():
    """Application configured with in-memory SQLite and CSRF protection for verification testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-csv-verification-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian@tallyo.dev", "LibrarianPass123!")
        AuthService.create_librarian("custodian_lib@tallyo.dev", "LibrarianPass123!")
        AuthService.register_member(
            {"email": "borrower@tallyo.dev", "password": "MemberPass123!"}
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
# 1. Complete 12-Step End-to-End Backend Integration Workflow
# ---------------------------------------------------------------------------


def test_end_to_end_csv_lifecycle_workflow(verification_app):
    """Verify complete end-to-end integration: Import -> Catalogue -> Custodian -> Loan -> Export -> Return -> Re-Export -> Lifecycle."""
    client = verification_app.test_client()

    # Step 1: Authenticate as Librarian
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    # Step 2: Import a CSV containing multiple valid items and at least one invalid row
    csv_content = (
        "title,category,identifying_code\n"
        "Sony Cinema Camera,Video,E2E-CAM-01\n"
        ",Missing Title Category,E2E-ERR-01\n"
        "DJI Wireless Mic,Audio,E2E-MIC-01\n"
    )
    import_resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_content.encode("utf-8")), "inventory.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": lib_csrf},
    )

    # Step 3: Confirm partial import results
    assert import_resp.status_code == 200
    import_data = import_resp.get_json()
    assert import_data["total_rows"] == 3
    assert import_data["imported_count"] == 2
    assert import_data["failed_count"] == 1
    assert len(import_data["imported"]) == 2
    assert len(import_data["errors"]) == 1

    item1_id = import_data["imported"][0]["item_id"]
    item2_id = import_data["imported"][1]["item_id"]
    assert import_data["imported"][0]["identifying_code"] == "E2E-CAM-01"
    assert import_data["imported"][1]["identifying_code"] == "E2E-MIC-01"

    assert import_data["errors"][0]["row"] == 3
    assert import_data["errors"][0]["identifying_code"] == "E2E-ERR-01"
    assert "Title cannot be empty." in import_data["errors"][0]["errors"]

    # Step 4: Retrieve imported items through the catalogue API
    cat_resp = client.get("/api/items")
    assert cat_resp.status_code == 200
    items_list = cat_resp.get_json()["items"]
    items_by_id = {it["id"]: it for it in items_list}

    assert item1_id in items_by_id
    assert items_by_id[item1_id]["title"] == "Sony Cinema Camera"
    assert items_by_id[item1_id]["is_available"] is True
    assert items_by_id[item1_id]["is_archived"] is False
    assert items_by_id[item1_id]["custodians"] == []

    # Step 5: Assign a custodian to an imported item
    with verification_app.app_context():
        custodian_user = User.query.filter_by(email="custodian_lib@tallyo.dev").first()
        custodian_id = custodian_user.id

    assign_resp = client.post(
        f"/api/items/{item1_id}/custodians",
        json={"user_id": custodian_id},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert assign_resp.status_code in (200, 201)

    # Verify custodian appears in catalogue detail
    detail_resp = client.get(f"/api/items/{item1_id}")
    assert detail_resp.status_code == 200
    custodians = detail_resp.get_json()["item"]["custodians"]
    assert len(custodians) == 1
    assert custodians[0]["email"] == "custodian_lib@tallyo.dev"

    # Step 6: Create and issue a direct loan for the imported item
    with verification_app.app_context():
        borrower_user = User.query.filter_by(email="borrower@tallyo.dev").first()
        borrower_id = borrower_user.id

    future_due = (datetime.now(UTC) + timedelta(days=7)).strftime("%Y-%m-%d")
    loan_resp = client.post(
        "/api/loans/direct",
        json={
            "item_id": item1_id,
            "borrower_id": borrower_id,
            "due_date": future_due,
        },
        headers={"X-CSRFToken": lib_csrf},
    )
    assert loan_resp.status_code == 201
    loan_id = loan_resp.get_json()["loan"]["id"]

    # Step 7: Export currently issued equipment
    export1_resp = client.get("/api/loans/export")
    assert export1_resp.status_code == 200

    # Step 8: Confirm the issued item, borrower, and due date appear in the CSV
    reader1 = csv.reader(io.StringIO(export1_resp.text.lstrip("\ufeff")))
    rows1 = list(reader1)
    header1 = rows1[0]
    assert header1 == [
        "loan_id",
        "item_title",
        "item_category",
        "identifying_code",
        "borrower_email",
        "issued_at",
        "due_date",
        "is_overdue",
    ]
    data1 = rows1[1:]
    assert len(data1) == 1
    assert int(data1[0][0]) == loan_id
    assert data1[0][1] == "Sony Cinema Camera"
    assert data1[0][3] == "E2E-CAM-01"
    assert data1[0][4] == "borrower@tallyo.dev"
    assert data1[0][7] == "false"  # future due date

    # Step 9: Return the loan using the existing individual return endpoint
    return_resp = client.post(
        f"/api/loans/{loan_id}/return",
        json={"notes": "Returned in perfect condition."},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert return_resp.status_code == 200
    assert return_resp.get_json()["loan"]["status"] == "returned"

    # Step 10: Export currently issued equipment again
    export2_resp = client.get("/api/loans/export")
    assert export2_resp.status_code == 200

    # Step 11: Confirm the returned loan NO LONGER appears
    reader2 = csv.reader(io.StringIO(export2_resp.text.lstrip("\ufeff")))
    rows2 = list(reader2)
    assert len(rows2) == 1  # Header row only
    assert rows2[0] == header1

    # Step 12: Confirm historical loan records and audit events remain preserved
    loans_history_resp = client.get(f"/api/items/{item1_id}/loans")
    assert loans_history_resp.status_code == 200
    item_loans = loans_history_resp.get_json()["loans"]
    assert len(item_loans) == 1
    assert item_loans[0]["id"] == loan_id
    assert item_loans[0]["status"] == "returned"

    timeline_resp = client.get(f"/api/loans/{loan_id}/timeline")
    assert timeline_resp.status_code == 200
    events = timeline_resp.get_json()["timeline"]
    event_types = [e["event_type"] for e in events]
    assert "issued" in event_types
    assert "returned" in event_types

    # Step 13: Verify imported items support editing, archival, and restoration
    patch_resp = client.patch(
        f"/api/items/{item2_id}",
        json={"title": "DJI Wireless Mic Pro"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.get_json()["item"]["title"] == "DJI Wireless Mic Pro"

    archive_resp = client.post(
        f"/api/items/{item2_id}/archive",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert archive_resp.status_code == 200
    assert archive_resp.get_json()["item"]["is_archived"] is True

    restore_resp = client.post(
        f"/api/items/{item2_id}/restore",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert restore_resp.status_code == 200
    assert restore_resp.get_json()["item"]["is_archived"] is False


# ---------------------------------------------------------------------------
# 2. Repeated Import Verification Workflow
# ---------------------------------------------------------------------------


def test_repeated_import_lifecycle(verification_app):
    """Verify repeated upload cycle: partial import -> duplicate rejection -> row correction -> subsequent partial import."""
    client = verification_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    # 1. Upload CSV containing valid and invalid rows
    initial_csv = (
        "title,category,identifying_code\n"
        "Item Alpha,Category A,REP-001\n"
        "Item Beta,,REP-002\n"  # Invalid: empty category
        "Item Gamma,Category C,REP-003\n"
    )

    resp1 = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(initial_csv.encode("utf-8")), "batch.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert resp1.status_code == 200
    res1 = resp1.get_json()
    assert res1["imported_count"] == 2  # REP-001, REP-003
    assert res1["failed_count"] == 1  # REP-002
    assert res1["errors"][0]["row"] == 3
    assert res1["errors"][0]["identifying_code"] == "REP-002"

    # 2. Upload identical CSV again: previously imported items are rejected as duplicates
    resp2 = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(initial_csv.encode("utf-8")), "batch.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert resp2.status_code == 200
    res2 = resp2.get_json()
    assert res2["imported_count"] == 0
    assert res2["failed_count"] == 3
    dup_errors = {e["identifying_code"]: e["errors"] for e in res2["errors"]}
    assert "already exists" in dup_errors["REP-001"][0]
    assert "Category cannot be empty." in dup_errors["REP-002"][0]
    assert "already exists" in dup_errors["REP-003"][0]

    # 3. Correct the invalid row (add Category B for REP-002) and re-upload
    corrected_csv = (
        "title,category,identifying_code\n"
        "Item Alpha,Category A,REP-001\n"
        "Item Beta,Category B,REP-002\n"  # Now valid
        "Item Gamma,Category C,REP-003\n"
    )
    resp3 = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(corrected_csv.encode("utf-8")), "corrected.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert resp3.status_code == 200
    res3 = resp3.get_json()
    assert res3["imported_count"] == 1  # REP-002 successfully imported!
    assert res3["failed_count"] == 2  # REP-001 and REP-003 remain duplicates
    assert res3["imported"][0]["identifying_code"] == "REP-002"

    # 4. Confirm catalogue contains all 3 items with original records intact
    with verification_app.app_context():
        items = Item.query.order_by(Item.code.asc()).all()
        codes = [it.code for it in items]
        assert "REP-001" in codes
        assert "REP-002" in codes
        assert "REP-003" in codes

        rep2 = Item.query.filter_by(code="REP-002").first()
        assert rep2.category == "Category B"


# ---------------------------------------------------------------------------
# 3. Transactional Integrity & Concurrency Collision Review
# ---------------------------------------------------------------------------


def test_concurrency_collision_isolation_leaves_session_clean(verification_app):
    """Savepoint rollback on concurrent uniqueness collision does not corrupt database session."""
    client = verification_app.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        "Item One,Cat A,COLL-001\n"
        "Item Two,Cat B,COLL-002\n"
        "Item Three,Cat C,COLL-003\n"
    )

    original_parse = ItemImportService.parse_and_validate

    def parse_with_concurrent_insert(*args, **kwargs):
        res, err, status = original_parse(*args, **kwargs)
        # Concurrent process commits COLL-002
        concurrent_item = Item(title="Concurrent Item", category="Concurrent", code="COLL-002")
        db.session.add(concurrent_item)
        db.session.commit()
        return res, err, status

    with patch.object(
        ItemImportService, "parse_and_validate", side_effect=parse_with_concurrent_insert
    ):
        resp = client.post(
            "/api/items/import",
            data={"file": (io.BytesIO(csv_data.encode("utf-8")), "collision.csv")},
            content_type="multipart/form-data",
            headers={"X-CSRFToken": lib_csrf},
        )

    assert resp.status_code == 200
    res = resp.get_json()
    assert res["imported_count"] == 2
    assert res["failed_count"] == 1
    assert [i["identifying_code"] for i in res["imported"]] == ["COLL-001", "COLL-003"]
    assert res["errors"][0]["identifying_code"] == "COLL-002"

    # Verify session remains completely operational for subsequent operations
    list_resp = client.get("/api/items")
    assert list_resp.status_code == 200
    items = list_resp.get_json()["items"]
    all_codes = {it["code"] for it in items}
    assert {"COLL-001", "COLL-002", "COLL-003"}.issubset(all_codes)


# ---------------------------------------------------------------------------
# 4. Health Check Verification
# ---------------------------------------------------------------------------


def test_health_check_endpoint(verification_app):
    """Verify Flask application health-check endpoint remains operational."""
    client = verification_app.test_client()
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"
    assert resp.get_json()["service"] == "tallyo-backend"
