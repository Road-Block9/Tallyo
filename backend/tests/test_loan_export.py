import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.dismissal import AlertDismissal
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.loan_export_service import LoanExportService
from sqlalchemy import event


@pytest.fixture
def export_app():
    """Application configured with in-memory SQLite and CSRF protection for export testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-loan-export-key",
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


def _login(client, email, password):
    """Log in user and return session cookie."""
    csrf_init = client.get("/api/auth/csrf").get_json()["csrf_token"]
    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRFToken": csrf_init},
    )
    assert login_resp.status_code == 200
    return login_resp.get_json()["csrf_token"]


# ---------------------------------------------------------------------------
# 1. Eligibility & Lifecycle Status Filtering
# ---------------------------------------------------------------------------


def test_export_includes_only_issued_loans(export_app):
    """Export includes currently Issued loans (overdue, non-overdue, dismissed) and excludes requested, returned, lost."""
    client = export_app.test_client()
    _login(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with export_app.app_context():
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()
        lib1 = User.query.filter_by(email="librarian@tallyo.dev").first()

        it1 = Item(title="Camera 1", category="AV", code="CAM-01")
        it2 = Item(title="Projector 1", category="AV", code="PROJ-01")
        it3 = Item(title="Laptop 1", category="IT", code="LAP-01")
        it4 = Item(title="Requested Item", category="IT", code="REQ-01")
        it5 = Item(title="Returned Item", category="IT", code="RET-01")
        it6 = Item(title="Lost Item", category="IT", code="LOST-01")
        db.session.add_all([it1, it2, it3, it4, it5, it6])
        db.session.flush()

        # 1. Issued, non-overdue (future due date)
        l_issued_active = Loan(
            item_id=it1.id,
            borrower_id=mem1.id,
            status="issued",
            issued_at=now - timedelta(days=2),
            due_date=now + timedelta(days=5),
        )

        # 2. Issued, overdue (past due date)
        l_issued_overdue = Loan(
            item_id=it2.id,
            borrower_id=mem2.id,
            status="issued",
            issued_at=now - timedelta(days=10),
            due_date=now - timedelta(days=3),
        )

        # 3. Issued, overdue WITH dismissal record
        l_issued_dismissed = Loan(
            item_id=it3.id,
            borrower_id=mem1.id,
            status="issued",
            issued_at=now - timedelta(days=15),
            due_date=now - timedelta(days=5),
        )
        db.session.add_all([l_issued_active, l_issued_overdue, l_issued_dismissed])
        db.session.flush()

        # Add dismissal record for l_issued_dismissed
        dismissal = AlertDismissal(
            loan_id=l_issued_dismissed.id,
            dismissed_by_id=lib1.id,
            dismissed_at=now - timedelta(days=2),
        )
        db.session.add(dismissal)

        # 4. Requested loan (excluded)
        l_requested = Loan(
            item_id=it4.id,
            borrower_id=mem1.id,
            status="requested",
            requested_at=now - timedelta(days=1),
        )

        # 5. Returned loan (excluded)
        l_returned = Loan(
            item_id=it5.id,
            borrower_id=mem2.id,
            status="returned",
            issued_at=now - timedelta(days=20),
            due_date=now - timedelta(days=10),
            returned_at=now - timedelta(days=9),
        )

        # 6. Lost loan (excluded)
        l_lost = Loan(
            item_id=it6.id,
            borrower_id=mem1.id,
            status="lost",
            issued_at=now - timedelta(days=30),
            due_date=now - timedelta(days=15),
            lost_at=now - timedelta(days=14),
        )
        db.session.add_all([l_requested, l_returned, l_lost])
        db.session.commit()

        active_id = l_issued_active.id
        overdue_id = l_issued_overdue.id
        dismissed_id = l_issued_dismissed.id

    resp = client.get("/api/loans/export")
    assert resp.status_code == 200
    assert resp.headers["Content-Type"] == "text/csv; charset=utf-8"
    assert "attachment; filename=\"currently_issued_equipment_" in resp.headers["Content-Disposition"]
    assert resp.headers["Cache-Control"] == "no-store"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"

    # Verify UTF-8 BOM
    raw_text = resp.text
    assert raw_text.startswith("\ufeff")

    # Parse CSV content
    reader = csv.reader(io.StringIO(raw_text.lstrip("\ufeff")))
    rows = list(reader)

    header = rows[0]
    assert header == [
        "loan_id",
        "item_title",
        "item_category",
        "identifying_code",
        "borrower_email",
        "issued_at",
        "due_date",
        "is_overdue",
    ]

    data_rows = rows[1:]
    assert len(data_rows) == 3

    exported_ids = {int(r[0]) for r in data_rows}
    assert exported_ids == {active_id, overdue_id, dismissed_id}

    # Verify overdue flags
    row_map = {int(r[0]): r for r in data_rows}
    assert row_map[active_id][7] == "false"
    assert row_map[overdue_id][7] == "true"
    assert row_map[dismissed_id][7] == "true"


# ---------------------------------------------------------------------------
# 2. Deterministic Sorting (due_date ASC, id ASC)
# ---------------------------------------------------------------------------


def test_deterministic_export_ordering(export_app):
    """Export orders by earliest due date first, then by loan_id ascending."""
    client = export_app.test_client()
    _login(client, "librarian@tallyo.dev", "LibrarianPass123!")

    base_time = datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)

    with export_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Item 1", category="Cat", code="CODE-1")
        i2 = Item(title="Item 2", category="Cat", code="CODE-2")
        i3 = Item(title="Item 3", category="Cat", code="CODE-3")
        i4 = Item(title="Item 4", category="Cat", code="CODE-4")
        db.session.add_all([i1, i2, i3, i4])
        db.session.flush()

        # L1: due 2026-12-05
        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=base_time + timedelta(days=5))
        # L2: due 2026-12-02 (same date as L3)
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=base_time + timedelta(days=2))
        # L3: due 2026-12-02 (same date as L2, higher id)
        l3 = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=base_time + timedelta(days=2))
        # L4: due 2026-12-01 (earliest)
        l4 = Loan(item_id=i4.id, borrower_id=mem.id, status="issued", due_date=base_time + timedelta(days=1))

        db.session.add_all([l1, l2, l3, l4])
        db.session.commit()

        expected_order = [l4.id, min(l2.id, l3.id), max(l2.id, l3.id), l1.id]

    resp = client.get("/api/loans/export")
    assert resp.status_code == 200

    reader = csv.reader(io.StringIO(resp.text.lstrip("\ufeff")))
    rows = list(reader)[1:]
    actual_order = [int(r[0]) for r in rows]
    assert actual_order == expected_order


# ---------------------------------------------------------------------------
# 3. Dynamic Overdue Boundary Precision
# ---------------------------------------------------------------------------


def test_overdue_boundary_precision(export_app):
    """Loan exactly at due_date is NOT overdue; loan 1 second past is overdue."""
    fixed_ref = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)

    with export_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        i1 = Item(title="Boundary Exact", category="Test", code="EXACT-01")
        i2 = Item(title="Past Due", category="Test", code="PAST-01")
        i3 = Item(title="Future Due", category="Test", code="FUTURE-01")
        db.session.add_all([i1, i2, i3])
        db.session.flush()

        # 1. Exactly at reference time
        l_exact = Loan(item_id=i1.id, borrower_id=mem.id, status="issued", due_date=fixed_ref)
        # 2. 1 second in the past
        l_past = Loan(item_id=i2.id, borrower_id=mem.id, status="issued", due_date=fixed_ref - timedelta(seconds=1))
        # 3. 1 second in the future
        l_future = Loan(item_id=i3.id, borrower_id=mem.id, status="issued", due_date=fixed_ref + timedelta(seconds=1))
        db.session.add_all([l_exact, l_past, l_future])
        db.session.commit()

        csv_text, filename = LoanExportService.export_issued_loans_csv(reference_time=fixed_ref)
        assert filename == "currently_issued_equipment_2026-11-29.csv"

        reader = csv.reader(io.StringIO(csv_text.lstrip("\ufeff")))
        rows = list(reader)[1:]
        status_map = {r[3]: r[7] for r in rows}

        assert status_map["EXACT-01"] == "false"  # reference_time > due_date is False when equal
        assert status_map["PAST-01"] == "true"
        assert status_map["FUTURE-01"] == "false"


# ---------------------------------------------------------------------------
# 4. Empty Export Behavior
# ---------------------------------------------------------------------------


def test_empty_export_returns_200_with_headers_only(export_app):
    """When no issued loans exist, returns HTTP 200 with valid CSV header row only."""
    client = export_app.test_client()
    _login(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.get("/api/loans/export")
    assert resp.status_code == 200
    assert resp.headers["Content-Type"] == "text/csv; charset=utf-8"
    assert "currently_issued_equipment_" in resp.headers["Content-Disposition"]

    reader = csv.reader(io.StringIO(resp.text.lstrip("\ufeff")))
    rows = list(reader)
    assert len(rows) == 1
    assert rows[0] == [
        "loan_id",
        "item_title",
        "item_category",
        "identifying_code",
        "borrower_email",
        "issued_at",
        "due_date",
        "is_overdue",
    ]


# ---------------------------------------------------------------------------
# 5. CSV Formula Injection Defense
# ---------------------------------------------------------------------------


def test_formula_injection_defense(export_app):
    """Values starting with dangerous formula prefixes (=, +, -, @, \\t, \\r, \\n) are prefixed with an apostrophe."""
    client = export_app.test_client()
    _login(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with export_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        # Dangerous user-controlled values
        it1 = Item(title="=cmd|' /C calc'!A0", category="+MathCategory", code="-CODE-01")
        it2 = Item(title="   @SUM(1,1)", category="\tTabCategory", code="\r\nBreakCode")
        it3 = Item(title="Standard Safe Title", category="Electronics", code="SAFE-01")
        db.session.add_all([it1, it2, it3])
        db.session.flush()

        l1 = Loan(item_id=it1.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        l2 = Loan(item_id=it2.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=3))
        l3 = Loan(item_id=it3.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=4))
        db.session.add_all([l1, l2, l3])
        db.session.commit()

        # Check raw database items remain unmodified
        db_it1 = db.session.get(Item, it1.id)
        assert db_it1.title == "=cmd|' /C calc'!A0"

    resp = client.get("/api/loans/export")
    assert resp.status_code == 200

    reader = csv.reader(io.StringIO(resp.text.lstrip("\ufeff")))
    rows = list(reader)[1:]
    row_map = {r[3]: r for r in rows}

    # it1 values: title starts with =, category with +, code with -
    r1 = row_map["'-CODE-01"]
    assert r1[1] == "'=cmd|' /C calc'!A0"
    assert r1[2] == "'+MathCategory"
    assert r1[3] == "'-CODE-01"

    # it2 values: title has leading spaces then @, category has \t, code has \r\n
    # Note: row_map key is identifying_code
    r2 = next(r for r in rows if "@SUM" in r[1])
    assert r2[1] == "'   @SUM(1,1)"
    assert r2[2] == "'\tTabCategory"
    assert r2[3] == "'\r\nBreakCode"

    # it3 values: safe text untouched
    r3 = row_map["SAFE-01"]
    assert r3[1] == "Standard Safe Title"
    assert r3[2] == "Electronics"
    assert r3[3] == "SAFE-01"

    # Server fields untouched
    assert r3[0].isdigit()
    assert r3[7] in ("true", "false")


# ---------------------------------------------------------------------------
# 6. Unicode Preservation & RFC 4180 Escaping
# ---------------------------------------------------------------------------


def test_unicode_and_rfc4180_escaping(export_app):
    """Quotes, commas, line breaks, and Unicode characters are preserved correctly."""
    client = export_app.test_client()
    _login(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with export_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        complex_title = 'Canon "EOS" 1500D, Special Kit (日本語 / Español / 📷)'
        complex_category = "Multi, Category & \"Quoted\""

        it = Item(title=complex_title, category=complex_category, code="UNICODE-01")
        db.session.add(it)
        db.session.flush()

        l = Loan(item_id=it.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=1))
        db.session.add(l)
        db.session.commit()

    resp = client.get("/api/loans/export")
    assert resp.status_code == 200

    reader = csv.reader(io.StringIO(resp.text.lstrip("\ufeff")))
    row = list(reader)[1]
    assert row[1] == complex_title
    assert row[2] == complex_category
    assert row[3] == "UNICODE-01"


# ---------------------------------------------------------------------------
# 7. Unpaginated Export Capacity
# ---------------------------------------------------------------------------


def test_export_exceeds_default_pagination_limit(export_app):
    """Export returns all issued loans, exceeding normal API pagination limits (20 items)."""
    client = export_app.test_client()
    _login(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with export_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        for i in range(25):
            it = Item(title=f"Bulk Item {i:02d}", category="Bulk", code=f"BULK-{i:02d}")
            db.session.add(it)
            db.session.flush()
            loan = Loan(
                item_id=it.id,
                borrower_id=mem.id,
                status="issued",
                due_date=now + timedelta(days=i + 1),
            )
            db.session.add(loan)
        db.session.commit()

    resp = client.get("/api/loans/export")
    assert resp.status_code == 200

    reader = csv.reader(io.StringIO(resp.text.lstrip("\ufeff")))
    rows = list(reader)
    # Header + 25 rows = 26
    assert len(rows) == 26


# ---------------------------------------------------------------------------
# 8. Authorization & Role Verification
# ---------------------------------------------------------------------------


def test_unauthenticated_request_rejected(export_app):
    """Unauthenticated export request returns 401."""
    client = export_app.test_client()
    resp = client.get("/api/loans/export")
    assert resp.status_code == 401


def test_member_forbidden_from_export(export_app):
    """Member role is rejected with 403 Forbidden even if they have active loans."""
    client = export_app.test_client()
    _login(client, "member1@tallyo.dev", "MemberPass123!")

    resp = client.get("/api/loans/export")
    assert resp.status_code == 403
    assert resp.get_json()["error"] == "Forbidden"


def test_all_librarians_can_export_regardless_of_custodianship(export_app):
    """Librarians can export all issued equipment regardless of custodian assignments."""
    client = export_app.test_client()
    _login(client, "librarian2@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with export_app.app_context():
        lib1 = User.query.filter_by(email="librarian@tallyo.dev").first()
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        # Item assigned to librarian1
        it = Item(title="Assigned to Lib1", category="Shared", code="LIB1-CUST")
        it.custodians.append(lib1)
        db.session.add(it)
        db.session.flush()

        loan = Loan(item_id=it.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=2))
        db.session.add(loan)
        db.session.commit()

    # librarian2 (who is not custodian) exports
    resp = client.get("/api/loans/export")
    assert resp.status_code == 200
    reader = csv.reader(io.StringIO(resp.text.lstrip("\ufeff")))
    rows = list(reader)[1:]
    assert any(r[3] == "LIB1-CUST" for r in rows)


# ---------------------------------------------------------------------------
# 9. Query Efficiency (Eager Loading / Single SQL Query)
# ---------------------------------------------------------------------------


def test_query_efficiency_single_select(export_app):
    """Querying loans with joinedload retrieves loan, item, and borrower in a single SQL query."""
    now = datetime.now(UTC)

    with export_app.app_context():
        mem = User.query.filter_by(email="member1@tallyo.dev").first()

        for i in range(5):
            it = Item(title=f"Query Item {i}", category="Query", code=f"QRY-{i}")
            db.session.add(it)
            db.session.flush()
            loan = Loan(item_id=it.id, borrower_id=mem.id, status="issued", due_date=now + timedelta(days=i + 1))
            db.session.add(loan)
        db.session.commit()

        # Count queries emitted by get_issued_loans()
        queries = []

        def query_listener(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        event.listen(db.engine, "before_cursor_execute", query_listener)
        try:
            loans = LoanExportService.get_issued_loans()
            assert len(loans) == 5
            # Access relationship properties to verify they were loaded in the initial query
            for l in loans:
                _ = l.item.title
                _ = l.borrower.email
        finally:
            event.remove(db.engine, "before_cursor_execute", query_listener)

        # There should be exactly 1 query executed
        assert len(queries) == 1
        assert "JOIN items" in queries[0] or "LEFT OUTER JOIN items" in queries[0]
        assert "JOIN users" in queries[0] or "LEFT OUTER JOIN users" in queries[0]
