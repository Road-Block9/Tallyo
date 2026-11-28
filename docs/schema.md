# Database Schema

## Overview

Tallyo uses PostgreSQL 16 with six tables. All timestamps are stored in UTC. Overdue status is computed, not persisted.

> [!NOTE]
> Database models, Alembic migrations, constraints, and triggers will be implemented in **Module 2: Database Schema and Models**. The schema documented below represents the confirmed logical design and requirements-derived rules.

## Database Configuration

- **Engine:** PostgreSQL 16
- **Driver:** Psycopg 3 (`postgresql+psycopg://`)
- **Connection Parameters:** Configured via environment variables (`DATABASE_URL`, `TEST_DATABASE_URL`).
- **Database Separation:**
  - **Development Database:** `tallyo_dev` (used during development runs)
  - **Testing Database:** `tallyo_test` (used exclusively during automated Pytest runs; tests are strictly isolated from development data)
  - Enforced and validated via configuration isolation assertions in `backend/tests/test_db.py`.

## Tables

### users

Stores user accounts and authentication credentials.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| *To be defined in Batch 1.2* | | | |

**Planned columns:** id, email, password hash, role, timestamps.

**Key rules:**
- Email must be unique.
- Role is either `librarian` or `member` (enforced by CHECK constraint).
- Public registration always creates members. Librarians are provisioned via CLI.

### items

Stores catalogue equipment entries.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| *To be defined in Batch 1.2* | | | |

**Planned columns:** id, title, category, code, archived status, timestamps.

**Key rules:**
- Identifying code must be globally unique, including archived items.
- Multiple items may share the same title or category.
- Categories are free-text (no separate categories table).
- Archiving preserves all associated loan history.

### loans

Stores loan records and lifecycle state.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| *To be defined in Batch 1.2* | | | |

**Planned columns:** id, item reference, borrower reference, status, requested date, due date, lifecycle timestamps.

**Key rules:**
- Status persists only: `requested`, `issued`, `returned`, `lost`.
- Overdue is computed from `status = 'issued'` and `due_date < NOW()`.
- Maximum one open loan (`requested` or `issued`) per item, enforced by partial unique index.
- Due date is set at issuance, nullable for requested loans.
- Requested date is server-generated.

### item_custodians

Association table for the many-to-many relationship between items and librarian users.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| *To be defined in Batch 1.2* | | | |

**Key rules:**
- No duplicate assignments (composite unique constraint).
- Only librarians can be custodians (application-level validation).
- Custodianship is informational; does not restrict permissions.

### loan_events

Immutable audit trail for loan lifecycle events.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| *To be defined in Batch 1.2* | | | |

**Planned columns:** id, loan reference, actor reference, event type, timestamp, notes.

**Key rules:**
- Records are immutable — no updates or deletes through the application.
- Database-level protection (trigger or permission-based, to be evaluated).
- Event types: `requested`, `issued`, `returned`, `lost`.
- Every state transition produces an audit event atomically.

### alert_dismissals

Tracks dismissed overdue alerts per loan.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| *To be defined in Batch 1.2* | | | |

**Planned columns:** id, loan reference, dismissed-by librarian reference, dismissal timestamp.

**Key rules:**
- Dismissal is permanent and global for the specific loan.
- A new loan on the same item generates a new alert if it becomes overdue.
- One dismissal record per loan (unique constraint on loan reference).

## Relationships

- A user can have many loans (as borrower).
- An item can have many loans (historical).
- Each loan belongs to exactly one item and one borrower.
- Items and librarian users have a many-to-many custodian relationship.
- Each loan can have many audit events.
- Each loan can have at most one alert dismissal.

## Design Principles

- Timestamps in UTC.
- Referential integrity via foreign keys.
- Concurrency protection via `SELECT FOR UPDATE` and partial unique index.
- Audit immutability enforced at the database level.
- No redundant availability or overdue flags.

---

*Status: Planned. Exact column definitions, data types, indexes, and constraints will be finalized in Batch 1.2.*
