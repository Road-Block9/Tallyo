# Architecture

## Overview

Tallyo is a **Layered Modular Monolith** — a full-stack web application consisting of a single Flask backend, a single React frontend, and a PostgreSQL database.

## System Components

```
┌─────────────────────────────────────────────────┐
│                   Browser                       │
│              React / Vite SPA                   │
└─────────────────┬───────────────────────────────┘
                  │ REST API (JSON) + CSV upload/download
                  │ Relative paths (e.g. /api/...)
┌─────────────────▼───────────────────────────────┐
│               Flask Application                 │
│                                                 │
│  ┌────────────┐  ┌────────────┐  ┌───────────┐ │
│  │   Routes   │  │  Services  │  │  Models   │ │
│  │ (Blueprints│──▶ (Business  │──▶(SQLAlchemy│ │
│  │  + Auth)   │  │   Logic)   │  │  + DB)    │ │
│  └────────────┘  └────────────┘  └───────────┘ │
└─────────────────┬───────────────────────────────┘
                  │ SQLAlchemy ORM
┌─────────────────▼───────────────────────────────┐
│              PostgreSQL 16                      │
│  Constraints, partial indexes, triggers         │
└─────────────────────────────────────────────────┘
```

## Layers

### Presentation Layer (Frontend)

- **Technology:** React 18, Vite 6, JavaScript, Tailwind CSS 3, React Router 6.
- **Structure:**
  - `src/main.jsx`: Application bootstrap and React Router provider.
  - `src/App.jsx`: Root component and initial verification view.
  - `src/api/client.js`: Lightweight API client using native `fetch()`, configured with relative URLs, JSON headers, and `credentials: 'include'` for session cookie propagation.
  - `src/index.css`: Tailwind utility integration (`@tailwind base; components; utilities;`).
- **Development Proxy:**
  - Vite dev server runs on `http://127.0.0.1:5173`.
  - Proxies `/api` requests to Flask backend at `http://127.0.0.1:5000`.
- **Responsibility:** User interface, navigation, displaying data, collecting input.
- **Communication:** REST API calls using the Fetch API with JSON payloads. CSV files for bulk operations.
- **Constraint:** The frontend is not the authority for business rules, permissions, or availability. All enforcement happens server-side.

### API / Controller Layer

- **Technology:** Flask blueprints, Flask-Login, Flask-WTF (CSRF).
- **Structure:**
  - `create_app(config_name)` application factory in `app/__init__.py`.
  - Extension initialization (`SQLAlchemy`, `Migrate`, `LoginManager`, `CSRFProtect`).
  - Environment-based configuration classes (`DevelopmentConfig`, `TestingConfig`, `ProductionConfig`) in `app/config.py`.
  - Application entry point in `wsgi.py`.
  - Initial blueprint: `health_bp` mounted at `/api` providing `GET /api/health`.
- **Responsibility:** HTTP request/response handling, authentication, authorization, request validation, consistent error responses.
- **Constraint:** Route handlers delegate to services. Complex business logic does not live in route handlers.

### Business Logic / Service Layer

- **Responsibility:** Domain logic organized around business capabilities.
- **Catalogue Management Flow (`ItemService`):**
  - `POST /api/items`: Restricted to Librarians (`@librarian_required`). Validates string types, non-empty whitespace-trimmed fields, length limits (title <= 255, category <= 100, code <= 50), and unique code constraints. Client-supplied IDs, timestamps, and archive state are strictly disregarded.
  - `GET /api/items`: Authenticated users (`@login_required`). Returns active items by default. Librarians can retrieve archived items via `?include_archived=true` or `?archived=true`; member requests specifying archive parameters are rejected with HTTP 403 Forbidden. Results use deterministic ordering (`ORDER BY id ASC`).
  - `GET /api/items/<item_id>`: Authenticated users (`@login_required`). Active items are accessible to both Librarians and Members. Archived items are accessible to Librarians but return HTTP 404 Not Found to Members to prevent status probing.
  - `PATCH /api/items/<item_id>`: Restricted to Librarians (`@librarian_required`). Allows partial updates to `title`, `category`, and `code`. Enforces string types, non-empty whitespace-trimmed values, length boundaries, and unique code checks (allowing retention of current code). Disallows direct mutation of IDs, archive status, or timestamps.
  - `POST /api/items/<item_id>/archive`: Restricted to Librarians (`@librarian_required`). Checks for active or requested loans (`status IN ('requested', 'issued')`); if present, rejects with HTTP 409 Conflict. Performs soft-archiving (`is_archived = True`, `archived_at = now()`) while preserving all historical loans, events, and custodian relationships. Idempotent on repeated calls.
  - `POST /api/items/<item_id>/restore`: Restricted to Librarians (`@librarian_required`). Restores archived item to active status (`is_archived = False`, `archived_at = None`), re-enabling default catalogue visibility. Idempotent on repeated calls.
  - **Decoupled Lending Availability:** Item archival is strictly decoupled from lending availability. Item models contain no persisted `is_available` column; lending availability is dynamically evaluated from open loan records.
- **Bulk Item CSV Import Flow (`ItemImportService`):**
  - `POST /api/items/import`: Restricted strictly to Librarians (`@librarian_required`) with Flask-WTF CSRF protection. Accepts `multipart/form-data` with file payload under form key `file`.
  - **File-Level Validation:** Rejects non-.csv files (HTTP 400), missing file field (HTTP 400), empty filename (HTTP 400), empty files (HTTP 400), missing/duplicate/unexpected headers (HTTP 400), rows exceeding 5,000 (HTTP 400), and payload sizes exceeding 2 MB (HTTP 413) prior to database mutation.
  - **Savepoint-Isolated Partial Success:** Processes rows in sequential order. Each valid row is inserted inside a nested savepoint (`db.session.begin_nested()`). Unforeseen uniqueness collisions (e.g. concurrent code insertion) roll back only the individual savepoint and append to `errors`.
  - **Atomic Batch Commit:** All valid rows are persisted in a single outer database commit (`db.session.commit()`).
  - **Structured Import Response:** Always returns HTTP 200 for structurally valid files with `{total_rows, imported_count, failed_count, imported, errors}` sorted ascending by 1-based source CSV row numbers.
  - **Immediate Availability:** Imported items are created active (`is_archived = False`), unassigned (0 custodians), and immediately available in catalogue and lending endpoints.
- **Audit History & Loan Timeline Flow (`LoanService`, `ItemService`):**
  - `GET /api/loans/<loan_id>/timeline`: Authenticated endpoint (`@login_required`). Returns chronological event history (`ORDER BY created_at ASC, id ASC`). Librarians receive full audit history with actor email, actor role, and recorded librarian notes. Members receive event history only for their own loans (`borrower_id == current_user.id`), with staff contact information and internal notes redacted (`notes = None`, actor email omitted). Unowned loans return HTTP 404 Not Found to Members to eliminate resource existence enumeration.
  - `GET /api/items/<item_id>/loans`: Authenticated endpoint (`@login_required`). Returns item lending history ordered reverse-chronologically (`ORDER BY requested_at DESC, id DESC`). Librarians receive complete historical records across active and archived items. Members receive only their own borrowing history on active items (or archived items they previously borrowed). If an item is archived and a Member never borrowed it, HTTP 404 Not Found is returned to prevent catalogue enumeration.
