import io
from unittest.mock import patch

import pytest
from app import create_app, db
from app.models.item import Item
from app.services.auth_service import AuthService
from app.services.item_import_service import (
    MAX_CSV_DATA_ROWS,
    MAX_CSV_FILE_SIZE,
    ItemImportService,
)
from sqlalchemy.exc import SQLAlchemyError


@pytest.fixture
def app_instance():
    """Application configured with in-memory SQLite and CSRF protection for import testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-import-persistence-key",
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
    csrf_token = login_resp.get_json()["csrf_token"]
    return csrf_token


# ---------------------------------------------------------------------------
# 1. Full Success Import
# ---------------------------------------------------------------------------


def test_full_import_success_endpoint(app_instance):
    """Librarian uploads valid CSV; all rows are committed with HTTP 200."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        "Sony Alpha 7 IV,Camera,CAM-101\n"
        "DJI Ronin SC,Gimbal,GIM-101\n"
        "Rode Wireless GO,Audio,AUD-101\n"
    )

    data = {
        "file": (io.BytesIO(csv_data.encode("utf-8")), "inventory.csv"),
    }

    resp = client.post(
        "/api/items/import",
        data=data,
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )

    assert resp.status_code == 200
    res_json = resp.get_json()
    assert res_json["total_rows"] == 3
    assert res_json["imported_count"] == 3
    assert res_json["failed_count"] == 0
    assert len(res_json["imported"]) == 3
    assert len(res_json["errors"]) == 0

    assert res_json["imported"][0]["row"] == 2
    assert res_json["imported"][0]["identifying_code"] == "CAM-101"
    assert isinstance(res_json["imported"][0]["item_id"], int)

    assert res_json["imported"][1]["row"] == 3
    assert res_json["imported"][1]["identifying_code"] == "GIM-101"

    assert res_json["imported"][2]["row"] == 4
    assert res_json["imported"][2]["identifying_code"] == "AUD-101"

    # Verify items exist in database and are available
    with app_instance.app_context():
        items = Item.query.order_by(Item.code.asc()).all()
        assert len(items) == 3
        codes = [it.code for it in items]
        assert codes == ["AUD-101", "CAM-101", "GIM-101"]
        for it in items:
            assert it.is_archived is False
            assert it.archived_at is None
            assert it.custodians.count() == 0


# ---------------------------------------------------------------------------
# 2. Partial Import Success (Valid rows persisted, invalid rows reported)
# ---------------------------------------------------------------------------


def test_partial_import_success(app_instance):
    """Valid rows are persisted even when other rows contain validation errors."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        "Valid Projector,AV Equipment,PROJ-001\n"
        ",Missing Title Category,ERR-001\n"
        "Valid Tripod,Accessories,TRIPOD-001\n"
        "Valid Name,,ERR-002\n"
    )

    data = {
        "file": (io.BytesIO(csv_data.encode("utf-8")), "partial.csv"),
    }

    resp = client.post(
        "/api/items/import",
        data=data,
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )

    assert resp.status_code == 200
    res_json = resp.get_json()
    assert res_json["total_rows"] == 4
    assert res_json["imported_count"] == 2
    assert res_json["failed_count"] == 2

    # Check imported items
    assert len(res_json["imported"]) == 2
    assert res_json["imported"][0]["row"] == 2
    assert res_json["imported"][0]["identifying_code"] == "PROJ-001"
    assert res_json["imported"][1]["row"] == 4
    assert res_json["imported"][1]["identifying_code"] == "TRIPOD-001"

    # Check error details
    assert len(res_json["errors"]) == 2
    err_map = {e["row"]: e for e in res_json["errors"]}
    assert 3 in err_map
    assert err_map[3]["identifying_code"] == "ERR-001"
    assert "Title cannot be empty." in err_map[3]["errors"]

    assert 5 in err_map
    assert err_map[5]["identifying_code"] == "ERR-002"
    assert "Category cannot be empty." in err_map[5]["errors"]

    # Verify database has exactly 2 items
    with app_instance.app_context():
        items = Item.query.all()
        assert len(items) == 2
        persisted_codes = {it.code for it in items}
        assert persisted_codes == {"PROJ-001", "TRIPOD-001"}


# ---------------------------------------------------------------------------
# 3. All Rows Invalid (Returns 200 with 0 imported)
# ---------------------------------------------------------------------------


def test_all_rows_invalid_returns_200(app_instance):
    """Structurally valid CSV where all rows fail validation returns 200 and commits 0 items."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        ",Missing Title,CODE-1\n"
        "Missing Code,Category,\n"
    )

    data = {
        "file": (io.BytesIO(csv_data.encode("utf-8")), "all_invalid.csv"),
    }

    resp = client.post(
        "/api/items/import",
        data=data,
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )

    assert resp.status_code == 200
    res_json = resp.get_json()
    assert res_json["total_rows"] == 2
    assert res_json["imported_count"] == 0
    assert res_json["failed_count"] == 2
    assert res_json["imported"] == []
    assert len(res_json["errors"]) == 2

    with app_instance.app_context():
        assert Item.query.count() == 0


