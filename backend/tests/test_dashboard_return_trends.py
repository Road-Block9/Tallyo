from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.dashboard_service import DashboardService


@pytest.fixture
def dashboard_app():
    """Application configured with in-memory SQLite and CSRF for dashboard testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-trends-key",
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


def test_empty_database_returns_eight_zeros(dashboard_app):
    """Empty database returns exactly eight weekly records, all zero-valued, in chronological order."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    resp = client.get("/api/dashboard/return-trends")
    assert resp.status_code == 200
    res = resp.get_json()

    assert "weekly_returns" in res
    weeks = res["weekly_returns"]
    assert len(weeks) == 8

    # Verify chronological ordering and valid date strings
    for i in range(len(weeks)):
        w = weeks[i]
        assert w["return_count"] == 0
        dt_start = datetime.strptime(w["week_start"], "%Y-%m-%d").replace(tzinfo=UTC)
        dt_end = datetime.strptime(w["week_end"], "%Y-%m-%d").replace(tzinfo=UTC)
        # Monday is weekday 0, Sunday is weekday 6
        assert dt_start.weekday() == 0
        assert dt_end.weekday() == 6
        assert (dt_end - dt_start).days == 6

        if i > 0:
            prev_start = datetime.strptime(weeks[i - 1]["week_start"], "%Y-%m-%d").replace(tzinfo=UTC)
            assert (dt_start - prev_start).days == 7


def test_unauthenticated_and_member_forbidden_trends(dashboard_app):
    """Weekly return trends are strictly restricted to Librarians."""
    client = dashboard_app.test_client()

    # Unauthenticated -> 401
    r1 = client.get("/api/dashboard/return-trends")
    assert r1.status_code == 401
    assert r1.get_json()["error"] == "Unauthorized"

    # Member -> 403
    _login_and_get_csrf(client, "member@tallyo.dev", "MemberPass123!")
    r2 = client.get("/api/dashboard/return-trends")
    assert r2.status_code == 403
    assert r2.get_json()["error"] == "Forbidden"


def test_weekly_return_counts_and_bucket_placement(dashboard_app):
    """Weekly returns are correctly placed into their exact chronological calendar week buckets."""
    # Fixed reference time: Wednesday 2026-11-25 15:00:00 UTC
    ref_time = datetime(2026, 11, 25, 15, 0, 0, tzinfo=UTC)

    # 8 weeks:
    # Week 0: 2026-10-05 to 2026-10-11
    # Week 1: 2026-10-12 to 2026-10-18
    # Week 2: 2026-10-19 to 2026-10-25
    # Week 3: 2026-10-26 to 2026-11-01
    # Week 4: 2026-11-02 to 2026-11-08
    # Week 5: 2026-11-09 to 2026-11-15
    # Week 6: 2026-11-16 to 2026-11-22
    # Week 7: 2026-11-23 to 2026-11-29 (current week)
    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()

        item = Item(title="Trend Item", category="Cat", code="TRD-01")
        db.session.add(item)
        db.session.flush()

        loans = [
            # 2 returns in Week 0 (one on Monday morning, one on Sunday afternoon)
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 10, 5, 1, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 10, 11, 23, 0, 0, tzinfo=UTC)),
            # 3 returns in Week 2
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 10, 20, 10, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 10, 21, 10, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 10, 22, 10, 0, 0, tzinfo=UTC)),
            # 1 return in Week 6
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 18, 12, 0, 0, tzinfo=UTC)),
            # 4 returns in Week 7 (current week)
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 23, 0, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 24, 14, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 25, 9, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 25, 14, 59, 59, tzinfo=UTC)),
        ]
        db.session.add_all(loans)
        db.session.commit()

        data, err, code = DashboardService.get_return_trends(reference_time=ref_time)
        assert code == 200
        assert err is None
        weeks = data["weekly_returns"]
        assert len(weeks) == 8

        expected_counts = [2, 0, 3, 0, 0, 0, 1, 4]
        for w, exp_cnt in zip(weeks, expected_counts, strict=False):
            assert w["return_count"] == exp_cnt

        assert weeks[0]["week_start"] == "2026-10-05"
        assert weeks[0]["week_end"] == "2026-10-11"
        assert weeks[7]["week_start"] == "2026-11-23"
        assert weeks[7]["week_end"] == "2026-11-29"


