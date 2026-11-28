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

### loans

Stores equipment loan lifecycle records.

| Column | Type | Nullable | Constraints & Indexes | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | Primary Key, Autoincrement | Unique loan identifier |
| `item_id` | `BIGINT` | No | FK → `items.id` ON DELETE RESTRICT, Index | Loaned catalogue item |
| `borrower_id` | `BIGINT` | No | FK → `users.id` ON DELETE RESTRICT, Index | User borrowing the item |
| `status` | `VARCHAR(20)` | No | Check: `status IN ('requested', 'issued', 'returned', 'lost')`, Index | Current loan status |
| `requested_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Server-generated request timestamp |
| `issued_at` | `TIMESTAMPTZ` | Yes | | Timestamp when librarian issues the loan |
| `due_date` | `TIMESTAMPTZ` | Yes | Index | Due date assigned by librarian at issuance |
| `returned_at` | `TIMESTAMPTZ` | Yes | | Timestamp when loan return is processed |
| `lost_at` | `TIMESTAMPTZ` | Yes | | Timestamp when item is marked as lost |
| `created_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | Default: `now()`, on-update `now()` | Last record update timestamp |

**Integrity & Rules:**
- **Database-enforced:**
  - Check constraint: `ck_loans_status` restricting status to `requested`, `issued`, `returned`, `lost`.
  - **Partial Unique Index:** `uq_loans_one_open_per_item` on `(item_id) WHERE status IN ('requested', 'issued')`. Guarantees that at most one open loan can exist per catalogue item at any time, even under concurrent requests.
  - Foreign keys protect historical loan integrity with `ON DELETE RESTRICT`.
  - B-tree indexes on `borrower_id` and `item_id` for fast user loan views and item loan history lookups.
- **Computed (not persisted):**
  - `is_overdue`: `status == 'issued' AND due_date < now()`. An overdue flag is never stored in the database to prevent synchronization anomalies.
- **Application-enforced (future):** Enforcing valid state transitions (`requested → issued → returned | lost`), validating future due date at issuance, and automatically archiving the associated catalogue item when transitioning to `lost`.

---

### loan_events

Immutable audit trail recording every state transition and administrative action on a loan.

| Column | Type | Nullable | Constraints & Indexes | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | Primary Key, Autoincrement | Unique event identifier |
| `loan_id` | `BIGINT` | No | FK → `loans.id` ON DELETE RESTRICT, Index | Associated loan record |
| `actor_id` | `BIGINT` | No | FK → `users.id` ON DELETE RESTRICT, Index | User/librarian responsible for event |
| `event_type` | `VARCHAR(20)` | No | Check: `event_type IN ('requested', 'issued', 'returned', 'lost')` | Type of lifecycle event |
| `notes` | `TEXT` | Yes | | Optional notes provided by librarian |
| `created_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Immutable event timestamp |

**Integrity & Rules:**
- **Database-enforced:**
  - Check constraint: `ck_loan_events_event_type`.
  - Composite Index: `ix_loan_events_timeline` on `(loan_id, created_at)` for fast chronological timeline retrieval.
  - Foreign keys protect event history with `ON DELETE RESTRICT`.
- **Audit Immutability (scheduled for Batch 2.4 migration):**
  - Evaluated trigger-based vs. database-permission-based enforcement.
  - **Selected Mechanism:** PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `loan_events` raising an exception (`RAISE EXCEPTION 'loan_events table is immutable; updates and deletes are prohibited'`). This reliably prevents modification or deletion from all application roles and connections without relying on separate database user provisioning.

---

### alert_dismissals

Tracks global dismissal of overdue alerts for individual loans.

| Column | Type | Nullable | Constraints & Indexes | Description |
|---|---|---|---|---|
| `id` | `BIGINT` | No | Primary Key, Autoincrement | Unique dismissal identifier |
| `loan_id` | `BIGINT` | No | FK → `loans.id` ON DELETE CASCADE, Unique, Index | Associated loan |
| `dismissed_by_id` | `BIGINT` | No | FK → `users.id` ON DELETE RESTRICT, Index | Librarian who dismissed the alert |
| `dismissed_at` | `TIMESTAMPTZ` | No | Default: `now()` (UTC) | Dismissal timestamp |

**Integrity & Rules:**
- **Database-enforced:** Unique constraint on `loan_id` ensuring a loan can be dismissed at most once globally.
- **Application-enforced (future):** Verifying that only librarians can dismiss alerts, and that dismissals only apply to currently overdue loans. Subsequent loans for the same catalogue item start undismissed and generate fresh alerts if they become overdue.

---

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
