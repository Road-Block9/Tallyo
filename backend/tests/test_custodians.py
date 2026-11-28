from datetime import UTC, datetime

import pytest
from app import create_app, db
from app.models.custodian import item_custodians
from app.models.item import Item
from app.models.user import User
from app.services.auth_service import AuthService


@pytest.fixture
def custodian_app():
    """Application configured for isolated custodian testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-custodian-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("lib1@tallyo.dev", "Password123!")
        AuthService.create_librarian("lib2@tallyo.dev", "Password123!")
        AuthService.register_member({"email": "member1@tallyo.dev", "password": "Password123!"})
        AuthService.register_member({"email": "member2@tallyo.dev", "password": "Password123!"})

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(custodian_app):
    return custodian_app.test_client()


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


def create_test_item(code, title="Equipment", category="General", is_archived=False):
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
# Custodian Assignment Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_custodian_assignment_rejected(client, custodian_app):
    """Unauthenticated users cannot assign custodians (401 Unauthorized)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-UNAUTH-01")
        item_id = item.id

    csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": 1},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 401


def test_member_cannot_assign_custodians(client, custodian_app):
    """Members cannot assign custodians (403 Forbidden)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-MEM-FORBID-01")
        item_id = item.id
        lib = User.query.filter_by(email="lib1@tallyo.dev").first()
        lib_id = lib.id

    csrf = login_user(client, "member1@tallyo.dev")
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 403


def test_csrf_protection_enforced_on_assignment(client, custodian_app):
    """Assignment without CSRF token is rejected (400 Bad Request)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-CSRF-01")
        item_id = item.id
        lib = User.query.filter_by(email="lib1@tallyo.dev").first()
        lib_id = lib.id

    login_user(client, "lib1@tallyo.dev")
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib_id},
    )
    assert res.status_code == 400


