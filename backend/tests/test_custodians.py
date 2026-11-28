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