- **Loan Export Flow (`LoanExportService`):**
  - `GET /api/loans/export`: Restricted strictly to Librarians (`@librarian_required`). Dynamically streams all currently issued loans (`status == 'issued'`) across active and archived items and all custodians.
  - **Relational Query:** Eagerly loads item and borrower in a single query via `joinedload(Loan.item)` and `joinedload(Loan.borrower)`, avoiding N+1 roundtrips.
  - **Deterministic Ordering:** Ordered by `due_date ASC`, then `id ASC`.
  - **Formula Injection Mitigation:** User-controlled text fields (`item_title`, `item_category`, `identifying_code`, `borrower_email`) starting with `=`, `+`, `-`, `@`, `\t`, `\r`, `\n` are prefixed with an apostrophe (`'`) for safe spreadsheet rendering.
  - **Download Delivery:** Returned with UTF-8 BOM, `Content-Disposition: attachment; filename="currently_issued_equipment_<date>.csv"`, and `Cache-Control: no-store`. Empty exports return HTTP 200 with headers only.
- **Custodian Management Flow (`CustodianService`):**
  - `POST /api/items/<item_id>/custodians`: Restricted to Librarians (`@librarian_required`). Assigns an eligible Librarian user as custodian for an equipment item. Validates item existence (active or archived) and user existence. Enforces role eligibility: only users with `role == 'librarian'` can be assigned (Member assignments are rejected with HTTP 400 Bad Request). Enforces composite uniqueness: duplicate assignments are rejected with HTTP 409 Conflict. Mutating operations acquire an exclusive row lock on the target item (`with_for_update()`).
  - `DELETE /api/items/<item_id>/custodians/<custodian_id>`: Restricted to Librarians (`@librarian_required`). Removes a specific custodian association. Validates item existence and association existence (returns HTTP 404 Not Found if the assignment does not exist). Deletes strictly the `item_custodians` association row; preserves the catalogue item, user account, loans, and audit records. Items may have zero custodians. Returns HTTP 204 No Content.
  - `GET /api/custodians`: Restricted to Librarians (`@librarian_required`). Retrieves all users with `role == 'librarian'` with dynamically calculated assignment metrics (`active_items_count`, `archived_items_count`, `total_items_count`). Uses database-level aggregation via `func.count(case(...))` to avoid N+1 queries. Includes Librarians with 0 assignments; strictly excludes Members. Ordered by user ID ascending.
  - `GET /api/custodians/<custodian_id>/items`: Restricted to Librarians (`@librarian_required`). Retrieves all items (active and archived) assigned to the specified custodian with dynamically derived lending availability. Returns 404 if user is nonexistent or not a Librarian. Eagerly evaluates open loans across retrieved items to eliminate N+1 queries. Ordered by item ID ascending.
  - `GET /api/items/<item_id>/custodians`: Restricted to Librarians (`@librarian_required`). Retrieves all Librarians assigned to an item with `id`, `email`, `role`, and `assigned_at`. Returns empty collection if item has no custodians; 404 if item does not exist. Ordered by user ID ascending.
  - **Catalogue Response Integration & Privacy Gating:** Catalogue listing (`GET /api/items`) and detail (`GET /api/items/<id>`) responses dynamically include assigned custodians (`[{"id": ..., "email": ...}]`) when queried by Librarians. In `GET /api/items`, custodians are batch-loaded in a single query across all returned item IDs to eliminate N+1 queries. For Members, `custodians` is omitted to prevent exposing internal staff contact information.
  - **Informational Responsibility Model & Loan Decoupling:** Custodianship is strictly informational, designating operational stewardship. It does not grant unique privileges or restrict existing Librarian capabilities; all Librarians retain global catalogue and lending oversight. Removing a custodian modifies only the `item_custodians` bridge row, leaving all active loans, historical records, and immutable audit events untouched.
- **Service domains:**
  - Authentication and accounts (`AuthService`)
  - Catalogue management (`ItemService`)
  - Loan management and lifecycle validation
  - Custodian assignments
  - Audit history
  - Overdue alerts
  - Bulk operations
  - Dashboard analytics

### Data Access Layer

- **Technology:** SQLAlchemy 2.1 via Flask-SQLAlchemy 3.1, PostgreSQL driver via Psycopg 3 (`psycopg[binary]`), Alembic migrations via Flask-Migrate 4.1.
- **Configuration & Integration:**
  - Extensions initialized in `app/__init__.py` using the application factory pattern (`db.init_app(app)`, `migrate.init_app(app, db)`).
  - Separate database targets: `DevelopmentConfig` defaults to `tallyo_dev` via `DATABASE_URL`; `TestingConfig` targets `tallyo_test` via `TEST_DATABASE_URL`.
  - Database connectivity verification utility (`app/db_check.py`) and Flask CLI command (`flask check-db`) executing `SELECT 1` without creating schema artifacts prematurely.
- **Migration & Integrity Strategy:**
  - Database changes are versioned using Flask-Migrate and Alembic (`backend/migrations/`).
  - PostgreSQL-specific constructs (partial unique index `uq_loans_one_open_per_item` on open loans, trigger-based audit immutability on `loan_events`) are codified directly in migration revisions.
  - Symmetrical `upgrade()` and `downgrade()` routines ensure zero-drift schema reproducibility.
- **Responsibility:** Models, relationships, queries, transactions, database constraints.
- **Constraint:** No generic repository abstraction. SQLAlchemy used directly through services.

### Database Layer

- **Technology:** PostgreSQL 16.
- **Responsibility:** Persistent source of truth. Constraints, partial unique indexes, triggers for audit immutability, transactions for consistency.

## Serving Strategy

### Production Serving (Single Origin)
- Flask serves the compiled React application directly from `frontend/dist`.
- Static files (JS, CSS, images under `frontend/dist/assets/`) are served directly.
- Non-API routes fallback to `frontend/dist/index.html` to support client-side React Router navigation and page reloads.
- **Strict API Isolation:** Unmatched routes starting with `/api` return a JSON 404 error and are never intercepted by the frontend HTML fallback.
- If the frontend has not been compiled, Flask returns a descriptive JSON 404 error informing the operator to run `npm run build`.

### Development Serving (Proxy Architecture)
- The Vite development server runs on `http://127.0.0.1:5173`.
- Vite's built-in development proxy forwards all `/api/*` traffic to the Flask backend running at `http://127.0.0.1:5000`.
- React components use relative API paths (e.g., `/api/health`), ensuring identical communication code across development and production environments without requiring CORS configuration.

## Security Architecture