# ---------------------------------------------------------------------------
# 4. Duplicate Re-import
# ---------------------------------------------------------------------------


def test_duplicate_reimport_fails_with_conflicts(app_instance):
    """Second upload of identical CSV rejects previously inserted codes."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        "Item Alpha,Category A,DUP-001\n"
        "Item Beta,Category B,DUP-002\n"
    )

    # First import: both succeed
    resp1 = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_data.encode("utf-8")), "items.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp1.status_code == 200
    assert resp1.get_json()["imported_count"] == 2

    # Second import: both fail due to database conflicts
    resp2 = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_data.encode("utf-8")), "items.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp2.status_code == 200
    res2 = resp2.get_json()
    assert res2["total_rows"] == 2
    assert res2["imported_count"] == 0
    assert res2["failed_count"] == 2
    assert "Identifying code 'DUP-001' already exists." in res2["errors"][0]["errors"]
    assert "Identifying code 'DUP-002' already exists." in res2["errors"][1]["errors"]


# ---------------------------------------------------------------------------
# 5. In-File Duplicate Rows
# ---------------------------------------------------------------------------


def test_infile_duplicates_first_row_eligible(app_instance):
    """First occurrence in CSV is imported, subsequent duplicate is rejected."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        "First Occurrence,Category 1,CLONE-01\n"
        "Second Occurrence,Category 2,CLONE-01\n"
    )

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_data.encode("utf-8")), "clones.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 200
    res = resp.get_json()
    assert res["imported_count"] == 1
    assert res["failed_count"] == 1
    assert res["imported"][0]["row"] == 2
    assert res["imported"][0]["identifying_code"] == "CLONE-01"
    assert res["errors"][0]["row"] == 3
    assert (
        "Identifying code 'CLONE-01' is duplicated within the import file."
        in res["errors"][0]["errors"]
    )


# ---------------------------------------------------------------------------
# 6. Savepoint Isolation and Concurrency Collision
# ---------------------------------------------------------------------------


def test_concurrency_savepoint_rollback(app_instance):
    """Savepoint rollback isolates runtime database collisions without aborting other rows."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = (
        "title,category,identifying_code\n"
        "Row 1 Item,Category A,RACE-001\n"
        "Row 2 Item,Category B,RACE-002\n"
        "Row 3 Item,Category C,RACE-003\n"
    )

    # We hook into parse_and_validate to sneakily insert RACE-002 into the database
    # right after candidate codes are checked, simulating a concurrent commit
    original_parse = ItemImportService.parse_and_validate

    def parse_with_concurrent_insert(*args, **kwargs):
        res, err, status = original_parse(*args, **kwargs)
        # Concurrently commit an item with RACE-002
        concurrent_item = Item(
            title="Sneaky Concurrent Item",
            category="Concurrent",
            code="RACE-002",
        )
        db.session.add(concurrent_item)
        db.session.commit()
        return res, err, status

    with patch.object(
        ItemImportService, "parse_and_validate", side_effect=parse_with_concurrent_insert
    ):
        resp = client.post(
            "/api/items/import",
            data={"file": (io.BytesIO(csv_data.encode("utf-8")), "race.csv")},
            content_type="multipart/form-data",
            headers={"X-CSRFToken": csrf_token},
        )

    assert resp.status_code == 200
    res = resp.get_json()
    assert res["total_rows"] == 3
    assert res["imported_count"] == 2  # RACE-001 and RACE-003 succeeded
    assert res["failed_count"] == 1  # RACE-002 caught by savepoint IntegrityError

    imported_codes = [it["identifying_code"] for it in res["imported"]]
    assert imported_codes == ["RACE-001", "RACE-003"]
    assert res["errors"][0]["identifying_code"] == "RACE-002"
    assert "already exists" in res["errors"][0]["errors"][0]

    with app_instance.app_context():
        # 3 items in total: Sneaky Concurrent Item, RACE-001, RACE-003
        all_codes = {it.code for it in Item.query.all()}
        assert all_codes == {"RACE-001", "RACE-002", "RACE-003"}


# ---------------------------------------------------------------------------
# 7. File-level Rejection Tests (No records persisted)
# ---------------------------------------------------------------------------


def test_missing_file_form_field(app_instance):
    """Missing 'file' field in multipart form returns 400."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/items/import",
        data={"wrong_field": "some data"},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 400
    assert "No file uploaded" in resp.get_json()["message"]


def test_empty_filename_rejected(app_instance):
    """File upload with empty filename returns 400."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(b"data"), "")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 400
    assert "No file selected" in resp.get_json()["message"]


def test_invalid_file_extension(app_instance):
    """Non-.csv file extensions return 400."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(b"data"), "inventory.xlsx")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 400
    assert "Only .csv files are supported." in resp.get_json()["message"]


