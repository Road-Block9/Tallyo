import pytest
from app import create_app, db
from app.models import Item, User, item_custodians


@pytest.fixture(scope="module")
def app():
    """Application fixture configured for testing."""
    app = create_app("testing")
    with app.app_context():
        yield app


def test_model_metadata_registered(app):
    """Verify that User, Item, and item_custodians are registered in SQLAlchemy metadata."""
    table_names = db.metadata.tables.keys()
    assert "users" in table_names
    assert "items" in table_names
    assert "item_custodians" in table_names


def test_user_model_attributes_and_roles(app):
    """Verify User model column attributes and role helper properties."""
    user = User(
        email="test@tallyo.dev",
        password_hash="hashed_pw_test",
        role="librarian",
    )

    assert user.email == "test@tallyo.dev"
    assert user.password_hash == "hashed_pw_test"
    assert user.role == "librarian"
    assert user.is_librarian is True
    assert user.is_member is False

    # Check Flask-Login UserMixin properties
    assert user.is_authenticated is True
    assert user.is_active is True
    assert user.is_anonymous is False

    # Role constraint check
    constraints = [
        c.name for c in User.__table__.constraints if hasattr(c, "name") and c.name
    ]
    assert "ck_users_role" in constraints


def test_item_model_attributes_and_archive(app):
    """Verify Item model column attributes and archive/restore state management."""
    item = Item(
        title="Sony Alpha A7 IV",
        category="Camera",
        code="CAM-001",
    )

    assert item.title == "Sony Alpha A7 IV"
    assert item.category == "Camera"
    assert item.code == "CAM-001"
    assert item.is_archived is False
    assert item.archived_at is None

    # Archive operation
    item.archive()
    assert item.is_archived is True
    assert item.archived_at is not None

    # Restore operation
    item.restore()
    assert item.is_archived is False
    assert item.archived_at is None


def test_item_custodians_table_structure(app):
    """Verify item_custodians association table schema and foreign keys."""
    table = item_custodians

    # Check columns
    col_names = [col.name for col in table.columns]
    assert "item_id" in col_names
    assert "user_id" in col_names
    assert "assigned_at" in col_names

    # Check primary key composite
    pk_cols = [col.name for col in table.primary_key.columns]
    assert "item_id" in pk_cols
    assert "user_id" in pk_cols

    # Supabase best practice: foreign key index on user_id
    indexed_cols = []
    for index in table.indexes:
        indexed_cols.extend([col.name for col in index.columns])
    assert "user_id" in indexed_cols


def test_custodian_relationship_configuration(app):
    """Verify many-to-many relationship declarations between User and Item."""
    assert hasattr(User, "assigned_items")
    assert hasattr(Item, "custodians")
