import csv
import io
from typing import BinaryIO, TextIO

from app import db
from app.models.item import Item
from app.services.item_service import (
    MAX_CATEGORY_LENGTH,
    MAX_CODE_LENGTH,
    MAX_TITLE_LENGTH,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

MAX_CSV_FILE_SIZE = 2 * 1024 * 1024  # 2 MB limit
MAX_CSV_DATA_ROWS = 5000  # 5,000 data rows limit
REQUIRED_CSV_COLUMNS = {"title", "category", "identifying_code"}


class ItemImportService:
    """Service for parsing and validating catalogue item CSV imports."""

    @staticmethod
    def parse_and_validate(
        file_or_content: bytes | str | BinaryIO | TextIO | None,
        filename: str | None = None,
        max_file_size: int = MAX_CSV_FILE_SIZE,
        max_data_rows: int = MAX_CSV_DATA_ROWS,
    ) -> tuple[dict | None, dict | None, int]:
        """Parse and validate a CSV file containing catalogue items for bulk import.

        - Treats uploaded content strictly as data without executing or writing to disk.
        - Supports standard UTF-8 and UTF-8 files containing a Byte Order Mark (BOM).
        - Enforces file size (2 MB) and data row (5,000 rows) limits.
        - Distinguishes file-level errors (400 / 413) from row-level validation errors (200).
        - Verifies column presence, header normalization, and rejects unexpected/duplicate headers.
        - Ignores completely blank rows and Preserves 1-based source row numbers.
        - Reuses catalogue field length and non-empty constraints.
        - Performs single batch lookup for existing active and archived item codes.
        - Enforces in-file uniqueness (first otherwise-valid row eligible; invalid rows do not reserve codes).
        - Does NOT create, mutate, or persist any database records.

        Returns:
            tuple[data, error, status_code]:
                - On file-level error: (None, error_dict, 400 or 413)
                - On successful validation: (result_dict, None, 200)
        """
        # 1. Validate filename extension if provided
        if filename is not None and (
            not isinstance(filename, str) or not filename.lower().endswith(".csv")
        ):
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Invalid file extension. Only .csv files are supported.",
                },
                400,
            )

        # 2. Extract content bytes
        if file_or_content is None:
            return (
                None,
                {"error": "Bad Request", "message": "No file content was provided."},
                400,
            )

        if hasattr(file_or_content, "read"):
            content_bytes = file_or_content.read()
            if hasattr(file_or_content, "seek"):
                file_or_content.seek(0)
            if isinstance(content_bytes, str):
                content_bytes = content_bytes.encode("utf-8")
        elif isinstance(file_or_content, str):
            content_bytes = file_or_content.encode("utf-8")
        elif isinstance(file_or_content, (bytes, bytearray)):
            content_bytes = bytes(file_or_content)
        else:
            return (
                None,
                {"error": "Bad Request", "message": "Unsupported file input format."},
                400,
            )

        # 3. Enforce upload size limits
        if len(content_bytes) > max_file_size:
            return (
                None,
                {
                    "error": "Payload Too Large",
                    "message": f"File size exceeds maximum allowed limit of {max_file_size // (1024 * 1024)} MB.",
                },
                413,
            )

        if len(content_bytes) == 0:
            return (
                None,
                {"error": "Bad Request", "message": "The uploaded CSV file is empty."},
                400,
            )

        # 4. Decode content (supports UTF-8 and UTF-8 BOM via utf-8-sig)
        try:
            text = content_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Unsupported text encoding. Please upload a UTF-8 encoded CSV file.",
                },
                400,
            )

        if "\0" in text:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "Malformed CSV file contains null bytes.",
                },
                400,
            )

        if not text.strip():
            return (
                None,
                {"error": "Bad Request", "message": "The uploaded CSV file is empty."},
                400,
            )

        # 5. Parse CSV structure and headers
        try:
            reader = csv.reader(io.StringIO(text))
            header_row = next(reader, None)
        except csv.Error as exc:
            return (
                None,
                {"error": "Bad Request", "message": f"Malformed CSV structure: {exc}."},
                400,
            )

        if header_row is None:
            return (
                None,
                {"error": "Bad Request", "message": "The uploaded CSV file is empty."},
                400,
            )

        normalized_headers = [h.strip().lower() for h in header_row]
        if not any(normalized_headers):
            return (
                None,
                {"error": "Bad Request", "message": "CSV header row is empty."},
                400,
            )

        # Check duplicate headers after normalization
        seen_headers = set()
        duplicate_headers = []
        for h in normalized_headers:
            if h in seen_headers:
                duplicate_headers.append(h)
            seen_headers.add(h)

        if duplicate_headers:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Duplicate column header(s) detected: {', '.join(sorted(set(duplicate_headers)))}.",
                },
                400,
            )

        # Check unexpected / unsupported headers
        unexpected = [h for h in normalized_headers if h not in REQUIRED_CSV_COLUMNS]
        if unexpected:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": (
                        f"Unexpected column(s) detected: {', '.join(sorted(unexpected))}. "
                        f"Allowed columns are: {', '.join(sorted(REQUIRED_CSV_COLUMNS))}."
                    ),
                },
                400,
            )

        # Check missing required headers
        missing = [c for c in REQUIRED_CSV_COLUMNS if c not in seen_headers]
        if missing:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"Missing required column(s): {', '.join(sorted(missing))}.",
                },
                400,
            )

        # 6. Process data rows
        col_idx = {h: idx for idx, h in enumerate(normalized_headers)}
        expected_count = len(normalized_headers)

        raw_candidates: list[tuple[int, str, str, str]] = []
        candidate_codes: set[str] = set()
        invalid_rows: list[dict] = []
        total_data_rows = 0

        last_line_num = reader.line_num

        try:
            for row in reader:
                row_start_line = last_line_num + 1
                last_line_num = reader.line_num

                # Ignore completely blank rows
                if not row or all(cell.strip() == "" for cell in row):
                    continue

                total_data_rows += 1
                row_errors = []

                if len(row) != expected_count:
                    if len(row) < expected_count:
                        row_errors.append(
                            f"Row has missing fields (expected {expected_count}, found {len(row)})."
                        )
                    else:
                        row_errors.append(
                            f"Row has extra fields (expected {expected_count}, found {len(row)})."
                        )
                    raw_code = (
                        row[col_idx["identifying_code"]].strip()
                        if col_idx.get("identifying_code", -1) < len(row)
                        else ""
                    )
                    code = raw_code or None
                else:
                    raw_title = row[col_idx["title"]]
                    raw_category = row[col_idx["category"]]
                    raw_code = row[col_idx["identifying_code"]]

                    title = raw_title.strip()
                    category = raw_category.strip()
                    code = raw_code.strip() or None

                    if not title:
                        row_errors.append("Title cannot be empty.")
                    elif len(title) > MAX_TITLE_LENGTH:
                        row_errors.append(
                            f"Title cannot exceed {MAX_TITLE_LENGTH} characters."
                        )

                    if not category:
                        row_errors.append("Category cannot be empty.")
                    elif len(category) > MAX_CATEGORY_LENGTH:
                        row_errors.append(
                            f"Category cannot exceed {MAX_CATEGORY_LENGTH} characters."
                        )

                    if not code:
                        row_errors.append("Identifying code cannot be empty.")
                    elif len(code) > MAX_CODE_LENGTH:
                        row_errors.append(
                            f"Identifying code cannot exceed {MAX_CODE_LENGTH} characters."
                        )

                if row_errors:
                    invalid_rows.append(
                        {
                            "row": row_start_line,
                            "identifying_code": code,
                            "errors": row_errors,
                        }
                    )
                else:
                    raw_candidates.append((row_start_line, title, category, code))
                    candidate_codes.add(code)

        except csv.Error as exc:
            return (
                None,
                {"error": "Bad Request", "message": f"Malformed CSV structure: {exc}."},
                400,
            )

        # Header-only file check
        if total_data_rows == 0:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": "The CSV file contains headers but no data rows.",
                },
                400,
            )

        # Maximum row limit check
        if total_data_rows > max_data_rows:
            return (
                None,
                {
                    "error": "Bad Request",
                    "message": f"The CSV file exceeds the maximum limit of {max_data_rows} data rows.",
                },
                400,
            )

        # 7. Single batch database query for existing codes (active and archived items)
        existing_codes: set[str] = set()
        if candidate_codes:
            existing_items = (
                db.session.query(Item.code)
                .filter(Item.code.in_(candidate_codes))
                .all()
            )
            existing_codes = {r[0] for r in existing_items}

        # 8. Detect database conflicts and in-file duplicates in sequential order
        seen_file_codes: set[str] = set()
        valid_rows: list[dict] = []

        for row_num, title, category, code in raw_candidates:
            dup_errors = []

            # Check existing item code in database (active or archived)
            if code in existing_codes:
                dup_errors.append(f"Identifying code '{code}' already exists.")
            # Check duplicate within the uploaded file
            elif code in seen_file_codes:
                dup_errors.append(
                    f"Identifying code '{code}' is duplicated within the import file."
                )

            if dup_errors:
                invalid_rows.append(
                    {
                        "row": row_num,
                        "identifying_code": code,
                        "errors": dup_errors,
                    }
                )
            else:
                seen_file_codes.add(code)
                valid_rows.append(
                    {
                        "row": row_num,
                        "title": title,
                        "category": category,
                        "identifying_code": code,
                    }
                )

        invalid_rows.sort(key=lambda x: x["row"])

        result = {
            "total_rows": total_data_rows,
            "valid_count": len(valid_rows),
            "invalid_count": len(invalid_rows),
            "valid_rows": valid_rows,
            "invalid_rows": invalid_rows,
        }
        return result, None, 200

    @staticmethod
    def import_items(
        file_or_content: bytes | str | BinaryIO | TextIO | None,
        filename: str | None = None,
        max_file_size: int = MAX_CSV_FILE_SIZE,
        max_data_rows: int = MAX_CSV_DATA_ROWS,
    ) -> tuple[dict | None, dict | None, int]:
        """Import catalogue equipment items from a CSV file with partial-success semantics.

        - Parses and validates input content using parse_and_validate.
        - File-level rejections (400 / 413) abort immediately without database writes.
        - Rows meeting validation criteria are inserted into an active transaction.
        - Each row is wrapped in a savepoint (begin_nested) to isolate concurrent collisions.
        - Commits all valid items in a single atomic database commit.
        - Invalid rows or savepoint integrity collisions are gathered into row-level errors.
        - Returns structured status (200) containing imported records and detailed errors.
        """
        data, error_resp, status_code = ItemImportService.parse_and_validate(
            file_or_content=file_or_content,
            filename=filename,
            max_file_size=max_file_size,
            max_data_rows=max_data_rows,
        )
        if error_resp is not None:
            return None, error_resp, status_code

        imported: list[dict] = []
        errors: list[dict] = list(data["invalid_rows"])

        try:
            if db.engine.dialect.name == "sqlite":
                db.session.execute(text("BEGIN IMMEDIATE"))

            for row_data in data["valid_rows"]:
                row_num = row_data["row"]
                title = row_data["title"]
                category = row_data["category"]
                code = row_data["identifying_code"]

                try:
                    with db.session.begin_nested():
                        item = Item(
                            title=title,
                            category=category,
                            code=code,
                            is_archived=False,
                            archived_at=None,
                        )
                        db.session.add(item)
                        db.session.flush()

                    imported.append(
                        {
                            "row": row_num,
                            "item_id": item.id,
                            "identifying_code": code,
                        }
                    )
                except IntegrityError:
                    errors.append(
                        {
                            "row": row_num,
                            "identifying_code": code,
                            "errors": [f"Identifying code '{code}' already exists."],
                        }
                    )

            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            return (
                None,
                {
                    "error": "Internal Server Error",
                    "message": "Failed to persist imported items due to database error.",
                },
                500,
            )

        imported.sort(key=lambda x: x["row"])
        errors.sort(key=lambda x: x["row"])

        result = {
            "total_rows": data["total_rows"],
            "imported_count": len(imported),
            "failed_count": len(errors),
            "imported": imported,
            "errors": errors,
        }
        return result, None, 200
