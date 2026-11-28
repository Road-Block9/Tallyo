import math
from datetime import UTC, datetime

from app import db
from app.models.event import LoanEvent
from app.models.item import Item
from app.models.loan import Loan
from app.models.user import User
from sqlalchemy import distinct, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload

MAX_NOTES_LENGTH = 1000
MAX_SEARCH_LENGTH = 100
VALID_STATUS_FILTERS = {"requested", "issued", "returned", "lost", "overdue"}

DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 20
MIN_PAGE_SIZE = 1
MAX_PAGE_SIZE = 100
DEFAULT_SORT_BY = "requested_at"
DEFAULT_SORT_ORDER = "desc"
VALID_SORT_FIELDS = {"due_date", "requested_at", "status"}
VALID_SORT_ORDERS = {"asc", "desc"}


def escape_like_string(val: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters (% and _) using backslash."""
    return val.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def validate_due_date(
    raw_due_date: str | None, reference_time: datetime | None = None
) -> tuple[datetime | None, str | None]:
    """Validate and parse a due date into an aware UTC datetime.

    Accepts:
    - ISO 8601 strings (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ / with timezone offset).
    - If date-only string (YYYY-MM-DD, length 10), sets time to 23:59:59 UTC (end of day).
    - Requires due date to be strictly later than reference_time (default: now UTC).
    """
    if raw_due_date is None or not isinstance(raw_due_date, str) or not raw_due_date.strip():
        return None, "A valid future due_date is required."

    raw_str = raw_due_date.strip()
    try:
        if len(raw_str) == 10 and raw_str.count("-") == 2:
            dt = datetime.fromisoformat(raw_str)
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=0, tzinfo=UTC)
        else:
            dt = datetime.fromisoformat(raw_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            else:
                dt = dt.astimezone(UTC)
    except (ValueError, TypeError):
        return (
            None,
            "Invalid due_date format. Expected ISO 8601 format (e.g. YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ).",
        )

    ref = reference_time or datetime.now(UTC)
    if dt <= ref:
        return None, "Due date must be in the future."

    return dt, None


def validate_notes(
    raw_notes: str | None, max_length: int = MAX_NOTES_LENGTH
) -> tuple[str | None, str | None]:
    """Validate optional librarian notes."""
    if raw_notes is None:
        return None, None
    if not isinstance(raw_notes, str):
        return None, "Notes must be a string."
    cleaned = raw_notes.strip()
    if not cleaned:
        return None, None
    if len(cleaned) > max_length:
        return None, f"Notes cannot exceed {max_length} characters."
    return cleaned, None


class LoanService:
    """Equipment loan lifecycle and business rules service."""

    @staticmethod
    def record_event(
        loan_id: int,
        actor_id: int,
        event_type: str,
        notes: str | None = None,
        created_at: datetime | None = None,
    ) -> LoanEvent:
        """Create an immutable audit event for a loan transition."""
        event = LoanEvent(
            loan_id=loan_id,
            actor_id=actor_id,
            event_type=event_type,
            notes=notes,
            created_at=created_at or datetime.now(UTC),
        )
        db.session.add(event)
        return event

    @staticmethod
    def request_loan(
        user_id: int,
        user_role: str,
        data: dict,
    ) -> tuple[dict | None, dict | None, int]:
        """Process a member equipment loan request.

        - Only members can request equipment loans.
        - Validates item_id in request body.
        - Concurrency defense: acquires exclusive row lock on Item with SELECT FOR UPDATE.
        - Rejects requests for nonexistent items (404).
        - Rejects requests for archived items (400).
        - Rejects requests if item currently has an open loan (requested or issued) (409).
        - Creates Loan record with status 'requested' and server-generated requested_at.
        - Creates corresponding immutable LoanEvent with event_type 'requested'.
        - Atomically commits both loan and event within the same database transaction.
        """
        if user_role != "member":
            return (
                None,
                {"error": "Forbidden", "message": "Only members can request equipment loans."},
                403,
            )

        if not isinstance(data, dict):
            return (
                None,
                {"error": "Bad Request", "message": "JSON body required."},
                400,
            )

        item_id = data.get("item_id")
        if (
            item_id is None
            or isinstance(item_id, bool)
            or not isinstance(item_id, int)
            or item_id <= 0
        ):
            return (
                None,
                {"error": "Bad Request", "message": "Valid positive integer item_id is required."},
                400,
            )

        try:
            # Acquire row-level lock on the item record (pessimistic locking)
            item = (
                db.session.query(Item)
                .filter_by(id=item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return (
                    None,
                    {"error": "Not Found", "message": "Item not found."},
                    404,
                )

            if item.is_archived:
                return (
                    None,
                    {"error": "Bad Request", "message": "Cannot request an archived item."},
                    400,
                )

            # Check for existing open loan (requested or issued)
            open_loan = (
                db.session.query(Loan)
                .filter(
                    Loan.item_id == item_id,
                    Loan.status.in_(["requested", "issued"]),
                )
                .first()
            )
            if open_loan:
                return (
                    None,
                    {
                        "error": "Conflict",
                        "message": "Item currently has an open loan and is unavailable.",
                    },
                    409,
                )

            now = datetime.now(UTC)
            loan = Loan(
                item_id=item_id,
                borrower_id=user_id,
                status="requested",
                requested_at=now,
                issued_at=None,
                due_date=None,
                returned_at=None,
                lost_at=None,
            )
            db.session.add(loan)
            db.session.flush()  # Generates loan.id for audit event foreign key

            LoanService.record_event(
                loan_id=loan.id,
                actor_id=user_id,
                event_type="requested",
                notes=None,
                created_at=now,
            )
            db.session.commit()

            return loan.to_dict(), None, 201

        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Conflict",
                    "message": "Item currently has an open loan and is unavailable.",
                },
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to request loan: {exc}"},
                500,
            )

    @staticmethod
    def issue_loan(
        loan_id: int,
        librarian_id: int,
        data: dict,
    ) -> tuple[dict | None, dict | None, int]:
        """Issue an existing requested loan to the borrower (Librarian-only).

        - Validates due date (must be future, aware UTC).
        - Validates optional librarian notes.
        - Concurrency defense: acquires exclusive locks on Item then Loan.
        - Verifies loan exists (404).
        - Rejects if loan status is not 'requested' (409 if already issued, 400 otherwise).
        - Rejects if associated item is archived (400).
        - Rejects if borrower is no longer an active member (400).
        - Rejects if another open loan exists for the item (409).
        - Sets status to 'issued', updates issued_at and due_date, preserves requested_at.
        - Records immutable 'issued' LoanEvent.
        - Commits atomically.
        """
        if not isinstance(data, dict):
            return None, {"error": "Bad Request", "message": "JSON body required."}, 400

        due_date, err_msg = validate_due_date(data.get("due_date"))
        if err_msg:
            return None, {"error": "Bad Request", "message": err_msg}, 400

        notes, notes_err = validate_notes(data.get("notes"))
        if notes_err:
            return None, {"error": "Bad Request", "message": notes_err}, 400

        try:
            # Query loan existence first to obtain item_id
            existing_loan = db.session.get(Loan, loan_id)
            if not existing_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            # Consistent lock order across catalogue & loans: Lock Item first, then Loan
            item = (
                db.session.query(Item)
                .filter_by(id=existing_loan.item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return None, {"error": "Not Found", "message": "Item not found."}, 404
            locked_loan = (
                db.session.query(Loan)
                .filter_by(id=loan_id)
                .with_for_update()
                .first()
            )

            if not locked_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            if locked_loan.status != "requested":
                if locked_loan.status == "issued":
                    return (
                        None,
                        {"error": "Conflict", "message": "Loan has already been issued."},
                        409,
                    )
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Cannot issue loan with status '{locked_loan.status}'.",
                    },
                    400,
                )

            if not item or item.is_archived:
                return (
                    None,
                    {"error": "Bad Request", "message": "Cannot issue loan for an archived item."},
                    400,
                )

            # Verify borrower remains an eligible active member
            borrower = db.session.get(User, locked_loan.borrower_id)
            if not borrower or borrower.role != "member":
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": "Borrower account is not an active member.",
                    },
                    400,
                )

            # Check if another open loan exists for the item (excluding this loan)
            conflicting_loan = (
                db.session.query(Loan)
                .filter(
                    Loan.item_id == item.id,
                    Loan.id != loan_id,
                    Loan.status.in_(["requested", "issued"]),
                )
                .first()
            )
            if conflicting_loan:
                return (
                    None,
                    {
                        "error": "Conflict",
                        "message": f"Another open loan exists for this item (Loan ID: {conflicting_loan.id}, Status: {conflicting_loan.status}).",
                    },
                    409,
                )

            now = datetime.now(UTC)
            locked_loan.status = "issued"
            locked_loan.issued_at = now
            locked_loan.due_date = due_date
            locked_loan.updated_at = now

            LoanService.record_event(
                loan_id=loan_id,
                actor_id=librarian_id,
                event_type="issued",
                notes=notes,
                created_at=now,
            )
            db.session.commit()

            return locked_loan.to_dict(), None, 200

        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Conflict",
                    "message": "Conflicting open loan exists for this item.",
                },
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to issue loan: {exc}"},
                500,
            )

    @staticmethod
    def create_direct_loan(
        librarian_id: int,
        data: dict,
    ) -> tuple[dict | None, dict | None, int]:
        """Create and directly issue a loan to a member (Librarian-only).

        - Accepts item_id, borrower_id, due_date, and optional notes.
        - Validates borrower exists and holds the Member role.
        - Validates item exists and is active (not archived).
        - Concurrency defense: acquires exclusive row lock on Item.
        - Rejects if item already has an open loan (409).
        - Creates loan directly in 'issued' status with server-generated requested_at and issued_at.
        - Records BOTH 'requested' and 'issued' LoanEvents within the same transaction.
        - Commits atomically.
        """
        if not isinstance(data, dict):
            return None, {"error": "Bad Request", "message": "JSON body required."}, 400

        item_id = data.get("item_id")
        if (
            item_id is None
            or isinstance(item_id, bool)
            or not isinstance(item_id, int)
            or item_id <= 0
        ):
            return (
                None,
                {"error": "Bad Request", "message": "Valid positive integer item_id is required."},
                400,
            )

        borrower_id = data.get("borrower_id")
        if (
            borrower_id is None
            or isinstance(borrower_id, bool)
            or not isinstance(borrower_id, int)
            or borrower_id <= 0
        ):
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Valid positive integer borrower_id is required.",
                },
                400,
            )

        due_date, err_msg = validate_due_date(data.get("due_date"))
        if err_msg:
            return None, {"error": "Bad Request", "message": err_msg}, 400

        notes, notes_err = validate_notes(data.get("notes"))
        if notes_err:
            return None, {"error": "Bad Request", "message": notes_err}, 400

        try:
            # Verify borrower exists and has Member role
            borrower = db.session.get(User, borrower_id)
            if not borrower:
                return None, {"error": "Not Found", "message": "Borrower not found."}, 404

            if borrower.role != "member":
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": "Direct loans can only be issued to accounts with the Member role.",
                    },
                    400,
                )

            # Lock the Item row (pessimistic locking)
            item = (
                db.session.query(Item)
                .filter_by(id=item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return None, {"error": "Not Found", "message": "Item not found."}, 404

            if item.is_archived:
                return (
                    None,
                    {"error": "Bad Request", "message": "Cannot create loan for an archived item."},
                    400,
                )

            # Check for existing open loan (requested or issued)
            open_loan = (
                db.session.query(Loan)
                .filter(
                    Loan.item_id == item_id,
                    Loan.status.in_(["requested", "issued"]),
                )
                .first()
            )
            if open_loan:
                return (
                    None,
                    {
                        "error": "Conflict",
                        "message": "Item currently has an open loan and is unavailable.",
                    },
                    409,
                )

            now = datetime.now(UTC)
            loan = Loan(
                item_id=item_id,
                borrower_id=borrower_id,
                status="issued",
                requested_at=now,
                issued_at=now,
                due_date=due_date,
                returned_at=None,
                lost_at=None,
            )
            db.session.add(loan)
            db.session.flush()  # Generates loan.id for audit events

            # Record BOTH Requested and Issued events with deterministic ordering
            LoanService.record_event(
                loan_id=loan.id,
                actor_id=librarian_id,
                event_type="requested",
                notes=None,
                created_at=now,
            )
            LoanService.record_event(
                loan_id=loan.id,
                actor_id=librarian_id,
                event_type="issued",
                notes=notes,
                created_at=now,
            )
            db.session.commit()

            return loan.to_dict(), None, 201

        except IntegrityError:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Conflict",
                    "message": "Item currently has an open loan and is unavailable.",
                },
                409,
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to create direct loan: {exc}"},
                500,
            )

    @staticmethod
    def compute_is_overdue(loan: Loan, reference_time: datetime | None = None) -> bool:
        """Dynamically evaluate whether a loan is overdue at reference_time.

        Rules:
        - Only loans with stored status 'issued' can be overdue.
        - Must have a due_date defined.
        - Due date must be strictly earlier than reference_time (default now UTC).
        - Requested, Returned, and Lost loans are never currently overdue.
        """
        if loan.status != "issued" or not loan.due_date:
            return False
        ref = reference_time or datetime.now(UTC)
        due = (
            loan.due_date
            if loan.due_date.tzinfo is not None
            else loan.due_date.replace(tzinfo=UTC)
        )
        return due < ref

    @staticmethod
    def return_loan(
        loan_id: int,
        librarian_id: int,
        data: dict | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Process the return of an issued equipment loan (Librarian-only).

        - Only loans with current status 'issued' can be returned.
        - Overdue loans remain eligible for return.
        - Rejects return if status is 'requested' (400) or terminal ('returned' -> 409, 'lost' -> 400).
        - Concurrency defense: acquires exclusive locks on Item first, then Loan.
        - Updates status to 'returned', sets returned_at to server UTC now.
        - Preserves borrower_id, requested_at, issued_at, and due_date.
        - Records immutable 'returned' LoanEvent.
        - Commits atomically.
        """
        if data is not None and not isinstance(data, dict):
            return None, {"error": "Bad Request", "message": "JSON body must be an object."}, 400

        notes = None
        if data:
            notes, notes_err = validate_notes(data.get("notes"))
            if notes_err:
                return None, {"error": "Bad Request", "message": notes_err}, 400

        try:
            existing_loan = db.session.get(Loan, loan_id)
            if not existing_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            # Consistent lock order across catalogue & loans: Lock Item first, then Loan
            item = (
                db.session.query(Item)
                .filter_by(id=existing_loan.item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return None, {"error": "Not Found", "message": "Item not found."}, 404
            locked_loan = (
                db.session.query(Loan)
                .filter_by(id=loan_id)
                .with_for_update()
                .first()
            )

            if not locked_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            if locked_loan.status != "issued":
                if locked_loan.status == "returned":
                    return (
                        None,
                        {"error": "Conflict", "message": "Loan has already been returned."},
                        409,
                    )
                if locked_loan.status == "lost":
                    return (
                        None,
                        {"error": "Bad Request", "message": "Cannot return a loan marked as lost."},
                        400,
                    )
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Cannot return loan with status '{locked_loan.status}'.",
                    },
                    400,
                )

            now = datetime.now(UTC)
            locked_loan.status = "returned"
            locked_loan.returned_at = now
            locked_loan.updated_at = now

            LoanService.record_event(
                loan_id=loan_id,
                actor_id=librarian_id,
                event_type="returned",
                notes=notes,
                created_at=now,
            )
            db.session.commit()

            return locked_loan.to_dict(), None, 200

        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to return loan: {exc}"},
                500,
            )

    @staticmethod
    def mark_loan_lost(
        loan_id: int,
        librarian_id: int,
        data: dict | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Mark an issued equipment loan as lost and auto-archive the item (Librarian-only).

        - Only loans with current status 'issued' can be marked as lost.
        - Rejects if status is 'requested' (400) or terminal ('lost' -> 409, 'returned' -> 400).
        - Concurrency defense: acquires exclusive locks on Item first, then Loan.
        - Updates loan status to 'lost', sets lost_at to server UTC now.
        - Automatically archives the associated catalogue item (item.archive()).
        - Records immutable 'lost' LoanEvent.
        - The loan status change, audit event, and item archival are committed atomically.
        """
        if data is not None and not isinstance(data, dict):
            return None, {"error": "Bad Request", "message": "JSON body must be an object."}, 400

        notes = None
        if data:
            notes, notes_err = validate_notes(data.get("notes"))
            if notes_err:
                return None, {"error": "Bad Request", "message": notes_err}, 400

        try:
            existing_loan = db.session.get(Loan, loan_id)
            if not existing_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            # Consistent lock order across catalogue & loans: Lock Item first, then Loan
            item = (
                db.session.query(Item)
                .filter_by(id=existing_loan.item_id)
                .with_for_update()
                .first()
            )
            if not item:
                return None, {"error": "Not Found", "message": "Item not found."}, 404
            locked_loan = (
                db.session.query(Loan)
                .filter_by(id=loan_id)
                .with_for_update()
                .first()
            )

            if not locked_loan:
                return None, {"error": "Not Found", "message": "Loan not found."}, 404

            if locked_loan.status != "issued":
                if locked_loan.status == "lost":
                    return (
                        None,
                        {"error": "Conflict", "message": "Loan has already been marked as lost."},
                        409,
                    )
                if locked_loan.status == "returned":
                    return (
                        None,
                        {"error": "Bad Request", "message": "Cannot mark a returned loan as lost."},
                        400,
                    )
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Cannot mark loan as lost with status '{locked_loan.status}'.",
                    },
                    400,
                )

            now = datetime.now(UTC)
            locked_loan.status = "lost"
            locked_loan.lost_at = now
            locked_loan.updated_at = now

            # Auto-archive the associated equipment item atomically
            if item:
                item.archive()

            LoanService.record_event(
                loan_id=loan_id,
                actor_id=librarian_id,
                event_type="lost",
                notes=notes,
                created_at=now,
            )
            db.session.commit()

            return locked_loan.to_dict(), None, 200

        except SQLAlchemyError as exc:
            db.session.rollback()
            return (
                None,
                {"error": "Internal Server Error", "message": f"Failed to mark loan as lost: {exc}"},
                500,
            )

    @staticmethod
    def build_loans_query(
        user_id: int,
        user_role: str,
        search: str | None = None,
        status: str | None = None,
        item_id: int | None = None,
        borrower_id: int | None = None,
        reference_time: datetime | None = None,
    ):
        """Construct authorized base query with validated search and filter criteria.

        - Enforces ownership in SQL: Librarians can access all loans; Members are restricted to own loans.
        - Case-insensitive search on Item.title OR User.email with safe wildcard escaping.
        - Status filter: 'requested', 'issued', 'returned', 'lost', or derived 'overdue'.
        - Item filter: specific item_id (accessible on both active and archived equipment).
        - Borrower filter: specific borrower_id (Members cannot view other borrowers' loans).
        - Eager loads related Item and User models to prevent N+1 queries.
        """
        # Validate status if supplied
        normalized_status = None
        if status is not None and status.strip() != "":
            normalized_status = status.strip().lower()
            if normalized_status not in VALID_STATUS_FILTERS:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Invalid status filter '{status}'. Allowed values: requested, issued, returned, lost, overdue.",
                    },
                    400,
                )

        # Validate search term length
        cleaned_search = None
        if search is not None:
            cleaned_search = search.strip()
            if len(cleaned_search) > MAX_SEARCH_LENGTH:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Search term exceeds maximum length of {MAX_SEARCH_LENGTH} characters.",
                    },
                    400,
                )

        # Base query joined with Item and Borrower User
        query = (
            db.session.query(Loan)
            .join(Item, Loan.item_id == Item.id)
            .join(User, Loan.borrower_id == User.id)
            .options(
                joinedload(Loan.item),
                joinedload(Loan.borrower),
            )
        )

        # 1. Macro-authorization & ownership filter
        if user_role != "librarian":
            query = query.filter(Loan.borrower_id == user_id)

        # 2. Status filter
        if normalized_status == "overdue":
            ref = reference_time or datetime.now(UTC)
            query = query.filter(Loan.status == "issued", Loan.due_date < ref)
        elif normalized_status is not None:
            query = query.filter(Loan.status == normalized_status)

        # 3. Item filter
        if item_id is not None:
            query = query.filter(Loan.item_id == item_id)

        # 4. Borrower filter
        if borrower_id is not None:
            query = query.filter(Loan.borrower_id == borrower_id)

        # 5. Search condition (Item.title OR User.email)
        if cleaned_search:
            pattern = f"%{escape_like_string(cleaned_search)}%"
            search_cond = or_(
                Item.title.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
            )
            query = query.filter(search_cond)

        return query, None, 200

    @staticmethod
    def get_loans(
        user_id: int,
        user_role: str,
        search: str | None = None,
        status: str | None = None,
        item_id: int | None = None,
        borrower_id: int | None = None,
        sort_by: str | None = None,
        sort_order: str | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
        reference_time: datetime | None = None,
    ) -> tuple[dict | None, dict | None, int]:
        """Retrieve paginated and sorted loans list based on user role and ownership.

        - Reuses build_loans_query for macro-authorization, search, and filtering.
        - Validates sort_by (due_date, requested_at, status) and sort_order (asc, desc).
        - Validates page (>= 1) and page_size (1-100).
        - Computes total matching records via database count query avoiding join duplication.
        - Applies primary sort and deterministic secondary sort (Loan.id DESC).
        - Places NULL due dates last in both ascending and descending order.
        - Applies database LIMIT and OFFSET pagination without loading all records into memory.
        - Returns structured payload with loans collection and pagination metadata.
        """
        # Validate sorting parameters
        normalized_sort_by = DEFAULT_SORT_BY
        if sort_by is not None and sort_by.strip() != "":
            normalized_sort_by = sort_by.strip().lower()
            if normalized_sort_by not in VALID_SORT_FIELDS:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Invalid sort_by field '{sort_by}'. Allowed fields: due_date, requested_at, status.",
                    },
                    400,
                )

        normalized_sort_order = DEFAULT_SORT_ORDER
        if sort_order is not None and sort_order.strip() != "":
            normalized_sort_order = sort_order.strip().lower()
            if normalized_sort_order not in VALID_SORT_ORDERS:
                return (
                    None,
                    {
                        "error": "Bad Request",
                        "message": f"Invalid sort_order '{sort_order}'. Allowed values: asc, desc.",
                    },
                    400,
                )

        # Validate pagination parameters
        if not isinstance(page, int) or page < 1:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Invalid page parameter. Must be an integer greater than or equal to 1.",
                },
                400,
            )

        if (
            not isinstance(page_size, int)
            or page_size < MIN_PAGE_SIZE
            or page_size > MAX_PAGE_SIZE
        ):
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Invalid page_size parameter. Must be an integer between {MIN_PAGE_SIZE} and {MAX_PAGE_SIZE}.",
                },
                400,
            )

        ref = reference_time or datetime.now(UTC)
        query, error_resp, status_code = LoanService.build_loans_query(
            user_id=user_id,
            user_role=user_role,
            search=search,
            status=status,
            item_id=item_id,
            borrower_id=borrower_id,
            reference_time=ref,
        )
        if error_resp:
            return None, error_resp, status_code

        # Total matching records count query (avoids duplicate counting from joins, avoids ordering/eager loading)
        total = (
            db.session.scalar(
                query.order_by(None).statement.with_only_columns(func.count(distinct(Loan.id)))
            )
            or 0
        )

        # Build sorting clauses
        if normalized_sort_by == "due_date":
            sort_col = (
                Loan.due_date.asc().nulls_last()
                if normalized_sort_order == "asc"
                else Loan.due_date.desc().nulls_last()
            )
        elif normalized_sort_by == "requested_at":
            sort_col = (
                Loan.requested_at.asc()
                if normalized_sort_order == "asc"
                else Loan.requested_at.desc()
            )
        elif normalized_sort_by == "status":
            sort_col = (
                Loan.status.asc()
                if normalized_sort_order == "asc"
                else Loan.status.desc()
            )

        sorted_query = query.order_by(sort_col, Loan.id.desc())

        # Offset-based pagination
        offset = (page - 1) * page_size
        loans = sorted_query.offset(offset).limit(page_size).all()

        total_pages = math.ceil(total / page_size) if total > 0 else 0
        has_next = page < total_pages
        has_previous = page > 1 and total_pages > 0

        result = {
            "loans": [loan.to_dict() for loan in loans],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_previous": has_previous,
            },
        }

        return result, None, 200

    @staticmethod
    def get_loan_by_id(
        loan_id: int,
        user_id: int,
        user_role: str,
    ) -> tuple[dict | None, dict | None, int]:
        """Retrieve single loan by ID with role-based access control.

        - Librarians can view any loan.
        - Members can view only their own loans.
        - Inaccessible loans return 404 (Not Found) to prevent resource ID enumeration.
        - Members retain access to their loans even if the item was subsequently archived.
        """
        loan = (
            db.session.query(Loan)
            .options(
                joinedload(Loan.item),
                joinedload(Loan.borrower),
            )
            .filter_by(id=loan_id)
            .first()
        )
        if not loan:
            return (
                None,
                {"error": "Not Found", "message": "Loan not found."},
                404,
            )

        if user_role != "librarian" and loan.borrower_id != user_id:
            return (
                None,
                {"error": "Not Found", "message": "Loan not found."},
                404,
            )

        return loan.to_dict(), None, 200

    @staticmethod
    def get_loan_timeline(
        loan_id: int,
        user_id: int,
        user_role: str,
    ) -> tuple[list[dict] | None, dict | None, int]:
        """Retrieve chronological audit timeline for a loan with role-based visibility.

        - Librarians can view the timeline of any loan.
        - Members can view the timeline only of their own loans.
        - Inaccessible or nonexistent loans return 404 Not Found to prevent ID enumeration.
        - Events returned in deterministic chronological order (created_at ASC, id ASC).
        - Eager loads actor to eliminate N+1 queries.
        - Role-based actor & notes visibility:
          - Librarians see full actor metadata (id, email, role) and recorded notes.
          - Members see actor role (e.g. 'librarian') without sensitive librarian email or internal notes.
        """
        loan = db.session.get(Loan, loan_id)
        if not loan:
            return None, {"error": "Not Found", "message": "Loan not found."}, 404

        if user_role != "librarian" and loan.borrower_id != user_id:
            return None, {"error": "Not Found", "message": "Loan not found."}, 404

        events = (
            db.session.query(LoanEvent)
            .options(joinedload(LoanEvent.actor))
            .filter_by(loan_id=loan_id)
            .order_by(LoanEvent.created_at.asc(), LoanEvent.id.asc())
            .all()
        )

        def _format_dt(dt):
            if not dt:
                return None
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt.isoformat()

        is_librarian = user_role == "librarian"
        timeline = []
        for event in events:
            if is_librarian:
                actor_info = {
                    "id": event.actor_id,
                    "email": event.actor.email if event.actor else None,
                    "role": event.actor.role if event.actor else None,
                }
                notes = event.notes
            else:
                actor_info = {
                    "id": event.actor_id,
                    "role": event.actor.role if event.actor else None,
                }
                notes = None

            timeline.append(
                {
                    "id": event.id,
                    "loan_id": event.loan_id,
                    "event_type": event.event_type,
                    "actor_id": event.actor_id,
                    "actor": actor_info,
                    "notes": notes,
                    "created_at": _format_dt(event.created_at),
                }
            )

        return timeline, None, 200