def test_returns_outside_eight_week_window_excluded(dashboard_app):
    """Returns before the 8-week window or in the future are strictly excluded."""
    ref_time = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        item = Item(title="Item", category="Cat", code="OUT-01")
        db.session.add(item)
        db.session.flush()

        loans = [
            # Sunday 2026-10-04 23:59:59 (1 second before 8-week window starts) -> EXCLUDED
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 10, 4, 23, 59, 59, tzinfo=UTC)),
            # Monday 2026-11-30 00:00:00 (following Monday, future week) -> EXCLUDED
            Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 30, 0, 0, 0, tzinfo=UTC)),
            # Non-returned loans inside the window -> EXCLUDED
            Loan(item_id=item.id, borrower_id=mem.id, status="issued", due_date=datetime(2026, 11, 20, 0, 0, 0, tzinfo=UTC)),
            Loan(item_id=item.id, borrower_id=mem.id, status="lost", lost_at=datetime(2026, 11, 20, 0, 0, 0, tzinfo=UTC)),
        ]
        db.session.add_all(loans)
        db.session.commit()

        data, err, code = DashboardService.get_return_trends(reference_time=ref_time)
        assert code == 200
        assert err is None
        # All 8 buckets must be 0
        assert all(w["return_count"] == 0 for w in data["weekly_returns"])


def test_current_week_count_matches_kpi_returns_this_week(dashboard_app):
    """The current week return count in return-trends strictly matches returns_this_week in KPIs."""
    ref_time = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        item = Item(title="Item", category="Cat", code="KPI-CMP-01")
        db.session.add(item)
        db.session.flush()

        # Returns across different weeks
        db.session.add_all(
            [
                # Past week (week 6)
                Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 18, 10, 0, 0, tzinfo=UTC)),
                # Current week (week 7)
                Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 23, 10, 0, 0, tzinfo=UTC)),
                Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 24, 15, 0, 0, tzinfo=UTC)),
                Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 11, 25, 8, 0, 0, tzinfo=UTC)),
            ]
        )
        db.session.commit()

        kpi_data, _, _ = DashboardService.get_kpis(reference_time=ref_time)
        trend_data, _, _ = DashboardService.get_return_trends(reference_time=ref_time)

        # Exact match
        assert kpi_data["returns_this_week"] == 3
        current_week_trend = trend_data["weekly_returns"][-1]
        assert current_week_trend["return_count"] == 3
        assert current_week_trend["return_count"] == kpi_data["returns_this_week"]


def test_cross_year_and_month_boundaries(dashboard_app):
    """Weekly grouping accurately calculates dates across month and year transitions."""
    # Reference time: Wednesday 2027-01-06 (spans from November 2026 to January 2027)
    ref_time = datetime(2027, 1, 6, 12, 0, 0, tzinfo=UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()
        item = Item(title="Item", category="Cat", code="YR-01")
        db.session.add(item)
        db.session.flush()

        # Place returns in 2026 and 2027
        # Week 6: 2026-12-28 to 2027-01-03 (New Year boundary week)
        l1 = Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC))
        # Week 7: 2027-01-04 to 2027-01-10 (Current week in 2027)
        l2 = Loan(item_id=item.id, borrower_id=mem.id, status="returned", returned_at=datetime(2027, 1, 5, 12, 0, 0, tzinfo=UTC))
        db.session.add_all([l1, l2])
        db.session.commit()

        data, err, code = DashboardService.get_return_trends(reference_time=ref_time)
        assert code == 200
        weeks = data["weekly_returns"]
        assert len(weeks) == 8

        # Week 0: 2026-11-16 to 2026-11-22
        assert weeks[0]["week_start"] == "2026-11-16"
        assert weeks[0]["week_end"] == "2026-11-22"

        # Week 6 spans Dec 2026 to Jan 2027
        assert weeks[6]["week_start"] == "2026-12-28"
        assert weeks[6]["week_end"] == "2027-01-03"
        assert weeks[6]["return_count"] == 1

        # Week 7 is in Jan 2027
        assert weeks[7]["week_start"] == "2027-01-04"
        assert weeks[7]["week_end"] == "2027-01-10"
        assert weeks[7]["return_count"] == 1


def test_archived_items_and_bulk_returns_included_in_trends(dashboard_app):
    """Returns on subsequently archived equipment and bulk returns are counted in return trends."""
    client = dashboard_app.test_client()
    _login_and_get_csrf(client, "librarian@tallyo.dev", "LibrarianPass123!")

    now = datetime.now(UTC)

    with dashboard_app.app_context():
        mem = User.query.filter_by(email="member@tallyo.dev").first()

        # Item that was returned, then subsequently archived
        i1 = Item(title="Archived Item", category="Cat", code="ARC-TRD-01", is_archived=True, archived_at=now)
        # Active items
        i2 = Item(title="Active Item", category="Cat", code="ACT-TRD-02", is_archived=False)
        db.session.add_all([i1, i2])
        db.session.flush()

        l1 = Loan(item_id=i1.id, borrower_id=mem.id, status="returned", returned_at=now - timedelta(days=1))
        l2 = Loan(item_id=i2.id, borrower_id=mem.id, status="returned", returned_at=now)
        db.session.add_all([l1, l2])
        db.session.commit()

    resp = client.get("/api/dashboard/return-trends")
    assert resp.status_code == 200
    res = resp.get_json()

    current_week = res["weekly_returns"][-1]
    # Both returns (including on archived item) are counted
    assert current_week["return_count"] >= 2

