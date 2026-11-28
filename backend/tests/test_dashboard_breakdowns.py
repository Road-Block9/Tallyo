from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.custodian import item_custodians
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService


@pytest.fixture
def dashboard_app():
    """Application configured with in-memory SQLite and CSRF for dashboard testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-breakdown-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian1@tallyo.dev", "LibrarianPass123!")
        AuthService.create_librarian("librarian2@tallyo.dev", "LibrarianPass123!")
        AuthService.register_member(
            {"email": "member@tallyo.dev", "password": "MemberPass123!"}
        )

        yield app

        db.session.remove()


def _login_and_get_csrf(client, email, password):
    """Log in user with CSRF token and return session with CSRF token."""
    csrf_init = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_init},
    )
    assert login_resp.status_code == 200
    return login_resp.get_json()["csrf_token"]


def test_empty_database_breakdowns(dashboard_app):
    """Empty database returns all 4 loan statuses with 0 counts, zeroed custodian breakdown, and 0 unassigned."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian1@tallyo.dev", "LibrarianPass123!")

    resp = client.get("/api/dashboard/breakdowns")
    assert resp.status_code == 200
    res = resp.get_json()

    assert res["loan_status_breakdown"] == [
        {"status": "requested", "count": 0},
        {"status": "issued", "count": 0},
        {"status": "returned", "count": 0},
        {"status": "lost", "count": 0},
    ]

    assert len(res["custodian_breakdown"]) == 2
    for c in res["custodian_breakdown"]:
        assert c["total_items"] == 0
        assert c["active_items"] == 0
        assert c["archived_items"] == 0
        assert c["items_out"] == 0

    assert res["unassigned_items"] == 0


def test_unauthenticated_and_member_forbidden_breakdowns(dashboard_app):
    """Dashboard breakdowns are strictly restricted to Librarians."""
    client = dashboard_app.test_client()

    # Unauthenticated -> 401
    r1 = client.get("/api/dashboard/breakdowns")
    assert r1.status_code == 401
    assert r1.get_json()["error"] == "Unauthorized"

    # Member -> 403
    _login_and_get_csrf(client, "member@tallyo.dev", "MemberPass123!")
    r2 = client.get("/api/dashboard/breakdowns")
    assert r2.status_code == 403
    assert r2.get_json()["error"] == "Forbidden"


def test_loan_status_breakdown_counts_and_ordering(dashboard_app):
    """Loan status breakdown accurately categorizes loans, includes overdue under issued, and preserves ordering."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian1@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()

        items = [Item(title=f"Item {k}", category="Cat", code=f"ST-{k}") for k in range(1, 11)]
        db.session.add_all(items)
        db.session.flush()

        # 2 requested
        l1 = Loan(item_id=items[0].id, borrower_id=mem.id, status="requested")
        l2 = Loan(item_id=items[1].id, borrower_id=mem.id, status="requested")

        # 3 issued (2 active, 1 overdue) -> all 3 count under 'issued'
        l3 = Loan(item_id=items[2].id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l4 = Loan(item_id=items[3].id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=5))
        l5 = Loan(item_id=items[4].id, borrower_id=mem.id, status="issued", due_date=now - timedelta(days=2))

        # 4 returned
        l6 = Loan(item_id=items[5].id, borrower_id=mem.id, status="returned", returned_at=now)
        l7 = Loan(item_id=items[6].id, borrower_id=mem.id, status="returned", returned_at=now)
        l8 = Loan(item_id=items[7].id, borrower_id=mem.id, status="returned", returned_at=now)
        l9 = Loan(item_id=items[8].id, borrower_id=mem.id, status="returned", returned_at=now)

        # 1 lost
        l10 = Loan(item_id=items[9].id, borrower_id=mem.id, status="lost", lost_at=now)

        db.session.add_all([l1, l2, l3, l4, l5, l6, l7, l8, l9, l10])
        db.session.commit()

    resp = client.get("/api/dashboard/breakdowns")
    assert resp.status_code == 200
    res = resp.get_json()

    assert res["loan_status_breakdown"] == [
        {"status": "requested", "count": 2},
        {"status": "issued", "count": 3},
        {"status": "returned", "count": 4},
        {"status": "lost", "count": 1},
    ]


def test_custodian_breakdown_with_active_archived_and_items_out(dashboard_app):
    """Custodian breakdown accurately reports total, active, archived, and items out per custodian."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian1@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        lib1 = User.query.filter_by(email="librarian1@tallyo.dev").first()

        # Item 1: Active, Issued (items_out)
        i1 = Item(title="Item 1", category="Cat", code="CUST-01", is_archived=False)
        # Item 2: Active, Requested (not issued)
        i2 = Item(title="Item 2", category="Cat", code="CUST-02", is_archived=False)
        # Item 3: Archived, Returned
        i3 = Item(title="Item 3", category="Cat", code="CUST-03", is_archived=True, archived_at=now)
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        # Assign all 3 items to lib1
        db.session.execute(
            item_custodians.insert(),
            [
                {"item_id": i1.id, "user_id": lib1.id},
                {"item_id": i2.id, "user_id": lib1.id},
                {"item_id": i3.id, "user_id": lib1.id},
            ],
        )

        # Loans:
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="requested")
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="returned", returned_at=now)
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        lib1_id = lib1.id

    resp = client.get("/api/dashboard/breakdowns")
    assert resp.status_code == 200
    res = resp.get_json()

    c_map = {c["custodian_id"]: c for c in res["custodian_breakdown"]}
    assert lib1_id in c_map
    c1 = c_map[lib1_id]
    assert c1["email"] == "librarian1@tallyo.dev"
    assert c1["total_items"] == 3
    assert c1["active_items"] == 2
    assert c1["archived_items"] == 1
    assert c1["items_out"] == 1

    # lib2 has 0 assigned items
    lib2 = next(c for c in res["custodian_breakdown"] if c["custodian_id"] != lib1_id)
    assert lib2["email"] == "librarian2@tallyo.dev"
    assert lib2["total_items"] == 0
    assert lib2["active_items"] == 0
    assert lib2["archived_items"] == 0
    assert lib2["items_out"] == 0


