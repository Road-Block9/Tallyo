from datetime import UTC, datetime, timedelta

import pytest
from app import create_app, db
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.loan_service import LoanService


@pytest.fixture
def pagination_app():
    """Application configured for isolated in-memory SQLite testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-loan-pagination-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        # Seed standard users
        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.register_member(
            {"email": "member1@tallyo.dev", "password": "Password123!"}
        )
        AuthService.register_member(
            {"email": "member2@tallyo.dev", "password": "Password123!"}
        )

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(pagination_app):
    """Test client maintaining session cookies."""
    return pagination_app.test_client()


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


def seed_pagination_data(pagination_app):
    """Seed 7 loans with distinct timestamps, statuses, and due dates."""
    with pagination_app.app_context():
        mem1 = User.query.filter_by(email="member1@tallyo.dev").first()
        mem2 = User.query.filter_by(email="member2@tallyo.dev").first()

        now = datetime.now(UTC)

        items = []
        for i in range(1, 8):
            item = Item(code=f"ITEM-{i:02d}", title=f"Equipment {i:02d}", category="Test")
            items.append(item)
        db.session.add_all(items)
        db.session.commit()

        # Create 7 loans:
        # Loan 1: mem1, requested, req: now - 7d, due: None
        l1 = Loan(
            item_id=items[0].id,
            borrower_id=mem1.id,
            status="requested",
            requested_at=now - timedelta(days=7),
            due_date=None,
        )
        # Loan 2: mem1, requested, req: now - 6d, due: None
        l2 = Loan(
            item_id=items[1].id,
            borrower_id=mem1.id,
            status="requested",
            requested_at=now - timedelta(days=6),
            due_date=None,
        )
        # Loan 3: mem1, issued, req: now - 5d, due: now + 3d (future)
        l3 = Loan(
            item_id=items[2].id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=5),
            issued_at=now - timedelta(days=4),
            due_date=now + timedelta(days=3),
        )
        # Loan 4: mem1, issued, req: now - 4d, due: now - 2d (overdue)
        l4 = Loan(
            item_id=items[3].id,
            borrower_id=mem1.id,
            status="issued",
            requested_at=now - timedelta(days=4),
            issued_at=now - timedelta(days=3),
            due_date=now - timedelta(days=2),
        )
        # Loan 5: mem2, issued, req: now - 3d, due: now + 10d
        l5 = Loan(
            item_id=items[4].id,
            borrower_id=mem2.id,
            status="issued",
            requested_at=now - timedelta(days=3),
            issued_at=now - timedelta(days=2),
            due_date=now + timedelta(days=10),
        )
        # Loan 6: mem2, returned, req: now - 2d, due: now - 1d, ret: now
        l6 = Loan(
            item_id=items[5].id,
            borrower_id=mem2.id,
            status="returned",
            requested_at=now - timedelta(days=2),
            issued_at=now - timedelta(days=2),
            due_date=now - timedelta(days=1),
            returned_at=now,
        )
        # Loan 7: mem2, lost, req: now - 1d, due: now - 1d, lost: now
        l7 = Loan(
            item_id=items[6].id,
            borrower_id=mem2.id,
            status="lost",
            requested_at=now - timedelta(days=1),
            issued_at=now - timedelta(days=1),
            due_date=now - timedelta(days=1),
            lost_at=now,
        )

        db.session.add_all([l1, l2, l3, l4, l5, l6, l7])
        db.session.commit()

        return {
            "mem1_id": mem1.id,
            "mem2_id": mem2.id,
            "loan_ids": [l1.id, l2.id, l3.id, l4.id, l5.id, l6.id, l7.id],
            "l1_id": l1.id,
            "l2_id": l2.id,
            "l3_id": l3.id,
            "l4_id": l4.id,
            "l5_id": l5.id,
            "l6_id": l6.id,
            "l7_id": l7.id,
        }


# ---------------------------------------------------------------------------
# 1. Sorting Tests
# ---------------------------------------------------------------------------


def test_default_sorting_is_requested_at_desc(pagination_app, client):
    """Default sorting is requested_at descending with loan ID descending tie-breaker."""
    data = seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 7

    # Requested at was seeded from oldest (l1, -7d) to newest (l7, -1d)
    # So desc order should be l7, l6, l5, l4, l3, l2, l1
    expected_order = [
        data["l7_id"],
        data["l6_id"],
        data["l5_id"],
        data["l4_id"],
        data["l3_id"],
        data["l2_id"],
        data["l1_id"],
    ]
    actual_order = [l["id"] for l in loans]
    assert actual_order == expected_order


def test_sort_by_requested_at_asc(pagination_app, client):
    """Sorting by requested_at ascending lists oldest requests first."""
    data = seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?sort_by=requested_at&sort_order=asc")
    assert res.status_code == 200
    loans = res.get_json()["loans"]
    assert len(loans) == 7

    expected_order = [
        data["l1_id"],
        data["l2_id"],
        data["l3_id"],
        data["l4_id"],
        data["l5_id"],
        data["l6_id"],
        data["l7_id"],
    ]
    actual_order = [l["id"] for l in loans]
    assert actual_order == expected_order


def test_sort_by_due_date_places_nulls_last(pagination_app, client):
    """Sorting by due_date places NULL due dates last in both ASC and DESC order."""
    data = seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    # ASC: non-null due dates ascending (l4: -2d, l6 & l7: -1d, l3: +3d, l5: +10d), then l2 & l1 (nulls)
    res_asc = client.get("/api/loans?sort_by=due_date&sort_order=asc")
    assert res_asc.status_code == 200
    loans_asc = res_asc.get_json()["loans"]
    assert len(loans_asc) == 7

    # Last 2 loans must have due_date is None
    assert loans_asc[-2]["due_date"] is None
    assert loans_asc[-1]["due_date"] is None
    null_ids_asc = {loans_asc[-2]["id"], loans_asc[-1]["id"]}
    assert null_ids_asc == {data["l1_id"], data["l2_id"]}

    # Non-null loans should be ascending by due date
    non_null_due_asc = [l["due_date"] for l in loans_asc[:-2]]
    assert non_null_due_asc == sorted(non_null_due_asc)

    # DESC: non-null due dates descending (l5: +10d, l3: +3d, l6 & l7: -1d, l4: -2d), then l2 & l1 (nulls)
    res_desc = client.get("/api/loans?sort_by=due_date&sort_order=desc")
    assert res_desc.status_code == 200
    loans_desc = res_desc.get_json()["loans"]
    assert len(loans_desc) == 7

    # Last 2 loans must have due_date is None
    assert loans_desc[-2]["due_date"] is None
    assert loans_desc[-1]["due_date"] is None
    null_ids_desc = {loans_desc[-2]["id"], loans_desc[-1]["id"]}
    assert null_ids_desc == {data["l1_id"], data["l2_id"]}

    # Non-null loans should be descending by due date
    non_null_due_desc = [l["due_date"] for l in loans_desc[:-2]]
    assert non_null_due_desc == sorted(non_null_due_desc, reverse=True)


def test_sort_by_status_alphabetical(pagination_app, client):
    """Sorting by status orders stored statuses alphabetically."""
    seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    # ASC: issued -> lost -> requested -> returned
    res_asc = client.get("/api/loans?sort_by=status&sort_order=asc")
    assert res_asc.status_code == 200
    statuses_asc = [l["status"] for l in res_asc.get_json()["loans"]]
    assert statuses_asc == sorted(statuses_asc)

    # DESC: returned -> requested -> lost -> issued
    res_desc = client.get("/api/loans?sort_by=status&sort_order=desc")
    assert res_desc.status_code == 200
    statuses_desc = [l["status"] for l in res_desc.get_json()["loans"]]
    assert statuses_desc == sorted(statuses_desc, reverse=True)


def test_deterministic_secondary_tie_breaker(pagination_app, client):
    """When sorting by status, loans with identical status are deterministically ordered by id DESC."""
    data = seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    # l1 and l2 are both 'requested'
    # l3, l4, l5 are all 'issued'
    res = client.get("/api/loans?sort_by=status&sort_order=asc")
    assert res.status_code == 200
    loans = res.get_json()["loans"]

    # Filter to issued loans
    issued_ids = [l["id"] for l in loans if l["status"] == "issued"]
    assert len(issued_ids) == 3
    # Secondary order is id desc
    assert issued_ids == sorted(
        [data["l3_id"], data["l4_id"], data["l5_id"]], reverse=True
    )

    # Filter to requested loans
    requested_ids = [l["id"] for l in loans if l["status"] == "requested"]
    assert len(requested_ids) == 2
    assert requested_ids == sorted([data["l1_id"], data["l2_id"]], reverse=True)


def test_invalid_sorting_parameters_rejected_with_400(client):
    """Invalid sort_by or sort_order fields return 400 Bad Request."""
    login_user(client, "librarian@tallyo.dev")

    # Invalid sort_by
    res_field = client.get("/api/loans?sort_by=item_title")
    assert res_field.status_code == 400
    assert res_field.get_json()["error"] == "Bad Request"
    assert "Invalid sort_by field" in res_field.get_json()["message"]

    # Invalid sort_order
    res_order = client.get("/api/loans?sort_order=ascending")
    assert res_order.status_code == 400
    assert res_order.get_json()["error"] == "Bad Request"
    assert "Invalid sort_order" in res_order.get_json()["message"]


# ---------------------------------------------------------------------------
# 2. Pagination Tests
# ---------------------------------------------------------------------------


def test_default_pagination_metadata(pagination_app, client):
    """Default pagination returns page 1, page_size 20 with complete metadata."""
    seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans")
    assert res.status_code == 200
    body = res.get_json()
    assert "loans" in body
    assert "pagination" in body

    meta = body["pagination"]
    assert meta["page"] == 1
    assert meta["page_size"] == 20
    assert meta["total"] == 7
    assert meta["total_pages"] == 1
    assert meta["has_next"] is False
    assert meta["has_previous"] is False


def test_pagination_traversal_pages_first_middle_last(pagination_app, client):
    """Test full pagination traversal with small page size (3 pages for 7 items)."""
    seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    # Page 1 (size 3) -> items 0..2
    res_p1 = client.get("/api/loans?page=1&page_size=3")
    assert res_p1.status_code == 200
    body_p1 = res_p1.get_json()
    assert len(body_p1["loans"]) == 3
    meta_p1 = body_p1["pagination"]
    assert meta_p1["page"] == 1
    assert meta_p1["page_size"] == 3
    assert meta_p1["total"] == 7
    assert meta_p1["total_pages"] == 3
    assert meta_p1["has_next"] is True
    assert meta_p1["has_previous"] is False

    # Page 2 (size 3) -> items 3..5
    res_p2 = client.get("/api/loans?page=2&page_size=3")
    assert res_p2.status_code == 200
    body_p2 = res_p2.get_json()
    assert len(body_p2["loans"]) == 3
    meta_p2 = body_p2["pagination"]
    assert meta_p2["page"] == 2
    assert meta_p2["total_pages"] == 3
    assert meta_p2["has_next"] is True
    assert meta_p2["has_previous"] is True

    # Page 3 (size 3) -> items 6 (partial final page)
    res_p3 = client.get("/api/loans?page=3&page_size=3")
    assert res_p3.status_code == 200
    body_p3 = res_p3.get_json()
    assert len(body_p3["loans"]) == 1
    meta_p3 = body_p3["pagination"]
    assert meta_p3["page"] == 3
    assert meta_p3["total_pages"] == 3
    assert meta_p3["has_next"] is False
    assert meta_p3["has_previous"] is True


def test_no_duplicate_or_missing_records_across_pages(pagination_app, client):
    """Pagination maintains stable page boundaries with no duplicate or omitted records."""
    data = seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    all_retrieved_ids = []
    for page in range(1, 4):
        res = client.get(f"/api/loans?page={page}&page_size=3")
        loans = res.get_json()["loans"]
        all_retrieved_ids.extend([l["id"] for l in loans])

    assert len(all_retrieved_ids) == 7
    assert set(all_retrieved_ids) == set(data["loan_ids"])
    # Unique across pages
    assert len(set(all_retrieved_ids)) == len(all_retrieved_ids)


def test_page_beyond_available_results_returns_empty_collection(
    pagination_app, client
):
    """Pages beyond available results return an empty loans collection with accurate metadata."""
    seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans?page=10&page_size=5")
    assert res.status_code == 200
    body = res.get_json()
    assert body["loans"] == []
    meta = body["pagination"]
    assert meta["page"] == 10
    assert meta["page_size"] == 5
    assert meta["total"] == 7
    assert meta["total_pages"] == 2
    assert meta["has_next"] is False
    assert meta["has_previous"] is True


def test_empty_result_set_pagination_metadata(client):
    """Empty result set returns total=0, total_pages=0, has_next=False, has_previous=False."""
    login_user(client, "librarian@tallyo.dev")

    res = client.get("/api/loans")
    assert res.status_code == 200
    body = res.get_json()
    assert body["loans"] == []
    meta = body["pagination"]
    assert meta["page"] == 1
    assert meta["page_size"] == 20
    assert meta["total"] == 0
    assert meta["total_pages"] == 0
    assert meta["has_next"] is False
    assert meta["has_previous"] is False


def test_invalid_pagination_parameters_rejected_with_400(client):
    """Invalid page numbers or page sizes are rejected with 400 Bad Request."""
    login_user(client, "librarian@tallyo.dev")

    # Invalid page numbers
    for bad_page in ["0", "-1", "abc", "1.5"]:
        res = client.get(f"/api/loans?page={bad_page}")
        assert res.status_code == 400
        assert res.get_json()["error"] == "Bad Request"
        assert "Invalid page parameter" in res.get_json()["message"]

    # Invalid page sizes
    for bad_size in ["0", "-5", "101", "xyz", "2.5"]:
        res = client.get(f"/api/loans?page_size={bad_size}")
        assert res.status_code == 400
        assert res.get_json()["error"] == "Bad Request"
        assert "Invalid page_size parameter" in res.get_json()["message"]


def test_maximum_page_size_enforced(pagination_app, client):
    """Page size of exactly 100 is permitted; 101 is rejected."""
    seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    res_100 = client.get("/api/loans?page_size=100")
    assert res_100.status_code == 200
    assert res_100.get_json()["pagination"]["page_size"] == 100

    res_101 = client.get("/api/loans?page_size=101")
    assert res_101.status_code == 400
    assert "Invalid page_size parameter" in res_101.get_json()["message"]


# ---------------------------------------------------------------------------
# 3. Scoping & Authorization with Pagination
# ---------------------------------------------------------------------------


def test_member_pagination_counts_exclude_unauthorized_records(
    pagination_app, client
):
    """Member pagination metadata strictly reflects only their own records."""
    seed_pagination_data(pagination_app)
    # mem1 has 4 loans (l1, l2, l3, l4); mem2 has 3 loans (l5, l6, l7)
    login_user(client, "member1@tallyo.dev")

    res = client.get("/api/loans?page=1&page_size=2")
    assert res.status_code == 200
    body = res.get_json()
    assert len(body["loans"]) == 2
    meta = body["pagination"]
    assert meta["total"] == 4  # NOT 7!
    assert meta["total_pages"] == 2
    assert meta["has_next"] is True
    assert meta["has_previous"] is False


# ---------------------------------------------------------------------------
# 4. Combined Search, Filtering, Sorting, and Pagination
# ---------------------------------------------------------------------------


def test_combined_search_filter_sort_paginate(pagination_app, client):
    """Combining search, status filter, sort, and pagination operates consistently."""
    seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    # Filter: status=issued (l3, l4, l5)
    # Sort: due_date asc (l4: -2d, l3: +3d, l5: +10d)
    # Page: page 1, size 2 -> should return [l4, l3]
    res_p1 = client.get(
        "/api/loans?status=issued&sort_by=due_date&sort_order=asc&page=1&page_size=2"
    )
    assert res_p1.status_code == 200
    body_p1 = res_p1.get_json()
    assert len(body_p1["loans"]) == 2
    assert body_p1["pagination"]["total"] == 3
    assert body_p1["pagination"]["total_pages"] == 2
    assert body_p1["pagination"]["has_next"] is True

    # Page 2 -> should return [l5]
    res_p2 = client.get(
        "/api/loans?status=issued&sort_by=due_date&sort_order=asc&page=2&page_size=2"
    )
    assert res_p2.status_code == 200
    body_p2 = res_p2.get_json()
    assert len(body_p2["loans"]) == 1
    assert body_p2["pagination"]["has_next"] is False
    assert body_p2["pagination"]["has_previous"] is True


def test_combined_overdue_filter_with_sorting_and_pagination(
    pagination_app, client
):
    """Derived overdue status filter works seamlessly with sorting and pagination."""
    data = seed_pagination_data(pagination_app)
    login_user(client, "librarian@tallyo.dev")

    # In seed data, only l4 is issued with due_date in past (-2d)
    res = client.get(
        "/api/loans?status=overdue&sort_by=due_date&sort_order=asc&page=1&page_size=10"
    )
    assert res.status_code == 200
    body = res.get_json()
    assert len(body["loans"]) == 1
    assert body["loans"][0]["id"] == data["l4_id"]
    assert body["loans"][0]["is_overdue"] is True
    assert body["pagination"]["total"] == 1
    assert body["pagination"]["total_pages"] == 1


# ---------------------------------------------------------------------------
# 5. Direct Service Unit Tests (LoanService.get_loans)
# ---------------------------------------------------------------------------


def test_loan_service_direct_pagination_validation(pagination_app):
    """Direct invocation of LoanService.get_loans validates parameters accurately."""
    with pagination_app.app_context():
        # Invalid sort field
        res, err, code = LoanService.get_loans(
            user_id=1, user_role="librarian", sort_by="unsupported"
        )
        assert res is None
        assert code == 400
        assert "Invalid sort_by field" in err["message"]

        # Invalid sort order
        res, err, code = LoanService.get_loans(
            user_id=1, user_role="librarian", sort_order="diagonal"
        )
        assert res is None
        assert code == 400
        assert "Invalid sort_order" in err["message"]

        # Invalid page
        res, err, code = LoanService.get_loans(
            user_id=1, user_role="librarian", page=0
        )
        assert res is None
        assert code == 400
        assert "Invalid page parameter" in err["message"]

        # Invalid page_size
        res, err, code = LoanService.get_loans(
            user_id=1, user_role="librarian", page_size=150
        )
        assert res is None
        assert code == 400
        assert "Invalid page_size parameter" in err["message"]
