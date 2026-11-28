import io

import pytest
from app import create_app, db
from app.models.item import Item
from app.services.auth_service import AuthService
from app.services.item_import_service import (
    MAX_CSV_DATA_ROWS,
    MAX_CSV_FILE_SIZE,
    ItemImportService,
)
from app.services.item_service import (
    MAX_CATEGORY_LENGTH,
    MAX_CODE_LENGTH,
    MAX_TITLE_LENGTH,
)


@pytest.fixture
def import_app():
    """Application configured for isolated in-memory testing."""
    test_config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-import-secret-key",
    }
    app = create_app("testing", test_config)
    with app.app_context():
        db.create_all()

        # Seed standard users
        AuthService.create_librarian("librarian@tallyo.dev", "Password123!")
        AuthService.register_member(
            {"email": "member1@tallyo.dev", "password": "Password123!"}
        )

        yield app

        db.session.remove()
        db.drop_all()


# ---------------------------------------------------------------------------
# 1. Valid CSV Formats & Encodings
# ---------------------------------------------------------------------------


def test_valid_csv_parsing(import_app):
    """Standard valid CSV content parses successfully with normalized fields."""
    csv_content = (
        "title,category,identifying_code\n"
        "Canon EOS 1500D,Camera,CAM-001\n"
        "Epson EB-X06,Projector,PROJ-001\n"
        "Bosch Drill Machine,Power Tools,TOOL-001\n"
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 3
        assert data["valid_count"] == 3
        assert data["invalid_count"] == 0
        assert len(data["valid_rows"]) == 3
        assert len(data["invalid_rows"]) == 0

        # Check normalized rows
        assert data["valid_rows"][0] == {
            "row": 2,
            "title": "Canon EOS 1500D",
            "category": "Camera",
            "identifying_code": "CAM-001",
        }
        assert data["valid_rows"][1] == {
            "row": 3,
            "title": "Epson EB-X06",
            "category": "Projector",
            "identifying_code": "PROJ-001",
        }
        assert data["valid_rows"][2] == {
            "row": 4,
            "title": "Bosch Drill Machine",
            "category": "Power Tools",
            "identifying_code": "TOOL-001",
        }


def test_utf8_with_bom_support(import_app):
    """CSV encoded with UTF-8 and Byte Order Mark (BOM) parses cleanly."""
    raw_csv = "title,category,identifying_code\nSony Alpha,Camera,CAM-BOM"
    bom_bytes = b"\xef\xbb\xbf" + raw_csv.encode("utf-8")

    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(bom_bytes)
        assert err is None
        assert code == 200
        assert data["valid_count"] == 1
        assert data["valid_rows"][0]["title"] == "Sony Alpha"
        assert data["valid_rows"][0]["identifying_code"] == "CAM-BOM"


def test_required_columns_in_different_orders(import_app):
    """Columns can appear in any order; field extraction remains accurate."""
    csv_content = (
        "identifying_code,title,category\n"
        "MIC-001,Rode Wireless GO,Audio\n"
        "LIGHT-001,Neewer Panel,Lighting\n"
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["valid_count"] == 2
        assert data["valid_rows"][0] == {
            "row": 2,
            "title": "Rode Wireless GO",
            "category": "Audio",
            "identifying_code": "MIC-001",
        }
        assert data["valid_rows"][1] == {
            "row": 3,
            "title": "Neewer Panel",
            "category": "Lighting",
            "identifying_code": "LIGHT-001",
        }


def test_header_case_and_whitespace_normalization(import_app):
    """Headers with mixed case and leading/trailing whitespace are normalized."""
    csv_content = (
        "  TITLE  ,  Category  ,  IDENTIFYING_CODE  \n"
        "  Panasonic Lumix  ,  Camera  ,  CAM-PANA  \n"
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["valid_count"] == 1
        assert data["valid_rows"][0] == {
            "row": 2,
            "title": "Panasonic Lumix",
            "category": "Camera",
            "identifying_code": "CAM-PANA",
        }


def test_quoted_values_containing_commas(import_app):
    """Fields with quotes containing commas are parsed correctly."""
    csv_content = (
        'title,category,identifying_code\n'
        '"Drill, Heavy Duty",Power Tools,TOOL-COMMA\n'
        '"DJI Ronin, 3-Axis Gimbal",Stabilizer,GIM-001\n'
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["valid_count"] == 2
        assert data["valid_rows"][0]["title"] == "Drill, Heavy Duty"
        assert data["valid_rows"][1]["title"] == "DJI Ronin, 3-Axis Gimbal"


def test_multiline_quoted_records(import_app):
    """Multiline quoted fields are parsed correctly and report physical start line."""
    csv_content = (
        'title,category,identifying_code\n'
        '"Projector Screen\n120 inch motorized",Video,SCRN-001\n'
        'Audio Interface,Sound,AUD-001\n'
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["valid_count"] == 2
        # Multiline record starts on line 2
        assert data["valid_rows"][0]["row"] == 2
        assert "Projector Screen\n120 inch motorized" in data["valid_rows"][0]["title"]
        # Next record starts on line 4 (line 2 and 3 consumed by previous multiline record)
        assert data["valid_rows"][1]["row"] == 4
        assert data["valid_rows"][1]["title"] == "Audio Interface"


# ---------------------------------------------------------------------------
# 2. File-Level Validation Errors
# ---------------------------------------------------------------------------


def test_empty_file_rejected(import_app):
    """Empty byte, string, or whitespace content is rejected with HTTP 400."""
    with import_app.app_context():
        # Completely empty
        _, err1, code1 = ItemImportService.parse_and_validate(b"")
        assert code1 == 400
        assert err1["message"] == "The uploaded CSV file is empty."

        # Whitespace only
        _, err2, code2 = ItemImportService.parse_and_validate("   \n\n  \t  ")
        assert code2 == 400
        assert err2["message"] == "The uploaded CSV file is empty."

        # None content
        _, _err3, code3 = ItemImportService.parse_and_validate(None)
        assert code3 == 400


def test_header_only_file_rejected(import_app):
    """CSV containing headers but zero data rows is rejected with HTTP 400."""
    csv_content = "title,category,identifying_code\n"
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(csv_content)
        assert code == 400
        assert "contains headers but no data rows" in err["message"]


def test_missing_required_headers_rejected(import_app):
    """CSV missing required headers is rejected with meaningful error."""
    csv_content = "title,identifying_code\nItem A,CODE-01\n"
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(csv_content)
        assert code == 400
        assert "Missing required column(s)" in err["message"]
        assert "category" in err["message"]


def test_duplicate_headers_rejected(import_app):
    """Duplicate column headers after normalization are rejected."""
    csv_content = "title,category,Title,identifying_code\nItem A,Cat,Item A,CODE-01\n"
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(csv_content)
        assert code == 400
        assert "Duplicate column header(s) detected: title" in err["message"]


def test_unexpected_columns_rejected(import_app):
    """Unexpected or unapproved columns are rejected with HTTP 400."""
    csv_content = "title,category,identifying_code,extra_col,price\nItem A,Cat,CODE-01,val,100\n"
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(csv_content)
        assert code == 400
        assert "Unexpected column(s) detected: extra_col, price" in err["message"]


def test_unsupported_encoding_rejected(import_app):
    """Non-UTF-8 binary encoding (e.g. invalid bytes) is rejected with HTTP 400."""
    invalid_bytes = b"\xff\xfe\x00\x00\x12\x34\x56\x78"
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(invalid_bytes)
        assert code == 400
        assert "Unsupported text encoding" in err["message"]


def test_null_bytes_rejected(import_app):
    """CSV containing null bytes is rejected with HTTP 400."""
    null_bytes_csv = b"title,category,identifying_code\nItem\x00A,Cat,CODE-01\n"
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(null_bytes_csv)
        assert code == 400
        assert "null bytes" in err["message"]


def test_file_size_limit_enforced(import_app):
    """Exceeding the 2 MB file size limit returns HTTP 413 Payload Too Large."""
    large_bytes = b"title,category,identifying_code\n" + b"A" * (MAX_CSV_FILE_SIZE + 10)
    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(large_bytes)
        assert code == 413
        assert err["error"] == "Payload Too Large"
        assert "exceeds maximum allowed limit" in err["message"]


def test_max_data_rows_limit_enforced(import_app):
    """Exceeding the 5,000 data rows limit returns HTTP 400 Bad Request."""
    header = "title,category,identifying_code\n"
    rows = "\n".join(f"Item {i},Cat,CODE-{i:05d}" for i in range(1, MAX_CSV_DATA_ROWS + 5))
    csv_content = header + rows

    with import_app.app_context():
        _, err, code = ItemImportService.parse_and_validate(csv_content)
        assert code == 400
        assert f"exceeds the maximum limit of {MAX_CSV_DATA_ROWS} data rows" in err["message"]


def test_filename_extension_validation(import_app):
    """Filename extension is validated if provided; non-csv files rejected."""
    csv_content = "title,category,identifying_code\nItem A,Cat,CODE-01\n"
    with import_app.app_context():
        # Valid .csv extension
        _data, err, code = ItemImportService.parse_and_validate(csv_content, filename="inventory.csv")
        assert code == 200
        assert err is None

        # Invalid .txt extension
        _, err_txt, code_txt = ItemImportService.parse_and_validate(csv_content, filename="inventory.txt")
        assert code_txt == 400
        assert "Invalid file extension" in err_txt["message"]


def test_file_like_object_support(import_app):
    """BytesIO and StringIO objects are supported and rewindable."""
    content = "title,category,identifying_code\nItem A,Cat,CODE-01\n"
    bytes_io = io.BytesIO(content.encode("utf-8"))
    string_io = io.StringIO(content)

    with import_app.app_context():
        data1, _, code1 = ItemImportService.parse_and_validate(bytes_io)
        assert code1 == 200
        assert data1["valid_count"] == 1

        data2, _, code2 = ItemImportService.parse_and_validate(string_io)
        assert code2 == 200
        assert data2["valid_count"] == 1


# ---------------------------------------------------------------------------
# 3. Row-Level Validation & Blank Rows
# ---------------------------------------------------------------------------


def test_completely_blank_rows_ignored(import_app):
    """Completely blank lines and lines containing only whitespace are ignored."""
    csv_content = (
        "title,category,identifying_code\n"
        "Canon EOS,Camera,CAM-001\n"
        "\n"
        "   \n"
        ",,\n"
        "  ,  ,  \n"
        "Epson Projector,Projector,PROJ-001\n"
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 2
        assert data["valid_count"] == 2
        assert data["invalid_count"] == 0
        assert data["valid_rows"][0]["row"] == 2
        assert data["valid_rows"][1]["row"] == 7


def test_missing_and_extra_row_fields(import_app):
    """Rows with missing or extra columns are flagged with row-level errors."""
    csv_content = (
        "title,category,identifying_code\n"
        "Missing Code,Camera\n"  # 2 columns (missing 1)
        "Too Many,Camera,CAM-002,Extra Value\n"  # 4 columns (extra 1)
        "Valid Item,Camera,CAM-003\n"
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 3
        assert data["valid_count"] == 1
        assert data["invalid_count"] == 2

        inv_map = {r["row"]: r["errors"] for r in data["invalid_rows"]}
        assert any("missing fields" in e for e in inv_map[2])
        assert any("extra fields" in e for e in inv_map[3])
        assert data["valid_rows"][0]["identifying_code"] == "CAM-003"


def test_empty_field_values_rejected(import_app):
    """Empty or whitespace-only field values produce row-level validation errors."""
    csv_content = (
        "title,category,identifying_code\n"
        "  ,Camera,CAM-001\n"  # Empty title
        "Canon EOS,  ,CAM-002\n"  # Empty category
        "Nikon D850,Camera,   \n"  # Empty code
        "   ,   ,   \n"  # Handled as completely blank row (ignored)
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 3
        assert data["invalid_count"] == 3
        assert data["valid_count"] == 0

        inv_map = {r["row"]: r["errors"] for r in data["invalid_rows"]}
        assert "Title cannot be empty." in inv_map[2]
        assert "Category cannot be empty." in inv_map[3]
        assert "Identifying code cannot be empty." in inv_map[4]


def test_field_length_restrictions(import_app):
    """Exceeding title (255), category (100), or code (50) limits produces errors."""
    long_title = "T" * (MAX_TITLE_LENGTH + 1)
    long_category = "C" * (MAX_CATEGORY_LENGTH + 1)
    long_code = "K" * (MAX_CODE_LENGTH + 1)

    csv_content = (
        f"title,category,identifying_code\n"
        f"{long_title},Camera,CAM-001\n"
        f"Valid Title,{long_category},CAM-002\n"
        f"Valid Title,Camera,{long_code}\n"
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["invalid_count"] == 3

        inv_map = {r["row"]: r["errors"] for r in data["invalid_rows"]}
        assert any(f"Title cannot exceed {MAX_TITLE_LENGTH}" in e for e in inv_map[2])
        assert any(f"Category cannot exceed {MAX_CATEGORY_LENGTH}" in e for e in inv_map[3])
        assert any(f"Category cannot exceed {MAX_CATEGORY_LENGTH}" not in e for e in inv_map[2])
        assert any(f"Identifying code cannot exceed {MAX_CODE_LENGTH}" in e for e in inv_map[4])


# ---------------------------------------------------------------------------
# 4. Duplicate Identifying Code Detection (DB & In-File)
# ---------------------------------------------------------------------------


def test_duplicate_active_and_archived_codes_detected(import_app):
    """Existing item codes in database (active or archived) are detected and flagged."""
    with import_app.app_context():
        # Seed an active item
        active_item = Item(code="ACTIVE-001", title="Active Item", category="Tools")
        # Seed an archived item
        archived_item = Item(code="ARCHIVED-001", title="Archived Item", category="AV")
        archived_item.archive()
        db.session.add_all([active_item, archived_item])
        db.session.commit()

    csv_content = (
        "title,category,identifying_code\n"
        "New Item 1,Tools,ACTIVE-001\n"  # Conflict with active item
        "New Item 2,AV,ARCHIVED-001\n"  # Conflict with archived item
        "Fresh Item,AV,FRESH-001\n"  # No conflict
    )

    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 3
        assert data["valid_count"] == 1
        assert data["invalid_count"] == 2

        inv_map = {r["row"]: r["errors"] for r in data["invalid_rows"]}
        assert "Identifying code 'ACTIVE-001' already exists." in inv_map[2]
        assert "Identifying code 'ARCHIVED-001' already exists." in inv_map[3]

        assert data["valid_rows"][0]["identifying_code"] == "FRESH-001"


def test_in_file_duplicate_detection_order(import_app):
    """In-file duplicates: first occurrence eligible; subsequent occurrences rejected."""
    csv_content = (
        "title,category,identifying_code\n"
        "First Canon,Camera,CAM-DUP\n"  # First occurrence -> Valid
        "Second Canon,Camera,CAM-DUP\n"  # Duplicate -> Invalid
        "Third Canon,Camera,CAM-DUP\n"  # Duplicate -> Invalid
        "Unique Nikon,Camera,NIKON-01\n"  # Valid
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 4
        assert data["valid_count"] == 2
        assert data["invalid_count"] == 2

        # Row 2 (first CAM-DUP) is valid
        assert data["valid_rows"][0]["row"] == 2
        assert data["valid_rows"][0]["identifying_code"] == "CAM-DUP"

        # Row 3 and 4 are flagged as duplicated
        inv_map = {r["row"]: r["errors"] for r in data["invalid_rows"]}
        assert "Identifying code 'CAM-DUP' is duplicated within the import file." in inv_map[3]
        assert "Identifying code 'CAM-DUP' is duplicated within the import file." in inv_map[4]

        # Row 5 (NIKON-01) is valid
        assert data["valid_rows"][1]["row"] == 5
        assert data["valid_rows"][1]["identifying_code"] == "NIKON-01"


def test_invalid_earlier_row_does_not_reserve_code(import_app):
    """An invalid earlier row must NOT reserve an identifying code against a later valid row."""
    csv_content = (
        "title,category,identifying_code\n"
        "  ,Camera,SHARED-001\n"  # Empty title -> INVALID, does not reserve code
        "Valid Later Item,Camera,SHARED-001\n"  # Valid -> ELIGIBLE
    )
    with import_app.app_context():
        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert err is None
        assert code == 200
        assert data["total_rows"] == 2
        assert data["invalid_count"] == 1
        assert data["valid_count"] == 1

        # Row 2 is invalid due to empty title
        assert data["invalid_rows"][0]["row"] == 2
        assert "Title cannot be empty." in data["invalid_rows"][0]["errors"]

        # Row 3 is VALID with SHARED-001
        assert data["valid_rows"][0]["row"] == 3
        assert data["valid_rows"][0]["title"] == "Valid Later Item"
        assert data["valid_rows"][0]["identifying_code"] == "SHARED-001"


# ---------------------------------------------------------------------------
# 5. Database State Invariance
# ---------------------------------------------------------------------------


def test_validation_does_not_create_or_modify_database_records(import_app):
    """Validation process strictly performs read lookups and creates zero database records."""
    csv_content = (
        "title,category,identifying_code\n"
        "Should Not Be In DB,Camera,NO-DB-001\n"
        "Also Not In DB,Audio,NO-DB-002\n"
    )
    with import_app.app_context():
        count_before = Item.query.count()

        data, err, code = ItemImportService.parse_and_validate(csv_content)
        assert code == 200
        assert err is None
        assert data["valid_count"] == 2

        count_after = Item.query.count()
        assert count_after == count_before  # ZERO database changes!

        # Item should not exist in database
        assert Item.query.filter_by(code="NO-DB-001").first() is None
        assert Item.query.filter_by(code="NO-DB-002").first() is None