- **Authentication Architecture:**
  - Standard session-based authentication managed by Flask-Login with secure HTTP-only cookies.
  - **Password Security:** Scrypt / PBKDF2 with SHA-256 via Werkzeug (`werkzeug.security.generate_password_hash` / `check_password_hash`). Passwords must be at least 8 characters. Password hashes are never exposed in JSON responses or API serialized models.
  - **Account Enumeration & Timing Side-Channel Defense:** Login endpoints return generic `401 Unauthorized: Invalid email or password.` for non-existent users, incorrect passwords, or unauthenticated requests. In addition, when an email is not found, a constant-time dummy password verification (`_DUMMY_PASSWORD_HASH`) is executed to ensure equal execution latency and eliminate timing-based user enumeration.
  - **Authentication Anti-Caching:** Blueprint-level `@auth_bp.after_request` guarantees `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` across all auth responses.
  - **Session Fixation Defense:** Active sessions are explicitly cleared (`session.clear()`) and CSRF tokens rotated upon login and logout.
  - **Public Registration Isolation:** Public registration (`POST /api/auth/register`) strictly allows creation of `member` role accounts. Any attempt to supply an unauthorized role is rejected with `403 Forbidden`. Librarian accounts can only be provisioned via the administrative CLI (`flask create-librarian`).

- **CSRF Protection Architecture:**
  - Global CSRF protection provided by Flask-WTF (`CSRFProtect`).
  - Dedicated endpoint `GET /api/auth/csrf` provides a signed token with cache-busting headers (`Cache-Control: no-store, no-cache, must-revalidate`).
  - Tokens are also rotated and returned upon `login` and `logout`.
  - State-changing API operations (`POST`, `PUT`, `PATCH`, `DELETE`) require the token via the `X-CSRFToken` request header.
  - Missing or invalid CSRF tokens trigger an application-level `CSRFError` handler returning a structured `400 Bad Request` JSON error.

- **Authorization & Role Separation (RBAC):**
  - Server-side role enforcement on every protected endpoint via lightweight, composable Python decorators (`app/utils/rbac.py`):
    - `@role_required(*allowed_roles)`: Verifies authentication (returns structured 401 JSON) and ensures `current_user.role in allowed_roles` (returns structured 403 JSON). Denies access by default.
    - `@librarian_required`: Explicit alias restricting endpoints to librarians.
    - `@member_required`: Explicit alias restricting endpoints to members.
  - Roles are strictly fetched from the server-side database record via Flask-Login's `user_loader`. Client-supplied request bodies, query parameters, or headers attempting to specify roles are completely ignored.
  - **Permission Matrix:**
    | Operation / Domain | Librarian | Member | Enforcement Level |
    |---|:---:|:---:|---|
    | Browse available items | Allowed | Allowed | Public / Authenticated |
    | Create, edit, archive, restore items | Allowed | Denied (403) | `@librarian_required` |
    | Assign / remove item custodians | Allowed | Denied (403) | `@librarian_required` |
    | Request loans | Denied (403) | Allowed | `@member_required` |
    | View own loans & permitted history | Allowed | Allowed | Resource Ownership |
    | View & manage all member loans | Allowed | Denied (403) | `@librarian_required` |
    | Issue loans directly / process returns | Allowed | Denied (403) | `@librarian_required` |
    | Mark loans as lost (triggers item archive) | Allowed | Denied (403) | `@librarian_required` |
    | CSV imports, exports & bulk returns | Allowed | Denied (403) | `@librarian_required` |
    | View loan details & timeline | Allowed | Own loans only (404 for others, notes/email redacted) | `@login_required` + ownership check |
    | View item loan history | Full history (active & archived) | Own loans on active/borrowed items (404 otherwise) | `@login_required` + ownership check |
    | View & dismiss overdue alerts | Allowed | Denied (403) | `@librarian_required` |
    | Administrative dashboard metrics | Allowed | Denied (403) | `@librarian_required` |

- **Resource Ownership Enforcement Strategy:**
  - Role-based authorization operates as the first gate (macro-authorization).
  - Domain service methods implement secondary resource-level ownership validation (micro-authorization):
    - When a Member requests loan details or personal history, the service validates that `loan.borrower_id == current_user.id`.
    - Access attempts to resources owned by another member are rejected with HTTP 403 Forbidden (or HTTP 404 to prevent resource existence enumeration).
    - Librarians bypass resource ownership checks for management operations, as their role entails system-wide oversight.

- **Session Cookies & Transport Hardening:**
  - Configured per environment (`SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE="Lax"`, `SESSION_COOKIE_SECURE=True` in production).
  - Global payload boundary: `MAX_CONTENT_LENGTH = 16 * 1024 * 1024` (16 MB) prevents memory exhaustion from oversized request bodies.
  - Baseline defensive headers: Application-wide `@app.after_request` handler attaches `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` to all API and static responses.

## Representative End-to-End Request Flow

The following sequence illustrates the lifecycle of an equipment loan — from initial member borrowing request, through librarian fulfillment, to return processing and audit logging:

```mermaid
sequenceDiagram
    autonumber
    actor Member as Member (Browser)
    actor Librarian as Librarian (Browser)
    participant Client as Fetch API Client
    participant Flask as Flask Controller (Blueprints)
    participant RBAC as RBAC & Auth Gate
    participant Svc as LoanService
    participant DB as PostgreSQL 16
    participant Trigger as trg_loan_events_immutable

    Note over Member,DB: 1. Member Submits Loan Request
    Member->>Client: Click "Request Equipment"
    Client->>Flask: POST /api/loans {item_id: 42} (with X-CSRFToken & Cookie)
    Flask->>RBAC: Evaluate session & @member_required
    RBAC-->>Flask: Authenticated Member (ID: 7)
    Flask->>Svc: LoanService.request_loan(user_id=7, data)
    Svc->>DB: BEGIN; SELECT * FROM items WHERE id=42 FOR UPDATE
    DB-->>Svc: Item locked & active
    Svc->>DB: INSERT INTO loans (item_id=42, borrower_id=7, status='requested')
    Svc->>DB: INSERT INTO loan_events (loan_id, actor_id=7, event_type='requested')
    Svc->>DB: COMMIT
    DB-->>Svc: Persisted atomically
    Svc-->>Flask: Loan record (status: 'requested')
    Flask-->>Member: 201 Created {loan: {...}}

    Note over Librarian,DB: 2. Librarian Issues Loan
    Librarian->>Client: Fill Due Date & Click "Issue Loan"
    Client->>Flask: POST /api/loans/10/issue {due_date: "2026-12-15"}
    Flask->>RBAC: Evaluate session & @librarian_required
    RBAC-->>Flask: Authenticated Librarian (ID: 2)
    Flask->>Svc: LoanService.issue_loan(loan_id=10, librarian_id=2, data)
    Svc->>DB: BEGIN; SELECT * FROM items WHERE id=42 FOR UPDATE
    Svc->>DB: SELECT * FROM loans WHERE id=10 FOR UPDATE
    Svc->>DB: UPDATE loans SET status='issued', due_date=..., issued_at=now()
    Svc->>DB: INSERT INTO loan_events (loan_id=10, actor_id=2, event_type='issued')
    Svc->>DB: COMMIT
    DB-->>Svc: Committed
    Svc-->>Flask: Updated loan
    Flask-->>Librarian: 200 OK {loan: {...}}

    Note over Librarian,DB: 3. Return Processing & Immutability Check
    Librarian->>Client: Click "Process Return"
    Client->>Flask: POST /api/loans/10/return {notes: "Good condition"}
    Flask->>Svc: LoanService.return_loan(loan_id=10, librarian_id=2, data)
    Svc->>DB: BEGIN; Lock item 42, then loan 10 FOR UPDATE
    Svc->>DB: UPDATE loans SET status='returned', returned_at=now()
    Svc->>DB: INSERT INTO loan_events (loan_id=10, actor_id=2, event_type='returned', notes='Good condition')
    Note over DB,Trigger: Database trigger enforces audit log cannot be modified or deleted
    DB->>Trigger: Check BEFORE UPDATE/DELETE on loan_events
    Trigger-->>DB: Passes (INSERT allowed)
    Svc->>DB: COMMIT
    DB-->>Svc: Persisted
    Svc-->>Flask: Loan returned; Item 42 dynamically available
    Flask-->>Librarian: 200 OK {loan: {...}}
```

