"""Demonstration dataset seeding utility for Tallyo.

Provides a reproducible, realistic demonstration dataset covering:
- Multiple equipment categories (Audio/Visual, Computing, Lab Equipment, Optics, Photography, Audio).
- Both available and currently loaned equipment.
- Dedicated Librarian staff accounts and Member borrower accounts.
- Multiple custodian assignments.
- Loans across all lifecycle states: requested, issued (on-time), issued (overdue), returned, and lost.
- Archived equipment and corresponding immutable audit event timelines.
"""

from datetime import UTC, datetime, timedelta

from app import db
from app.models.custodian import item_custodians
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.utils.security import hash_password


def seed_demonstration_data() -> dict:
    """Seed demonstration data idempotently without modifying existing records."""
    now = datetime.now(UTC)

    # 1. Check if demo accounts already exist
    demo_librarian = User.query.filter_by(email="librarian_demo@tallyo.local").first()
    if demo_librarian:
        return {
            "status": "already_seeded",
            "message": "Demonstration data is already present in the database.",
        }

    # 2. Provision Demo Users
    librarian1 = User(
        email="librarian_demo@tallyo.local",
        password_hash=hash_password("DemoLibrarian123!"),
        role="librarian",
    )
    librarian2 = User(
        email="staff_curator@tallyo.local",
        password_hash=hash_password("DemoLibrarian123!"),
        role="librarian",
    )
    member1 = User(
        email="borrower_alice@tallyo.local",
        password_hash=hash_password("DemoMember123!"),
        role="member",
    )
    member2 = User(
        email="borrower_bob@tallyo.local",
        password_hash=hash_password("DemoMember123!"),
        role="member",
    )

    db.session.add_all([librarian1, librarian2, member1, member2])
    db.session.flush()

    # 3. Create Demonstration Equipment Items
    item_cam = Item(
        title="Sony FX6 Cinema Camera",
        category="Audio/Visual",
        code="CAM-DEMO-01",
        is_archived=False,
    )
    item_mic = Item(
        title="Sennheiser MKH 416 Shotgun Microphone",
        category="Audio/Visual",
        code="MIC-DEMO-02",
        is_archived=False,
    )
    item_lpt = Item(
        title='MacBook Pro M3 Max 16"',
        category="Computing",
        code="LPT-DEMO-03",
        is_archived=False,
    )
    item_osc = Item(
        title="Tektronix 4-Channel Digital Oscilloscope",
        category="Lab Equipment",
        code="OSC-DEMO-04",
        is_archived=False,
    )
    item_lns = Item(
        title="Canon RF 50mm f/1.2L USM Lens",
        category="Optics",
        code="LNS-DEMO-05",
        is_archived=False,
    )
    item_drn = Item(
        title="DJI Inspire 3 Cinema Drone",
        category="Photography",
        code="DRN-DEMO-06",
        is_archived=True,
        archived_at=now - timedelta(days=5),
    )
    item_rec = Item(
        title="Zoom H6 All-Black Handy Recorder",
        category="Audio",
        code="REC-DEMO-07",
        is_archived=False,
    )

    db.session.add_all([item_cam, item_mic, item_lpt, item_osc, item_lns, item_drn, item_rec])
    db.session.flush()

    # 4. Assign Custodians (Multiple Stewards)
    db.session.execute(
        item_custodians.insert().values(
            [
                {"item_id": item_cam.id, "user_id": librarian1.id, "assigned_at": now},
                {"item_id": item_cam.id, "user_id": librarian2.id, "assigned_at": now},
                {"item_id": item_mic.id, "user_id": librarian1.id, "assigned_at": now},
                {"item_id": item_osc.id, "user_id": librarian2.id, "assigned_at": now},
                {"item_id": item_rec.id, "user_id": librarian1.id, "assigned_at": now},
            ]
        )
    )

    # 5. Create Loans Across All Lifecycle States

    # Loan 1: Active, On-time Issued Loan
    loan1 = Loan(
        item_id=item_cam.id,
        borrower_id=member1.id,
        status="issued",
        requested_at=now - timedelta(days=2),
        issued_at=now - timedelta(days=2),
        due_date=now + timedelta(days=7),
    )
    db.session.add(loan1)
    db.session.flush()

    ev1_req = LoanEvent(
        loan_id=loan1.id,
        actor_id=member1.id,
        event_type="requested",
        created_at=now - timedelta(days=2),
    )
    ev1_iss = LoanEvent(
        loan_id=loan1.id,
        actor_id=librarian1.id,
        event_type="issued",
        notes="Checked out for weekend film production; verified battery and charger included.",
        created_at=now - timedelta(days=2, seconds=-1),
    )
    db.session.add_all([ev1_req, ev1_iss])

    # Loan 2: Active, Overdue Issued Loan
    loan2 = Loan(
        item_id=item_mic.id,
        borrower_id=member2.id,
        status="issued",
        requested_at=now - timedelta(days=10),
        issued_at=now - timedelta(days=9),
        due_date=now - timedelta(days=3),  # 3 days overdue
    )
    db.session.add(loan2)
    db.session.flush()

    ev2_req = LoanEvent(
        loan_id=loan2.id,
        actor_id=member2.id,
        event_type="requested",
        created_at=now - timedelta(days=10),
    )
    ev2_iss = LoanEvent(
        loan_id=loan2.id,
        actor_id=librarian1.id,
        event_type="issued",
        notes="Standard 7-day loan for studio recording.",
        created_at=now - timedelta(days=9),
    )
    db.session.add_all([ev2_req, ev2_iss])

    # Loan 3: Pending Borrowing Request
    loan3 = Loan(
        item_id=item_lpt.id,
        borrower_id=member1.id,
        status="requested",
        requested_at=now - timedelta(hours=3),
    )
    db.session.add(loan3)
    db.session.flush()

    ev3_req = LoanEvent(
        loan_id=loan3.id,
        actor_id=member1.id,
        event_type="requested",
        created_at=now - timedelta(hours=3),
    )
    db.session.add(ev3_req)

    # Loan 4: Completed, Returned Loan
    loan4 = Loan(
        item_id=item_osc.id,
        borrower_id=member2.id,
        status="returned",
        requested_at=now - timedelta(days=14),
        issued_at=now - timedelta(days=13),
        due_date=now - timedelta(days=6),
        returned_at=now - timedelta(days=2),
    )
    db.session.add(loan4)
    db.session.flush()

    ev4_req = LoanEvent(
        loan_id=loan4.id,
        actor_id=member2.id,
        event_type="requested",
        created_at=now - timedelta(days=14),
    )
    ev4_iss = LoanEvent(
        loan_id=loan4.id,
        actor_id=librarian2.id,
        event_type="issued",
        notes="Issued for circuit lab coursework.",
        created_at=now - timedelta(days=13),
    )
    ev4_ret = LoanEvent(
        loan_id=loan4.id,
        actor_id=librarian2.id,
        event_type="returned",
        notes="Returned in excellent condition; all probes present and calibrated.",
        created_at=now - timedelta(days=2),
    )
    db.session.add_all([ev4_req, ev4_iss, ev4_ret])

    # Loan 5: Lost Loan (Equipment Auto-Archived)
    loan5 = Loan(
        item_id=item_drn.id,
        borrower_id=member1.id,
        status="lost",
        requested_at=now - timedelta(days=20),
        issued_at=now - timedelta(days=19),
        due_date=now - timedelta(days=12),
        lost_at=now - timedelta(days=5),
    )
    db.session.add(loan5)
    db.session.flush()

    ev5_req = LoanEvent(
        loan_id=loan5.id,
        actor_id=member1.id,
        event_type="requested",
        created_at=now - timedelta(days=20),
    )
    ev5_iss = LoanEvent(
        loan_id=loan5.id,
        actor_id=librarian1.id,
        event_type="issued",
        notes="Issued with spare propellers and dual flight batteries.",
        created_at=now - timedelta(days=19),
    )
    ev5_lost = LoanEvent(
        loan_id=loan5.id,
        actor_id=librarian1.id,
        event_type="lost",
        notes="Reported lost during field expedition; drone and gimbal unrecovered. Equipment retired to archive.",
        created_at=now - timedelta(days=5),
    )
    db.session.add_all([ev5_req, ev5_iss, ev5_lost])

    # Loan 6: Historical Returned Loan
    loan6 = Loan(
        item_id=item_rec.id,
        borrower_id=member2.id,
        status="returned",
        requested_at=now - timedelta(days=5),
        issued_at=now - timedelta(days=4),
        due_date=now + timedelta(days=3),
        returned_at=now - timedelta(days=1),
    )
    db.session.add(loan6)
    db.session.flush()

    ev6_req = LoanEvent(
        loan_id=loan6.id,
        actor_id=member2.id,
        event_type="requested",
        created_at=now - timedelta(days=5),
    )
    ev6_iss = LoanEvent(
        loan_id=loan6.id,
        actor_id=librarian1.id,
        event_type="issued",
        notes="Walk-in loan issuance with windscreen and 64GB SD card.",
        created_at=now - timedelta(days=4),
    )
    ev6_ret = LoanEvent(
        loan_id=loan6.id,
        actor_id=librarian1.id,
        event_type="returned",
        notes="Returned on time. Memory card wiped per privacy policy.",
        created_at=now - timedelta(days=1),
    )
    db.session.add_all([ev6_req, ev6_iss, ev6_ret])

    db.session.commit()

    return {
        "status": "success",
        "message": "Demonstration dataset seeded successfully.",
        "accounts": [
            {"email": "librarian_demo@tallyo.local", "role": "librarian", "password": "DemoLibrarian123!"},
            {"email": "staff_curator@tallyo.local", "role": "librarian", "password": "DemoLibrarian123!"},
            {"email": "borrower_alice@tallyo.local", "role": "member", "password": "DemoMember123!"},
            {"email": "borrower_bob@tallyo.local", "role": "member", "password": "DemoMember123!"},
        ],
    }
