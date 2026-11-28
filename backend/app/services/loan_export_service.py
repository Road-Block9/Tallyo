import csv
import io
from datetime import UTC, datetime

from app.models.loan import Loan
from sqlalchemy.orm import joinedload

DANGEROUS_PREFIXES = ("=", "+", "-", "@")
DANGEROUS_WHITESPACE = ("\t", "\r", "\n")
EXPORT_CSV_COLUMNS = [
    "loan_id",
    "item_title",
    "item_category",
    "identifying_code",
    "borrower_email",
    "issued_at",
    "due_date",
    "is_overdue",
]


class LoanExportService:
    """Service for generating spreadsheet-safe CSV exports of currently issued equipment loans."""

    @staticmethod
    def sanitize_cell(value: str | None) -> str:
        """Apply spreadsheet formula injection defense (CSV injection mitigation).

        If a user-controlled text value begins with dangerous formula prefixes
        (=, +, -, @) or control whitespace characters (\\t, \\r, \\n), even after
        leading spaces, prefix it with a single apostrophe (') so spreadsheet
        software (e.g. Excel, Calc, Sheets) interprets the cell as a text literal
        rather than executable code or a dynamic formula.

        Ordinary text values without dangerous prefixes are left unchanged.
        """
        if value is None:
            return ""
        if not isinstance(value, str):
            value = str(value)

        stripped = value.lstrip()
        if stripped and (stripped[0] in DANGEROUS_PREFIXES or value[0] in DANGEROUS_WHITESPACE):
            return f"'{value}"

        return value

    @staticmethod
    def format_timestamp_utc(dt: datetime | None) -> str:
        """Format datetime to ISO 8601 UTC representation (YYYY-MM-DDTHH:MM:SSZ)."""
        if dt is None:
            return ""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        else:
            dt = dt.astimezone(UTC)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def get_issued_loans() -> list[Loan]:
        """Query currently issued loans with item and borrower eagerly loaded in a single query."""
        return (
            Loan.query.options(
                joinedload(Loan.item),
                joinedload(Loan.borrower),
            )
            .filter(Loan.status == "issued")
            .order_by(Loan.due_date.asc(), Loan.id.asc())
            .all()
        )

    @staticmethod
    def export_issued_loans_csv(
        reference_time: datetime | None = None,
    ) -> tuple[str, str]:
        """Generate a complete CSV export of currently issued equipment loans.

        Returns:
            tuple[csv_content, filename]:
                - csv_content: UTF-8 BOM + standard CSV string.
                - filename: Safe server-generated filename with UTC date.
        """
        if reference_time is None:
            reference_time = datetime.now(UTC)
        elif reference_time.tzinfo is None:
            reference_time = reference_time.replace(tzinfo=UTC)
        else:
            reference_time = reference_time.astimezone(UTC)

        loans = LoanExportService.get_issued_loans()

        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\r\n")

        # 1. Header row
        writer.writerow(EXPORT_CSV_COLUMNS)

        # 2. Data rows
        for loan in loans:
            due_dt = loan.due_date
            if due_dt is not None and due_dt.tzinfo is None:
                due_dt = due_dt.replace(tzinfo=UTC)
            elif due_dt is not None:
                due_dt = due_dt.astimezone(UTC)

            # Overdue evaluated against uniform reference timestamp: strictly reference_time > due_date
            is_overdue = "true" if (due_dt is not None and reference_time > due_dt) else "false"

            item_title = LoanExportService.sanitize_cell(loan.item.title if loan.item else "")
            item_category = LoanExportService.sanitize_cell(loan.item.category if loan.item else "")
            identifying_code = LoanExportService.sanitize_cell(loan.item.code if loan.item else "")
            borrower_email = LoanExportService.sanitize_cell(loan.borrower.email if loan.borrower else "")

            writer.writerow(
                [
                    loan.id,
                    item_title,
                    item_category,
                    identifying_code,
                    borrower_email,
                    LoanExportService.format_timestamp_utc(loan.issued_at),
                    LoanExportService.format_timestamp_utc(loan.due_date),
                    is_overdue,
                ]
            )

        # Prepend UTF-8 Byte Order Mark (BOM) for transparent spreadsheet compatibility
        csv_text = "\ufeff" + output.getvalue()
        filename = f"currently_issued_equipment_{reference_time.strftime('%Y-%m-%d')}.csv"
        return csv_text, filename