## Concurrency and Row-Level Locking Strategy

To safeguard transactional integrity across concurrent catalogue and loan operations without external distributed locks or queue systems, Tallyo utilizes PostgreSQL pessimistic row-level locking:
1. **Mutating Catalogue Operations:**
   - In `ItemService.update_item`, `archive_item`, and `restore_item`, the target item record is fetched using `db.session.query(Item).filter_by(id=item_id).with_for_update().first()`.
   - This places an exclusive row lock (`SELECT ... FOR UPDATE`) inside the database transaction, preventing concurrent race conditions between item archival/modification and loan transactions (Module 5).
2. **Item-Level Locking for Loan Services (Module 5):**
   - Loan creation (`POST /api/loans`), direct issuance (`POST /api/loans/direct`), and loan transitions (`POST /api/loans/<id>/issue`, `return`, `lost`) acquire row-level locks on the target `Item` (`with_for_update()`) before validating availability or active loan constraints.
   - **Hierarchical Lock Order:** When an operation involves both an `Item` and a `Loan` (such as `POST /api/loans/<id>/issue`, `return`, `lost`), the system strictly acquires the lock on the `Item` row first, followed by the `Loan` row second. This uniform hierarchy eliminates circular wait conditions and database deadlocks.
   - Dual-layer protection: The row lock serializes operations in application transactions, and the database partial unique index (`uq_loans_one_open_per_item`) guarantees storage-level constraint enforcement.
3. **Atomic Audit Trail Recording:**
   - Loan creation and its corresponding initial `LoanEvent` (type: `requested`) are recorded within the same database transaction.
   - For direct loan creation (`POST /api/loans/direct`), both `requested` and `issued` events are created in the same transaction with identical timestamps but deterministic autoincrement ID ordering (`event1.id < event2.id`), with optional librarian notes associated exclusively with the `issued` event.
   - Loan return (`POST /api/loans/<id>/return`) and lost item reporting (`POST /api/loans/<id>/lost`) record corresponding `returned` and `lost` events atomically.
   - If event recording fails, the transaction is rolled back completely, leaving no orphan loan or item state mutations.
   - **Actor Identity & Immutability:** Actor ID is derived exclusively from the authenticated session (`current_user.id`) and cannot be spoofed. Immutability is enforced at the database layer via PostgreSQL trigger `trg_loan_events_immutable` prohibiting UPDATE across all columns (notes, actor_id, timestamps, event_type, loan_id) and DELETE.
   - **Referential Integrity Restraints:** Foreign key relationships on `loan_events.loan_id`, `loan_events.actor_id`, `loans.item_id`, and `loans.borrower_id` specify `ON DELETE RESTRICT`, preventing accidental cascade deletion of historical records.
   - **Operational Boundaries:** Database triggers intercept standard application operations and queries, but do not prevent table-level `TRUNCATE` (which requires table-level triggers or role permission restrictions) or administrative superuser overrides (`ALTER TABLE ... DISABLE TRIGGER ALL`). Hardware WORM storage is out of scope.
4. **Terminal State Integrity & Auto-Archival:**
   - Permitted transitions: `requested -> issued -> returned` or `requested -> issued -> lost`.
   - `returned` and `lost` are immutable terminal states; transitions directly from `requested` to `returned` or `lost` are rejected (400).
   - Marking a loan lost automatically archives the item (`item.archive()`) atomically. Restoring the item via the catalogue API preserves the historical lost loan and enables new requests.
   - Dynamic overdue calculation: `is_overdue` is dynamically calculated (`status == 'issued' AND due_date < now()`) during serialization without persisting redundant columns or enum values. Overdue loans remain eligible for return.
5. **Non-Blocking Read Operations:**
   - Read operations (`GET /api/items`, `GET /api/items/<id>`, `GET /api/loans`, `GET /api/loans/<id>`, `GET /api/loans/<id>/timeline`, `GET /api/items/<id>/loans`) execute standard non-locking `SELECT` statements (`db.session.get()`, `joinedload()`), maintaining high throughput and avoiding unnecessary lock contention.

## Loan Discovery, Search, Filtering, Sorting and Pagination Architecture (Module 8)

The loan listing endpoint (`GET /api/loans`) provides server-side discovery with multi-parameter filtering, case-insensitive search, allowlisted multi-field sorting, and windowed offset-based pagination:
1. **Query Builder Layer (`LoanService.build_loans_query`):**
   - Decoupled query construction from execution, establishing a reusable base query pattern.
   - Eagerly loads relational models via `joinedload(Loan.item)` and `joinedload(Loan.borrower)` to guarantee zero N+1 database queries during serialization.
