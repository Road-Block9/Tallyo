import logging
from datetime import UTC, datetime, timedelta

from app import db
from app.models.custodian import item_custodians
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from sqlalchemy import case, func

logger = logging.getLogger(__name__)


class DashboardService:
    @staticmethod
    def get_kpis(
        reference_time: datetime | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Calculate high-level operational KPIs dynamically from PostgreSQL.

        Metrics:
        - items_out: Count of loans with status == 'issued' (including overdue and dismissed loans).
        - overdue_items: Count of loans with status == 'issued' AND due_date < reference_time.
        - returns_this_week: Count of loans where returned_at falls within the current calendar week
          (Monday 00:00:00 UTC inclusive to next Monday 00:00:00 UTC exclusive).
        - total_items: Total count of all catalogue items, including archived items.

        Returns:
            tuple[data, error_dict, status_code]
        """
        ref = reference_time or datetime.now(UTC)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=UTC)

        # Calculate current week boundaries in UTC (Monday 00:00:00 to next Monday 00:00:00)
        # ref.weekday(): Monday is 0, Sunday is 6
        week_start = (ref - timedelta(days=ref.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        next_week_start = week_start + timedelta(days=7)

        # 1. Total catalogue items (all inventory: active and archived)
        total_items = db.session.scalar(func.count(Item.id)) or 0

        # 2. Combined loan aggregate query in a single SQL roundtrip
        # Using case() with coalesce(sum(...), 0) guarantees cross-dialect compatibility (PostgreSQL & SQLite)
        loan_kpi_row = db.session.query(
            func.coalesce(
                func.sum(case((Loan.status == "issued", 1), else_=0)),
                0,
            ).label("items_out"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Loan.status == "issued") & (Loan.due_date < ref),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("overdue_items"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Loan.returned_at >= week_start)
                            & (Loan.returned_at < next_week_start),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("returns_this_week"),
        ).one()

        items_out = int(loan_kpi_row.items_out)
        overdue_items = int(loan_kpi_row.overdue_items)
        returns_this_week = int(loan_kpi_row.returns_this_week)

        data = {
            "items_out": items_out,
            "overdue_items": overdue_items,
            "returns_this_week": returns_this_week,
            "total_items": total_items,
        }
        return data, None, 200

    @staticmethod
    def get_breakdowns() -> tuple[dict | None, dict | None, int]:
        """Calculate loan status breakdown and custodian workload analytics dynamically from PostgreSQL.

        Returns:
            tuple[data, error_dict, status_code]
        """
        # 1. Loan status breakdown: count loans by lifecycle status in consistent order
        status_counts_query = (
            db.session.query(Loan.status, func.count(Loan.id))
            .group_by(Loan.status)
            .all()
        )
        counts_map = dict(status_counts_query)

        ordered_statuses = ["requested", "issued", "returned", "lost"]
        loan_status_breakdown = [
            {"status": st, "count": int(counts_map.get(st, 0))}
            for st in ordered_statuses
        ]

        # 2. Custodian breakdown: equipment distribution per eligible Librarian
        # Pre-aggregate issued items in a subquery to avoid row multiplication from historical loans
        issued_items_sub = (
            db.session.query(Loan.item_id.label("issued_item_id"))
            .filter(Loan.status == "issued")
            .subquery()
        )

        custodian_rows = (
            db.session.query(
                User.id.label("custodian_id"),
                User.email,
                func.count(item_custodians.c.item_id).label("total_items"),
                func.count(
                    case(
                        (Item.is_archived.is_(False), item_custodians.c.item_id),
                        else_=None,
                    )
                ).label("active_items"),
                func.count(
                    case(
                        (Item.is_archived.is_(True), item_custodians.c.item_id),
                        else_=None,
                    )
                ).label("archived_items"),
                func.count(issued_items_sub.c.issued_item_id).label("items_out"),
            )
            .outerjoin(item_custodians, User.id == item_custodians.c.user_id)
            .outerjoin(Item, item_custodians.c.item_id == Item.id)
            .outerjoin(issued_items_sub, Item.id == issued_items_sub.c.issued_item_id)
            .filter(User.role == "librarian")
            .group_by(User.id, User.email)
            .order_by(User.id.asc())
            .all()
        )

        custodian_breakdown = [
            {
                "custodian_id": row.custodian_id,
                "email": row.email,
                "total_items": int(row.total_items),
                "active_items": int(row.active_items),
                "archived_items": int(row.archived_items),
                "items_out": int(row.items_out),
            }
            for row in custodian_rows
        ]

        # 3. Unassigned catalogue items: items with zero custodian assignments
        unassigned_items = (
            db.session.query(func.count(Item.id))
            .filter(~Item.custodians.any())
            .scalar()
            or 0
        )

        result = {
            "loan_status_breakdown": loan_status_breakdown,
            "custodian_breakdown": custodian_breakdown,
            "unassigned_items": int(unassigned_items),
        }
        return result, None, 200

    @staticmethod
    def get_return_trends(
        reference_time: datetime | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Calculate weekly equipment return counts for the last 8 calendar weeks dynamically from PostgreSQL.

        Rules:
        - UTC consistently.
        - Monday is the beginning of each calendar week (inclusive 00:00:00).
        - Includes the current week and 7 preceding weeks (exactly 8 weeks).
        - Chronologically ordered from oldest week to newest (current week).
        - Uses loan returned_at timestamp.
        - Counts only loans with status == 'returned' (including individual, bulk, and archived equipment returns).
        - Display week_end is inclusive Sunday date (YYYY-MM-DD); database boundary is exclusive next Monday.
        - Weeks with zero returns are included with return_count: 0.

        Returns:
            tuple[data, error_dict, status_code]
        """
        ref = reference_time or datetime.now(UTC)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=UTC)

        # Current week's Monday at 00:00:00 UTC
        current_week_start = (ref - timedelta(days=ref.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        # Build 8 weekly intervals from oldest (7 weeks ago) to newest (current week)
        week_windows: list[tuple[datetime, datetime]] = []
        for i in range(7, -1, -1):
            w_start = current_week_start - timedelta(weeks=i)
            w_end = w_start + timedelta(days=7)
            week_windows.append((w_start, w_end))

        overall_start = week_windows[0][0]
        overall_end = week_windows[-1][1]

        # Single combined aggregate query for all 8 weekly buckets
        case_cols = [
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Loan.status == "returned")
                            & (Loan.returned_at >= w_start)
                            & (Loan.returned_at < w_end),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label(f"w_{idx}")
            for idx, (w_start, w_end) in enumerate(week_windows)
        ]

        row = (
            db.session.query(*case_cols)
            .filter(
                Loan.status == "returned",
                Loan.returned_at >= overall_start,
                Loan.returned_at < overall_end,
            )
            .one()
        )

        weekly_returns = []
        for idx, (w_start, _w_end) in enumerate(week_windows):
            count_val = int(getattr(row, f"w_{idx}"))
            week_end_date = w_start + timedelta(days=6)
            weekly_returns.append(
                {
                    "week_start": w_start.strftime("%Y-%m-%d"),
                    "week_end": week_end_date.strftime("%Y-%m-%d"),
                    "return_count": count_val,
                }
            )

        return {"weekly_returns": weekly_returns}, None, 200
