import pytest
from app import create_app, db
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService


@pytest.fixture
def item_app():
    """Application fixture configured specifically for catalogue API testing."""
    app = create_app(
        "testing",
        config_override={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": True,
            "SECRET_KEY": "test-secret-key-for-items",
        },
    )

    with app.app_context():
        db.create_all()
        # Seed a librarian and a member
        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.register_member(
            {"email": "member@tallyo.dev", "password": "Password123!"}
        )
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(item_app):
    """Test client maintaining session cookies."""
    return item_app.test_client()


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
# Authentication and Access Guard Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_requests_to_items_rejected_with_401(client):
    """Unauthenticated requests must receive structured JSON 401."""
    # List
    res_list = client.get("/api/items")
    assert res_list.status_code == 401
    assert res_list.get_json()["error"] == "Unauthorized"

    # Detail
    res_detail = client.get("/api/items/1")
    assert res_detail.status_code == 401
    assert res_detail.get_json()["error"] == "Unauthorized"

    # Create without token or session
    res_create = client.post(
        "/api/items",
        json={"title": "Camera", "category": "AV", "code": "CAM-01"},
    )
    assert res_create.status_code == 400  # CSRF fails first


def test_member_cannot_create_item_returns_403(client):
    """Authenticated members must be rejected with HTTP 403 Forbidden."""
    csrf_token = login_user(client, "member@tallyo.dev")

    res = client.post(
        "/api/items",
        json={"title": "Oscilloscope", "category": "Electronics", "code": "OSC-01"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"
    assert res.get_json()["message"] == "Insufficient permissions."


# ---------------------------------------------------------------------------
# Catalogue Creation API Tests
# ---------------------------------------------------------------------------


def test_librarian_can_create_valid_item_returns_201(client):
    """Librarians can create equipment items with valid attributes."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    payload = {
        "title": "  Sony A7 IV Camera  ",
        "category": "  Audiovisual  ",
        "code": "  CAM-SONY-001  ",
    }
    res = client.post(
        "/api/items",
        json=payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["message"] == "Item created successfully."
    item = data["item"]
    assert item["title"] == "Sony A7 IV Camera"
    assert item["category"] == "Audiovisual"
    assert item["code"] == "CAM-SONY-001"
    assert item["is_archived"] is False
    assert item["archived_at"] is None
    assert item["id"] is not None
    assert item["created_at"] is not None
    assert item["updated_at"] is not None


def test_create_item_enforces_csrf_protection(client):
    """Mutating item creation must fail with HTTP 400 when CSRF token is missing."""
    login_user(client, "librarian@tallyo.dev")

    res = client.post(
        "/api/items",
        json={"title": "Tripod", "category": "AV", "code": "TRP-01"},
    )
    assert res.status_code == 400
    assert "CSRF" in res.get_json()["message"]


def test_create_item_rejects_empty_or_whitespace_fields(client):
    """Blank or whitespace-only fields must be rejected with HTTP 400."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Missing / empty title
    res1 = client.post(
        "/api/items",
        json={"title": "   ", "category": "AV", "code": "CODE-1"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 400
    assert "Title cannot be empty" in res1.get_json()["message"]

    # Missing / empty category
    res2 = client.post(
        "/api/items",
        json={"title": "Valid Title", "category": "", "code": "CODE-2"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 400
    assert "Category cannot be empty" in res2.get_json()["message"]

    # Missing / empty code
    res3 = client.post(
        "/api/items",
        json={"title": "Valid Title", "category": "AV", "code": "  "},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 400
    assert "Code cannot be empty" in res3.get_json()["message"]


def test_create_item_rejects_oversized_fields(client):
    """Fields exceeding database length limits must be rejected with HTTP 400."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Code > 50 chars
    res_code = client.post(
        "/api/items",
        json={"title": "Valid", "category": "AV", "code": "C" * 51},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_code.status_code == 400
    assert "Code cannot exceed 50 characters" in res_code.get_json()["message"]

    # Category > 100 chars
    res_cat = client.post(
        "/api/items",
        json={"title": "Valid", "category": "C" * 101, "code": "VALID-01"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_cat.status_code == 400
    assert "Category cannot exceed 100 characters" in res_cat.get_json()["message"]

    # Title > 255 chars
    res_title = client.post(
        "/api/items",
        json={"title": "T" * 256, "category": "AV", "code": "VALID-02"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_title.status_code == 400
    assert "Title cannot exceed 255 characters" in res_title.get_json()["message"]


def test_create_item_rejects_duplicate_code_active_and_archived(client, item_app):
    """Identifying codes must be globally unique across active and archived items."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    # 1. Create first item
    res1 = client.post(
        "/api/items",
        json={"title": "First Item", "category": "Tools", "code": "UNIQUE-001"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 201

    # 2. Attempt duplicate code -> 409 Conflict
    res2 = client.post(
        "/api/items",
        json={"title": "Second Item", "category": "Tools", "code": "UNIQUE-001"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 409
    assert res2.get_json()["error"] == "Conflict"
    assert "already exists" in res2.get_json()["message"]

    # 3. Archive first item directly
    with item_app.app_context():
        item = Item.query.filter_by(code="UNIQUE-001").first()
        item.archive()
        db.session.commit()

    # 4. Attempt to create item reusing the archived item's code -> must still be 409 Conflict
    res3 = client.post(
        "/api/items",
        json={"title": "Third Item", "category": "Tools", "code": "UNIQUE-001"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 409
    assert res3.get_json()["error"] == "Conflict"


def test_create_item_allows_duplicate_titles_and_categories(client):
    """Items may share duplicate titles and categories as long as codes differ."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    res1 = client.post(
        "/api/items",
        json={"title": "Soldering Iron", "category": "Electronics", "code": "SOLD-01"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 201

    res2 = client.post(
        "/api/items",
        json={"title": "Soldering Iron", "category": "Electronics", "code": "SOLD-02"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 201
    assert res2.get_json()["item"]["code"] == "SOLD-02"


def test_create_item_disregards_client_supplied_ids_and_archive_state(client):
    """Server generates IDs, timestamps, and enforces non-archived initial state."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    spoofed_payload = {
        "title": "Oscilloscope Rigol",
        "category": "Electronics",
        "code": "RIGOL-01",
        "id": 9999,
        "is_archived": True,
        "archived_at": "2020-01-01T00:00:00Z",
    }
    res = client.post(
        "/api/items",
        json=spoofed_payload,
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 201
    item = res.get_json()["item"]
    assert item["id"] != 9999
    assert item["is_archived"] is False
    assert item["archived_at"] is None


# ---------------------------------------------------------------------------
# Catalogue Listing API Tests
# ---------------------------------------------------------------------------


def test_empty_catalogue_listing_returns_empty_list(client):
    """Empty catalogue returns 200 with an empty list."""
    login_user(client, "member@tallyo.dev")
    res = client.get("/api/items")
    assert res.status_code == 200
    assert res.get_json() == {"items": []}


def test_members_and_librarians_can_list_active_items(client, item_app):
    """Both roles can list non-archived items by default."""
    # Seed items
    with item_app.app_context():
        i1 = Item(title="Active Item 1", category="Cat A", code="ACT-1")
        i2 = Item(title="Active Item 2", category="Cat B", code="ACT-2")
        i3 = Item(title="Archived Item 3", category="Cat C", code="ARC-3")
        i3.archive()
        db.session.add_all([i1, i2, i3])
        db.session.commit()

    # Member view -> only active items
    login_user(client, "member@tallyo.dev")
    res_member = client.get("/api/items")
    assert res_member.status_code == 200
    items_member = res_member.get_json()["items"]
    assert len(items_member) == 2
    codes_member = [i["code"] for i in items_member]
    assert "ACT-1" in codes_member
    assert "ACT-2" in codes_member
    assert "ARC-3" not in codes_member

    # Librarian default view -> only active items
    login_user(client, "librarian@tallyo.dev")
    res_lib = client.get("/api/items")
    assert res_lib.status_code == 200
    items_lib = res_lib.get_json()["items"]
    assert len(items_lib) == 2


def test_librarian_can_retrieve_archived_items(client, item_app):
    """Librarians can retrieve archived items via query parameters."""
    with item_app.app_context():
        i1 = Item(title="Active Item", category="Cat A", code="ACT-10")
        i2 = Item(title="Archived Item", category="Cat B", code="ARC-20")
        i2.archive()
        db.session.add_all([i1, i2])
        db.session.commit()

    login_user(client, "librarian@tallyo.dev")

    # include_archived=true -> returns both
    res_all = client.get("/api/items?include_archived=true")
    assert res_all.status_code == 200
    assert len(res_all.get_json()["items"]) == 2

    # archived=true -> returns only archived
    res_archived = client.get("/api/items?archived=true")
    assert res_archived.status_code == 200
    items = res_archived.get_json()["items"]
    assert len(items) == 1
    assert items[0]["code"] == "ARC-20"


def test_member_cannot_retrieve_archived_items_list_returns_403(client):
    """Members attempting to query archived items receive HTTP 403 Forbidden."""
    login_user(client, "member@tallyo.dev")

    res1 = client.get("/api/items?include_archived=true")
    assert res1.status_code == 403
    assert res1.get_json()["error"] == "Forbidden"

    res2 = client.get("/api/items?archived=true")
    assert res2.status_code == 403
    assert res2.get_json()["error"] == "Forbidden"


# ---------------------------------------------------------------------------
# Item Detail API Tests
# ---------------------------------------------------------------------------


def test_get_item_detail_active_item(client, item_app):
    """Both librarians and members can access active item details."""
    with item_app.app_context():
        item = Item(title="Laser Cutter", category="Fabrication", code="CUT-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    # Member
    login_user(client, "member@tallyo.dev")
    res_member = client.get(f"/api/items/{item_id}")
    assert res_member.status_code == 200
    assert res_member.get_json()["item"]["code"] == "CUT-01"

    # Librarian
    login_user(client, "librarian@tallyo.dev")
    res_lib = client.get(f"/api/items/{item_id}")
    assert res_lib.status_code == 200
    assert res_lib.get_json()["item"]["code"] == "CUT-01"


def test_get_item_detail_archived_item_permissions(client, item_app):
    """Archived items are accessible to Librarians but return 404 to Members."""
    with item_app.app_context():
        item = Item(title="Old Lathe", category="Machining", code="LATHE-OLD")
        item.archive()
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    # Librarian can access archived item detail
    login_user(client, "librarian@tallyo.dev")
    res_lib = client.get(f"/api/items/{item_id}")
    assert res_lib.status_code == 200
    assert res_lib.get_json()["item"]["is_archived"] is True
    assert res_lib.get_json()["item"]["archived_at"] is not None

    # Member querying archived item receives 404 (inaccessible item treated as not found)
    login_user(client, "member@tallyo.dev")
    res_member = client.get(f"/api/items/{item_id}")
    assert res_member.status_code == 404
    assert res_member.get_json()["error"] == "Not Found"


def test_get_item_detail_nonexistent_returns_404(client):
    """Nonexistent item ID returns HTTP 404 Not Found."""
    login_user(client, "librarian@tallyo.dev")
    res = client.get("/api/items/999999")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"


# ---------------------------------------------------------------------------
# Batch 4.2: Item Editing (PATCH) Tests
# ---------------------------------------------------------------------------


def test_librarian_can_edit_item_partial_update(client, item_app):
    """Librarians can partially update title, category, or code while preserving unchanged fields."""
    with item_app.app_context():
        item = Item(title="Original Title", category="Original Cat", code="ORIG-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Update only title
    res = client.patch(
        f"/api/items/{item_id}",
        json={"title": "Updated Title"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    data = res.get_json()["item"]
    assert data["title"] == "Updated Title"
    assert data["category"] == "Original Cat"
    assert data["code"] == "ORIG-01"


def test_librarian_can_update_code_to_new_unique_code(client, item_app):
    """Librarians can update identifying codes as long as the new code is unique."""
    with item_app.app_context():
        item = Item(title="Drill Press", category="Tools", code="DRILL-OLD")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.patch(
        f"/api/items/{item_id}",
        json={"code": "DRILL-NEW"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    assert res.get_json()["item"]["code"] == "DRILL-NEW"


def test_update_item_allows_retaining_existing_code(client, item_app):
    """Updating other attributes while sending the same code does not cause self-conflict."""
    with item_app.app_context():
        item = Item(title="Multimeter", category="Electronics", code="METER-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.patch(
        f"/api/items/{item_id}",
        json={"title": "Digital Multimeter", "code": "METER-01"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    assert res.get_json()["item"]["title"] == "Digital Multimeter"
    assert res.get_json()["item"]["code"] == "METER-01"


def test_update_item_rejects_duplicate_code_belonging_to_another_item(client, item_app):
    """Updating code to another active or archived item's code is rejected with 409 Conflict."""
    with item_app.app_context():
        i1 = Item(title="Item 1", category="Cat", code="CODE-AAA")
        i2 = Item(title="Item 2", category="Cat", code="CODE-BBB")
        i3 = Item(title="Item 3", category="Cat", code="CODE-CCC")
        i3.archive()
        db.session.add_all([i1, i2, i3])
        db.session.commit()
        i2_id = i2.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Conflict with active item
    res1 = client.patch(
        f"/api/items/{i2_id}",
        json={"code": "CODE-AAA"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 409
    assert res1.get_json()["error"] == "Conflict"

    # Conflict with archived item
    res2 = client.patch(
        f"/api/items/{i2_id}",
        json={"code": "CODE-CCC"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 409
    assert res2.get_json()["error"] == "Conflict"


def test_update_item_rejects_unauthorized_fields(client, item_app):
    """Attempts to mutate internal IDs, timestamps, or archive status directly receive 400 Bad Request."""
    with item_app.app_context():
        item = Item(title="Camera", category="AV", code="CAM-99")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.patch(
        f"/api/items/{item_id}",
        json={"id": 500, "is_archived": True, "created_at": "2020-01-01T00:00:00Z"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 400
    assert "Unauthorized field" in res.get_json()["message"]


def test_update_item_rejects_empty_or_whitespace_fields(client, item_app):
    """Empty or whitespace-only update values receive 400 Bad Request."""
    with item_app.app_context():
        item = Item(title="Microscope", category="Science", code="MIC-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Empty title
    res1 = client.patch(
        f"/api/items/{item_id}",
        json={"title": "   "},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 400

    # Empty code
    res2 = client.patch(
        f"/api/items/{item_id}",
        json={"code": ""},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 400

    # Empty payload
    res3 = client.patch(
        f"/api/items/{item_id}",
        json={},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 400


def test_member_cannot_edit_item_returns_403(client, item_app):
    """Members cannot edit items."""
    with item_app.app_context():
        item = Item(title="3D Printer", category="Fab", code="PRINT-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "member@tallyo.dev")

    res = client.patch(
        f"/api/items/{item_id}",
        json={"title": "Hacked Title"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Batch 4.2: Item Archiving Tests
# ---------------------------------------------------------------------------


def test_librarian_can_archive_eligible_item(client, item_app):
    """Librarians can archive an item that has no active or requested loans."""
    with item_app.app_context():
        item = Item(title="Band Saw", category="Woodworking", code="SAW-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        f"/api/items/{item_id}/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["message"] == "Item archived successfully."
    assert data["item"]["is_archived"] is True
    assert data["item"]["archived_at"] is not None

    # Verify item is excluded from default catalogue listing
    list_res = client.get("/api/items")
    item_codes = [i["code"] for i in list_res.get_json()["items"]]
    assert "SAW-01" not in item_codes


def test_repeated_archive_requests_are_consistent(client, item_app):
    """Repeated archive calls on an already archived item return 200 consistently."""
    with item_app.app_context():
        item = Item(title="Belt Sander", category="Woodworking", code="SAND-01")
        item.archive()
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        f"/api/items/{item_id}/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    assert "already archived" in res.get_json()["message"]
    assert res.get_json()["item"]["is_archived"] is True


def test_archive_item_with_open_loans_fails_with_409(client, item_app):
    """Items with Requested or Issued loans cannot be manually archived."""
    with item_app.app_context():
        member = User.query.filter_by(email="member@tallyo.dev").first()
        item = Item(title="Generator", category="Power", code="GEN-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        # 1. Open loan in 'requested' status
        loan = Loan(item_id=item_id, borrower_id=member.id, status="requested")
        db.session.add(loan)
        db.session.commit()

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # Attempt to archive -> 409 Conflict
    res1 = client.post(
        f"/api/items/{item_id}/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 409
    assert "active or requested loan" in res1.get_json()["message"]

    # 2. Update loan to 'issued' status -> still 409 Conflict
    with item_app.app_context():
        loan = Loan.query.filter_by(item_id=item_id).first()
        loan.status = "issued"
        db.session.commit()

    res2 = client.post(
        f"/api/items/{item_id}/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 409
    assert res2.get_json()["error"] == "Conflict"

    # 3. Transition loan to terminal status 'returned' -> now archival succeeds!
    with item_app.app_context():
        loan = Loan.query.filter_by(item_id=item_id).first()
        loan.status = "returned"
        db.session.commit()

    res3 = client.post(
        f"/api/items/{item_id}/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 200
    assert res3.get_json()["message"] == "Item archived successfully."


def test_member_cannot_archive_or_restore_item(client, item_app):
    """Members cannot archive or restore items."""
    with item_app.app_context():
        item = Item(title="Thermal Camera", category="Optics", code="THERM-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "member@tallyo.dev")

    res_archive = client.post(
        f"/api/items/{item_id}/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_archive.status_code == 403

    res_restore = client.post(
        f"/api/items/{item_id}/restore",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res_restore.status_code == 403


# ---------------------------------------------------------------------------
# Batch 4.2: Item Restoration Tests
# ---------------------------------------------------------------------------


def test_librarian_can_restore_archived_item(client, item_app):
    """Librarians can restore an archived item back to active status."""
    with item_app.app_context():
        item = Item(title="Spectrometer", category="Lab", code="SPEC-01")
        item.archive()
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        f"/api/items/{item_id}/restore",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["message"] == "Item restored successfully."
    assert data["item"]["is_archived"] is False
    assert data["item"]["archived_at"] is None

    # Restored item now appears in regular catalogue listing
    list_res = client.get("/api/items")
    codes = [i["code"] for i in list_res.get_json()["items"]]
    assert "SPEC-01" in codes


def test_repeated_restore_requests_are_consistent(client, item_app):
    """Repeated restore calls on an active item return 200 consistently."""
    with item_app.app_context():
        item = Item(title="Active Item", category="Lab", code="ACTIVE-SPEC")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    csrf_token = login_user(client, "librarian@tallyo.dev")

    res = client.post(
        f"/api/items/{item_id}/restore",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res.status_code == 200
    assert "already active" in res.get_json()["message"]
    assert res.get_json()["item"]["is_archived"] is False


def test_archiving_and_restoring_preserves_loan_and_custodian_relationships(client, item_app):
    """Archiving and restoring an item retains all historical loan and custodian relationships."""
    with item_app.app_context():
        librarian = User.query.filter_by(email="librarian@tallyo.dev").first()
        member = User.query.filter_by(email="member@tallyo.dev").first()

        item = Item(title="Precision Scale", category="Lab", code="SCALE-01")
        item.custodians.append(librarian)
        db.session.add(item)
        db.session.commit()
        item_id = item.id

        # Historical returned loan
        loan = Loan(item_id=item_id, borrower_id=member.id, status="returned")
        db.session.add(loan)
        db.session.commit()

    csrf_token = login_user(client, "librarian@tallyo.dev")

    # 1. Archive item
    client.post(f"/api/items/{item_id}/archive", headers={"X-CSRFToken": csrf_token})

    # Verify relationships in DB
    with item_app.app_context():
        archived_item = db.session.get(Item, item_id)
        assert archived_item.is_archived is True
        assert archived_item.custodians.count() == 1
        assert archived_item.loans.count() == 1

    # 2. Restore item
    client.post(f"/api/items/{item_id}/restore", headers={"X-CSRFToken": csrf_token})

    # Verify relationships in DB still intact
    with item_app.app_context():
        restored_item = db.session.get(Item, item_id)
        assert restored_item.is_archived is False
        assert restored_item.custodians.count() == 1
        assert restored_item.loans.count() == 1


def test_patch_archive_restore_enforce_csrf_protection(client, item_app):
    """State-changing PATCH, archive, and restore endpoints require valid CSRF tokens."""
    with item_app.app_context():
        item = Item(title="Projector", category="AV", code="PROJ-01")
        db.session.add(item)
        db.session.commit()
        item_id = item.id

    login_user(client, "librarian@tallyo.dev")

    # PATCH without CSRF
    res1 = client.patch(f"/api/items/{item_id}", json={"title": "New Title"})
    assert res1.status_code == 400

    # Archive without CSRF
    res2 = client.post(f"/api/items/{item_id}/archive")
    assert res2.status_code == 400

    # Restore without CSRF
    res3 = client.post(f"/api/items/{item_id}/restore")
    assert res3.status_code == 400


def test_edit_archive_restore_nonexistent_item_returns_404(client):
    """Editing, archiving, or restoring nonexistent item ID returns HTTP 404."""
    csrf_token = login_user(client, "librarian@tallyo.dev")

    # PATCH nonexistent
    res1 = client.patch(
        "/api/items/999999",
        json={"title": "Ghost"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 404

    # Archive nonexistent
    res2 = client.post(
        "/api/items/999999/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 404

    # Restore nonexistent
    res3 = client.post(
        "/api/items/999999/restore",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 404


def test_edit_archive_restore_unauthenticated_returns_401(client):
    """Unauthenticated edit, archive, or restore requests receive HTTP 401 when CSRF token is present."""
    csrf_token = client.get("/api/auth/csrf").get_json()["csrf_token"]

    # PATCH unauth
    res1 = client.patch(
        "/api/items/1",
        json={"title": "Unauth"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert res1.status_code == 401

    # Archive unauth
    res2 = client.post(
        "/api/items/1/archive",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res2.status_code == 401

    # Restore unauth
    res3 = client.post(
        "/api/items/1/restore",
        headers={"X-CSRFToken": csrf_token},
    )
    assert res3.status_code == 401