def test_librarian_can_assign_eligible_custodian(client, custodian_app):
    """Librarian can assign another Librarian as custodian to an active item (201 Created)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-ASSIGN-01", title="Oscilloscope")
        item_id = item.id
        lib2 = User.query.filter_by(email="lib2@tallyo.dev").first()
        lib2_id = lib2.id

    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib2_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["item_id"] == item_id
    assert data["user_id"] == lib2_id
    assert data["assigned_at"] is not None
    assert data["custodian"]["email"] == "lib2@tallyo.dev"
    assert data["custodian"]["role"] == "librarian"
    assert "password_hash" not in data["custodian"]

    # Verify association in database
    with custodian_app.app_context():
        assoc = db.session.query(item_custodians).filter_by(item_id=item_id, user_id=lib2_id).first()
        assert assoc is not None


def test_multiple_librarians_can_be_assigned_to_same_item(client, custodian_app):
    """An item can have multiple distinct librarian custodians."""
    with custodian_app.app_context():
        item = create_test_item("CUST-MULTI-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")

    res1 = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res1.status_code == 201

    res2 = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib2_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res2.status_code == 201

    with custodian_app.app_context():
        assocs = db.session.query(item_custodians).filter_by(item_id=item_id).all()
        assert len(assocs) == 2
        assigned_user_ids = {a.user_id for a in assocs}
        assert assigned_user_ids == {lib1_id, lib2_id}


def test_one_librarian_can_be_assigned_to_multiple_items(client, custodian_app):
    """One librarian can be custodian for multiple distinct equipment items."""
    with custodian_app.app_context():
        item1 = create_test_item("CUST-ITEM-01")
        item2 = create_test_item("CUST-ITEM-02")
        item1_id = item1.id
        item2_id = item2.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")

    res1 = client.post(
        f"/api/items/{item1_id}/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res1.status_code == 201

    res2 = client.post(
        f"/api/items/{item2_id}/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res2.status_code == 201

    with custodian_app.app_context():
        assocs = db.session.query(item_custodians).filter_by(user_id=lib1_id).all()
        assert len(assocs) == 2
        assigned_item_ids = {a.item_id for a in assocs}
        assert assigned_item_ids == {item1_id, item2_id}


def test_duplicate_custodian_assignment_rejected(client, custodian_app):
    """Assigning the same librarian twice to the same item returns 409 Conflict."""
    with custodian_app.app_context():
        item = create_test_item("CUST-DUP-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")

    res1 = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res1.status_code == 201

    # Second attempt: duplicate -> 409 Conflict
    res2 = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res2.status_code == 409
    assert "already a custodian" in res2.get_json()["message"]


def test_member_cannot_be_assigned_as_custodian(client, custodian_app):
    """Users with member role are not eligible to be custodians (400 Bad Request)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-MEM-ELIG-01")
        item_id = item.id
        mem1_id = User.query.filter_by(email="member1@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": mem1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 400
    assert "Only users with the Librarian role" in res.get_json()["message"]

    # Verify no record created
    with custodian_app.app_context():
        assoc = db.session.query(item_custodians).filter_by(item_id=item_id, user_id=mem1_id).first()
        assert assoc is None


def test_assign_custodian_nonexistent_item_returns_404(client, custodian_app):
    """Attempting to assign a custodian to a nonexistent item returns 404 Not Found."""
    with custodian_app.app_context():
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.post(
        "/api/items/999999/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 404
    assert "Item not found" in res.get_json()["message"]


def test_assign_custodian_nonexistent_user_returns_404(client, custodian_app):
    """Attempting to assign a nonexistent user returns 404 Not Found."""
    with custodian_app.app_context():
        item = create_test_item("CUST-NOUSER-01")
        item_id = item.id

    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": 999999},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 404
    assert "User not found" in res.get_json()["message"]


def test_assign_custodian_invalid_payload_returns_400(client, custodian_app):
    """Malformed or missing user_id returns 400 Bad Request."""
    with custodian_app.app_context():
        item = create_test_item("CUST-BADPAY-01")
        item_id = item.id

    csrf = login_user(client, "lib1@tallyo.dev")

    # Missing body
    res1 = client.post(
        f"/api/items/{item_id}/custodians",
        headers={"X-CSRFToken": csrf},
    )
    assert res1.status_code == 400

    # Non-integer user_id
    res2 = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": "not-an-int"},
        headers={"X-CSRFToken": csrf},
    )
    assert res2.status_code == 400


def test_custodian_assignment_works_for_archived_items(client, custodian_app):
    """Librarians can assign custodians to archived items."""
    with custodian_app.app_context():
        item = create_test_item("CUST-ARCH-01", is_archived=True)
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib1_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 201

    with custodian_app.app_context():
        assoc = db.session.query(item_custodians).filter_by(item_id=item_id, user_id=lib1_id).first()
        assert assoc is not None


# ---------------------------------------------------------------------------
# Custodian Removal Tests
# ---------------------------------------------------------------------------


def test_unauthenticated_custodian_removal_rejected(client, custodian_app):
    """Unauthenticated users cannot remove custodians (401 Unauthorized)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-REM-UNAUTH-01")
        item_id = item.id

    csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    res = client.delete(
        f"/api/items/{item_id}/custodians/1",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 401


def test_member_cannot_remove_custodians(client, custodian_app):
    """Members cannot remove custodians (403 Forbidden)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-REM-MEM-01")
        item_id = item.id
        lib_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib_id, assigned_at=datetime.now(UTC)))
        db.session.commit()

    csrf = login_user(client, "member1@tallyo.dev")
    res = client.delete(
        f"/api/items/{item_id}/custodians/{lib_id}",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 403


def test_csrf_protection_enforced_on_removal(client, custodian_app):
    """Removal without CSRF token is rejected (400 Bad Request)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-REM-CSRF-01")
        item_id = item.id

    login_user(client, "lib1@tallyo.dev")
    res = client.delete(
        f"/api/items/{item_id}/custodians/1",
    )
    assert res.status_code == 400


def test_librarian_can_remove_existing_custodian(client, custodian_app):
    """Librarian can remove an existing custodian assignment (204 No Content)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-REM-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=datetime.now(UTC)))
        db.session.commit()

    csrf = login_user(client, "lib2@tallyo.dev")
    res = client.delete(
        f"/api/items/{item_id}/custodians/{lib1_id}",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 204
    assert res.data == b""

    # Verify association removed, but item and user preserved
    with custodian_app.app_context():
        assoc = db.session.query(item_custodians).filter_by(item_id=item_id, user_id=lib1_id).first()
        assert assoc is None
        assert db.session.get(Item, item_id) is not None
        assert db.session.get(User, lib1_id) is not None


def test_remove_nonexistent_custodian_assignment_returns_404(client, custodian_app):
    """Attempting to remove an assignment that does not exist returns 404 Not Found."""
    with custodian_app.app_context():
        item = create_test_item("CUST-NOASS-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.delete(
        f"/api/items/{item_id}/custodians/{lib1_id}",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 404
    assert "assignment not found" in res.get_json()["message"].lower()


def test_remove_custodian_from_nonexistent_item_returns_404(client, custodian_app):
    """Attempting to remove a custodian from a nonexistent item returns 404 Not Found."""
    csrf = login_user(client, "lib1@tallyo.dev")
    res = client.delete(
        "/api/items/999999/custodians/1",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 404
    assert "Item not found" in res.get_json()["message"]


def test_removing_one_custodian_preserves_other_custodians(client, custodian_app):
    """Removing one custodian leaves other custodians on the same and other items untouched."""
    with custodian_app.app_context():
        item1 = create_test_item("CUST-ISO-01")
        item2 = create_test_item("CUST-ISO-02")
        item1_id = item1.id
        item2_id = item2.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id

        # Item 1 has both lib1 and lib2; Item 2 has lib1
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item1_id, user_id=lib1_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=item1_id, user_id=lib2_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=item2_id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    csrf = login_user(client, "lib1@tallyo.dev")

    # Remove lib1 from Item 1
    res = client.delete(
        f"/api/items/{item1_id}/custodians/{lib1_id}",
        headers={"X-CSRFToken": csrf},
    )
    assert res.status_code == 204

    with custodian_app.app_context():
        # Item 1 should only have lib2 remaining
        item1_assocs = db.session.query(item_custodians).filter_by(item_id=item1_id).all()
        assert len(item1_assocs) == 1
        assert item1_assocs[0].user_id == lib2_id

        # Item 2 still has lib1
        item2_assocs = db.session.query(item_custodians).filter_by(item_id=item2_id).all()
        assert len(item2_assocs) == 1
        assert item2_assocs[0].user_id == lib1_id


def test_custodian_assignments_survive_archival_and_restoration(client, custodian_app):
    """Archiving and restoring an item preserves all custodian assignments."""
    with custodian_app.app_context():
        item = create_test_item("CUST-SURV-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    csrf = login_user(client, "lib1@tallyo.dev")

    # 1. Archive item
    res_arch = client.post(f"/api/items/{item_id}/archive", headers={"X-CSRFToken": csrf})
    assert res_arch.status_code == 200

    with custodian_app.app_context():
        assoc = db.session.query(item_custodians).filter_by(item_id=item_id, user_id=lib1_id).first()
        assert assoc is not None

    # 2. Restore item
    res_rest = client.post(f"/api/items/{item_id}/restore", headers={"X-CSRFToken": csrf})
    assert res_rest.status_code == 200

    with custodian_app.app_context():
        assoc = db.session.query(item_custodians).filter_by(item_id=item_id, user_id=lib1_id).first()
        assert assoc is not None


# ---------------------------------------------------------------------------
# Dedicated Custodian Listing API Tests (Batch 7.2)
# ---------------------------------------------------------------------------


def test_unauthenticated_custodian_listing_and_association_rejected(client, custodian_app):
    """Unauthenticated requests to custodian endpoints receive HTTP 401 Unauthorized."""
    with custodian_app.app_context():
        item = create_test_item("CUST-LIST-UNAUTH-01")
        item_id = item.id

    assert client.get("/api/custodians").status_code == 401
    assert client.get("/api/custodians/1/items").status_code == 401
    assert client.get(f"/api/items/{item_id}/custodians").status_code == 401


def test_member_cannot_access_custodian_endpoints(client, custodian_app):
    """Members cannot access dedicated custodian management endpoints (HTTP 403 Forbidden)."""
    with custodian_app.app_context():
        item = create_test_item("CUST-LIST-MEM-01")
        item_id = item.id
        lib1 = User.query.filter_by(email="lib1@tallyo.dev").first()
        lib1_id = lib1.id

    login_user(client, "member1@tallyo.dev")
    assert client.get("/api/custodians").status_code == 403
    assert client.get(f"/api/custodians/{lib1_id}/items").status_code == 403
    assert client.get(f"/api/items/{item_id}/custodians").status_code == 403


def test_librarian_can_retrieve_custodian_list_with_accurate_counts(client, custodian_app):
    """Librarians retrieve dedicated custodian list with database-aggregated assignment counts."""
    with custodian_app.app_context():
        # Provision a third librarian who has 0 items
        AuthService.create_librarian("lib3@tallyo.dev", "Password123!")

        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id
        lib3_id = User.query.filter_by(email="lib3@tallyo.dev").first().id

        # Item 1: active (assigned to lib1 and lib2)
        i1 = create_test_item("CUST-CNT-01", is_archived=False)
        # Item 2: archived (assigned to lib1)
        i2 = create_test_item("CUST-CNT-02", is_archived=True)
        # Item 3: active (assigned to lib1)
        i3 = create_test_item("CUST-CNT-03", is_archived=False)

        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=i1.id, user_id=lib1_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=i1.id, user_id=lib2_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=i2.id, user_id=lib1_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=i3.id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    login_user(client, "lib1@tallyo.dev")
    res = client.get("/api/custodians")
    assert res.status_code == 200
    data = res.get_json()
    assert "custodians" in data
    custodians = data["custodians"]

    # Verify only librarians appear (members excluded)
    emails = [c["email"] for c in custodians]
    assert "lib1@tallyo.dev" in emails
    assert "lib2@tallyo.dev" in emails
    assert "lib3@tallyo.dev" in emails
    assert "member1@tallyo.dev" not in emails
    assert "member2@tallyo.dev" not in emails

    # Map by user ID
    c_map = {c["id"]: c for c in custodians}

    # lib1: 2 active (i1, i3), 1 archived (i2) -> total 3
    assert c_map[lib1_id]["active_items_count"] == 2
    assert c_map[lib1_id]["archived_items_count"] == 1
    assert c_map[lib1_id]["total_items_count"] == 3

    # lib2: 1 active (i1), 0 archived -> total 1
    assert c_map[lib2_id]["active_items_count"] == 1
    assert c_map[lib2_id]["archived_items_count"] == 0
    assert c_map[lib2_id]["total_items_count"] == 1

    # lib3: 0 active, 0 archived -> total 0
    assert c_map[lib3_id]["active_items_count"] == 0
    assert c_map[lib3_id]["archived_items_count"] == 0
    assert c_map[lib3_id]["total_items_count"] == 0


def test_librarian_can_retrieve_individual_custodian_items(client, custodian_app):
    """Retrieve all catalogue items assigned to a specific Librarian with derived availability."""
    with custodian_app.app_context():
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        i1 = create_test_item("CUST-ITEMASSOC-01", title="Spectrum Analyzer", is_archived=False)
        i2 = create_test_item("CUST-ITEMASSOC-02", title="Archived Lens", is_archived=True)
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=i1.id, user_id=lib1_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=i2.id, user_id=lib1_id, assigned_at=now))
        db.session.commit()
        i1_id = i1.id
        i2_id = i2.id

    login_user(client, "lib2@tallyo.dev")
    res = client.get(f"/api/custodians/{lib1_id}/items")
    assert res.status_code == 200
    data = res.get_json()
    assert data["custodian_id"] == lib1_id
    items = data["items"]
    assert len(items) == 2
    item_ids = [it["id"] for it in items]
    assert item_ids == [i1_id, i2_id]

    # Verify attributes and derived availability
    item_map = {it["id"]: it for it in items}
    assert item_map[i1_id]["title"] == "Spectrum Analyzer"
    assert item_map[i1_id]["is_archived"] is False
    assert item_map[i1_id]["is_available"] is True

    assert item_map[i2_id]["title"] == "Archived Lens"
    assert item_map[i2_id]["is_archived"] is True
    assert item_map[i2_id]["is_available"] is False


def test_individual_custodian_zero_items_returns_empty_collection(client, custodian_app):
    """Librarian with zero assigned items returns 200 OK with empty items list."""
    with custodian_app.app_context():
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id

    login_user(client, "lib1@tallyo.dev")
    res = client.get(f"/api/custodians/{lib2_id}/items")
    assert res.status_code == 200
    data = res.get_json()
    assert data["custodian_id"] == lib2_id
    assert data["items"] == []


def test_get_custodian_items_nonexistent_or_ineligible_returns_404(client, custodian_app):
    """Requesting items for a nonexistent user or a member returns HTTP 404 Not Found."""
    with custodian_app.app_context():
        mem1_id = User.query.filter_by(email="member1@tallyo.dev").first().id

    login_user(client, "lib1@tallyo.dev")

    # Nonexistent user
    res_none = client.get("/api/custodians/999999/items")
    assert res_none.status_code == 404
    assert "not found" in res_none.get_json()["message"].lower()

    # Member user (ineligible)
    res_mem = client.get(f"/api/custodians/{mem1_id}/items")
    assert res_mem.status_code == 404
    assert "not found" in res_mem.get_json()["message"].lower()


def test_item_custodian_retrieval_api(client, custodian_app):
    """GET /api/items/<item_id>/custodians retrieves all custodians of an item."""
    with custodian_app.app_context():
        item = create_test_item("CUST-ITEMCUST-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id

        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=now))
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib2_id, assigned_at=now))
        db.session.commit()

    login_user(client, "lib1@tallyo.dev")
    res = client.get(f"/api/items/{item_id}/custodians")
    assert res.status_code == 200
    data = res.get_json()
    assert data["item_id"] == item_id
    custs = data["custodians"]
    assert len(custs) == 2
    assert [c["id"] for c in custs] == [lib1_id, lib2_id]
    assert custs[0]["email"] == "lib1@tallyo.dev"
    assert custs[0]["role"] == "librarian"
    assert custs[0]["assigned_at"] is not None
    assert "password_hash" not in custs[0]


