import socket
from datetime import UTC, datetime

import pytest
from app import create_app, db
from app.db_check import check_db_connection
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


def postgres_is_live(host="127.0.0.1", port=5432):
    """Fast check whether PostgreSQL port is open and responsive."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            app = create_app("testing")
            with app.app_context():
                success, _ = check_db_connection()
                return success
    except OSError:
        return False


requires_postgres = pytest.mark.skipif(
    not postgres_is_live(),
    reason="Live PostgreSQL testing database not currently accessible on TEST_DATABASE_URL",
)


@pytest.fixture
def audit_app():
    """Application configured for isolated audit event testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-audit-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.register_member({"email": "member1@tallyo.dev", "password": "Password123!"})
        AuthService.register_member({"email": "member2@tallyo.dev", "password": "Password123!"})

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(audit_app):
    return audit_app.test_client()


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


def create_test_item(code, title="Test Equipment", category="General", is_archived=False):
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
# LoanEvent Model Serialization Tests
# ---------------------------------------------------------------------------


def test_loan_event_to_dict_serialization(audit_app):
    """LoanEvent.to_dict() produces standard dictionary with ISO UTC timestamps and actor info."""
    with audit_app.app_context():
        item = create_test_item("EVENT-SERIAL-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        now = datetime.now(UTC)

        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested", requested_at=now)
        db.session.add(loan)
        db.session.commit()

        event = LoanEvent(
            loan_id=loan.id,
            actor_id=m1.id,
            event_type="requested",
            notes="Initial member request",
            created_at=now,
        )
        db.session.add(event)
        db.session.commit()

        d = event.to_dict()
        assert d["id"] == event.id
        assert d["loan_id"] == loan.id
        assert d["event_type"] == "requested"
        assert d["actor_id"] == m1.id
        assert d["actor"]["email"] == "member1@tallyo.dev"
        assert d["actor"]["role"] == "member"
        assert d["notes"] == "Initial member request"
        assert d["created_at"] is not None
        assert "T" in d["created_at"]


# ---------------------------------------------------------------------------
# Audit Event Coverage Across Complete Lifecycle
# ---------------------------------------------------------------------------


def test_audit_event_coverage_and_actor_distinction_return_flow(client, audit_app):
    """Complete lifecycle (Request -> Issue -> Return) records exactly 3 events with distinct actors."""
    with audit_app.app_context():
        item = create_test_item("AUDIT-RET-01", "Projector", "AV")
        item_id = item.id
        m1_id = User.query.filter_by(email="member1@tallyo.dev").first().id
        lib_id = User.query.filter_by(email="librarian@tallyo.dev").first().id

    # 1. Member requests loan
    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    assert res_req.status_code == 201
    loan_id = res_req.get_json()["loan"]["id"]

    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 1
        assert events[0].event_type == "requested"
        assert events[0].actor_id == m1_id  # Actor is the Member
        assert events[0].notes is None

    # 2. Librarian issues loan with notes
    lib_csrf = login_user(client, "librarian@tallyo.dev")
    res_iss = client.post(
        f"/api/loans/{loan_id}/issue",
        json={
            "due_date": "2030-12-31T18:00:00Z",
            "notes": "Bulb checked and power cable included.",
        },
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_iss.status_code == 200

    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 2
        # Borrower remains member1, but actor for 'issued' is librarian
        loan = db.session.get(Loan, loan_id)
        assert loan.borrower_id == m1_id
        assert events[1].event_type == "issued"
        assert events[1].actor_id == lib_id  # Actor is the Librarian
        assert events[1].notes == "Bulb checked and power cable included."

    # 3. Librarian returns loan with notes
    res_ret = client.post(
        f"/api/loans/{loan_id}/return",
        json={"notes": "Returned with all cables in good condition."},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_ret.status_code == 200

    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 3
        assert [e.event_type for e in events] == ["requested", "issued", "returned"]
        assert events[2].actor_id == lib_id
        assert events[2].notes == "Returned with all cables in good condition."
        # Verify strict deterministic ID ordering
        assert events[0].id < events[1].id < events[2].id


def test_audit_event_coverage_lost_flow(client, audit_app):
    """Complete lifecycle (Request -> Issue -> Lost) records exactly 3 events with auto-archival."""
    with audit_app.app_context():
        item = create_test_item("AUDIT-LOST-01", "Microphone", "Audio")
        item_id = item.id
        lib_id = User.query.filter_by(email="librarian@tallyo.dev").first().id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan_id = res_req.get_json()["loan"]["id"]

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T18:00:00Z"},
        headers={"X-CSRFToken": lib_csrf},
    )

    res_lost = client.post(
        f"/api/loans/{loan_id}/lost",
        json={"notes": "Reported stolen from auditorium."},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_lost.status_code == 200

    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 3
        assert [e.event_type for e in events] == ["requested", "issued", "lost"]
        assert events[2].actor_id == lib_id
        assert events[2].notes == "Reported stolen from auditorium."
        assert events[0].id < events[1].id < events[2].id


def test_direct_loan_creation_records_both_events_deterministic_order(client, audit_app):
    """Direct loan creation records both requested and issued events; notes attached only to issued."""
    with audit_app.app_context():
        item = create_test_item("AUDIT-DIR-01", "Lab Kit", "Science")
        item_id = item.id
        m1_id = User.query.filter_by(email="member1@tallyo.dev").first().id
        lib_id = User.query.filter_by(email="librarian@tallyo.dev").first().id

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    payload = {
        "item_id": item_id,
        "borrower_id": m1_id,
        "due_date": "2030-11-20T17:00:00Z",
        "notes": "Direct walk-in request processed at counter.",
    }
    res = client.post(
        "/api/loans/direct",
        json=payload,
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res.status_code == 201
    loan_id = res.get_json()["loan"]["id"]

    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 2

        # First event is requested: actor is librarian, notes is None
        assert events[0].event_type == "requested"
        assert events[0].actor_id == lib_id
        assert events[0].notes is None

        # Second event is issued: actor is librarian, notes matches payload
        assert events[1].event_type == "issued"
        assert events[1].actor_id == lib_id
        assert events[1].notes == "Direct walk-in request processed at counter."

        # Chronological autoincrement ID guarantee
        assert events[0].id < events[1].id


# ---------------------------------------------------------------------------
# Actor Identity & Timestamp Enforcement
# ---------------------------------------------------------------------------


def test_actor_identity_derived_from_session_never_client_supplied(client, audit_app):
    """Client cannot supply fake actor_id or created_at in loan requests or transitions."""
    with audit_app.app_context():
        item = create_test_item("ACTOR-FORGE-01")
        item_id = item.id
        m1_id = User.query.filter_by(email="member1@tallyo.dev").first().id
        m2_id = User.query.filter_by(email="member2@tallyo.dev").first().id
        lib_id = User.query.filter_by(email="librarian@tallyo.dev").first().id

    # Member 1 attempts to pass actor_id of Member 2 and ancient timestamp
    m1_csrf = login_user(client, "member1@tallyo.dev")
    res1 = client.post(
        "/api/loans",
        json={
            "item_id": item_id,
            "actor_id": m2_id,
            "created_at": "2010-01-01T00:00:00Z",
        },
        headers={"X-CSRFToken": m1_csrf},
    )
    assert res1.status_code == 201
    loan_id = res1.get_json()["loan"]["id"]

    with audit_app.app_context():
        event = LoanEvent.query.filter_by(loan_id=loan_id).first()
        assert event.actor_id == m1_id  # Forced to authenticated session actor
        assert event.created_at.year >= 2026

    # Librarian attempts to pass actor_id of Member 1 in issue
    lib_csrf = login_user(client, "librarian@tallyo.dev")
    res2 = client.post(
        f"/api/loans/{loan_id}/issue",
        json={
            "due_date": "2030-12-31T18:00:00Z",
            "actor_id": m1_id,
            "created_at": "2010-01-01T00:00:00Z",
        },
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res2.status_code == 200

    with audit_app.app_context():
        iss_event = LoanEvent.query.filter_by(loan_id=loan_id, event_type="issued").first()
        assert iss_event.actor_id == lib_id
        assert iss_event.created_at.year >= 2026


# ---------------------------------------------------------------------------
# Librarian Notes Validation and Standardization
# ---------------------------------------------------------------------------


def test_librarian_notes_whitespace_normalization_and_empty_handling(client, audit_app):
    """Empty or whitespace-only notes normalize to None; leading/trailing whitespace is stripped."""
    with audit_app.app_context():
        item1 = create_test_item("NOTES-NORM-01")
        item2 = create_test_item("NOTES-NORM-02")
        item3 = create_test_item("NOTES-NORM-03")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()

        now = datetime.now(UTC)
        l1 = Loan(item_id=item1.id, borrower_id=m1.id, status="requested", requested_at=now)
        l2 = Loan(item_id=item2.id, borrower_id=m1.id, status="requested", requested_at=now)
        l3 = Loan(item_id=item3.id, borrower_id=m1.id, status="requested", requested_at=now)
        db.session.add_all([l1, l2, l3])
        db.session.commit()
        l1_id, l2_id, l3_id = l1.id, l2.id, l3.id

    lib_csrf = login_user(client, "librarian@tallyo.dev")

    # Case 1: Whitespace-only string -> normalizes to None
    client.post(
        f"/api/loans/{l1_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z", "notes": "    \t   \n   "},
        headers={"X-CSRFToken": lib_csrf},
    )
    # Case 2: Omitted notes -> normalizes to None
    client.post(
        f"/api/loans/{l2_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": lib_csrf},
    )
    # Case 3: Leading and trailing whitespace -> trimmed
    client.post(
        f"/api/loans/{l3_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z", "notes": "  Clean condition verified.  "},
        headers={"X-CSRFToken": lib_csrf},
    )

    with audit_app.app_context():
        e1 = LoanEvent.query.filter_by(loan_id=l1_id, event_type="issued").first()
        e2 = LoanEvent.query.filter_by(loan_id=l2_id, event_type="issued").first()
        e3 = LoanEvent.query.filter_by(loan_id=l3_id, event_type="issued").first()

        assert e1.notes is None
        assert e2.notes is None
        assert e3.notes == "Clean condition verified."


def test_librarian_notes_multiline_support(client, audit_app):
    """Valid multiline notes are preserved without stripping interior newlines."""
    with audit_app.app_context():
        item = create_test_item("NOTES-MULTI-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    multiline_text = "Inspection checklist:\n1. Lens caps present\n2. Battery charged\n3. Memory card formatted"

    res = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z", "notes": multiline_text},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res.status_code == 200

    with audit_app.app_context():
        event = LoanEvent.query.filter_by(loan_id=loan_id, event_type="issued").first()
        assert event.notes == multiline_text


def test_librarian_notes_validation_rejections(client, audit_app):
    """Non-string notes or notes exceeding 1000 characters are rejected with HTTP 400."""
    with audit_app.app_context():
        item = create_test_item("NOTES-ERR-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    lib_csrf = login_user(client, "librarian@tallyo.dev")

    # Exceeding 1000 characters
    res_len = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z", "notes": "X" * 1001},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_len.status_code == 400
    assert "1000 characters" in res_len.get_json()["message"]

    # Non-string notes (integer, boolean, object)
    for bad_note in [12345, True, {"text": "invalid"}]:
        res_type = client.post(
            f"/api/loans/{loan_id}/issue",
            json={"due_date": "2030-12-31T00:00:00Z", "notes": bad_note},
            headers={"X-CSRFToken": lib_csrf},
        )
        assert res_type.status_code == 400
        assert "Notes must be a string" in res_type.get_json()["message"]


def test_member_loan_request_cannot_create_notes(client, audit_app):
    """Member loan requests do not allow members to record librarian notes."""
    with audit_app.app_context():
        item = create_test_item("MEM-NO-NOTES-01")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res = client.post(
        "/api/loans",
        json={"item_id": item_id, "notes": "Member attempting to supply notes"},
        headers={"X-CSRFToken": m1_csrf},
    )
    assert res.status_code == 201
    loan_id = res.get_json()["loan"]["id"]

    with audit_app.app_context():
        event = LoanEvent.query.filter_by(loan_id=loan_id).first()
        assert event.notes is None


# ---------------------------------------------------------------------------
# Failed Operations and Error Invariants
# ---------------------------------------------------------------------------


def test_failed_operations_do_not_produce_audit_events(client, audit_app):
    """Failed lifecycle attempts (e.g. invalid status or conflicts) produce zero audit events."""
    with audit_app.app_context():
        item = create_test_item("FAIL-AUDIT-01")
        m1 = User.query.filter_by(email="member1@tallyo.dev").first()
        loan = Loan(item_id=item.id, borrower_id=m1.id, status="requested")
        db.session.add(loan)
        db.session.commit()
        loan_id = loan.id

    lib_csrf = login_user(client, "librarian@tallyo.dev")

    # 1. Failed issue attempt (past due date)
    res1 = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2020-01-01T00:00:00Z", "notes": "Should fail"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res1.status_code == 400

    # 2. Failed return attempt on requested loan
    res2 = client.post(
        f"/api/loans/{loan_id}/return",
        json={"notes": "Should fail"},
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res2.status_code == 400

    # Verify no audit events were created
    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).all()
        assert len(events) == 0


def test_catalogue_restoration_preserves_historical_audit_events(client, audit_app):
    """Archiving and restoring an equipment item leaves historical loan events untouched."""
    with audit_app.app_context():
        item = create_test_item("HIST-RESTORE-01")
        item_id = item.id

    m1_csrf = login_user(client, "member1@tallyo.dev")
    res_req = client.post(
        "/api/loans",
        json={"item_id": item_id},
        headers={"X-CSRFToken": m1_csrf},
    )
    loan_id = res_req.get_json()["loan"]["id"]

    lib_csrf = login_user(client, "librarian@tallyo.dev")
    client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "2030-12-31T00:00:00Z"},
        headers={"X-CSRFToken": lib_csrf},
    )
    client.post(
        f"/api/loans/{loan_id}/lost",
        json={"notes": "Lost in field"},
        headers={"X-CSRFToken": lib_csrf},
    )

    # Item is restored via catalogue API
    res_rest = client.post(
        f"/api/items/{item_id}/restore",
        headers={"X-CSRFToken": lib_csrf},
    )
    assert res_rest.status_code == 200

    # Verify historical events remain completely intact
    with audit_app.app_context():
        events = LoanEvent.query.filter_by(loan_id=loan_id).order_by(LoanEvent.id.asc()).all()
        assert len(events) == 3
        assert [e.event_type for e in events] == ["requested", "issued", "lost"]
        assert events[2].notes == "Lost in field"


# ---------------------------------------------------------------------------
# Declarative Immutability & Referential Integrity Unit Tests (Offline)
# ---------------------------------------------------------------------------


def test_schema_loan_events_referential_integrity_and_immutability(audit_app):
    """Verify declarative foreign key constraints, indexes, and absence of mutation endpoints."""
    # 1. Check foreign key ondelete='RESTRICT' on loan_events
    le_table = LoanEvent.__table__
    fk_actor = next(fk for fk in le_table.foreign_keys if fk.parent.name == "actor_id")
    fk_loan = next(fk for fk in le_table.foreign_keys if fk.parent.name == "loan_id")
    assert fk_actor.ondelete == "RESTRICT"
    assert fk_loan.ondelete == "RESTRICT"

    # 2. Check foreign key ondelete='RESTRICT' on loans
    loan_table = Loan.__table__
    fk_item = next(fk for fk in loan_table.foreign_keys if fk.parent.name == "item_id")
    fk_borrower = next(fk for fk in loan_table.foreign_keys if fk.parent.name == "borrower_id")
    assert fk_item.ondelete == "RESTRICT"
    assert fk_borrower.ondelete == "RESTRICT"

    # 3. Check composite timeline index
    timeline_idx = next(idx for idx in le_table.indexes if idx.name == "ix_loan_events_timeline")
    assert [c.name for c in timeline_idx.columns] == ["loan_id", "created_at"]

    # 4. Check that no application API route allows PUT, PATCH, or DELETE on loan events
    mutation_methods = {"PUT", "PATCH", "DELETE"}
    for rule in audit_app.url_map.iter_rules():
        rule_str = str(rule.rule)
        if "timeline" in rule_str or "loan_event" in rule_str or "events" in rule_str:
            overlapping = mutation_methods.intersection(rule.methods)
            assert not overlapping, f"Prohibited mutation method {overlapping} on audit route {rule_str}"


# ---------------------------------------------------------------------------
# Dedicated Live PostgreSQL Audit Immutability Test
# ---------------------------------------------------------------------------


@requires_postgres
def test_live_audit_immutability_trigger_rejects_modification():
    """PostgreSQL trigger trg_loan_events_immutable prohibits UPDATE (all columns) and DELETE on loan_events."""
    app = create_app("testing")
    with app.app_context():
        mem1 = User.query.filter_by(role="member").first()
        mem2 = User(email="other_mem_trg@tallyo.dev", password_hash="h", role="member")
        item1 = Item(title="Trigger Test 1", category="Test", code="TRG-IMMUT-01")
        item2 = Item(title="Trigger Test 2", category="Test", code="TRG-IMMUT-02")
        db.session.add_all([mem2, item1, item2])
        db.session.commit()

        loan1 = Loan(item_id=item1.id, borrower_id=mem1.id, status="requested")
        loan2 = Loan(item_id=item2.id, borrower_id=mem2.id, status="requested")
        db.session.add_all([loan1, loan2])
        db.session.commit()

        original_time = datetime.now(UTC)
        event = LoanEvent(
            loan_id=loan1.id,
            actor_id=mem1.id,
            event_type="requested",
            notes="Original tamper-proof note",
            created_at=original_time,
        )
        db.session.add(event)
        db.session.commit()
        event_id = event.id
        loan2_id = loan2.id
        mem2_id = mem2.id

    with app.app_context():
        # 1. Attempt UPDATE notes -> trigger must raise exception
        with pytest.raises(DBAPIError) as exc_notes:
            db.session.execute(
                text("UPDATE loan_events SET notes = 'tampered note' WHERE id = :id"),
                {"id": event_id},
            )
            db.session.commit()
        assert "loan_events table is immutable" in str(exc_notes.value)
        db.session.rollback()

        # Verify original record preserved
        e = db.session.get(LoanEvent, event_id)
        assert e.notes == "Original tamper-proof note"

        # 2. Attempt UPDATE actor_id -> trigger must raise exception
        with pytest.raises(DBAPIError) as exc_actor:
            db.session.execute(
                text("UPDATE loan_events SET actor_id = :new_actor WHERE id = :id"),
                {"new_actor": mem2_id, "id": event_id},
            )
            db.session.commit()
        assert "loan_events table is immutable" in str(exc_actor.value)
        db.session.rollback()

        e = db.session.get(LoanEvent, event_id)
        assert e.actor_id == mem1.id

        # 3. Attempt UPDATE event_type -> trigger must raise exception
        with pytest.raises(DBAPIError) as exc_type:
            db.session.execute(
                text("UPDATE loan_events SET event_type = 'issued' WHERE id = :id"),
                {"id": event_id},
            )
            db.session.commit()
        assert "loan_events table is immutable" in str(exc_type.value)
        db.session.rollback()

        e = db.session.get(LoanEvent, event_id)
        assert e.event_type == "requested"

        # 4. Attempt UPDATE created_at -> trigger must raise exception
        with pytest.raises(DBAPIError) as exc_time:
            db.session.execute(
                text("UPDATE loan_events SET created_at = '2000-01-01 00:00:00+00' WHERE id = :id"),
                {"id": event_id},
            )
            db.session.commit()
        assert "loan_events table is immutable" in str(exc_time.value)
        db.session.rollback()

        e = db.session.get(LoanEvent, event_id)
        assert e.created_at == original_time

        # 5. Attempt UPDATE loan_id (reassign to different loan) -> trigger must raise exception
        with pytest.raises(DBAPIError) as exc_reassign:
            db.session.execute(
                text("UPDATE loan_events SET loan_id = :new_loan WHERE id = :id"),
                {"new_loan": loan2_id, "id": event_id},
            )
            db.session.commit()
        assert "loan_events table is immutable" in str(exc_reassign.value)
        db.session.rollback()

        e = db.session.get(LoanEvent, event_id)
        assert e.loan_id == loan1.id

        # 6. Attempt DELETE -> trigger must raise exception
        with pytest.raises(DBAPIError) as exc_delete:
            db.session.execute(
                text("DELETE FROM loan_events WHERE id = :id"),
                {"id": event_id},
            )
            db.session.commit()
        assert "loan_events table is immutable" in str(exc_delete.value)
        db.session.rollback()

        # Event still exists
        assert db.session.get(LoanEvent, event_id) is not None


@requires_postgres
def test_live_audit_referential_integrity_restricts_deletion():
    """Foreign key RESTRICT constraints protect loans, users, and items referenced by audit events."""
    app = create_app("testing")
    with app.app_context():
        mem = User.query.filter_by(role="member").first()
        item = Item(title="Ref Int Test", category="Test", code="REF-INT-01")
        db.session.add(item)
        db.session.commit()

        loan = Loan(item_id=item.id, borrower_id=mem.id, status="requested")
        db.session.add(loan)
        db.session.commit()

        event = LoanEvent(
            loan_id=loan.id,
            actor_id=mem.id,
            event_type="requested",
            notes="Ref integrity test event",
        )
        db.session.add(event)
        db.session.commit()

        item_id = item.id
        loan_id = loan.id
        user_id = mem.id

    with app.app_context():
        # 1. Attempting to delete loan must be rejected because loan_events references it with RESTRICT
        with pytest.raises(DBAPIError) as exc_loan:
            db.session.execute(text("DELETE FROM loans WHERE id = :id"), {"id": loan_id})
            db.session.commit()
        assert "violates foreign key constraint" in str(exc_loan.value)
        db.session.rollback()

        # 2. Attempting to delete user must be rejected because loan_events and loans reference it with RESTRICT
        with pytest.raises(DBAPIError) as exc_user:
            db.session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
            db.session.commit()
        assert "violates foreign key constraint" in str(exc_user.value)
        db.session.rollback()

        # 3. Attempting to delete item must be rejected because loans references it with RESTRICT
        with pytest.raises(DBAPIError) as exc_item:
            db.session.execute(text("DELETE FROM items WHERE id = :id"), {"id": item_id})
            db.session.commit()
        assert "violates foreign key constraint" in str(exc_item.value)
        db.session.rollback()

        # 4. Attempting to insert loan_event with nonexistent loan_id fails with foreign key violation
        with pytest.raises(DBAPIError) as exc_fk_loan:
            db.session.execute(
                text("INSERT INTO loan_events (loan_id, actor_id, event_type, created_at) VALUES (999999, :uid, 'requested', NOW())"),
                {"uid": user_id},
            )
            db.session.commit()
        assert "violates foreign key constraint" in str(exc_fk_loan.value)
        db.session.rollback()

        # 5. Attempting to insert loan_event with nonexistent actor_id fails with foreign key violation
        with pytest.raises(DBAPIError) as exc_fk_actor:
            db.session.execute(
                text("INSERT INTO loan_events (loan_id, actor_id, event_type, created_at) VALUES (:lid, 999999, 'requested', NOW())"),
                {"lid": loan_id},
            )
            db.session.commit()
        assert "violates foreign key constraint" in str(exc_fk_actor.value)
        db.session.rollback()