def test_multi_custodian_overlap(dashboard_app):
    """Items assigned to multiple custodians are counted once per custodian without mutating unassigned."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian1@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        lib1 = User.query.filter_by(email="librarian1@tallyo.dev").first()
        lib2 = User.query.filter_by(email="librarian2@tallyo.dev").first()

        # Item 1 assigned to BOTH lib1 and lib2, and currently issued
        i1 = Item(title="Shared Item", category="Cat", code="SHR-01", is_archived=False)
        db.session.add(i1)
        db.session.flush()

        db.session.execute(
            item_custodians.insert(),
            [
                {"item_id": i1.id, "user_id": lib1.id},
                {"item_id": i1.id, "user_id": lib2.id},
            ],
        )

        loan = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        db.session.add(loan)
        db.session.commit()

    resp = client.get("/api/dashboard/breakdowns")
    assert resp.status_code == 200
    res = resp.get_json()

    for c in res["custodian_breakdown"]:
        assert c["total_items"] == 1
        assert c["active_items"] == 1
        assert c["archived_items"] == 0
        assert c["items_out"] == 1

    # Item is assigned (to both), so unassigned is 0
    assert res["unassigned_items"] == 0


def test_unassigned_items_count(dashboard_app):
    """Unassigned items accurately counts catalogue items with zero custodian assignments."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian1@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        lib1 = User.query.filter_by(email="librarian1@tallyo.dev").first()

        # Assigned item
        i1 = Item(title="Assigned 1", category="Cat", code="ASN-01")
        # 3 Unassigned items (2 active, 1 archived)
        i2 = Item(title="Unassigned 1", category="Cat", code="UNASN-01", is_archived=False)
        i3 = Item(title="Unassigned 2", category="Cat", code="UNASN-02", is_archived=False)
        i4 = Item(title="Unassigned 3", category="Cat", code="UNASN-03", is_archived=True, archived_at=now)
        db.session.add_all([i1, i2, i3, i4])
        db.session.flush()

        db.session.execute(
            item_custodians.insert(),
            [{"item_id": i1.id, "user_id": lib1.id}],
        )
        db.session.commit()

    resp = client.get("/api/dashboard/breakdowns")
    assert resp.status_code == 200
    res = resp.get_json()

    assert res["unassigned_items"] == 3


def test_historical_loans_do_not_inflate_equipment_counts(dashboard_app):
    """Multiple historical loans on an item do not inflate custodian total or active counts."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian1@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        lib1 = User.query.filter_by(email="librarian1@tallyo.dev").first()

        # Single item assigned to lib1
        i1 = Item(title="Item With History", category="Cat", code="HIST-01", is_archived=False)
        db.session.add(i1)
        db.session.flush()

        db.session.execute(
            item_custodians.insert(),
            [{"item_id": i1.id, "user_id": lib1.id}],
        )

        # 4 returned historical loans + 1 active issued loan
        loans = [
            Loan(item_id=i1.id, borrower_id=mem.id, status="returned", returned_at=now - timedelta(days=k))
            for k in range(1, 5)
        ]
        active_loan = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        db.session.add_all(loans + [active_loan])
        db.session.commit()

        lib1_id = lib1.id

    resp = client.get("/api/dashboard/breakdowns")
    assert resp.status_code == 200
    res = resp.get_json()

    c_map = {c["custodian_id"]: c for c in res["custodian_breakdown"]}
    c1 = c_map[lib1_id]
    # Counts must NOT be multiplied by 5 historical loans!
    assert c1["total_items"] == 1
    assert c1["active_items"] == 1
    assert c1["archived_items"] == 0
    assert c1["items_out"] == 1

    # Loan status breakdown should count all 5 loans correctly
    st_map = {s["status"]: s["count"] for s in res["loan_status_breakdown"]}
    assert st_map["returned"] == 4
    assert st_map["issued"] == 1