def test_item_without_custodians_returns_empty_collection(client, custodian_app):
    """GET /api/items/<item_id>/custodians returns empty list when item has no custodians."""
    with custodian_app.app_context():
        item = create_test_item("CUST-NOCUST-01")
        item_id = item.id

    login_user(client, "lib1@tallyo.dev")
    res = client.get(f"/api/items/{item_id}/custodians")
    assert res.status_code == 200
    data = res.get_json()
    assert data["item_id"] == item_id
    assert data["custodians"] == []


def test_item_custodians_nonexistent_item_returns_404(client, custodian_app):
    """GET /api/items/999999/custodians returns HTTP 404 Not Found."""
    login_user(client, "lib1@tallyo.dev")
    res = client.get("/api/items/999999/custodians")
    assert res.status_code == 404


def test_catalogue_response_integration_librarian_vs_member(client, custodian_app):
    """Librarian catalogue responses include custodians; Member responses do not expose them."""
    with custodian_app.app_context():
        item = create_test_item("CUST-INTEG-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    # 1. Librarian view: GET /api/items
    login_user(client, "lib2@tallyo.dev")
    res_lib_list = client.get("/api/items")
    assert res_lib_list.status_code == 200
    lib_item = next(it for it in res_lib_list.get_json()["items"] if it["id"] == item_id)
    assert "custodians" in lib_item
    assert len(lib_item["custodians"]) == 1
    assert lib_item["custodians"][0]["id"] == lib1_id
    assert lib_item["custodians"][0]["email"] == "lib1@tallyo.dev"

    # Librarian detail view: GET /api/items/<id>
    res_lib_detail = client.get(f"/api/items/{item_id}")
    assert res_lib_detail.status_code == 200
    assert "custodians" in res_lib_detail.get_json()["item"]
    assert res_lib_detail.get_json()["item"]["custodians"][0]["email"] == "lib1@tallyo.dev"

    # 2. Member view: GET /api/items
    login_user(client, "member1@tallyo.dev")
    res_mem_list = client.get("/api/items")
    assert res_mem_list.status_code == 200
    mem_item = next(it for it in res_mem_list.get_json()["items"] if it["id"] == item_id)
    assert "custodians" not in mem_item

    # Member detail view: GET /api/items/<id>
    res_mem_detail = client.get(f"/api/items/{item_id}")
    assert res_mem_detail.status_code == 200
    assert "custodians" not in res_mem_detail.get_json()["item"]


def test_assignment_and_removal_reflected_in_subsequent_retrievals(client, custodian_app):
    """Assigning and removing custodians is immediately reflected across all retrieval endpoints."""
    with custodian_app.app_context():
        item = create_test_item("CUST-LIFECYCLE-01")
        item_id = item.id
        lib2_id = User.query.filter_by(email="lib2@tallyo.dev").first().id

    csrf = login_user(client, "lib1@tallyo.dev")

    # Initial: 0 items for lib2
    res_init = client.get(f"/api/custodians/{lib2_id}/items")
    assert len(res_init.get_json()["items"]) == 0

    # Step 1: Assign lib2 as custodian
    res_assign = client.post(
        f"/api/items/{item_id}/custodians",
        json={"user_id": lib2_id},
        headers={"X-CSRFToken": csrf},
    )
    assert res_assign.status_code == 201

    # Verify reflected in custodian items
    res_after_assign = client.get(f"/api/custodians/{lib2_id}/items")
    assert len(res_after_assign.get_json()["items"]) == 1
    assert res_after_assign.get_json()["items"][0]["id"] == item_id

    # Verify reflected in item custodians
    res_item_cust = client.get(f"/api/items/{item_id}/custodians")
    assert len(res_item_cust.get_json()["custodians"]) == 1
    assert res_item_cust.get_json()["custodians"][0]["id"] == lib2_id

    # Verify reflected in custodian list counts
    res_list = client.get("/api/custodians")
    c_entry = next(c for c in res_list.get_json()["custodians"] if c["id"] == lib2_id)
    assert c_entry["total_items_count"] == 1

    # Step 2: Remove custodian
    res_remove = client.delete(
        f"/api/items/{item_id}/custodians/{lib2_id}",
        headers={"X-CSRFToken": csrf},
    )
    assert res_remove.status_code == 204

    # Verify removal reflected everywhere
    res_after_remove = client.get(f"/api/custodians/{lib2_id}/items")
    assert len(res_after_remove.get_json()["items"]) == 0

    res_item_after_remove = client.get(f"/api/items/{item_id}/custodians")
    assert len(res_item_after_remove.get_json()["custodians"]) == 0

    res_list_after = client.get("/api/custodians")
    c_entry_after = next(c for c in res_list_after.get_json()["custodians"] if c["id"] == lib2_id)
    assert c_entry_after["total_items_count"] == 0


# ---------------------------------------------------------------------------
# Batch 7.3 Verification and Edge Case Tests
# ---------------------------------------------------------------------------


def test_assignment_counts_dynamically_update_on_item_archival_and_restoration(client, custodian_app):
    """Archiving and restoring an item dynamically updates active/archived counts while preserving total."""
    with custodian_app.app_context():
        item = create_test_item("CUST-ARCHCNT-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    csrf = login_user(client, "lib1@tallyo.dev")

    # 1. Initially active: active=1, archived=0, total=1
    res1 = client.get("/api/custodians")
    c1 = next(c for c in res1.get_json()["custodians"] if c["id"] == lib1_id)
    assert c1["active_items_count"] == 1
    assert c1["archived_items_count"] == 0
    assert c1["total_items_count"] == 1

    # 2. Archive item: active=0, archived=1, total=1
    res_arch = client.post(f"/api/items/{item_id}/archive", headers={"X-CSRFToken": csrf})
    assert res_arch.status_code == 200

    res2 = client.get("/api/custodians")
    c2 = next(c for c in res2.get_json()["custodians"] if c["id"] == lib1_id)
    assert c2["active_items_count"] == 0
    assert c2["archived_items_count"] == 1
    assert c2["total_items_count"] == 1

    # 3. Restore item: active=1, archived=0, total=1
    res_rest = client.post(f"/api/items/{item_id}/restore", headers={"X-CSRFToken": csrf})
    assert res_rest.status_code == 200

    res3 = client.get("/api/custodians")
    c3 = next(c for c in res3.get_json()["custodians"] if c["id"] == lib1_id)
    assert c3["active_items_count"] == 1
    assert c3["archived_items_count"] == 0
    assert c3["total_items_count"] == 1


def test_custodian_removal_preserves_active_loans_and_audit_history(client, custodian_app):
    """Removing a custodian deletes only the bridge row; active loans and audit events are untouched."""
    with custodian_app.app_context():
        item = create_test_item("CUST-LOANPRES-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        mem1_id = User.query.filter_by(email="member1@tallyo.dev").first().id

        # Assign custodian
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    # Member requests loan
    mem_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post("/api/loans", json={"item_id": item_id}, headers={"X-CSRFToken": mem_csrf})
    assert res_req.status_code == 201
    loan_id = res_req.get_json()["loan"]["id"]

    # Librarian issues loan
    lib_csrf = login_user(client, "lib1@tallyo.dev")
    res_iss = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z", "notes": "Issued by custodian"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_iss.status_code == 200

    # Remove custodian assignment
    res_rem = client.delete(f"/api/items/{item_id}/custodians/{lib1_id}", headers={"X-CSRFToken": lib_csrf})
    assert res_rem.status_code == 204

    # Verify loan, status, and audit timeline remain completely intact
    with custodian_app.app_context():
        from app.models.event import LoanEvent
        from app.models.loan import Loan

        loan = db.session.get(Loan, loan_id)
        assert loan is not None
        assert loan.status == "issued"
        assert loan.borrower_id == mem1_id

        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 2
        assert [e.event_type for e in events] == ["requested", "issued"]

    # Loan timeline endpoint still accessible and accurate
    res_tl = client.get(f"/api/loans/{loan_id}/timeline")
    assert res_tl.status_code == 200
    assert len(res_tl.get_json()["timeline"]) == 2


def test_non_custodian_librarian_can_still_manage_loans_on_item(client, custodian_app):
    """Informational stewardship invariant: Librarians can manage loans on items where they are not custodian."""
    with custodian_app.app_context():
        item = create_test_item("CUST-PERM-01")
        item_id = item.id
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id

        # Item assigned ONLY to lib1
        now = datetime.now(UTC)
        db.session.execute(item_custodians.insert().values(item_id=item_id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

    # Member requests loan
    mem_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post("/api/loans", json={"item_id": item_id}, headers={"X-CSRFToken": mem_csrf})
    loan_id = res_req.get_json()["loan"]["id"]

    # lib2 (NOT custodian) issues the loan
    lib2_csrf = login_user(client, "lib2@tallyo.dev")
    res_iss = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z", "notes": "Issued by non-custodian"},
        headers={"X-CSRFToken": lib2_csrf},
    )
    assert res_iss.status_code == 200

    # lib2 (NOT custodian) returns the loan
    res_ret = client.post(
        f"/api/loans/{loan_id}/return",
        json={"notes": "Returned by non-custodian"},
        headers={"X-CSRFToken": lib2_csrf},
    )
    assert res_ret.status_code == 200


def test_database_composite_pk_prevents_duplicate_assignment(custodian_app):
    """Database-level composite primary key on item_custodians rejects duplicate insertions."""
    from sqlalchemy.exc import IntegrityError

    with custodian_app.app_context():
        item = create_test_item("CUST-DBDUP-01")
        lib1_id = User.query.filter_by(email="lib1@tallyo.dev").first().id
        now = datetime.now(UTC)

        # 1. First insert succeeds
        db.session.execute(item_custodians.insert().values(item_id=item.id, user_id=lib1_id, assigned_at=now))
        db.session.commit()

        # 2. Second direct SQL insert fails with IntegrityError
        with pytest.raises(IntegrityError):
            db.session.execute(item_custodians.insert().values(item_id=item.id, user_id=lib1_id, assigned_at=now))
            db.session.commit()

        db.session.rollback()