2. **Multi-Parameter Filtering Criteria:**
   - `search` (string, max 100 chars): Case-insensitive partial matching across `Item.title` OR `User.email` using PostgreSQL `ILIKE`. Search terms have SQL wildcard characters (`%`, `_`, `\`) safely escaped to prevent wildcard injection and unintended table-wide matching. Empty strings or whitespace-only inputs are normalized to bypass filtering.
   - `status` (string, case-insensitive): Supports persisted loan statuses (`requested`, `issued`, `returned`, `lost`) and the derived filter `overdue`. Filtering by `issued` includes all currently issued loans (both on-time and overdue). Filtering by `overdue` translates to SQL `status == 'issued' AND due_date < reference_time`, returning only delinquent active loans while preserving their canonical stored status (`"issued"`) and setting serialized `is_overdue = True`. Invalid status values return HTTP 400 Bad Request.
   - `item_id` (integer): Filters loans associated with a specific catalogue item. Accessible for active and archived equipment. Non-integer, zero, or negative values return HTTP 400 Bad Request; nonexistent IDs return an empty list (`{"loans": []}`) with HTTP 200 OK.
   - `borrower_id` (integer): Filters loans by borrower. Librarians can filter by any valid borrower ID. Members remain strictly constrained to their own loans; passing another borrower's ID yields an empty list without leaking whether that borrower exists (anti-enumeration defense).
3. **Macro-Authorization & Ownership Enforcement:**
   - Scoping is enforced directly in SQL: if `current_user.role != "librarian"`, `query.filter(Loan.borrower_id == current_user.id)` is unconditionally appended to the query.
4. **Server-side Sorting (`sort_by`, `sort_order`):**
   - Supported sorting fields (explicit allowlist): `due_date`, `requested_at`, `status`. Arbitrary column interpolation is strictly prohibited.
   - Supported directions: `asc`, `desc`.
   - Default sorting: `requested_at` descending (`desc`).
   - Deterministic tie-breaker: `Loan.id` descending is applied as the secondary ordering clause across all queries.
   - Null-safe due date placement: `due_date` sorting explicitly specifies `NULLS LAST` in both ascending and descending order (`Loan.due_date.asc().nulls_last()` and `Loan.due_date.desc().nulls_last()`), ensuring loans without assigned due dates (e.g. requested state) never preempt dated active loans.
   - Status ordering: alphabetical ordering on stored status strings (`'issued'`, `'lost'`, `'requested'`, `'returned'`).
   - Invalid sort fields or directions return HTTP 400 Bad Request.
5. **Server-side Pagination and Total Counting (`page`, `page_size`):**
   - Implemented using PostgreSQL `LIMIT` and `OFFSET` through SQLAlchemy: `offset((page - 1) * page_size).limit(page_size)`.
   - Defaults: `page = 1`, `page_size = 20`. Page sizes are bounded between `MIN_PAGE_SIZE = 1` and `MAX_PAGE_SIZE = 100`.
   - Non-positive or malformed numeric parameters return HTTP 400 Bad Request.
   - Total matching records are calculated directly in PostgreSQL before LIMIT/OFFSET using `db.session.scalar(query.order_by(None).statement.with_only_columns(func.count(distinct(Loan.id))))`. This avoids counting duplicated rows from joins, suppresses eager loading overhead, and guarantees that total counts never expose unauthorized records.
   - Returns a structured envelope containing the `loans` collection and complete `pagination` metadata: `page`, `page_size`, `total`, `total_pages`, `has_next`, and `has_previous`. Pages requested beyond the available result set return an empty collection with accurate total metadata.
6. **Query Verification & Security Invariants (Batch 8.3):**
   - **SQL AND-Precedence over Search OR:** The macro-authorization filter `Loan.borrower_id == user_id` is applied as an independent `.filter()` call preceding the search condition. SQLAlchemy compiles multiple `.filter()` statements into `WHERE Loan.borrower_id = :id AND (Item.title ILIKE ... OR User.email ILIKE ...)`. The parenthesis grouping guarantees that OR-search conditions can never breach member ownership boundaries.
   - **SQL Injection Defense:** All search inputs, status filters, and IDs are strictly validated or parameterized. Client wildcards are escaped with backslashes (`\%`, `\_`), and search string injection attempts (e.g. `' OR 1=1 --`) are bound as literal string literals without dynamic query string interpolation.
   - **Constant-Query Scalability ($O(1)$ Database Trips):** Because related `Item` and `Borrower` entities are loaded via `joinedload`, serializing paginated loans executes exactly 2 queries (1 count query + 1 slice query) regardless of page size, eliminating N+1 queries.

## Overdue Alerts and Notification Badge Architecture (Module 9 - Batch 9.1)

The alert retrieval API provides real-time notification endpoints for administrative loan delinquency management:
1. **Endpoints and Role-Based Protection:**
   - `GET /api/alerts/overdue`: Returns active overdue loans and count.
   - `GET /api/alerts/overdue/count`: Returns the current badge count (`{"count": N}`).
   - Strictly restricted to Librarians using `@librarian_required`. Unauthenticated requests return HTTP 401; Members return HTTP 403 Forbidden to protect borrower lending privacy.
2. **Dynamic Overdue Identification:**
   - Active alerts are identified when `Loan.status == "issued"` AND `Loan.due_date < reference_time` (aware UTC).
   - Non-active loans (`requested`, `returned`, `lost`) are excluded directly in SQL. Returning or marking a loan as lost transitions its status away from `issued`, automatically removing its alert.
3. **Global Dismissal Anti-Join Filtering:**
   - Overdue loans that have been dismissed are recorded in `alert_dismissals`.
   - The query excludes dismissed loans using SQLAlchemy `~Loan.alert_dismissal.has()`, compiling to `NOT EXISTS (SELECT 1 FROM alert_dismissals WHERE loans.id = alert_dismissals.loan_id)`.
   - The anti-join leverages the unique index `ix_alert_dismissals_loan_id`, guaranteeing sub-millisecond execution.
   - Dismissals are per-loan (`loan_id`), not per-item or per-borrower; subsequent loans on the same equipment alert normally if overdue.
4. **Ordering & Tie-Breaking:**
   - Results are ordered by `Loan.due_date.asc()` (longest overdue first) with `Loan.id.asc()` as deterministic tie-breaker.
5. **Dynamic Duration Serialization & Immediate Deadline Visibility:**
   - Queries and duration calculations share a synchronized `reference_time: datetime` (aware UTC).
   - Response attributes: `loan_id`, `item_id`, `item_title`, `item_code`, `borrower_id`, `borrower_email`, `due_date`, `issued_at`, `days_overdue`, `overdue_duration_seconds`, and `overdue_duration`.
   - Loans overdue by less than 24 hours appear with `days_overdue = 0` and active duration (e.g., `"12 hours overdue"` or `"less than 1 hour overdue"`), ensuring immediate visibility without waiting for a full 24-hour cycle.
6. **Scalar Distinct Database Badge Count:**
   - The count endpoint executes `SELECT count(DISTINCT loans.id) FROM loans WHERE ...` via `db.session.scalar()` with zero model hydration in memory, providing an ultra-lightweight badge polling target.
7. **Alert Dismissal Creation Architecture (`POST /api/alerts/overdue/<loan_id>/dismiss`):**
   - **Access Control:** Restricted strictly to Librarians (`@librarian_required`). Enforces CSRF token verification on state-changing POST requests.
   - **Eligibility Verification:** Nonexistent loans return HTTP 404. For un-dismissed loans, verifies that current status is `issued` and `due_date < now()`; loans in `requested`, on-time `issued`, `returned`, or `lost` state return HTTP 409 Conflict.
   - **Idempotency & Retry Resilience:** If a dismissal record already exists for the loan, returns HTTP 200 OK immediately, preserving the original `dismissed_by_id` and `dismissed_at` timestamps without duplicate creation or record updates. Retries succeed even if the loan has subsequently reached a terminal status (`returned` or `lost`).
   - **Pessimistic Concurrency Hierarchy:** Locks `Item` first (`with_for_update()`), then `Loan` (`with_for_update()`), matching Tallyo's return/lost locking convention to prevent deadlocks. Catches database `IntegrityError` on concurrent inserts, rolling back the sub-transaction and recovering the existing record idempotently.
   - **Server-Derived Attribution:** Dismissing Librarian ID is extracted strictly from the authenticated session (`current_user.id`), and timestamps are generated server-side in UTC (`datetime.now(UTC)`). Client-supplied body attributes are ignored.
   - **Domain State Independence:** Dismissal only affects notification visibility (`alert_dismissals` table); it never mutates loan status, due date, overdue calculations, item availability, or audit events (`loan_events`).
8. **Zero Heavy Infrastructure:**
   - Evaluated dynamically in real-time. No background workers, Celery, cron jobs, WebSockets, or stored overdue status flags are utilized.

## Operations and Analytics Architecture (Session 4)

### CSV Item Import, Parsing and Validation (Module 10 - Batch 10.1)

The CSV import pipeline provides high-throughput, memory-bounded parsing and validation for bulk catalogue creation:
1. **In-Memory Streaming & Safety Boundaries:**
   - Content is processed in memory via Python's standard `csv.reader` over `io.StringIO` without writing files to local disk, mitigating path traversal and storage exhaustion vulnerabilities.
   - Resource limits: Maximum 2 MB upload size (`MAX_CSV_FILE_SIZE = 2 * 1024 * 1024`, returning HTTP 413) and maximum 5,000 data rows (`MAX_CSV_DATA_ROWS = 5000`, returning HTTP 400).
   - Encoding: Decodes transparently using `utf-8-sig`, automatically stripping UTF-8 Byte Order Marks (BOM) while supporting standard UTF-8. Null bytes (`\0`) and non-UTF-8 encodings fail fast.
2. **Column Contract & Order-Independence:**
   - Required headers are strictly allowlisted: `title`, `category`, and `identifying_code`.
   - Headers are normalized (whitespace stripped, lowercased). The pipeline maps columns dynamically via index lookup, permitting columns in any order.
   - Fails fast on file-level defects: missing headers, duplicate headers, or unexpected additional columns.
3. **Two-Tiered Error Architecture:**
   - **File-Level Errors:** Reject the file prior to row processing with HTTP 400 or HTTP 413 (empty file, invalid encoding, header defects, size/row limit breaches).
   - **Row-Level Errors:** Validate non-blank data rows independently, preserving exact 1-based source line numbers (`row: N`) and collecting all validation failures per row. Completely blank rows are ignored.
4. **Duplicate Identifying Code Detection:**
   - **Database Lookups:** Gathers all candidate codes from field-valid rows and performs a single batch query (`Item.code.in_(candidate_codes)`), checking both active and archived equipment simultaneously without N+1 roundtrips.
   - **In-File Duplicates:** Accepts the first otherwise-valid occurrence and rejects subsequent duplicate codes. An invalid earlier row does not reserve an identifying code against a later valid row.
5. **Decoupled Validation & Deferred Persistence:**
   - Batch 10.1 executes read-only validation, returning structured `{total_rows, valid_count, invalid_count, valid_rows, invalid_rows}` dictionaries with zero database insertions. Item persistence and endpoint routing are implemented in Batch 10.2.

### Bulk Loan Returns (Module 11 - Batches 11.1 & 11.2)

The bulk loan return pipeline provides transactional, high-concurrency check-in for multiple items in a single operation:
1. **Endpoint & Access Control:**
   - `POST /api/loans/bulk-return`: Restricted strictly to Librarians (`@librarian_required`) with Flask-WTF CSRF verification.
   - Unauthenticated requests return HTTP 401; Members return HTTP 403 Forbidden.
2. **Pre-Processing Request Sanitization:**
   - Validates JSON body against a strict allowlist (`loan_ids`, `notes`).
   - Enforces array of positive integers (`isinstance(x, int) and not isinstance(x, bool) and x > 0`) without duplicates, floats, booleans, or nulls.
   - Imposes a maximum batch limit of 100 loans (`MAX_BULK_RETURN_LIMIT = 100`).
   - Validates optional `notes` (max 1000 characters).
3. **Shared Return Execution & Locking Order:**
   - Reuses centralized `_execute_loan_return_step(loan_id, librarian_id, notes)` shared with individual returns.
   - Follows strict item-first pessimistic row locking (`Item` then `Loan` with `with_for_update()`) to eliminate deadlock risks.
   - Validates loan lifecycle status (`issued` required). Overdue and alert-dismissed loans remain eligible.
   - Transitions status to `returned`, records UTC `returned_at`, and appends immutable `LoanEvent` with `event_type="returned"`.
4. **Independent Per-Loan Transaction Isolation & Standardized Outcomes:**
   - Each loan executes within an isolated transaction. Valid returns commit immediately (`db.session.commit()`), releasing row locks in sub-millisecond time.
   - Domain validation failures roll back uncommitted changes (`db.session.rollback()`) and append structured failure outcomes.
   - Individual outcomes in the `results` array strictly preserve original request submission order:
     - `success`: `{"loan_id": ID, "outcome": "success", "status": "returned", "returned_at": ISO8601}`
     - `failed`: `{"loan_id": ID, "outcome": "failed", "error_code": CODE, "message": MSG, "status": STATUS}`
     - `unprocessed`: `{"loan_id": ID, "outcome": "unprocessed", "error_code": "PROCESSING_INTERRUPTED", "message": MSG}`
     - `unknown`: `{"loan_id": ID, "outcome": "unknown", "error_code": "OUTCOME_UNKNOWN", "message": MSG}`
   - Standardized machine-readable error codes: `LOAN_NOT_FOUND`, `INVALID_LOAN_STATUS`, `LOAN_ALREADY_RETURNED`, `RETURN_CONFLICT`, `RETURN_FAILED`, `PROCESSING_INTERRUPTED`, `OUTCOME_UNKNOWN`.
5. **Reconciled Overall Outcomes & Interrupted Processing Semantics:**
   - Completed processing (`outcome: "success"`, `"partial_success"`, or `"failed"`) returns HTTP 200.
   - Interrupted processing resulting from unexpected infrastructure/database failures returns HTTP 500 with `outcome: "interrupted"`, preserving earlier commits, reporting unattempted loans as `unprocessed`, withholding raw database stack traces, logging internal errors, and providing explicit advisory guidance to refresh state.
6. **Repeated Request Behavior & Idempotency Invariants:**
   - Re-submitting previously returned loans reports `outcome: "failed"` with `LOAN_ALREADY_RETURNED` without modifying historical `returned_at` timestamps, responsible librarian IDs, or creating duplicate audit events.
7. **Automatic Notification & Availability Synchronization:**
   - Transitioning loans to `returned` status automatically excludes them from active overdue alert queries (`GET /api/alerts/overdue` and count) via SQL status conditions.
   - Items with 0 remaining open loans become immediately available for new lending requests.

### Dashboard Analytics (Module 12 - Batch 12.1)

The dashboard provides real-time operational visibility for library staff:
1. **Endpoint & Access Control:**
   - `GET /api/dashboard/kpis`: Restricted strictly to Librarians (`@librarian_required`).
   - Unauthenticated requests return HTTP 401; Members return HTTP 403 Forbidden.
2. **KPI Calculation Architecture:**
   - All four KPIs are computed dynamically in PostgreSQL/SQLite without stored counters, materialized views, or analytics rollups:
     - `items_out`: Count of loans currently in `issued` status.
     - `overdue_items`: Count of loans in `issued` status with `due_date < ref_time` (aware UTC). Alert dismissals do not suppress or reduce this operational liability metric.
     - `returns_this_week`: Count of loans returned between Monday 00:00:00 UTC (inclusive) and next Monday 00:00:00 UTC (exclusive) using `returned_at`.
     - `total_items`: Total count of all catalogue records in `items` table, including active and archived items.
3. **Database Query Efficiency:**
   - Executes in exactly two database queries:
     - Query 1: Single combined SQL query using `coalesce(sum(case(...)), 0)` on `loans` table for `items_out`, `overdue_items`, and `returns_this_week`.
     - Query 2: Scalar count `SELECT count(items.id) FROM items` for total inventory.
   - Zero table scans or model instance hydration into application memory.

### Dashboard Breakdown Analytics (Module 12 - Batch 12.2)

Provides granular inventory and lifecycle distribution analytics:
1. **Endpoint & Access Control:**
   - `GET /api/dashboard/breakdowns`: Gated by `@librarian_required`.
   - Unauthenticated requests return HTTP 401; Members return HTTP 403 Forbidden.
2. **Loan Status Breakdown:**
   - Evaluates loans across all four schema statuses: `requested`, `issued`, `returned`, `lost`.
   - Deterministically ordered in lifecycle order, returning count 0 for absent statuses.
   - Overdue loans are counted within `issued`.
3. **Custodian Workload Distribution & Anti-Inflation Architecture:**
   - For each Librarian custodian, aggregates `total_items`, `active_items`, `archived_items`, and `items_out`.
   - Employs a pre-aggregated subquery (`SELECT item_id FROM loans WHERE status = 'issued'`) to join with `Item`, eliminating Cartesian join inflation from multiple historical returned loans on the same equipment.
   - Includes Librarians with 0 assignments (all zeroed counts).
   - Accurately tracks `unassigned_items` across the catalogue via index anti-join.
4. **Query Performance:**
   - Entire breakdown endpoint executes in exactly 3 targeted SQL queries.

### Dashboard Weekly Return Trends (Module 12 - Batch 12.3)

Provides chronological operational equipment return velocity over eight rolling calendar weeks:
1. **Endpoint & Access Control:**
   - `GET /api/dashboard/return-trends`: Protected by `@librarian_required`.
   - Unauthenticated requests return HTTP 401; Members return HTTP 403 Forbidden.
2. **Weekly Interval Calculation:**
   - Evaluates exactly 8 calendar weeks ending in the current week (indexes 0 to 7).
   - Week 7 represents the current, potentially incomplete week.
   - Week 0 represents the calendar week 7 weeks prior to the current week.
   - Monday 00:00:00 UTC marks the start of each weekly interval.
   - Response payload represents `week_start` (Monday `YYYY-MM-DD`) and `week_end` (inclusive Sunday `YYYY-MM-DD`).
3. **Database Query Efficiency & Cross-Dialect Portability:**
   - Computes all 8 weekly counts in a single database roundtrip using 8 conditional `coalesce(sum(case(...)), 0)` aggregations on `Loan.returned_at`.
   - Uses Python `timedelta` date boundaries to filter `returned_at >= overall_start AND returned_at < overall_end`, avoiding dialect-specific date truncation functions (`date_trunc` vs `strftime`).
   - Guarantees zero-return weeks are populated with `return_count: 0`.
   - Current week return count strictly matches `returns_this_week` in `GET /api/dashboard/kpis`.
4. **Data Scope:**
   - Returns on both active and archived items are included in historical trends.

### Session 4 Integration Architecture & Scalability Verification (Batch 12.4)

Session 4 integrates CSV operations (Module 10), bulk returns (Module 11), and dashboard analytics (Module 12) into a cohesive operational workflow:
1. **Dynamic Inventory & Operational State Sync:**
   - CSV item imports dynamically increment total catalogue inventory (`total_items` in `GET /api/dashboard/kpis`) upon partial or full completion.
   - Equipment loans issued from imported inventory immediately register in currently issued CSV exports (`GET /api/loans/export`), increment `items_out` KPI, appear under `issued` in loan status breakdowns, and increment `items_out` under assigned custodians.
   - Bulk returns (`POST /api/loans/bulk-return`) transition loans to `returned`, immediately restoring item availability (`is_available: true`), removing items from CSV exports, decrementing `items_out`, incrementing `returns_this_week`, and incrementing current-week return trend buckets.
2. **Database Query Efficiency & Anti-Inflation Guarantees:**
   - Zero stored counters, materialized views, or periodic background rollup jobs; all metrics derive dynamically from PostgreSQL indexed queries.
   - Subquery pre-aggregation (`SELECT item_id FROM loans WHERE status = 'issued'`) eliminates Cartesian join inflation from multiple historical loans on custodian-assigned equipment.
   - Return trend calculations construct 8 conditional `coalesce(sum(case(...)), 0)` expressions across rolling date boundaries in a single query ($O(1)$ database roundtrip).
3. **Role-Based Access Control & Read-Only Invariants:**
   - All dashboard endpoints (`/kpis`, `/breakdowns`, `/return-trends`) and CSV exports require Librarian role (`@librarian_required`); unauthenticated requests return 401, Member requests return 403 Forbidden.
   - Dashboard endpoints are strictly read-only and execute without modifying database records, altering session state, or generating audit events.

### Frontend Foundation & Design System (Finalized UI Redesign)

The frontend architecture implements Tallyo's finalized Colorful UI design system across all Librarian and Member interfaces:
1. **Visual Foundation & Tokens:**
   - Cool periwinkle-gray canvas (`#F3F5FA`) paired with crisp white `rounded-[24px]` surfaces (`#FFFFFF`), subtle `#ECEEF4` borders, and soft elevation.
   - Primary UI font: **Plus Jakarta Sans** (weights 400, 500, 600, 700).
   - Monospace font: **JetBrains Mono** for equipment identifying codes, serials, and timestamps.
   - Tabular numerals (`tabular-nums`) applied to KPI figures and numerical table cells for vertical alignment.
   - Primary actions use Royal Blue (`#2457F5`) and Dark Charcoal (`#1A1D23`) pill-shaped controls (`rounded-full`); the Dashboard features a lime-green gradient hero banner (`#C8F169` &rarr; `#DCF898` &rarr; `#F1F9DF`) with floating white KPI tiles and a matte-black (`#16181D`) Circulation Status summary card.
   - Brand assets (`frontend/public/tallyo-logo.png`, `favicon.ico`, `favicon-32x32.png`, `favicon-16x16.png`) are served consistently in the top navigation bar, mobile drawer, and browser tab.
2. **Component Architecture:**
   - `Header` & `Sidebar`: Top horizontal floating pill navigation bar on desktop (`lg+`) with dark charcoal active pills (`#1A1D23`), paired with a responsive off-canvas drawer (`Sidebar`) on mobile/tablet (`< lg`).
   - `Table`: Standardized 48px row heights, sentence-case sans-serif headers, monospace identifying code formatting, and soft hover highlighting.
   - `StatusBadge`: Pill-shaped pastel status badges (`Requested`, `Issued`, `Returned`, `Lost`, `Overdue`, `Available`, `Archived`) with dot indicators.
   - `Button`, `Input`, & `Modal`: Pill-shaped buttons, `rounded-xl` inputs with `#2457F5` focus rings, and `rounded-[24px]` accessible modal dialogs.

### Frontend Authentication & Protected Routing (Module 13 - Batch 13.2)

Establishes secure, session-authoritative frontend routing:
1. **Authentication State & Storage Policy:**
   - React Context (`AuthContext`) manages `user`, `role`, `isLoading`, and `networkError`.
   - Authoritative state is derived exclusively from Flask HTTP-only session cookies via `GET /api/auth/me`.
   - Zero tokens or credentials reside in `localStorage` or `sessionStorage`.
2. **CSRF Lifecycle Management:**
   - `apiClient` transparently handles CSRF token acquisition (`GET /api/auth/csrf`) and attaches `X-CSRFToken` to mutating HTTP verbs (`POST`, `PUT`, `DELETE`).
   - Synchronizes fresh tokens returned from `POST /api/auth/login` and `POST /api/auth/logout`.
3. **Route Protection Topology:**
   - `ProtectedRoute`: Evaluates active session and optional `allowedRoles`. Prevents flash of protected content during initial hydration via `isLoading` check. Redirects unauthenticated visitors to `/login` preserving target location. Redirects unauthorized roles (e.g. Member accessing `/dashboard`) to valid default landing pages (`/items`).
   - `PublicOnlyRoute`: Prevents authenticated users from seeing `/login` or `/register`, immediately directing Librarians to `/dashboard` and Members to `/items`.
4. **Form Usability & Validation:**
   - Form inputs bind explicit `<label>` IDs, autocomplete attributes (`email`, `current-password`, `new-password`), and accessible eye toggles.
   - Registration strictly provisions Member accounts and validates matching passwords prior to submission without sending confirmation fields to the backend.

### Role-Based Navigation & Nested Layout Integration (Module 13 - Batch 13.3)

Establishes a persistent application shell with strict role-based route separation:
1. **Nested Layout Hierarchy:**
   - `AuthenticatedLayout` acts as the persistent parent route layout wrapping an `<Outlet />`.
   - Navigating between operational pages swaps only child views without remounting the sticky top pill navigation bar (`Header`) or mobile drawer (`Sidebar`).
   - Public authentication routes (`/login`, `/register`) remain standalone and outside the shell.
2. **Role-Based Navigation Visibility:**
   - **Librarian (`role === "librarian"`):** Access to Dashboard (`/dashboard`), Equipment (`/items`), Loans (`/loans`), Custodians (`/custodians`), and Overdue Alerts (`/alerts`).
   - **Member (`role === "member"`):** Minimal, focused access to Equipment (`/items`) and My Loans (`/my-loans`).
   - Unauthorized attempts by Members to access Librarian routes redirect cleanly to `/items`.
   - Navigation links highlight parent items for nested paths (`/items/123` keeps `/items` active).
3. **Contextual Header & Account Controls:**
   - Displays the Tallyo logo and wordmark, role-scoped pill navigation, overdue alert bell (Librarians, with indicator dot when `overdueCount > 0`), dark charcoal user profile pill, and accessible logout button (`POST /api/auth/logout`).
4. **Mobile Navigation Ergonomics:**
   - Off-canvas drawer on screens `< lg` with dark backdrop, automatic closure on route change, Escape-key listener, and background scroll locking (`overflow: hidden`).
   - Responsive 404 Not Found page for invalid routes.

### Equipment Catalogue & Item Detail Architecture (Module 13 - Batch 13.4)

Implements the `/items` catalogue browsing interface and `/items/:itemId` detail view:
1. **Role-Based Dataset & Privacy Redaction:**
   - **Librarians:** Browse active and archived equipment via `include_archived` / `archived` toggles; view assigned staff custodians.
   - **Members:** View active equipment only (`is_archived: false`); internal custodian emails and administrative actions are completely redacted at both the API and UI levels.
2. **Search & Multi-Dimensional Filtering:**
   - Real-time client-side substring matching on `title` and monospaced `code`.
   - Dynamic category filter dropdown populated from active inventory categories.
   - Circulation availability filter (`all`, `available`, `unavailable`).
   - Filter reset and match counters (`tabular-nums`) displaying exact record counts.
3. **Structured Item Detail Presentation:**
   - Dedicated `/items/:itemId` view presenting monospaced identifying code, category, circulation status, archive timestamps, and assigned custodians (for Librarians).
   - Graceful 404 handling when navigating to nonexistent items or when a Member requests an archived item.

### Dashboard & Analytics Architecture (Module 13 - Batch 13.12)

Implements the `/dashboard` operational analytics surface and data visualizations:
1. **Parallel Multi-Endpoint Ingestion:**
   - Client requests `GET /api/dashboard/kpis`, `GET /api/dashboard/breakdowns`, and `GET /api/dashboard/return-trends` concurrently via `Promise.allSettled()`.
   - Isolates individual endpoint failures; a failure in breakdowns or trends does not block rendering of operational KPIs.
2. **Recharts Data Visualization:**
   - Incorporates `recharts` for 8-week return trends bar chart with zero superfluous animations (`isAnimationActive={false}`).
   - Custom high-contrast tooltip rendering exact UTC range boundaries and return totals with tabular numerals.
   - Distinct emerald bar fill for completed weeks and differentiated styling for the current in-progress week.
3. **Structured Distribution Visualizer:**
   - Segmented horizontal distribution visualizer displaying relative proportions and exact counts for `requested`, `issued`, `returned`, and `lost` loans.
   - Retains backend terminology and notes that overdue loans are counted under `issued`.
4. **Custodian Workload Distribution:**
   - Tabular presentation of equipment assignments per eligible Librarian (`total_assigned`, `active_items`, `archived_items`, `items_out`).
   - Distinct callout displaying unassigned equipment count with zero custodians.

## Deliberately Excluded

The following are explicitly out of scope unless authorized:

- Microservices or service decomposition
- Redis, message queues, or background workers
- Docker or container orchestration
- WebSocket or real-time features
- Optional assignment features (reservations, late fees, QR codes, email reminders, renewals, etc.)

---

*Status: Completed & Verified. Fully aligned with production implementation and all 10 mandatory assignment specifications.*
