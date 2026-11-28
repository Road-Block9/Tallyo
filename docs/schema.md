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

Stores user accounts, credentials, and role assignments.

| Column | Type | Nullable | Constraints & Indexes | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | Primary Key, Autoincrement | Unique account identifier |
| `email` | `VARCHAR(255)` | No | Unique, Index | Normalized user email address |
| `password_hash` | `VARCHAR(255)` | No | | Secure password hash (Werkzeug) |
| `role` | `VARCHAR(20)` | No | Check: `role IN ('librarian', 'member')` | Single role restriction |
| `created_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Account creation timestamp |

**Integrity & Rules:**
- **Database-enforced:** Primary key, unique email, non-nullable credentials, check constraint restricting role to `librarian` or `member`.
- **Application-enforced (future):** Case-insensitive email normalization on input, password hashing prior to persistence, self-registration restricted exclusively to the `member` role.

---

### items

Stores catalogue equipment items.

| Column | Type | Nullable | Constraints & Indexes | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | Primary Key, Autoincrement | Unique item identifier |
| `title` | `VARCHAR(255)` | No | Index | Equipment name/title (duplicates allowed) |
| `category` | `VARCHAR(100)` | No | Index | Free-text category (duplicates allowed) |
| `code` | `VARCHAR(50)` | No | Unique, Index | Globally unique identifying code |
| `is_archived` | `BOOLEAN` | No | Default: `false`, Index | Fast boolean filter for active catalogue |
| `archived_at` | `TIMESTAMPTZ` | Yes | | Exact UTC timestamp of item archival |
| `created_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | Default: `now()`, on-update `now()` | Last record update timestamp |

**Integrity & Rules:**
- **Database-enforced:** Primary key, globally unique code across all items (active and archived), non-nullable required fields.
- **Application-enforced (future):** Excluding archived items from default catalogue listings (`WHERE is_archived = false`), preserving loan history upon archival, automatic archival when a loan transitions to `Lost`. Availability is explicitly computed from loan records, not persisted as a redundant column.

---

### item_custodians

Association table implementing the many-to-many relationship between catalogue items and librarian custodians.

| Column | Type | Nullable | Constraints & Indexes | Description |
|---|---|---|---|---|
| `item_id` | `BIGINT` | No | FK → `items.id` ON DELETE CASCADE, Composite PK | Reference to catalogue item |
| `user_id` | `BIGINT` | No | FK → `users.id` ON DELETE CASCADE, Composite PK, Index | Reference to librarian user |
| `assigned_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Custodianship assignment timestamp |

**Integrity & Rules:**
- **Database-enforced:** Composite primary key `(item_id, user_id)` preventing duplicate custodian assignments; foreign keys with cascading deletions; explicit B-tree index on `user_id` for fast reverse queries (Supabase FK indexing best practice).
- **Application-enforced (future):** Validating that any user assigned as a custodian holds the `librarian` role before persisting the assignment.

---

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