def test_empty_csv_file_rejected(app_instance):
    """Empty CSV file returns 400."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(b"   \n\n"), "empty.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 400
    assert "The uploaded CSV file is empty." in resp.get_json()["message"]


def test_invalid_headers_rejected(app_instance):
    """CSV with missing or invalid headers returns 400."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    # Missing identifying_code column
    bad_csv = "title,category\nCamera,AV\n"
    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(bad_csv.encode("utf-8")), "bad.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 400
    assert "Missing required column(s)" in resp.get_json()["message"]


def test_file_size_exceeded_returns_413(app_instance):
    """Uploading file larger than 2 MB returns HTTP 413."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    large_bytes = b"title,category,identifying_code\n" + b"A" * (MAX_CSV_FILE_SIZE + 10)
    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(large_bytes), "oversize.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 413
    assert "File size exceeds maximum allowed limit" in resp.get_json()["message"]


def test_row_limit_exceeded_returns_400(app_instance):
    """CSV containing more than 5,000 data rows returns 400."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    rows = ["title,category,identifying_code"]
    for i in range(MAX_CSV_DATA_ROWS + 1):
        rows.append(f"Item {i},Cat,CODE-{i}")
    csv_text = "\n".join(rows)

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_text.encode("utf-8")), "overflow.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 400
    assert "exceeds the maximum limit of 5000 data rows" in resp.get_json()["message"]


# ---------------------------------------------------------------------------
# 8. Authentication, Authorization & CSRF Enforcement
# ---------------------------------------------------------------------------


def test_unauthenticated_request_rejected(app_instance):
    """Unauthenticated import request returns 401."""
    client = app_instance.test_client()
    # Fetch CSRF token as guest
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(b"title,category,identifying_code\nA,B,C\n"), "items.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 401


def test_member_forbidden(app_instance):
    """Member role is forbidden from item import with 403."""
    client = app_instance.test_client()
    csrf_token = _login_and_get_csrf(client, "member@tallyo.dev", "MemberPass123!")

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(b"title,category,identifying_code\nA,B,C\n"), "items.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": csrf_token},
    )
    assert resp.status_code == 403
    assert resp.get_json()["error"] == "Forbidden"


def test_csrf_protection_enforced(app_instance):
    """Librarian request without CSRF token returns 400."""
    client = app_instance.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(b"title,category,identifying_code\nA,B,C\n"), "items.csv")},
        content_type="multipart/form-data",
        # No X-CSRFToken header provided
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# 9. Catalogue Integration (Immediate Availability & Lifecycle)
# ---------------------------------------------------------------------------


def test_imported_items_appear_in_catalogue_and_can_be_borrowed(app_instance):
    """Imported items are immediately queryable via catalogue API and can be loaned."""
    client = app_instance.test_client()
    lib_csrf = _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    csv_data = "title,category,identifying_code\nLens 50mm,Lenses,LENS-50\n"
    import_resp = client.post(
        "/api/items/import",
        data={"file": (io.BytesIO(csv_data.encode("utf-8")), "lenses.csv")},
        content_type="multipart/form-data",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert import_resp.status_code == 200
    item_id = import_resp.get_json()["imported"][0]["item_id"]

    # Check catalogue listing
    list_resp = client.get("/api/items")
    assert list_resp.status_code == 200
    items_list = list_resp.get_json()["items"]
    assert any(it["id"] == item_id and it["is_available"] is True for it in items_list)

    # Check item detail
    detail_resp = client.get(f"/api/items/{item_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.get_json()["item"]["code"] == "LENS-50"

    # Log in as Member and request a loan on the newly imported item
    mem_csrf = _login_and_get_csrf(client, "member@tallyo.dev", "MemberPass123!")
    loan_resp = client.post(
        "/api/loans",
        json={"item_id": item_id, "duration_days": 3},
        headers={"X-CSRFToken": mem_csrf},
    )
    assert loan_resp.status_code == 201
    assert loan_resp.get_json()["loan"]["item_id"] == item_id


# ---------------------------------------------------------------------------
# 10. Database Rollback on Unexpected System Error
# ---------------------------------------------------------------------------


def test_unexpected_database_failure_returns_500(app_instance):
    """Unexpected SQLAlchemyError during commit rolls back and returns 500."""
    csv_data = (
        "title,category,identifying_code\n"
        "Crash Item,Category,CRASH-01\n"
    )

    with app_instance.app_context():
        with patch.object(
            db.session, "commit", side_effect=SQLAlchemyError("Simulated DB connection failure")
        ):
            res, err, status = ItemImportService.import_items(csv_data, filename="crash.csv")
            assert res is None
            assert status == 500
            assert err["error"] == "Internal Server Error"
            assert "Failed to persist imported items" in err["message"]

        # Ensure no records were persisted
        assert Item.query.count() == 0
