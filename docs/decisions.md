# Engineering Decisions

## Decision 1: Layered Modular Monolith

**Context:** The application needs a backend, frontend, and database. The question is how to organize these components.

**Selected:** Layered monolith — single Flask backend with organized service layers, React SPA frontend, PostgreSQL database.

**Rejected alternatives:**
- **Microservices:** Excessive complexity for a small-organization tool with a 12-hour budget. No independent scaling requirements.
- **Server-rendered templates (Jinja2):** Would simplify deployment but limits interactivity for dashboard visualizations, bulk operations, and responsive UI. The assignment specifies React.

**Trade-offs:** A monolith is simpler to deploy and reason about, but all components share one process and scale together. Acceptable for the target scale.

## Decision 2: Session-Based Authentication over JWT

**Context:** The SPA needs authenticated API access.

**Selected:** Flask-Login with server-side sessions and session cookies.

**Rejected alternatives:**
- **JWT (stateless tokens):** Adds complexity (token refresh, secure storage, revocation) without benefit for a single-origin monolith. JWTs are better suited for distributed systems or third-party API access.
- **OAuth2 / third-party auth:** Unnecessary for internal organizational use with email/password requirements.

**Trade-offs:** Session-based auth requires server-side session storage (filesystem or database), but is simpler to implement, easier to revoke, and naturally secure with HttpOnly cookies. Flask-Login handles this well.

## Decision 3: Free-Text Categories

**Context:** Catalogue items have categories. The question is whether categories should be a managed entity (separate table with CRUD) or free-text.

**Selected:** Free-text string field on the items table. No separate categories table.

**Rejected alternatives:**
- **Separate categories table with foreign key:** Provides normalization and consistent naming, but adds an extra entity to manage, additional API endpoints, and UI complexity — none of which are required by the assignment.

**Trade-offs:** Free-text allows inconsistent naming (e.g., "Camera" vs "Cameras"). Acceptable given the small-organization context and the fact that categories aren't used for business logic enforcement.

## Decision 4: Flask-WTF for CSRF Protection

**Context:** State-changing API requests from the React SPA need CSRF protection.

**Selected:** Flask-WTF providing CSRF tokens via a dedicated endpoint. The SPA fetches a token and sends it with state-changing requests.

**Rejected alternatives:**
- **SameSite cookies + Content-Type / Origin checks only:** Simpler, but the project specification explicitly requires CSRF token protection and not reliance on cookie attributes alone.
- **Custom CSRF implementation:** Unnecessary when Flask-WTF provides a well-tested solution.

**Trade-offs:** Adds a dependency (Flask-WTF) and requires the SPA to manage token lifecycle. But provides standard, auditable CSRF protection.

## Decision 5: PostgreSQL Partial Unique Index for Loan Availability

**Context:** At most one open loan (requested or issued) may exist per catalogue item at any time. This must be enforced even under concurrent requests.

**Selected:** PostgreSQL partial unique index on `(item_id) WHERE status IN ('requested', 'issued')`, combined with application-level `SELECT FOR UPDATE` during loan creation.

**Rejected alternatives:**
- **Application-only validation:** Vulnerable to race conditions between concurrent requests. Two simultaneous requests could both pass the check and create conflicting loans.
- **Full table lock:** Too coarse. Would serialize all loan operations, not just those for the same item.
- **Separate availability boolean on items table:** Introduces a denormalized flag that could become inconsistent with actual loan data. Availability should be derived from loan records.

**Trade-offs:** The partial unique index is PostgreSQL-specific (not portable to SQLite), which is why we use a real PostgreSQL test database rather than SQLite for testing.

## Decision 6: Auto-Archive on Lost

**Context:** When a loan is marked as Lost, what happens to the catalogue item?

**Selected:** Automatically archive the item within the same transaction that marks the loan as Lost. The item can be restored if the equipment is recovered.

**Rejected alternatives:**
- **Leave item active:** An item whose equipment is lost would still appear as available, which is misleading.
- **Delete the item:** Violates the requirement to preserve loan history.
- **Manual archiving by librarian:** Adds an extra step that could be forgotten, leaving lost items in the active catalogue.

**Trade-offs:** Automatic archiving couples the loan Lost transition with catalogue state. A librarian must explicitly restore the item if found. This was confirmed as a business decision.

## Decision 7: Real PostgreSQL for Testing

**Context:** Backend tests need a database. SQLite is faster but doesn't support all PostgreSQL features used by the application.

**Selected:** Dedicated PostgreSQL test database with test isolation.

**Rejected alternatives:**
- **SQLite in-memory:** Faster test execution, but cannot verify partial unique indexes, PostgreSQL-specific date functions (`date_trunc`), or trigger-based audit immutability. Would give false confidence.

**Trade-offs:** Tests are slower and require a running PostgreSQL instance. But they verify actual production behavior, particularly for concurrency and constraint enforcement.

## Decision 8: Psycopg 3 Driver over Psycopg 2

**Context:** The application needs a PostgreSQL database driver for SQLAlchemy on Python 3.13 and Windows.

**Selected:** `psycopg` (v3) via `psycopg[binary]`.

**Rejected alternatives:**
- **`psycopg2` / `psycopg2-binary`:** Psycopg 2 is legacy; wheels can have compatibility gaps on newer Python versions (Python 3.13). Psycopg 3 is the modern default recommended by SQLAlchemy 2.0+.
- **`asyncpg`:** Unnecessary complexity since Flask is running synchronously and SQLAlchemy ORM standard session management works seamlessly with synchronous drivers.

**Trade-offs:** Connection strings use the `postgresql+psycopg://` URI scheme instead of `postgresql+psycopg2://`. Fully supported by SQLAlchemy 2.0+.

## Decision 9: Native Fetch API Client with Vite Development Proxy

**Context:** The React SPA needs to communicate with the Flask REST backend during development and in production.

**Selected:** A lightweight utility client around the browser's native `fetch()` API combined with Vite's development proxy (`/api` forwarded to `http://127.0.0.1:5000`).

**Rejected alternatives:**
- **Axios:** Adds an external dependency and bundle weight. Modern `fetch()` supports all required features (custom headers, JSON serialization, async/await, credentials handling).
- **Hardcoded absolute backend URLs:** Breaks across development, staging, and production environments. Requires CORS in development.

**Trade-offs:** Relative paths (`/api/...`) work consistently in development via Vite proxy and in production via Flask static serving without cross-origin configuration. Custom error class handles network vs HTTP error differentiation cleanly.

## Decision 10: Flask Single-Origin Static Serving with Strict API 404 Isolation

**Context:** Production deployments and final submission require serving the frontend SPA and backend API from a single origin, while supporting client-side routing (React Router) without corrupting API errors.

**Selected:** Flask serves `frontend/dist` static assets and falls back to `index.html` for non-API routes, but explicitly intercepts all unmatched `/api/*` routes and returns structured JSON 404 responses.

**Rejected alternatives:**
- **Catch-all returning `index.html` indiscriminately:** A common mistake in SPA backends where typos in API calls (e.g. `GET /api/helath`) return HTTP 200 with HTML text, causing JSON parse errors in API clients that are notoriously hard to debug.
- **Separate web server (Nginx/Caddy) reverse proxy:** Adds additional deployment and process management complexity contrary to the simple monolithic architecture.

**Trade-offs:** Requires an explicit route guard in Flask (`serve_frontend` checks `path.startswith('api')` and `app.errorhandler(404)` checks `request.path.startswith('/api')`), but completely eliminates accidental HTML leakage to API consumers.

## Decision 11: Dual Archive Tracking Pattern and BigInteger Primary Keys

**Context:** Requirement 2 dictates that catalogue items can be archived and restored, and excluded from default views without deleting associated loan history.

**Selected:**
1. **Dual archive tracking:** An indexed boolean `is_archived` (default `False`) paired with a nullable timestamp `archived_at` (`TIMESTAMPTZ`).
2. **BigInteger primary keys:** Standardizing on 64-bit integer identifiers across `users` and `items` in accordance with Supabase PostgreSQL best practices.
3. **Explicit foreign key indexing:** Adding an index on `item_custodians.user_id` to complement the composite primary key `(item_id, user_id)`.

**Rejected alternatives:**
- **Soft deletion via `deleted_at` only:** While common, querying `WHERE deleted_at IS NULL` performs poorer than boolean filtering on partial/B-tree indexes, and "archived" has distinct domain meaning from "deleted".
- **Separate archived items table:** Moving archived items to an archive table breaks foreign keys from historical loans and adds unnecessary schema duplication.
- **Standard 32-bit Integer PKs:** Prone to eventual sequence exhaustion in relational systems; modern Postgres best practices recommend `BigInteger`.

**Trade-offs:** Stores both a boolean flag and a timestamp (minor storage overhead), but optimizes read query speed for the dominant query pattern (active catalogue browsing) while preserving full auditability of when archival occurred.

## Decision 12: Partial Unique Index for Single-Active-Loan and Trigger-Based Audit Immutability

**Context:** Requirement 4 prohibits multiple open loans (`requested` or `issued`) on the same catalogue item simultaneously, even under concurrent requests. Requirement 9 requires loan audit history to be immutable at the database level.

**Selected:**
1. **Partial Unique Index:** A PostgreSQL partial unique index on `loans(item_id) WHERE status IN ('requested', 'issued')`.
2. **Trigger-Based Audit Immutability:** A PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `loan_events` raising an exception.

**Rejected alternatives:**
- **Application-only locking:** Vulnerable to race conditions or bugs where a code path bypasses locking.
- **Database permission revocation (REVOKE UPDATE, DELETE on loan_events):** Requires creating and managing multiple PostgreSQL database users/roles (e.g. read-write app user vs admin user), which complicates local development and migration execution.
- **Application-level soft delete flags for audit:** Fails Requirement 9's strict rule that audit records must not be modifiable or deletable by any user, including librarians.

**Trade-offs:** The partial unique index and trigger are PostgreSQL-specific features (confirming Decision 7 to use real PostgreSQL for testing), but provide rock-solid, declarative consistency that cannot be bypassed by concurrent API calls or application-level bugs.

## Decision 13: Alembic Migration-Managed Triggers for Audit Immutability

**Context:** Requirement 9 requires immutable audit history, and Batch 2.4 mandates a reproducible schema migration strategy. How should database triggers and custom functions be managed?

**Selected:** Embed trigger creation (`CREATE TRIGGER trg_loan_events_immutable`) and function definition (`CREATE OR REPLACE FUNCTION prevent_loan_events_modification`) directly within Alembic migration revision scripts using `op.execute()`. Include explicit symmetrical drop statements in `downgrade()`.

**Rejected alternatives:**
- **External unmanaged SQL scripts:** Running manual SQL scripts outside of Alembic leads to schema drift between development, testing, and production environments.
- **SQLAlchemy event listeners (`before_update`, `before_delete`):** Executed in Python client memory, not in the database engine. Can be bypassed by direct SQL queries, raw bulk operations, or psql sessions.

**Trade-offs:** Custom trigger DDL must be manually maintained inside migration scripts since Alembic's autogenerate detects tables and columns but not database triggers. This is documented and cleanly separated in revision `001_initial_schema.py`.

## Decision 14: Session-Based Cookie Authentication with Flask-Login and CSRF Cache Management

**Context:** Batch 3.2 requires implementing authentication APIs (`/register`, `/login`, `/logout`, `/me`, `/csrf`). The architecture specifies session-based cookies via Flask-Login rather than JWT or OAuth. State-changing requests must be protected against CSRF via Flask-WTF.

**Selected:**
1. Standard Flask session cookies with `HttpOnly` and `SameSite="Lax"`.
2. Session fixation defense: Explicitly clearing the session dict (`session.clear()`) on login and logout.
3. Explicitly invalidating Flask's request-cached CSRF token (`g.pop("csrf_token", None)`) when clearing the session before invoking `generate_csrf()`. This ensures that a new secret token is written into the fresh session rather than returning a stale token bound to the wiped session.
4. Returning the fresh CSRF token in both `/api/auth/csrf` and the JSON response of `login` and `logout`, allowing the frontend client to seamlessly sync its header state.

**Rejected alternatives:**
- **JWT (JSON Web Tokens):** Adds unnecessary complexity (token rotation, refresh tokens, blacklisting/revocation storage) for a monolithic single-origin architecture. Cookies handled by the browser are simpler and less prone to XSS credential theft when configured with `HttpOnly`.
- **Stateless Bearer Tokens:** Requires explicit client-side token storage (e.g. `localStorage`), creating vulnerabilities to cross-site scripting.

**Trade-offs:** Server-side sessions require session cookie maintenance and careful CSRF header handling (`X-CSRFToken`) on all mutating requests, but align with security best practices and project architecture.

## Decision 15: Strict Member-Only Public Registration and Role Isolation

**Context:** Requirement 1 dictates that only two roles exist (`member` and `librarian`). Public registration is intended only for borrowing members, while librarian accounts have privileged administrative powers.

**Selected:**
1. Public registration (`POST /api/auth/register`) strictly sets `user.role = "member"`.
2. Any client payload attempting to specify a different role (e.g., `{"role": "librarian"}`) is immediately rejected with `403 Forbidden` rather than silently ignored or accepted.
3. Librarian accounts can only be provisioned via an administrative CLI command (`flask create-librarian`).

**Rejected alternatives:**
- **Silently ignoring the `role` field on registration:** Masking an explicit privilege escalation attempt obscures malicious or misconfigured client requests. Explicitly rejecting unauthorized roles enforces security transparency.
- **Admin registration token/secret in payload:** Exposing an admin registration passcode in client-facing requests risks accidental leakage in frontend code or network traces. Administrative account creation belongs strictly out-of-band on the server CLI.

**Trade-offs:** Administrative onboarding requires CLI access to the server, which is the standard security model for single-organization operational tools.

## Decision 16: Lightweight Server-Side Decorators for Role-Based Access Control

**Context:** Batch 3.3 mandates role-based access control across two distinct roles (`librarian` and `member`). The solution must be reusable, server-enforced, independent of client requests, and return structured JSON 401/403 responses without introducing heavy RBAC frameworks.

**Selected:**
1. Custom route decorator `@role_required(*allowed_roles)` in `app/utils/rbac.py`.
2. Convenience aliases `@librarian_required` and `@member_required` supporting both `@decorator` and `@decorator()` syntax.
3. Strict reliance on `current_user.is_authenticated` and `current_user.role` from the database. Client-supplied headers, query parameters, or request body attributes claiming a role are ignored.
4. Deny-by-default: unauthenticated calls return 401; authenticated users lacking the required role return 403.

**Rejected alternatives:**
- **Third-party RBAC libraries (e.g., Flask-Principal, Flask-User):** Introduces unnecessary complexity, permission tables, and dependency bloat for a two-role application.
- **Frontend-only route gating:** Easily bypassed using standard HTTP clients (e.g. `curl`, Postman). Security must always be enforced on the backend.
- **Ad-hoc `if current_user.role != 'librarian'` checks inside view functions:** Causes logic duplication and increases the risk of omitting access checks on new endpoints.

**Trade-offs:** Requires writing Python decorator wrappers, but results in clean, declarative route definitions with centralized error handling.

## Decision 17: Interactive CLI-Only Librarian Account Provisioning

**Context:** Requirement 1 and Batch 3.3 specify that librarian accounts must be created securely without public registration endpoints or default hardcoded credentials.

**Selected:**
1. Administrative Flask CLI command: `flask create-librarian`.
2. Requires interactive terminal input with hidden password entry and password confirmation (`click.prompt(..., hide_input=True)`).
3. Plaintext passwords are not accepted as CLI arguments or flags (`--password`) to prevent credential leakage into shell history (`.bash_history`), process listings (`ps aux`), or logs.
4. Leverages existing security utilities for email validation, password length checks (>= 8 chars), and password hashing via Werkzeug (`scrypt`).
5. Explicitly assigns `role="librarian"` and handles database transactions safely with rollback on `IntegrityError` or `SQLAlchemyError`.

**Rejected alternatives:**
- **Default seed account (e.g., admin@tallyo.dev / admin123):** Poses a severe vulnerability if deployed without changing defaults.
- **CLI flag with plaintext password (`--password <pwd>`):** Exposes credentials in process tables and command history.
- **Public secret signup URL (`/api/auth/register-librarian?secret=...`):** Vulnerable to brute force and secret exposure in code repositories or environment logs.

**Trade-offs:** Initial system setup requires command-line access to the server, which is the expected standard for administrative provisioning in self-hosted enterprise systems.

## Decision 18: Constant-Time Dummy Password Verification for Timing Side-Channel Defense

**Context:** Batch 3.4 security review identified that `AuthService.authenticate_user()` returned immediately when a queried user did not exist, skipping expensive cryptographic password verification (`scrypt` / `pbkdf2`). This created a measurable latency difference (~1ms vs ~60ms) allowing attackers to enumerate valid email addresses.

**Selected:**
1. Generate a dummy salted password hash at module load (`_DUMMY_PASSWORD_HASH`).
2. If `user is None`, execute `verify_password(password, _DUMMY_PASSWORD_HASH)` before returning the generic error.
3. Equalizes execution timing profiles between nonexistent accounts and incorrect passwords without introducing complex background tasks.

**Rejected alternatives:**
- **Random sleep delays (`time.sleep`):** Unreliable, increases overall server latency, and fails to match CPU-bound cryptographic execution profiles.
- **Ignoring timing attacks:** Violates security review standards for authentication services.

**Trade-offs:** Adds ~50ms of CPU hashing time to failed login attempts on nonexistent accounts, but successfully closes the timing side-channel.

## Decision 19: Blueprint-Level Security Headers and Production Startup Validation

> [!NOTE]
> **Decision Revised in Decision 60 (Module 17):** In Batch 17.1, blueprint-only header scoping was identified as leaving non-auth API endpoints and static SPA responses without defensive headers. This approach was revised to implement an application-wide `@app.after_request` hook and global `MAX_CONTENT_LENGTH` ceiling.

**Context:** Authentication responses (including error messages, CSRF tokens, and user profile data) must never be cached by intermediate proxies, browser disks, or shared caches. Additionally, production environments must fail fast if secrets are missing.

**Selected:**
1. Implement an `@auth_bp.after_request` hook applying `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` uniformly across all authentication responses.
2. Hook `config_cls.init_app(app)` in `create_app()` so `ProductionConfig.init_app` enforces the presence of `SECRET_KEY` and `DATABASE_URL` upon application startup.

**Rejected alternatives:**
- **Manually setting headers on every route function:** Error-prone, brittle, and easily forgotten on error handlers or future routes.
- **Permitting fallback default secrets in production:** Severe vulnerability where accidental deployments run with default insecure keys.

**Trade-offs:** Minimal overhead in request processing while guaranteeing consistent security headers and fail-fast production startup validation.

## Decision 20: Catalogue Service Layer Architecture and Role-Gated Archive Visibility

**Context:** Batch 4.1 introduces catalogue creation (`POST /api/items`), catalogue listing (`GET /api/items`), and item detail (`GET /api/items/<id>`). The system must enforce role restrictions (only librarians can create items or view archived items), validate input types and length boundaries, and handle identifying code uniqueness.

**Selected:**
1. **Service Layer Isolation (`ItemService`):** Place validation, normalization, and database transaction rollback handling in `app/services/item_service.py`, keeping the Blueprint route handlers strictly focused on request parsing and response formatting.
2. **Role-Gated Archive Visibility:**
   - Listing: By default, queries filter `is_archived == False`. Librarians may pass `?include_archived=true` or `?archived=true`. If a Member attempts to pass archive parameters, the request is rejected with `403 Forbidden`.
   - Detail: If a Member requests an archived item ID, the service returns `404 Not Found` rather than `403 Forbidden`, preventing Members from probing for the existence of archived equipment.
3. **Decoupled Availability Concept:** In accordance with Requirement 2 and Requirement 4, item archival is strictly separated from lending availability. The `Item` table contains no mutable `is_available` flag; availability will be computed dynamically from open loan records in Module 5.

**Rejected alternatives:**
- **Persisting an `is_available` boolean on the `items` table:** Vulnerable to state synchronization drift between loan records and item flags during concurrent transactions.
- **Returning HTTP 403 when a Member queries an archived item by ID:** Discloses that the item ID exists in the system, leaking operational information.

**Trade-offs:** Returning 404 for archived items to members requires a role-aware check in `get_item_by_id`, but adheres to defense-in-depth principles.

## Decision 21: Open-Loan Archival Barrier and Soft-Archival Historical Integrity

**Context:** Batch 4.2 implements item editing (`PATCH /api/items/<id>`), archiving (`POST /api/items/<id>/archive`), and restoration (`POST /api/items/<id>/restore`). Requirement 2 dictates that catalogue items can be archived and restored without deleting associated loans or custodians. Additionally, an item cannot be manually archived while actively in use.

**Selected:**
1. **Open-Loan Archival Barrier:** Query the `loans` table before executing manual item archiving. If any loan exists for this item in `'requested'` or `'issued'` status, reject the request with `HTTP 409 Conflict`. Items can only be manually archived when all loans are in terminal states (`'returned'` or `'lost'`).
2. **Zero Cascading Deletions:** Use soft-archiving (`is_archived = True`, `archived_at = now()`) exclusively. No permanent deletion endpoint is implemented. Database foreign keys from `loans` and `item_custodians` point to `items.id` with `ondelete="RESTRICT"`, preventing accidental cascade drops.
3. **Partial Updates with Code Retention:** The `PATCH` endpoint accepts partial updates, allowing librarians to update `title` or `category` without triggering uniqueness errors on the existing `code`. If `code` changes, uniqueness is validated across all active and archived items.
4. **Idempotent Transitions:** Repeated calls to archive an already archived item or restore an already active item return `200 OK` with descriptive state messages rather than erroring.

**Rejected alternatives:**
- **Silently canceling or terminating open loans upon item archiving:** Destroys active borrower tracking and corrupts audit accountability. Open loans must be properly returned or marked lost before archiving.
- **Physical deletion (`DELETE /api/items/<id>`):** Violates Requirement 2 and corrupts historical audit trails.
- **Requiring full representation on updates (`PUT` only):** Forcing clients to provide unchanged fields increases race condition windows and unnecessary client payload size.

**Trade-offs:** Checking open loans adds a fast indexed query (`item_id` index on `loans`) prior to archival, but guarantees business process integrity.

## Decision 22: Item-Level Row Locking and Concurrency Protection for Mutations

**Context:** Batch 4.3 reviews catalogue endpoints in preparation for Module 5 (Loan Management). When multiple users or background operations concurrently attempt to request loans, issue loans, or archive items, race conditions (check-then-act) can cause inconsistencies (e.g., an item being archived while simultaneously being issued on loan, or double-booking an item).

**Selected:**
1. Apply explicit row-level locking (`SELECT ... FOR UPDATE` via `with_for_update()`) on all mutating operations in `ItemService` (`update_item`, `archive_item`, `restore_item`).
2. Establish the requirement that future loan services (Module 5) will acquire row-level locks on target `Item` records before checking availability or altering status.
3. Keep read-only queries (`get_item_by_id`, `list_items`) non-blocking (`db.session.get(Item, item_id)`), ensuring reads do not block on concurrent writes and writes do not lock read-only catalog browsing.

**Rejected alternatives:**
- **Relying solely on application-level checks without database locks:** Vulnerable to race conditions under concurrent requests where two requests check open loans before either commits.
- **Table-level locking (`LOCK TABLE items IN EXCLUSIVE MODE`):** Severe performance bottleneck that blocks all readers and writes across the entire catalogue.
- **External distributed locks (e.g., Redis Redlock):** Adds unnecessary architectural complexity and external dependencies violating technical constraints.

**Trade-offs:** `with_for_update()` introduces brief serialized locks on specific item rows during active transactions, but guarantees atomicity and consistency in PostgreSQL (and is fully compatible with SQLite in-memory tests).

## Decision 23: Pessimistic Row-Level Locking and Atomic Audit Trail for Loan Creation

**Context:** Batch 5.1 implements Member loan requests (`POST /api/loans`). The system must enforce that an item can never have more than one open loan (`requested` or `issued`), prevent race conditions (such as concurrent requests for the same item or requesting an item while it is being archived), and create an audit event.

**Selected:**
1. **Pessimistic Row-Level Locking:** In `LoanService.request_loan`, acquire an exclusive row lock on the target `Item` row using `db.session.query(Item).filter_by(id=item_id).with_for_update().first()` within the transaction prior to inspecting archive status or open loans.
2. **Dual-Layer Concurrency Defense:** Pair the row-level lock with PostgreSQL's partial unique index `uq_loans_one_open_per_item` on `(item_id) WHERE status IN ('requested', 'issued')`. If two concurrent requests race, the first locks the row and completes, while the second either reads the updated open loan and returns HTTP 409 Conflict gracefully, or trips the database partial unique index on commit and returns HTTP 409 Conflict without unhandled exceptions.
3. **Atomic Audit Trail Recording:** The initial `Loan` record (status: `requested`) and its corresponding `LoanEvent` (type: `requested`, actor: `current_user.id`) are inserted in the exact same database transaction. If audit event creation fails, the entire transaction is rolled back, guaranteeing zero partial or orphaned records.
4. **Anti-Enumeration Ownership Protection:** On `GET /api/loans/<loan_id>`, if an authenticated Member requests a loan belonging to another Member, return HTTP 404 Not Found instead of HTTP 403 Forbidden. This prevents malicious members from probing for the existence of other users' loans.

**Rejected alternatives:**
- **Application-only check without row locking:** Vulnerable to classic check-then-act race conditions where two simultaneous requests check availability and both proceed to insert.
- **Optimistic concurrency control with version column:** Excessive rollback and retry churn on high-demand catalogue items.
- **Returning HTTP 403 on cross-member loan access:** Leaks whether a given loan ID exists.

**Trade-offs:** Brief transaction serialization on the specific `Item` row under contention, but guarantees absolute integrity with zero external infrastructure.

## Decision 24: Dynamic Catalogue Availability Derived from Open Loan Records

**Context:** The catalogue retrieval endpoints (`GET /api/items` and `GET /api/items/<id>`) must inform users whether an equipment item is available for borrowing. Requirement 2 and Requirement 4 mandate that availability must not be stored as a redundant column on the `items` table, while Requirement 8 dictates avoiding N+1 queries and exposing borrower information.

**Selected:**
1. **Single-Query Availability Lookup in Listings:** In `ItemService.get_items`, retrieve all item IDs with active open loans (`requested` or `issued`) using a single indexed query (`db.session.query(Loan.item_id).filter(Loan.status.in_(["requested", "issued"])).all()`). Availability is computed in-memory per item: `is_available = (not item.is_archived) and (item.id not in open_loan_item_ids)`.
2. **Individual Item Availability:** In `ItemService.get_item_by_id`, execute a single fast `EXISTS` check on open loans for that item ID.
3. **Zero Data Desynchronization:** Eliminates the possibility of state drift between a persisted item flag and actual loan records.
4. **Privacy Preservation:** Catalogue responses expose only boolean `is_available: true/false`, never leaking borrower identities or active loan details to browsing members.

**Rejected alternatives:**
- **Persisting an `is_available` boolean column on `items`:** Vulnerable to desynchronization when loans are requested, issued, returned, or marked lost across concurrent transactions.
- **Querying open loans in a loop per item:** Creates an N+1 query performance bottleneck.

**Trade-offs:** Adds one lightweight index query on catalogue listings, but ensures 100% data consistency and eliminates N+1 latency.

## Decision 25: Hierarchical Lock Ordering and Atomic Dual-Audit for Direct Loan Issuance

**Context:** Batch 5.2 introduces loan issuance (`POST /api/loans/<id>/issue`) and direct walk-in loan creation (`POST /api/loans/direct`). To prevent deadlocks between concurrent item operations and loan transitions, a strict lock acquisition hierarchy must be established. Additionally, direct loan issuance must produce a complete, unbroken audit trail without committing an intermediate requested state.

**Selected:**
1. **Hierarchical Lock Ordering:** Always acquire locks in the strict sequence `Item` first (`Item WITH FOR UPDATE`), then `Loan` second (`Loan WITH FOR UPDATE`). This uniform order across both catalogue mutations and loan operations eliminates circular wait conditions and database deadlocks.
2. **Atomic Dual-Audit for Direct Loans:** In `LoanService.create_direct_loan`, insert the loan directly in `issued` status, and insert two sequential `LoanEvent` audit records (`requested` then `issued`) within the same transaction. The events share identical timestamps but possess strictly increasing autoincrement IDs (`event1.id < event2.id`), with `Loan.events` relationship sorted by `(created_at.asc(), id.asc())`.
3. **End-of-Day Due Date Disambiguation:** When clients supply a date-only due date (`YYYY-MM-DD`), the backend interprets it as `23:59:59 UTC` of that date rather than `00:00:00 UTC`, granting borrowers until the end of the specified calendar day before overdue evaluation triggers.
4. **Member Role Borrowing Restriction:** Enforce on the server that only accounts with the `member` role can be designated as borrowers on direct loans; Librarian accounts cannot be assigned as borrowers.

**Rejected alternatives:**
- **Committing a temporary `requested` loan to the database then updating it to `issued`:** Exposes an invalid intermediate state to concurrent readers and duplicates transactions.
- **Interpreting date-only due dates as midnight `00:00:00 UTC`:** Causes same-day issuances to become immediately overdue or invalid upon creation.
- **Unordered locking:** Vulnerable to PostgreSQL deadlocks under concurrent requests.

**Trade-offs:** Requires generating two audit event rows during direct creation, but maintains 100% audit compliance and historical continuity.

## Decision 26: Terminal Loan State Integrity, Automatic Lost-Item Archival, and Dynamic Overdue Computation

**Context:** Batch 5.3 completes the core lending lifecycle transitions (`POST /api/loans/<id>/return` and `POST /api/loans/<id>/lost`) and introduces overdue calculation. The system must guarantee terminal loan state integrity, prevent double returns or invalid state transitions, handle lost equipment safely, and avoid stale persisted overdue flags.

**Selected:**
1. **Strict Permitted State Transitions:** Loans strictly follow `requested -> issued -> returned` or `requested -> issued -> lost`. State transitions from `requested` directly to `returned` or `lost` are rejected with HTTP 400. Once a loan reaches a terminal state (`returned` or `lost`), it cannot be transitioned further (subsequent attempts return HTTP 409 Conflict if attempting the same terminal transition, or HTTP 400 if attempting a different transition).
2. **Atomic Lost-Item Archival:** Marking a loan as lost automatically sets `item.is_archived = True` and records `archived_at` on the associated `Item` in the exact same transaction, accompanied by an immutable `lost` LoanEvent.
3. **Catalogue Restoration Decoupled from Historical Loans:** If a lost item is subsequently recovered, a Librarian restores it via the existing `POST /api/items/<id>/restore` endpoint. The historical loan remains immutably in `lost` status, while the item becomes immediately available for new requests (`is_available = True`).
4. **Overdue Calculation on the Fly:** `is_overdue` is computed dynamically (`status == 'issued' AND due_date < now()`) during serialization and is never persisted as a database column or status enum. Requested, Returned, and Lost loans are never overdue, and overdue loans remain eligible for return.

**Rejected alternatives:**
- **Persisting an `is_overdue` column:** Requires background cron jobs or polling daemons that introduce race conditions, state drift, and desynchronization.
- **Mutating historical loan status when restoring an item:** Corrupts the historical audit trail of the lost loan.
- **Allowing returns on requested loans:** Violates physical custody invariants (an item cannot be returned if it was never issued).

**Trade-offs:** Dynamic overdue computation requires evaluating the due date at request time, but completely eliminates synchronization bugs and daemon dependencies.

## Decision 27: Multi-Layer Concurrency Defense via Hierarchical Pessimistic Row Locking and Storage-Level Partial Unique Indexes

**Context:** Batch 5.4 completes Module 5 by verifying concurrent loan lifecycle operations. Shared lending systems are vulnerable to race conditions such as simultaneous member requests on a single piece of equipment, racing walk-in creations, duplicate issuances, simultaneous return and lost reports, and race conditions between item archival and loan creation.

**Selected:**
1. **Strict Hierarchical Pessimistic Locking:** Acquire row-level locks exclusively in the fixed order `Item` first (`Item WITH FOR UPDATE`), then `Loan` second (`Loan WITH FOR UPDATE`). This uniform sequence across catalogue and loan services eliminates circular wait conditions and prevents database deadlocks.
2. **PostgreSQL Partial Unique Index:** Invariant enforcement at the storage layer: `uq_loans_one_open_per_item` (`UNIQUE (item_id) WHERE status IN ('requested', 'issued')`) physically prohibits multiple open loans for any equipment item, serving as an absolute safety net even under extreme load or concurrent race windows.
3. **Application Exception Handling:** The application layer catches database `IntegrityError` from partial unique index violations and maps them to HTTP 409 Conflict with meaningful client messages ("Item currently has an open loan and is unavailable."), ensuring clean transaction rollbacks with zero unhandled 500 errors.
4. **Deterministic Multi-Threaded Verification:** Concurrency verification using `threading.Barrier` and `concurrent.futures.ThreadPoolExecutor` tests:
   - Simultaneous member requests -> exactly one 201 Created, one 409 Conflict.
   - Simultaneous direct creations -> exactly one 201 Created, one 409 Conflict.
   - Simultaneous issuance -> exactly one 200 OK, one 409 Conflict.
   - Simultaneous return and lost reports -> exactly one terminal transition (200 OK), one rejected (400 Bad Request).
   - Simultaneous item archival and loan requests -> mutually exclusive serialization; no archived item acquires an open loan.

**Rejected alternatives:**
- **Relying solely on application-level checks without row locks:** Subject to check-then-act race conditions where both concurrent requests read `is_available = True` before either inserts.
- **Table-level locking (`LOCK TABLE loans`):** Severe throughput bottleneck that serializes all loan operations across the entire catalogue rather than isolating locks to the contested equipment item.
- **Distributed locks (Redis / Redlock):** Adds external infrastructure complexity, network latency, and operational failure modes that are unnecessary for a centralized relational database.

**Trade-offs:** Holding row-level locks briefly serializes concurrent transactions on the specific contested equipment item, but guarantees 100% database integrity and zero conflicting state transitions.

## Decision 28: Immutable Audit Trail Integrity, Session-Derived Actor Identity, and Standardized Librarian Notes

**Context:** Requirement 3 mandates an append-only audit trail recording every equipment loan state change with timestamps, actor IDs, and optional librarian notes. Batch 6.1 consolidates audit recording across all loan operations to ensure non-repudiation, tamper-resistance, and accurate attribution.

**Selected:**
1. **Session-Derived Actor Identity:** The `actor_id` on all `LoanEvent` records is strictly derived from the authenticated session (`current_user.id`) and cannot be overridden by client request bodies. This preserves clear accountability and separates the borrower from the actor performing operations (e.g. librarian issuing or returning a loan).
2. **Transactional Atomicity:** Audit event recording participates directly in the parent loan transaction (`LoanService.record_event`). The recording helper does not independently commit transactions; if an audit event insertion fails, the entire business operation rolls back, preventing un-audited loan mutations.
3. **Standardized Librarian Notes:** Notes are accepted exclusively on authorized Librarian operations (`POST /issue`, `POST /direct`, `POST /return`, `POST /lost`). Notes are optional, validated as strings up to 1000 characters, whitespace-normalized, with empty or whitespace-only inputs stored as `None`. Valid multiline notes are preserved with interior newlines. Member loan requests cannot record notes (`notes = None`).
4. **Direct Loan Event Sequencing:** For direct walk-in loan creation, both `Requested` and `Issued` events are inserted within the same transaction with identical timestamps but strictly increasing autoincrement IDs (`event1.id < event2.id`), with librarian notes associated exclusively with the `Issued` event.
5. **Defense-in-Depth Immutability:**
   - Application layer: Zero APIs or service methods exist to update or delete `LoanEvent` rows.
   - Database layer: PostgreSQL trigger `trg_loan_events_immutable` unconditionally rejects UPDATE and DELETE queries.
   - Referential integrity: Foreign keys on `loan_id` and `actor_id` specify `ON DELETE RESTRICT`, preventing accidental cascade deletion of audit history.

**Rejected alternatives:**
- **Asynchronous / background audit recording via message queues:** Introduces message loss risks, out-of-order event ingestion, and eventual consistency delays.
- **Client-supplied actor timestamps:** Susceptible to clock skew, deliberate tampering, and retroactive record falsification.
- **Separate notes-editing endpoint:** Violates audit immutability by allowing post-hoc alteration of historical records.

**Trade-offs:** Storing audit events synchronously in the parent transaction adds a minor write latency per state transition, but guarantees 100% audit consistency with zero orphan records.

## Decision 29: Role-Based Audit Timeline Visibility, Notes Redaction, and Archived Item Lending History Access

**Context:** Requirement 3 mandates timeline retrieval and item lending history. The system must prevent unauthorized disclosure of internal staff notes and librarian contact information to borrowing members, while ensuring members retain access to their legitimate borrowing history on archived or lost equipment without exposing the general existence of unborrowed archived catalogue items.

**Selected:**
1. **Timeline Role-Based Redaction:** In `GET /api/loans/<id>/timeline`, Librarians receive full actor metadata (`id`, `email`, `role`) and librarian notes. Members receive their own loan's lifecycle progression and actor `role` (e.g. `role: "librarian"`), but internal librarian notes and staff email addresses are strictly redacted (`notes: null`, email omitted).
2. **Enumeration Prevention via HTTP 404:** Access attempts by Members to other Members' loan timelines or another Member's item loan history return HTTP 404 Not Found rather than HTTP 403 Forbidden, preventing attackers from probing valid loan or item IDs.
3. **Archived Item Lending History Gating:** In `GET /api/items/<id>/loans`, Librarians can inspect all historical loans on archived items. A Member can inspect their own historical loans on an archived item if they previously borrowed it; if the Member has no borrowing history on that archived item, the endpoint returns HTTP 404 Not Found, preserving catalogue privacy.
4. **Query Efficiency and Ordering:** Timelines use `created_at ASC, id ASC` leveraging composite index `ix_loan_events_timeline(loan_id, created_at)`. Item loan histories use `requested_at DESC, id DESC` leveraging the index on `loans.item_id`. Both eager-load related models (`joinedload`) to eliminate N+1 queries.

**Rejected alternatives:**
- **Exposing internal librarian notes to borrowing members:** Leaks confidential administrative remarks regarding equipment condition, damage, or user behavior.
- **Returning HTTP 403 on inaccessible loans or archived items:** Leaks whether an ID corresponds to an existing resource in the system.
- **Client-side timeline filtering:** Transmits confidential data over the network and relies on untrusted clients to redact it.

**Trade-offs:** Applying role-based filtering in service queries requires slightly differentiated serialization logic, but ensures robust zero-trust data protection.

## Decision 30: Audit Immutability Enforcement Scope, Referential Restraints, and Operational Boundaries

**Context:** Batch 6.3 completes Module 6 and Session 2 by verifying the database-level immutability mechanism, referential integrity restraints, and audit trail consistency. We must clearly define the technical scope of the immutability mechanism, its referential boundaries, and its realistic operational limits.

**Selected:**
1. **Multi-Column UPDATE and DELETE Prohibition:** The PostgreSQL trigger `trg_loan_events_immutable` unconditionally raises an exception on ANY `UPDATE` or `DELETE` attempt on `loan_events`, protecting notes, actor identities, timestamps, event types, and loan associations.
2. **Referential Restraint Boundaries:** Foreign keys on `loan_events.loan_id`, `loan_events.actor_id`, `loans.item_id`, and `loans.borrower_id` all utilize `ON DELETE RESTRICT`. Parent entities cannot be deleted while referenced by audit records.
3. **Realistic Operational Boundaries:**
   - PostgreSQL row-level triggers (`BEFORE UPDATE OR DELETE FOR EACH ROW`) do not intercept `TRUNCATE` operations. In PostgreSQL, `TRUNCATE` does not fire row-level `DELETE` triggers; preventing `TRUNCATE` requires table-level `BEFORE TRUNCATE` triggers or, preferably, revoking `TRUNCATE` privileges from standard application database roles.
   - Database-level triggers protect against application-level operations and standard database users, but do not protect against privileged superusers who execute administrative DDL commands (e.g. `ALTER TABLE loan_events DISABLE TRIGGER ALL`). Hardware WORM storage or external cryptographic ledger immutability is out of scope.
4. **Defense-in-Depth Layering:**
   - Application layer: The backend exposes zero mutating routes or service functions for audit events, ensuring that normal application connections can neither update nor delete audit history.
   - Database layer: Triggers prevent direct SQL update/delete operations, and `RESTRICT` foreign keys prevent cascading deletion.

**Rejected alternatives:**
- **Relying solely on application-level immutability:** Vulnerable to direct database connections, scripts, or accidental administrative queries.
- **Claiming absolute tamper-proof storage:** Inaccurate engineering assertion; software triggers cannot prevent superuser DDL or filesystem tampering.
- **Cascading deletion on loans (`ON DELETE CASCADE`):** Highly dangerous pattern that would silently destroy the audit trail if a loan record were deleted.

**Trade-offs:** Immutability triggers require database-level migration maintenance, but provide robust multi-layered protection against accidental or unauthorized modification of historical records.

## Decision 31: Informational Custodian Model, Librarian Role Invariants, and Archived Item Custodian Management

**Context:** Requirement 5 mandates that catalogue items can have assigned librarian custodians. We must establish whether custodianship alters user permissions, which user roles are eligible, how duplicate associations are prevented, and whether archived items can maintain custodian assignments.

**Selected:**
1. **Informational Responsibility Model:** Custodianship represents operational accountability and equipment stewardship (e.g. inventory checks, maintenance), rather than authorization segmentation. Being a custodian does not grant additional capabilities beyond standard Librarian rights, nor does it restrict other Librarians from performing catalogue edits, loan issuance, or returns on that item.
2. **No Custodian Role Fragmentation:** We do not introduce a third `custodian` user role. System roles remain strictly `librarian` and `member`. Any user with `role == 'librarian'` is eligible to become a custodian; members are strictly prohibited (`role == 'member'` returns HTTP 400 Bad Request).
3. **Many-to-Many Relational Cardinality:**
   - An item can have zero, one, or multiple custodians.
   - A librarian can be custodian for multiple items.
   - Items can have all custodians removed (no minimum custodian retention rule).
4. **Archived Equipment Stewardship:** Custodians can be assigned or removed on both active and archived items. When an item is archived or marked lost, its custodian assignments are preserved intact. When restored, assignments remain active.
5. **Transactional Integrity & Concurrency:**
   - Modifying custodian assignments acquires an exclusive row lock on the target item (`with_for_update()`).
   - Duplicate assignments are prevented at both the application level and the database level (composite PK on `item_custodians(item_id, user_id)`), returning HTTP 409 Conflict.
   - Deletion removes only the association record; the Librarian account, Item, Loans, and Audit events remain strictly preserved.

**Rejected alternatives:**
- **Separate "Custodian" role:** Would unnecessarily segment user permissions and require complex permission hierarchies when all librarians are already trusted staff.
- **Exclusive single-custodian restriction:** Unrealistic for shared facilities where multiple staff members oversee labs or audiovisual kits.
- **Cascading user or item deletion upon custodian removal:** Extremely dangerous; removing an assignment must only remove the many-to-many bridge row.

**Trade-offs:** Managing custodians through an association table requires managing composite relationships, but provides maximum operational flexibility without modifying the core role authorization system.

## Decision 32: Database-Level Custodian Assignment Aggregation, Batch Catalogue Relationship Loading, and Member Privacy Redaction

**Context:** Requirement 5 requires dedicated custodian listing with assignment counts, retrieval of items per custodian, and displaying custodians on catalogue items. We must avoid N+1 queries, avoid persisting redundant count columns, and prevent exposing staff contact information to borrowing members.

**Selected:**
1. **Dynamic Database Aggregation (`GET /api/custodians`):** Instead of storing redundant item counts on user records or executing separate count queries for each Librarian, `CustodianService.get_custodians` executes a single aggregated query with conditional counting (`COUNT(CASE WHEN items.is_archived = false THEN 1 END)`). This accurately computes active, archived, and total assignment counts in one query ($O(1)$ database trips) while including librarians with zero assignments.
2. **Batch Catalogue Loading (`GET /api/items`):** In the catalogue listing endpoint, when accessed by a Librarian, assigned custodians are loaded via a single batch join on `item_custodians.c.item_id.in_(item_ids)` and `users`. Custodians are mapped to item dictionaries in Python memory, completely eliminating N+1 query overhead.
3. **Role-Based Member Privacy Redaction:** Custodianship information is included exclusively in catalogue responses accessed by Librarians (`user_role == 'librarian'`). For Members (`user_role == 'member'`), `custodians` is omitted from both listing and detail responses to prevent harvesting of staff email addresses or operational metadata.
4. **Availability Calculation on Custodian Items:** When retrieving items assigned to an individual custodian (`GET /api/custodians/<id>/items`), derived availability is evaluated dynamically using a single query for open loan IDs, mirroring the standard catalogue availability contract.

**Rejected alternatives:**
- **Persisting `active_items_count` on `User` table:** Causes denormalization anomalies, requires triggers or distributed increments, and introduces sync bugs on item archival or restoration.
- **Executing count queries per librarian (N+1):** Degrades API throughput linearly with the number of staff members.
- **Exposing custodian contact details to members:** Violates role-based privacy principles by leaking internal staff emails to general members.

**Trade-offs:** Conditional aggregation requires careful SQL group-by syntax, but delivers maximum query performance and data consistency with zero schema overhead.

## Decision 33: Informational Stewardship Invariant, Loan Decoupling, and Dynamic Classification Stability

**Context:** Batch 7.3 completes Module 7 by verifying custodian functionality, invariant enforcement, and interaction with catalogue and loan lifecycles. We must establish whether custodian removal impacts equipment loans and verify the stability of dynamic assignment metrics.

**Selected:**
1. **Loan Decoupling & Historical Non-Interference:** Custodian assignment and removal operate strictly on the many-to-many bridge table `item_custodians`. Removing a custodian leaves active loans, loan statuses, borrowers, and immutable `loan_events` audit records completely unaffected.
2. **Global Librarian Operational Authority:** In accordance with the informational stewardship model, custodian assignment conveys caretaking responsibility rather than exclusive access control. A Librarian who is not assigned as custodian to an item retains full authority to issue, return, or mark lost loans on that equipment.
3. **Dynamic Classification Stability:** Custodian assignment counts (`active_items_count`, `archived_items_count`) dynamically adapt to catalogue transitions (`POST /archive` and `POST /restore`) in real time through SQL conditional counting without batch jobs, background tasks, or persisted count columns.
4. **Storage-Level Composite Uniqueness:** Verified that the composite primary key `(item_id, user_id)` on `item_custodians` independently rejects duplicate assignment attempts at the database level (`IntegrityError`), providing complete protection against race conditions.

**Rejected alternatives:**
- **Restricting loan operations exclusively to assigned custodians:** Would paralyze operations in multi-staff facilities when a designated custodian is unavailable.
- **Cascading loan cancellation upon custodian removal:** Extremely destructive and invalidates patron loan obligations.

**Trade-offs:** Decoupling custodians from lending logic requires maintaining clear conceptual boundaries in documentation, but ensures high operational flexibility and robust lending continuity.

## Decision 34: Server-Side Loan Search Parameterization, Derived Overdue Querying, and Borrower Filter Gating

**Context:** Requirement 6 requires searching loans by item title and borrower email, and filtering by status, item, and borrower. We must establish how partial search is safely executed in PostgreSQL, how the derived `overdue` status interacts with persisted statuses, how anti-enumeration is enforced on borrower filtering, and how query construction is decoupled for subsequent sorting and pagination.

**Selected:**
1. **Unified Loan Listing Endpoint (`GET /api/loans`):** Rather than introducing a separate `/search` endpoint, existing loan listing is extended with optional query parameters (`search`, `status`, `item_id`, `borrower_id`).
2. **Safe ILIKE Wildcard Escaping:** Free-text searches on `Item.title` OR `User.email` use parameterized `ILIKE` with manual escaping of SQL wildcard metacharacters (`%`, `_`, and `\`) via backslash escapes (`escape="\\"`). Inputs are capped at 100 characters (`MAX_SEARCH_LENGTH = 100`) to prevent heavy wildcard evaluation, and whitespace-only queries are ignored.
3. **Derived Overdue vs Persisted Status:**
   - The `status` filter supports persisted statuses (`requested`, `issued`, `returned`, `lost`) and the virtual status `overdue`.
   - `status=issued` queries `Loan.status == 'issued'`, returning all currently checked-out equipment, including those past their due date.
   - `status=overdue` filters by `Loan.status == 'issued' AND Loan.due_date < reference_time`, returning only delinquent loans while preserving their canonical stored status `"issued"` and exposing `is_overdue = True` in serialized output.
4. **Role Scoping & Member Anti-Enumeration on Borrower Filter:**
   - Librarians can pass any `borrower_id` to inspect that patron's loan history.
   - For Members, ownership filtering (`Loan.borrower_id == current_user.id`) is always enforced in SQL. If a Member supplies `?borrower_id=<other_id>`, the query adds the filter resulting in zero rows (`{"loans": []}` with HTTP 200 OK), completely preventing user enumeration or confirmation of other account IDs.
5. **Decoupled Base Query Construction (`build_loans_query`):** `LoanService.build_loans_query` constructs and validates the filtered SQLAlchemy query with joined eager loading (`joinedload(Loan.item)`, `joinedload(Loan.borrower)`). This cleanly separates query construction from result execution, preparing the query builder for direct reuse by Batch 8.2 (sorting and windowed pagination) without code duplication.

**Rejected alternatives:**
- **Separate `/api/loans/search` endpoint:** Breaks REST conventions and duplicates macro-authorization logic.
- **Unescaped wildcard search:** Allows users to pass `%` or `_` to trigger expensive full-table sequence matching.
- **Returning 403 Forbidden when a Member filters by another `borrower_id`:** Confirms to an attacker that the targeted user ID exists in the system.
- **Persisting `overdue` as a stored status column:** Violates Decision 5 and introduces synchronization lag.

**Trade-offs:** Server-side parameterized search requires careful string sanitization and join joins, but protects the database and ensures consistent data presentation across all user roles.

## Decision 35: Offset-Based Pagination Envelope, Allowlisted Multi-Field Sorting with Null-Safe Due Dates, and Join-Safe Total Counting

**Context:** Requirement 6 requires sorting loans by due date, request date, and status, as well as pagination with total counts and page metadata. We must establish the sorting allowlist, tie-breaking strategy, placement of null due dates, pagination strategy, total count query design, and response schema compatibility.

**Selected:**
1. **Allowlisted Direct SQL Sorting:**
   - Supported fields are strictly allowlisted: `due_date`, `requested_at`, and `status`. Arbitrary client strings are rejected with HTTP 400 Bad Request to eliminate SQL injection vectors.
   - Supported directions are `asc` and `desc` (default: `desc`).
   - Default sort: `requested_at` descending (`Loan.requested_at.desc()`).
   - Secondary tie-breaker: `Loan.id.desc()` is unconditionally appended as the secondary ordering clause across all queries to ensure deterministic row ordering across identical values.
   - Null-Safe Due Date Placement: When sorting by `due_date`, `NULLS LAST` is explicitly applied in both ascending (`Loan.due_date.asc().nulls_last()`) and descending (`Loan.due_date.desc().nulls_last()`) orders, ensuring unissued loans (due date NULL) always appear at the end of the list rather than preempting active loans.
   - Alphabetical Status Ordering: Stored status values are sorted alphabetically (`'issued'`, `'lost'`, `'requested'`, `'returned'`).
2. **Offset-Based Windowed Pagination (`LIMIT` / `OFFSET`):**
   - Standard pagination using SQLAlchemy `.offset((page - 1) * page_size).limit(page_size)`.
   - Defaults: `page = 1`, `page_size = 20`. Page size is capped at 100 (`MAX_PAGE_SIZE = 100`) and bounded at 1 (`MIN_PAGE_SIZE = 1`).
   - Validates that `page` and `page_size` are positive integers, returning HTTP 400 Bad Request on zero, negative, malformed, or out-of-bounds values.
   - Only the requested slice of loans is fetched from PostgreSQL; entire datasets are never loaded into application memory.
3. **Join-Safe Database Total Counting:**
   - Total matching records are computed via `db.session.scalar(query.order_by(None).statement.with_only_columns(func.count(distinct(Loan.id))))`.
   - Stripping `ORDER BY` and utilizing `distinct(Loan.id)` ensures optimal execution and prevents duplicate counting caused by relational joins to `items` and `users`.
   - The total count query respects all macro-authorization and active search/filter criteria, guaranteeing that members never see total counts reflecting unauthorized records.
4. **Structured Response Metadata Envelope:**
   - Enriches the response with a top-level `pagination` object (`page`, `page_size`, `total`, `total_pages`, `has_next`, `has_previous`).
   - Preserves top-level `"loans": [...]` key, maintaining full backwards compatibility with existing consumers and integration tests.
   - Empty result sets return `total = 0`, `total_pages = 0`, `has_next = False`, `has_previous = False`.

**Rejected alternatives:**
- **Cursor-based (keyset) pagination:** Excessive complexity for the current organizational volume; prevents arbitrary page jumps (e.g. jumping directly to page 5).
- **Client-side pagination / in-memory slice:** Loads all records into Python heap, degrading memory and bandwidth as historical records accumulate.
- **SQLAlchemy standard `query.count()`:** Can trigger subquery wrapping with unnecessary join loading.
- **Placing NULL due dates first in descending sort (PostgreSQL default):** Causes unissued requested loans to clutter the top of overdue/due-date inspection lists.

**Trade-offs:** Offset-based pagination experiences latency degradation at extreme offsets ($N > 100,000$), but provides straightforward random-access navigation and simple client integration at Tallyo's target operating scale.

## Decision 36: Loan Discovery Security Invariants, Constant-Query Relational Serialization, and 100x Scalability Mitigations

**Context:** Batch 8.3 completes Module 8 by conducting query efficiency, security, and functional verification across loan discovery APIs. We must verify that multi-field OR-search cannot bypass member ownership scoping, verify SQL injection immunity, confirm that paginated responses avoid N+1 queries, and document database scalability mitigations at 100x scale.

**Selected:**
1. **Parenthesized Macro-Authorization Precedence:**
   - In `LoanService.build_loans_query`, ownership scoping (`Loan.borrower_id == user_id`) for non-librarians is applied as a distinct filter before search predicates.
   - SQLAlchemy compiles this into `WHERE loans.borrower_id = :user_id AND (Item.title ILIKE ... OR User.email ILIKE ...)`. The explicit parenthesization guarantees that OR-search conditions can never breach tenant isolation or allow members to discover another member's loans.
2. **Parameterized Search Literal Immunity:**
   - Client-provided search inputs are escaped using `escape_like_string()` and passed as bound parameters to SQLAlchemy's `.ilike(pattern, escape="\\")`.
   - Injection payloads (such as `' OR 1=1 --` or SQL statement terminators) are safely treated as literal characters, preventing SQL injection and unexpected table-wide sequence scans.
3. **Constant Query Count ($O(1)$ Database Trips):**
   - Verified via SQLAlchemy engine event listeners that `LoanService.get_loans` executes exactly 2 queries (1 count query + 1 slice query) regardless of whether `page_size` is 5, 20, or 100.
   - Eager relationship joins (`joinedload(Loan.item)`, `joinedload(Loan.borrower)`) hydrate parent entities in the initial query, eliminating N+1 roundtrips during `.to_dict()` serialization.
4. **100x Scalability Mitigations:**
   - Evaluated query execution plans at 100x volume (~100,000 historical loans). Identified that while existing B-tree indexes (`ix_loans_borrower_id`, `ix_loans_item_id`, `ix_loans_status`, `ix_loans_due_date`) optimize filtered range lookups, substring matching (`ILIKE '%...%'`) will trigger sequential table scans at large volumes. Recommended introducing PostgreSQL `pg_trgm` GIN indexes if search latency increases at scale, while keeping the current schema unchanged for the target small-organization workload.

**Rejected alternatives:**
- **Prematurely adding `pg_trgm` GIN indexes in this batch:** Adds index maintenance overhead and disk consumption without justification at current dataset sizes.
- **Switching to keyset pagination prematurely:** Keyset pagination prevents arbitrary page jumps (e.g. jumping directly to page 5 in an administrative table), which is required by the UI specification.

**Trade-offs:** Retaining B-tree indexes and offset pagination keeps schema complexity low and satisfies all current performance requirements, while establishing clear mitigation pathways for future scale.

## Decision 37: Dynamic Overdue Alert Generation, Anti-Join Dismissal Filtering, and Badge Count Query Strategy

**Context:** Requirement 7 and Batch 9.1 mandate active overdue alert retrieval and notification count badges for Librarians. We must establish how active alerts are identified, how dismissed alerts are excluded, how duration metrics are computed, how badge counts are aggregated efficiently, and how role boundaries and re-alerting invariants are maintained.

**Selected:**
1. **Dynamic Overdue Identification:**
   - A loan generates an active alert if and only if `status == 'issued'` and `due_date < reference_time` (aware UTC).
   - Loans in `requested`, `returned`, or `lost` status are excluded at the SQL level.
   - Overdue status is strictly computed dynamically at query time; no persistent `is_overdue` column or asynchronous scheduler is introduced.
2. **SQL Anti-Join Dismissal Filtering:**
   - Dismissals are stored globally in `alert_dismissals` linked via foreign key `loan_id`.
   - Active queries exclude dismissed loans using SQLAlchemy `~Loan.alert_dismissal.has()`, compiling to `NOT EXISTS (SELECT 1 FROM alert_dismissals WHERE loans.id = alert_dismissals.loan_id)`.
   - Utilizing the unique index `ix_alert_dismissals_loan_id`, PostgreSQL executes an optimal index anti-join in sub-millisecond time.
   - Dismissals are strictly per-loan (`loan_id`), not per-item or per-borrower; subsequent loans on the same equipment alert normally if overdue.
3. **Reference Time Synchronization and Duration Serialization:**
   - Query filters and duration computations share a single synchronized `reference_time: datetime` (aware UTC), eliminating race conditions between filtering and serialization.
   - Durations are calculated relative to `due_date`: `days_overdue = delta.days`, `overdue_duration_seconds = int(delta.total_seconds())`, and humanized `overdue_duration`.
   - Loans overdue by less than 24 hours appear with `days_overdue = 0` and active duration (e.g., `"12 hours overdue"`), ensuring immediate visibility upon deadline expiration.
4. **Ordering Strategy:**
   - Sorted by `Loan.due_date.asc()` (longest overdue first) with `Loan.id.asc()` as deterministic secondary tie-breaker.
5. **Scalar Distinct Database Badge Count:**
   - `GET /api/alerts/overdue/count` executes `db.session.scalar(select(func.count(distinct(Loan.id))).select_from(Loan)...)` returning `{"count": N}` directly from SQL without hydrating model instances into Python memory.
6. **Strict Role-Based Authorization:**
   - Both endpoints are gated with `@librarian_required`. Unauthenticated requests return HTTP 401; Members return HTTP 403 Forbidden to protect borrower lending privacy.

**Rejected alternatives:**
- **Asynchronous background worker (Celery/Cron) updating persistent alert records:** Introduces synchronization lag, background service complexity, and stale state anomalies.
- **Python-level filtering of dismissals:** Loading all overdue loans and filtering in memory wastes database bandwidth and memory as records grow.
- **Per-item dismissal persistence:** Suppressing alerts at the item level would incorrectly suppress future overdue loans on the same equipment.

**Trade-offs:** Dynamic querying evaluates deadlines at request time, requiring index utilization on `status` and `due_date`, but eliminates asynchronous cache invalidation risks and guarantees 100% consistency.

## Decision 38: Global Alert Dismissal Idempotency, Concurrency Handling, and Notification-Domain State Separation

**Context:** Requirement 7 and Batch 9.2 mandate overdue alert dismissal for Librarians (`POST /api/alerts/overdue/<loan_id>/dismiss`). We must establish the architectural boundaries between lending domain state and notification visibility, design the transaction concurrency model, and define idempotent request handling.

**Selected:**
1. **Strict Notification-Domain Separation:**
   - Dismissal represents a notification display preference and does not alter core loan lifecycle state.
   - Dismissing an alert does not alter `Loan.status` (remains `'issued'`), does not alter `Loan.due_date`, does not resolve the overdue condition (`Loan.is_overdue` remains `True`), does not change item availability, and does not record a `LoanEvent` audit record.
   - Dismissed loans remain fully visible in standard loan listings, overdue searches (`GET /api/loans?status=overdue`), and future dashboard analytics.
2. **Global Single-Record Dismissal & Strict Idempotency:**
   - Dismissals are stored globally in `alert_dismissals` linked via foreign key `loan_id` with a database-level unique constraint (`uq_alert_dismissals_loan_id`).
   - Repeated dismissal requests for an already dismissed loan succeed with HTTP 200, returning the existing record and preserving the original `dismissed_by_id` and `dismissed_at` timestamps without modification.
   - Retry attempts remain successful (HTTP 200) even if the previously dismissed loan has subsequently been Returned or marked Lost.
3. **Pessimistic Concurrency & Item-First Lock Hierarchy:**
   - Adheres to Tallyo's established lock order: `Item` row lock (`with_for_update()`) acquired first, followed by `Loan` row lock (`with_for_update()`), preventing deadlocks with concurrent `return_loan` or `mark_loan_lost` operations.
   - Re-checks dismissal existence under lock to prevent redundant work.
   - Graceful race condition recovery: if a concurrent request inserts an `AlertDismissal` record just prior to commit, the resulting `IntegrityError` is caught, the transaction safely rolled back, and the existing record retrieved and returned as an idempotent HTTP 200 success.
4. **Server-Derived Identity and UTC Timestamping:**
   - Dismissing Librarian identity is strictly derived from the authenticated session (`current_user.id`).
   - Dismissal timestamp is generated exclusively on the server in UTC (`datetime.now(UTC)`). Client-supplied request bodies attempting to override these values are strictly ignored.
5. **Per-Loan Re-Alerting Semantics:**
   - Dismissal records are keyed to `loan_id`, not `item_id`. When a dismissed loan is returned and the item is re-issued under a subsequent loan, the new loan generates an alert normally if it becomes overdue.

**Rejected alternatives:**
- **Adding an `overdue_dismissed` status to `loans.status`:** Violates the loan lifecycle state machine, breaks active/open loan constraints, and conflates lending state with UI notification preferences.
- **Recording dismissals as `LoanEvent` audit rows:** Overdue alert dismissals are transient operational actions, not legal/physical custody changes.
- **Per-librarian dismissal tables:** Unnecessary complexity for Tallyo's shared equipment management model; all librarians share the same overdue operational queue.

**Trade-offs:** Storing dismissals in a separate `alert_dismissals` table requires an anti-join query for active alerts, but cleanly decouples notification tracking from physical lending operations and avoids database row bloat on `loans`.

## Decision 39: In-Memory CSV Streaming, Two-Tiered Validation Boundary, and In-File Duplicate Non-Reservation Strategy

**Context:** Requirement 8 and Batch 10.1 mandate bulk CSV item import capability with strict validation rules. We must establish the parsing engine, memory and file upload boundaries, encoding support, error differentiation (file-level vs row-level), and duplicate detection mechanics across database and intra-file scopes.

**Selected:**
1. **Standard Library In-Memory Stream Processing:**
   - Utilizes Python's standard `csv.reader` over `io.StringIO` in memory.
   - Prohibits heavy analytical dependencies (e.g. Pandas) and avoids writing uploaded files permanently to the server disk, mitigating path traversal and residual data leakage.
   - Enforces configurable resource bounds: maximum 2 MB file size (HTTP 413 Payload Too Large) and maximum 5,000 data rows (HTTP 400 Bad Request).
2. **Transparent UTF-8 and BOM Normalization:**
   - Decodes bytes using `utf-8-sig`, cleanly stripping UTF-8 Byte Order Marks (`\ufeff`) if present while supporting standard UTF-8. Non-UTF-8 encodings fail fast with HTTP 400 Bad Request. Rejects null bytes (`\0`) to prevent C-parser truncation vulnerabilities.
3. **Strict Column Contract and Order-Independent Mapping:**
   - Required headers are strictly allowlisted: `title`, `category`, and `identifying_code`.
   - Headers are normalized (whitespace stripped, lowercase). Columns are resolved dynamically via index mapping, allowing headers in arbitrary order.
   - Fails fast on file-level defects: missing headers, duplicate headers, or unexpected additional columns.
4. **Two-Tiered Error Architecture (File-Level vs Row-Level):**
   - File-level errors (empty file, invalid encoding, missing/extra headers, size/row limit breaches) reject the file immediately with HTTP 400/413 before any database queries.
   - Row-level errors validate rows independently, recording exact 1-based source line numbers (`row: N`) and collecting all validation failures per row without failing the entire batch. Completely blank rows are ignored.
5. **Single-Batch Database Conflict Lookup & In-File Non-Reservation:**
   - Candidate codes from valid rows are queried against PostgreSQL in a single batch lookup (`Item.code.in_(candidate_codes)`), checking both active and archived items simultaneously without $N$ database roundtrips.
   - In-file duplicate detection accepts the first otherwise-valid occurrence and rejects subsequent duplicates.
   - Crucially, an earlier row that is invalid for field errors (e.g. empty title) does *not* reserve its identifying code, allowing a subsequent valid row with the same code to be accepted.
6. **Separation of Validation from Persistence:**
   - Batch 10.1 performs read-only parsing and validation, returning structured `{total_rows, valid_count, invalid_count, valid_rows, invalid_rows}` dictionaries with zero database insertions or mutations. Persistence is deferred to Batch 10.2.

**Rejected alternatives:**
- **Third-party Pandas or Polars libraries:** Introduces multi-megabyte binary wheels and excessive memory overhead for standard CSV operations.
- **Temporary disk spooling (`tempfile`):** Requires disk cleanup hooks, file permission management, and introduces disk exhaustion / path traversal attack vectors.
- **Row-by-row database uniqueness queries ($N+1$ lookups):** Degrades latency as CSV row counts increase.

**Trade-offs:** In-memory parsing consumes process memory proportional to file size, but bounding file sizes at 2 MB ensures peak memory consumption stays well under 10 MB per import.

## Decision 40: CSV Item Import Partial Success and Savepoint Transaction Isolation

**Context:** Requirement 8 mandates bulk CSV item import with partial-success policy where valid items are committed even if other rows fail validation or concurrent collision. We must define the transaction strategy, error boundary, recovery model, and API response contract.

**Selected:**
1. **Outer Transaction with Row-Level Savepoint Isolation (`begin_nested`):**
   - Import executes within an outer database transaction. Each valid row is inserted inside a nested savepoint (`db.session.begin_nested()`) and immediately flushed (`db.session.flush()`).
   - If an unexpected concurrency collision occurs on `code` (triggering `IntegrityError`), the context manager automatically rolls back only that row's savepoint, leaving the outer transaction active and uncorrupted. The failed row is appended to the `errors` collection.
   - All successfully flushed items are committed in a single final atomic commit (`db.session.commit()`).
   - If a catastrophic database failure occurs during the final commit, the entire transaction is rolled back (`db.session.rollback()`) and HTTP 500 Internal Server Error is returned.
2. **Two-Tiered HTTP Status Code Semantics:**
   - **File-Level Rejections (HTTP 400 / 413):** Structural defects (empty file, invalid headers, unexpected columns, encoding errors, data rows > 5,000) return HTTP 400. Payloads exceeding 2 MB return HTTP 413. Zero database writes or transactions are attempted.
   - **Batch Processing Success / Partial Success (HTTP 200):** If the CSV structure is valid, the endpoint always returns HTTP 200, even if 0 items were imported due to row-level validation or conflict errors (`imported_count: 0`).
   - **Authentication & Authorization (HTTP 401 / 403):** Strictly restricted to Librarians (`@librarian_required`). Unauthenticated requests receive HTTP 401; Members receive HTTP 403 Forbidden.
   - **CSRF Protection (HTTP 400):** Protected by Flask-WTF; requests without a valid CSRF token in `X-CSRFToken` or form body are rejected.
3. **Structured Batch Import Response Contract:**
   - Returns a structured JSON payload:
     - `total_rows`: Total processed nonblank data rows.
     - `imported_count`: Number of successfully committed items.
     - `failed_count`: Number of failed rows.
     - `imported`: List of `{"row": N, "item_id": ID, "identifying_code": CODE}` ordered ascending by row number.
     - `errors`: List of `{"row": N, "identifying_code": CODE, "errors": [...]}` ordered ascending by row number.
4. **Catalogue Default State & Lifecycle Decoupling:**
   - Imported items are inserted with `is_archived = False`, `archived_at = None`, 0 initial custodians, and 0 loans.
   - Newly imported items are immediately queryable via catalogue APIs (`GET /api/items`) and available for immediate lending (`POST /api/loans`).

**Rejected alternatives:**
- **All-or-nothing atomic rollback on row validation error:** Directly contradicts Requirement 8's explicit mandate for partial import success.
- **Auto-committing on each row ($N$ commits):** High disk I/O overhead and risks leaving partial data in unrecoverable states if the server crashes mid-import.
- **Returning HTTP 400 when `imported_count == 0` on a structurally valid CSV:** Conflates HTTP transport/parsing failures with domain-level data validation results.

**Trade-offs:** Savepoints incur minor database catalog overhead in PostgreSQL, but ensure total transactional isolation for recoverable row failures while allowing a single commit for all valid rows.

## Decision 41: CSV Export of Currently Issued Equipment, Formula Injection Defense, and In-Memory Streaming

**Context:** Requirement 8 mandates CSV export of currently issued equipment loans with borrower and due date information. We must establish the export scope, filtering conditions, CSV schema, formula injection sanitization, ordering semantics, and streaming architecture.

**Selected:**
1. **Scope and Eligibility Determination:**
   - Eligibility is determined strictly by lifecycle status: `loans.status == 'issued'`.
   - Includes all currently issued equipment: both overdue and non-overdue loans.
   - Includes loans with dismissed overdue alerts; dismissal is an alert suppression mechanism that does not alter lending status.
   - Includes all equipment across all custodians; all Librarians have global operational oversight to export all issued equipment.
   - Excludes requested, returned, and lost loans.
2. **Fixed Column Contract and Deterministic Ordering:**
   - 8 columns: `loan_id`, `item_title`, `item_category`, `identifying_code`, `borrower_email`, `issued_at`, `due_date`, `is_overdue`.
   - UTC ISO 8601 timestamps (`YYYY-MM-DDTHH:MM:SSZ`).
   - Dynamic overdue flag (`true` or `false`) computed against a single UTC reference timestamp for the entire export run (`reference_time > due_date`).
   - Deterministically ordered by `due_date ASC`, then `loan_id ASC` (earliest due dates first for immediate visibility into overdue and approaching deadlines).
3. **CSV Formula Injection (CSV Injection) Mitigation:**
   - User-controlled text fields (`item_title`, `item_category`, `identifying_code`, `borrower_email`) are inspected for dangerous formula prefixes (`=`, `+`, `-`, `@`) and whitespace control characters (`\t`, `\r`, `\n`), including leading spaces.
   - Potentially dangerous strings are prefixed with a single apostrophe (`'`). In spreadsheet applications (Excel, LibreOffice Calc, Google Sheets), this instructs the parser to treat the cell as a text literal rather than executing DDE formulas or macro payloads.
   - Original database records are never modified.
   - Server-generated numeric, timestamp, and boolean fields are not apostrophe-prefixed.
   - *Limitations:* An apostrophe prefix is a client-side spreadsheet convention. While effective for spreadsheet software, downstream analytical parsers (e.g. data science scripts) will read the apostrophe literally; it does not replace input validation or parameterized queries elsewhere in the system.
4. **Transparent Encoding and Response Hardening:**
   - Prepends a UTF-8 Byte Order Mark (`\ufeff`) so spreadsheet applications on Windows and macOS automatically open the CSV in UTF-8 without character corruption.
   - Response headers: `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="currently_issued_equipment_<YYYY-MM-DD>.csv"`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.
   - Empty exports (0 issued loans) return HTTP 200 with the valid CSV header row only.
5. **In-Memory Generation:**
   - Generated using standard library `csv.writer` over `io.StringIO` without writing to server disk.
   - *Memory Considerations:* For small-to-medium organizations (hundreds to thousands of concurrent active loans), in-memory generation consumes under 2 MB RAM. For millions of rows, generator-based HTTP chunked streaming would be required, but is unnecessary for Tallyo's scale.

**Rejected alternatives:**
- **Filtering by overdue status:** The assignment requires exporting all currently issued equipment, not only overdue loans.
- **Exporting returned/historical loans:** Historical audit timeline is accessible via `/api/loans/<id>/timeline` and `/api/items/<id>/loans`; the operational export focuses strictly on issued equipment currently out with borrowers.
- **Third-party spreadsheet generators (e.g. openpyxl, pandas):** Incurs heavy binary dependencies when standard CSV is universally supported and lightweight.

**Trade-offs:** In-memory generation buffers the complete CSV before transmission, but simplifies testing, avoids temporary disk management, and comfortably accommodates the entire organizational inventory.

## Decision 42: Bulk Loan Return Request Validation, Shared Return Logic, and Per-Loan Independent Transaction Isolation

**Context:** Requirement 8 and Module 11 mandate bulk loan returns. We must determine how bulk return requests are validated, how business logic is shared with individual returns without divergence, how locking and transactions are structured across multiple loans, and how partial successes and unexpected database failures are isolated and reported.

**Selected:**
1. **Shared Return Execution Logic (`_execute_loan_return_step`):**
   - Extracted shared return logic from `LoanService.return_loan` into `_execute_loan_return_step(loan_id, librarian_id, notes)`.
   - Preserves strict item-first pessimistic row locking (`Item` locked first with `with_for_update()`, then `Loan` locked with `with_for_update()`), preventing deadlocks with concurrent loan operations across the system.
   - Enforces business rules: loan must exist, status must be `issued`. Nonexistent loans return `"Loan not found."`, while loans in `requested`, `returned`, or `lost` state return descriptive error reasons.
   - Overdue loans and loans with dismissed overdue alerts remain fully eligible for return.
   - Transitions status to `returned`, records UTC timestamp (`datetime.now(UTC)`), and records immutable `LoanEvent` with `event_type="returned"`, `actor_id=librarian_id`, and notes.
   - Returning the loan automatically restores item lending availability (as the item has 0 active open loans).
2. **Strict Request Validation and Resource Boundaries:**
   - Allowlisted request payload keys (`{"loan_ids", "notes"}`); unexpected fields return HTTP 400.
   - `loan_ids` must be a non-empty array of positive integers (`isinstance(x, int) and not isinstance(x, bool) and x > 0`). Non-lists, empty lists, floats, booleans, zero, negative numbers, or duplicate IDs return HTTP 400.
   - Batch size cap: `MAX_BULK_RETURN_LIMIT = 100`. Requests with > 100 loans return HTTP 400, preventing transaction timeouts and extended row lock holding.
   - Optional `notes` validated (string, max 1000 characters).
3. **Independent Per-Loan Transaction Isolation (Partial Success):**
   - Each loan in the batch is processed in its own independent database transaction.
   - Successfully validated returns are committed immediately (`db.session.commit()`), immediately releasing pessimistic row locks on `Item` and `Loan`.
   - Domain-level failures roll back the uncommitted loan state (`db.session.rollback()`) and append `{loan_id, reason}` to `failed_loans`, without impacting previously committed or subsequent loans.
   - In the event of an unexpected database or transport error on a loan, its session state is rolled back (`db.session.rollback()`), it is appended to `failed_loans`, previously committed returns remain securely persisted, and all subsequent loans in the batch are appended to `unprocessed_loans` and returned immediately.
4. **Structured API Response Contract:**
   - Returns HTTP 200 with structured JSON:
     - `total_requested`: Total loans submitted in the batch.
     - `returned_count`: Number of successfully returned loans.
     - `failed_count`: Number of loans that failed validation or domain rules.
     - `unprocessed_count`: Number of loans skipped due to a prior database error.
     - `returned_loans`: Array of successfully returned loan IDs.
     - `failed_loans`: Array of `{"loan_id": ID, "reason": "..."}` objects.
     - `unprocessed_loans`: Array of unprocessed loan IDs.
5. **Access Control & Concurrency Guarantees:**
   - Endpoint `POST /api/loans/bulk-return` is restricted strictly to Librarians (`@librarian_required`). Unauthenticated requests receive HTTP 401; Members receive HTTP 403 Forbidden.
   - Protected against CSRF via Flask-WTF (`X-CSRFToken` header required).
   - Concurrent operations (e.g., simultaneous individual return or marking lost) are cleanly serialized by row-level locking. If a race condition occurs, one operation commits and the competing operation safely records the loan as failed without corrupting database state.
   - Returning overdue loans immediately removes them from active overdue alert queries (`GET /api/alerts/overdue` and count) through SQL status filtering.

**Rejected alternatives:**
- **All-or-nothing atomic bulk return transaction:** If 1 of 50 physical returns has an administrative issue, rolling back all 49 valid returns requires manual re-entry and delays physical equipment check-in.
- **Single transaction with savepoints for bulk returns:** Holding open locks on up to 100 items and loans across an entire batch creates severe lock contention and deadlock risks under high concurrency. Independent commits release each item's lock in milliseconds.
- **Duplicating return logic in a new bulk service:** Violates DRY and risks behavioral drift between individual and bulk return flows.

**Trade-offs:** Committing per loan issues multiple database commits, but eliminates lock contention, releases equipment availability instantly, and guarantees maximum resilience against unexpected failures.

## Decision 43: Standardized Bulk Return Outcomes, Machine-Readable Error Codes, and Interrupted Failure Reporting

**Context:** Requirement 8 mandates detailed individual loan outcome reporting and error transparency for bulk returns without breaking existing consumers or exposing internal exception traces. We must determine the finalized response schema, individual outcome statuses, stable machine-readable error codes, overall outcome categories, HTTP status semantics for interrupted infrastructure failures, and repeated request idempotency invariants.

**Selected:**
1. **Unified Request-Order Outcome Results:**
   - Every submitted loan identifier receives exactly one entry in the `results` array, strictly preserving the original request submission order.
   - Successful outcomes (`outcome: "success"`) provide `loan_id`, `status: "returned"`, and ISO 8601 UTC `returned_at`.
   - Confirmed business-rule failures (`outcome: "failed"`) provide `loan_id`, stable machine-readable `error_code`, human-readable `message`, and current loan `status` where reliably known.
   - Unattempted operations following a failure (`outcome: "unprocessed"`) provide `loan_id`, `error_code: "PROCESSING_INTERRUPTED"`, and clear explanatory guidance.
   - Uncertain outcomes resulting from transport/connection failures during transaction commit (`outcome: "unknown"`) provide `loan_id`, `error_code: "OUTCOME_UNKNOWN"`, and explicit advice to refresh state before retrying.
2. **Stable Machine-Readable Error Codes:**
   - `LOAN_NOT_FOUND`: Nonexistent loan records.
   - `INVALID_LOAN_STATUS`: Loans in `requested` or `lost` status (only `issued` loans are eligible for return).
   - `LOAN_ALREADY_RETURNED`: Loans that have already reached terminal `returned` status.
   - `RETURN_CONFLICT`: Concurrent update conflicts or row-level deadlock prevention.
   - `RETURN_FAILED`: Generic database or operation failures during loan return.
   - `PROCESSING_INTERRUPTED`: Operations bypassed due to a preceding database failure.
   - `OUTCOME_UNKNOWN`: Connection loss or socket reset during transaction finalization.
3. **Reconciled Overall Outcome Categories & HTTP Status Semantics:**
   - `success`: All requested loans were successfully returned (`returned_count == total_requested`). HTTP 200.
   - `partial_success`: Some loans succeeded and others encountered confirmed individual failures (`returned_count > 0` and `(failed_count > 0 or unprocessed_count > 0)`). HTTP 200.
   - `failed`: All attempted loans encountered confirmed individual failures (`returned_count == 0` and `failed_count == total_requested`). HTTP 200.
   - `interrupted`: Unexpected database or network infrastructure failures stopped execution (`unprocessed_count > 0` or `unknown_count > 0`). Returns HTTP 500 with the structured summary and an advisory message advising the client to refresh affected loan states before retrying.
   - Counts strictly reconcile: `returned_count + failed_count + unprocessed_count + unknown_count == total_requested`.
4. **Information Hiding and Exception Logging:**
   - Internal database exception messages, driver stack traces, and SQL queries are strictly withheld from client responses.
   - System failures are logged on the server using standard `logging.getLogger(__name__)`.
5. **Repeated Request Idempotency & Audit Preservation:**
   - Repeating a bulk return request with previously returned loans does not overwrite original `returned_at` timestamps, does not modify responsible Librarian attribution, and does not create duplicate `LoanEvent` audit records.
   - Previously returned loans report `outcome: "failed"` with `error_code: "LOAN_ALREADY_RETURNED"`, while any accompanying eligible issued loans continue processing normally.
6. **Backward Compatibility:**
   - Preserves convenience fields `returned_loans`, `failed_loans`, and `unprocessed_loans` alongside the standardized `results` array, ensuring complete compatibility with existing consumers.

**Rejected alternatives:**
- **Returning HTTP 200 on interrupted processing:** Hides server/infrastructure crashes from API monitoring and treats unexpected database disconnections as routine business logic failures.
- **Exposing raw database error messages in API responses:** Leaks internal database schema and connection details, creating security vulnerabilities.
- **Reordering results by outcome:** Breaks client-side array index correlation between submitted inputs and server outputs.

**Trade-offs:** Preserving request order and legacy convenience fields slightly increases response payload size, but eliminates client-side sorting overhead and guarantees zero breakage for existing API clients.

## Decision 44: Dynamic Dashboard KPI Aggregation, Total Inventory Archived Item Inclusion, and Weekly Calendar Boundaries

**Context:** Requirement 9 mandates a dashboard with key operational metrics (`items_out`, `overdue_items`, `returns_this_week`, `total_items`). We must establish whether these are dynamically aggregated or stored in analytics tables, how total items accounts for archived equipment, how weekly returns are bounded, and how dismissed overdue notifications interact with operational metrics.

**Selected:**
1. **Dynamic Database Aggregation (Zero Stored Counters):**
   - All four KPIs are computed dynamically in real time from PostgreSQL/SQLite.
   - Stored counters, summary tables, periodic background rollups, and cache layers are deliberately rejected to eliminate split-brain cache invalidation anomalies and transaction synchronization overhead.
   - Computes loan metrics in a single combined SQL aggregate query using `coalesce(sum(case(...)), 0)`:
     - `items_out`: `status == 'issued'`. One open loan per item guarantees this exactly reflects equipment units currently in borrowers' hands.
     - `overdue_items`: `status == 'issued' AND due_date < :ref_time`.
     - `returns_this_week`: `returned_at >= :week_start AND returned_at < :next_week_start`.
   - Computes `total_items` in a separate lightweight scalar query: `SELECT count(items.id) FROM items`.
   - Entire KPI endpoint executes in exactly 2 optimized SQL queries without loading model instances into application memory.
2. **Total Items Interpreted as Total Organizational Inventory:**
   - `total_items` counts all catalogue items in `items`, including archived items (`is_archived == True` and `False`).
   - *Rationale:* Archival represents a lifecycle state of an item (e.g. decommissioned, retired, lost), not its deletion from the equipment registry. Including archived items reflects the comprehensive historic and physical inventory asset registry of the organization, while `items_out` and lending endpoints reflect active operational availability.
3. **Inclusive Monday to Exclusive Next Monday Calendar Boundaries:**
   - Calendar week is calculated in aware UTC based on standard ISO 8601 week definitions where Monday is the first day of the week.
   - Range: `[week_start, next_week_start)` where `week_start` is Monday at 00:00:00 UTC and `next_week_start` is following Monday at 00:00:00 UTC.
   - Direct timestamp range filtering (`returned_at >= :start AND returned_at < :end`) utilizes index seek scans without date-truncation function penalties.
4. **Alert Dismissal Independence:**
   - Overdue alert dismissals (`alert_dismissals` table) suppress notification banners for Librarians, but do not alter the underlying lending status (`status == 'issued'`) or loan due dates.
   - Operational dashboard KPIs (`items_out` and `overdue_items`) are computed directly from `loans` and do not join or filter by `alert_dismissals`. A dismissed overdue loan remains an active overdue operational liability.
5. **Role-Based Access Control:**
   - Restricted strictly to Librarians (`@librarian_required`). Unauthenticated access returns HTTP 401; Member access returns HTTP 403 Forbidden to protect organizational operational metrics and borrower privacy.

**Rejected alternatives:**
- **Separate analytics tables or redis counters:** Introduces dual-write hazards and synchronization bugs if a loan is marked lost or returned outside the counter update flow.
- **Excluding archived items from `total_items`:** Conflates available catalogue items with total registered equipment inventory.
- **Filtering `overdue_items` by dismissed alerts:** Misleads librarians into believing overdue equipment has been resolved when it was merely acknowledged.

**Trade-offs:** Dynamic SQL aggregation requires database computation per request, but indexes and composite `case()` expressions execute in under 5ms for small-to-medium inventory scale while guaranteeing 100% operational consistency.

## Decision 45: Dashboard Status Grouping, Overlapping Custodian Analytics, and Non-Inflated Subquery Aggregation

**Context:** Requirement 9 mandates breakdown analytics for loan lifecycle statuses and custodian equipment workloads. We must establish how loan statuses are aggregated and ordered, how many-to-many custodian assignments are presented without artificial categorization constraints, how historical loans are prevented from inflating equipment counts, and how unassigned equipment is tracked.

**Selected:**
1. **Exhaustive Lifecycle Status Grouping with Deterministic Ordering:**
   - Aggregates loan records across all 4 database-level lifecycle statuses (`requested`, `issued`, `returned`, `lost`) using a single `GROUP BY loans.status` query.
   - All 4 categories are returned in fixed lifecycle sequence: `["requested", "issued", "returned", "lost"]`, defaulting to count 0 if absent.
   - Each loan contributes to exactly one lifecycle status. Overdue loans are counted within `issued` rather than split into a separate pseudo-status, preserving schema truth.
   - Includes loans on both active and archived equipment across full history.
2. **Overlapping Custodian Workload Semantics:**
   - Because Tallyo permits items to have multiple custodian assignments, custodian counts are calculated on a per-custodian basis (`item_custodians` joined to `Item`).
   - The sum of `total_items` across custodians can legitimately exceed total inventory. The API explicitly presents custodian distribution as individual responsibility workloads rather than mutually exclusive inventory partitions.
   - Eligible librarians with zero assignments are included with zeroed counts via `LEFT OUTER JOIN`.
   - Deterministically ordered by `User.id ASC`.
3. **Prevention of Join Inflation via Subquery Pre-Aggregation:**
   - To compute currently issued equipment per custodian (`items_out`) without multiplying item rows against multiple historical loans, active issued equipment is isolated in a subquery (`SELECT item_id FROM loans WHERE status = 'issued'`).
   - Because `uq_loans_one_open_per_item` guarantees at most one issued loan per item, joining this subquery to `Item` creates a strict 1:1 or 1:0 relationship.
   - Eliminates Cartesian row explosion and prevents historical returned loans from inflating `total_items`, `active_items`, `archived_items`, or `items_out`.
4. **Catalogue-Wide Unassigned Equipment Tracking:**
   - Unassigned items are calculated via an anti-join (`NOT EXISTS (SELECT 1 FROM item_custodians WHERE item_custodians.item_id = items.id)`).
   - Counts all unassigned inventory across both active and archived states.
5. **Query Efficiency:**
   - The entire breakdown endpoint executes in exactly 3 SQL queries without loading full tables or relationship graphs into application memory.

**Rejected alternatives:**
- **Joining `loans` directly to `item_custodians` in a single query:** Causes Cartesian multiplication where items with multiple historical loans inflate item counts by the number of historical loans.
- **Enforcing single-custodian exclusivity in analytics:** Misrepresents real-world team custody established in Module 7.
- **Omitting Librarians with zero assignments:** Hides under-utilized staff from administrative workload planning.

**Trade-offs:** Running three targeted SQL queries rather than one monolithic query slightly separates execution, but keeps query plans clean, fast, and completely free of cross-table join inflation.

## Decision 46: Eight-Week Rolling Return Trends, Inclusive Display vs Exclusive DB Boundaries, and Single-Query Aggregation

**Context:** Requirement 9 mandates weekly equipment return analytics for the last eight calendar weeks, including the current, potentially incomplete week. We must establish how calendar week intervals are calculated, how zero-return weeks are handled, how date boundaries are presented for user consumption versus queried in SQL, and how to query multiple rolling intervals efficiently without dialect-specific date math or separate queries per week.

**Selected:**
1. **Eight Consecutive Calendar Week Windows (UTC):**
   - The reference timestamp (defaults to `datetime.now(timezone.utc)`) determines the current week start: Monday 00:00:00 UTC (`current_week_start = ref_time.date() - timedelta(days=ref_time.weekday())`).
   - The eight-week window covers `[current_week_start - 7 weeks, current_week_start + 1 week)`.
   - The array strictly contains 8 entries sorted chronologically from oldest (index 0) to current week (index 7).
2. **Inclusive Display vs Exclusive Database Boundaries:**
   - Display fields: `week_start` is formatted as Monday (`YYYY-MM-DD`), and `week_end` is formatted as inclusive Sunday (`YYYY-MM-DD`, computed as `w_start + timedelta(days=6)`). This matches natural human expectations for calendar weeks without ambiguous midnight timestamps.
   - Database boundary: Filtering uses strict half-open intervals `returned_at >= :w_start AND returned_at < :w_end` (where `w_end` is the following Monday 00:00:00 UTC). This guarantees that every second of the week up to 23:59:59.999 UTC is captured without microsecond rounding anomalies.
3. **Single SQL Aggregation Query with Zero Model Hydration:**
   - Rather than executing 8 separate queries or relying on database-specific truncation functions (`date_trunc('week', ...)` in PostgreSQL vs `strftime('%W', ...)` in SQLite), the query constructs 8 conditional expressions in a single statement: `coalesce(sum(case((Loan.returned_at >= w_start) & (Loan.returned_at < w_end), else_=0)), 0)`.
   - Filtered at the top level by `Loan.returned_at >= overall_start AND Loan.returned_at < overall_end`, taking full advantage of the index on `loans.returned_at`.
   - The query returns a single row of 8 integer sums in $O(1)$ database trips with zero Python model hydration.
4. **Current Week Parity with Dashboard KPI:**
   - Evaluated at the same reference timestamp, the return count for week 7 (`weekly_returns[7]["return_count"]`) is identical to `returns_this_week` in `GET /api/dashboard/kpis`.
5. **Zero-Return Weeks and Historical Equipment Integrity:**
   - Weeks with zero equipment returns explicitly return `return_count: 0`.
   - Counts include returns on active, archived, and lost equipment.
6. **Role-Based Access Control:**
   - Gated by `@librarian_required`. Unauthenticated requests return HTTP 401 Unauthorized; Member requests return HTTP 403 Forbidden.

**Rejected alternatives:**
- **Executing 8 sequential count queries (N=8 queries):** Incurs unnecessary network roundtrips to the database.
- **Using SQL `date_trunc` / `GROUP BY`:** Incompatible across PostgreSQL and SQLite during local testing, and skips weeks with zero returns unless complex `generate_series` calendar joins are used.
- **Frontend-only aggregation:** Requires transmitting raw loan records to clients, violating data minimality and leaking operational history.

**Trade-offs:** Generating 8 `case()` expressions in SQLAlchemy produces a slightly wider SQL query, but executes in a single sub-millisecond database roundtrip and guarantees full cross-database compatibility with zero empty-bucket gaps.

## Decision 47: Session-Authoritative Frontend State and In-Memory CSRF Lifecycle

**Context:** Batch 13.2 implements login, registration, protected routing, and session state management. We must establish where authentication truth resides, how session persistence across page reloads is handled, how CSRF tokens are refreshed without leaking credentials or vulnerable browser storage, and how route protection prevents flash of unauthorized content.

**Selected:**
1. **Backend Session Cookie as Authoritative Source of Truth:**
   - The frontend stores zero passwords, session tokens, or JWTs in `localStorage` or `sessionStorage`, eliminating credential theft vectors via XSS.
   - Authentication state is strictly backed by the HTTP-only Flask session cookie (`credentials: "include"`).
   - On application mount or hard refresh, `AuthProvider` queries `GET /api/auth/me`. If HTTP 200, the user profile (`id`, `email`, `role`) is populated; if HTTP 401, the user is cleanly marked unauthenticated.
2. **In-Memory CSRF Token Lifecycle:**
   - CSRF tokens are cached exclusively in memory within `apiClient`.
   - On the first mutating request (`POST`, `PUT`, `DELETE`), if no token is cached, `apiClient` requests `GET /api/auth/csrf` and caches the token.
   - Whenever backend endpoints (`/login`, `/logout`) issue a refreshed `csrf_token`, `apiClient` automatically updates its cached token.
   - On CSRF validation errors (HTTP 400 with CSRF message) or logout, the cached token is invalidated.
3. **Flash-Free Protected Route Architecture:**
   - `ProtectedRoute` and `PublicOnlyRoute` track `isLoading` during the initial `/api/auth/me` handshake.
   - While loading, a minimal spinner is rendered, strictly preventing protected operational dashboards or catalogues from briefly rendering for unauthenticated users before redirection.
4. **Member-Only Self-Registration & Separation of Privilege:**
   - The `/register` route exposes zero role inputs and sends only `email` and `password`. Self-registration always creates Member accounts (`role: "member"`).
   - Password confirmation is validated strictly client-side to save roundtrips and is never transmitted to the backend.
   - Successful registration redirects to `/login` with confirmation message rather than automatically logging in, enforcing explicit credential validation.

**Rejected alternatives:**
- **Storing JWTs or auth tokens in `localStorage`:** Vulnerable to script injection and out-of-sync session invalidation upon backend logout.
- **Client-side role switching or self-assigned Librarian registration:** Massive privilege escalation hazard.
- **Transmitting `confirm_password` over the wire:** Redundant payload that adds zero security value to the backend.

**Trade-offs:** Initial page load incurs a lightweight network roundtrip to `/api/auth/me` before rendering protected content, but guarantees 100% session fidelity and prevents stale client auth state.

## Decision 48: Persistent Nested Application Shell, Route Hierarchy, and Zero-Fabrication Navigation State

**Context:** Batch 13.3 integrates role-based navigation and application layout. We must establish how the authenticated layout persists across route transitions without unnecessary remounting, how active navigation highlighting behaves for nested paths, how mobile drawers handle accessibility and scroll events, and how notification counters prevent misleading operational states.

**Selected:**
1. **Persistent Nested Routing via `<Outlet />` (`AuthenticatedLayout`):**
   - The desktop sidebar (240px) and contextual header (56px) are mounted in a parent route layout component (`AuthenticatedLayout`).
   - Authenticated operational sub-routes render within an `<Outlet />`.
   - Navigating between pages (e.g. `/dashboard` to `/items` to `/loans`) swaps only the child view, completely eliminating layout flicker, sidebar unmounting, and scroll position loss.
   - Public authentication pages (`/login`, `/register`) live outside this shell in isolated centered views.
2. **Active Parent Path Matching:**
   - Sidebar links highlight active states using `location.pathname === link.path || (link.path !== '/' && location.pathname.startsWith(`${link.path}/`))`.
   - Ensures nested detail views (e.g. `/items/42` or future edit views) keep their parent operational navigation item ("Equipment") active.
3. **Zero-Fabricated Notification Badge Policy:**
   - Overdue notification badge space is reserved on the alerts link and header bell, but strictly hides the badge when `overdueCount <= 0` (no placeholder or dummy badge counts). Real counts will bind in Batch 13.11 directly to `GET /api/alerts/overdue/count`.
4. **Accessible Mobile Drawer Ergonomics:**
   - Mobile navigation uses an off-canvas drawer with backdrop, automatic link click closure, Escape key dismissal listener, and body scroll lock (`document.body.style.overflow = "hidden"` while drawer is open) to prevent background page interaction.

**Rejected alternatives:**
- **Wrapping every individual page with `<AppShell>`:** Triggers full component remount on every route transition, re-evaluating layout hooks and re-rendering the sidebar.
- **Displaying dummy notification counts for visual demonstration:** Misleads librarians into believing active equipment overdue liabilities exist.

**Trade-offs:** Nested layout routing requires route grouping in React Router, but provides standard SPA performance and silky-smooth page transitions.

## Decision 49: Modal-Driven Equipment Lifecycle Mutations, Unified Form Architecture, and Explicit Concurrency Conflict Handling

**Context:** Batch 13.5 implements equipment creation, editing, archival, and restoration. We must decide how administrative form interactions are structured, how duplicate code conflicts and open loan archival conflicts are handled in the UI, how modal accessibility is guaranteed, and how role boundaries are preserved.

**Selected:**
1. **Unified Equipment Form Component (`ItemFormModal`):**
   - Reusable across creation (`POST /api/items`) and editing (`PATCH /api/items/<item_id>`).
   - Fields strictly restricted to updatable backend attributes: `title` (max 255), `code` (max 50, monospaced uppercase), and `category` (max 100 with datalist suggestions).
   - Form state preserves entered values upon failure, eliminating user data loss during validation or conflict errors.
   - Dual-layer validation: client-side validation prevents empty submissions, while backend 409 Conflict errors (e.g. duplicate identifying code) directly target and highlight the code input.
2. **Accessible, Non-Intrusive Modal System (`Modal` and `ConfirmDialog`):**
   - Implements WAI-ARIA `role="dialog"`, `aria-modal="true"`, and `aria-labelledby`.
   - Listens for Escape key to close dialogs, restores body scroll via cleanup effects, and traps backdrop interactions.
   - Restrained sizing (`max-w-md` for confirms, `max-w-lg` for forms), crisp borders, and zero gratuitous animation delays.
3. **Explicit Archival Confirmation and Conflict Surfacing:**
   - Archive actions explain that archival removes assets from circulation while retaining loan history and custodian stewardships.
   - Backend 409 Conflict responses (preventing archival when open `requested` or `issued` loans exist) are rendered inline within the confirmation dialog so the librarian understands the exact blocking loan condition.
4. **Strict Role-Based UI Gating:**
   - Creation, editing, archival, and restoration buttons are strictly rendered for `user.role === 'librarian'`.
   - Members see clean, read-only catalogue tables and detail pages with no administrative dead ends or disabled administrative controls.

**Rejected alternatives:**
- **Separate full-page routes for item creation and editing (`/items/new`, `/items/:id/edit`):** Fragmented operational workflow requiring full page transitions and navigation resets for a 3-field form.
- **Optimistic UI updates before backend confirmation:** Risk of displaying phantom items or invalid states when database unique constraints fail.
- **Generic browser `window.confirm()` alerts:** Inaccessible, unstyled, unable to display backend conflict explanations or loading indicators.

**Trade-offs:** Custom modal state management requires maintaining modal open/close hooks, but provides an accessible, non-disruptive administrative workflow.

## Decision 50: Explicit Loan Lifecycle Action Dialogs, Server-Authoritative Availability Synchronization, and Member Data Isolation

**Context:** Batch 13.6 implements loan management, member requests, and loan lifecycle actions (Issue, Direct, Return, Lost). We must decide how lifecycle transitions are initiated, how required future due dates and optional notes are collected, how Member borrower data is isolated, and how Direct Walk-In Loan Issuance handles member selection given existing API endpoints.

**Selected:**
1. **Contextual Action Modals (`LoanActionModals`):**
   - `IssueLoanModal`: Requires future due date (defaults to 14 days ahead, constrained by `min` tomorrow), supports optional notes up to 1000 characters.
   - `ReturnLoanModal`: Accessible to all `issued` loans including overdue items, clearly explains circulation restoration, accepts optional equipment inspection remarks.
   - `MarkLostModal`: Uses destructive red styling and explicit warnings detailing that marking equipment as lost transitions the loan to `lost` and automatically archives the asset (`item.archive()`).
   - `DirectLoanModal`: Allows Librarians to directly issue a walk-in loan by selecting an available active item and specifying the borrowing Member's numeric ID (with suggestions from existing loans).
2. **Server-Authoritative State and Availability Synchronization:**
   - The UI never mutates loan status or equipment availability optimistically.
   - Upon successful request, issue, return, or lost confirmation, state updates reflect server response payloads and refresh list views.
   - 409 Conflict errors (e.g. concurrent request on an item already requested, re-issuing an issued loan, or returning a returned loan) are displayed inline in the action modal, preserving entered notes and inputs.
3. **Strict Zero-Leakage Member Borrowing Isolation:**
   - Members see `/my-loans` containing only their personal borrowing records.
   - Cross-member loan detail requests (`/loans/:id`) return 404 Not Found to prevent enumeration.
   - Internal staff notes and staff contact emails are never rendered to borrowing members.
4. **Member Selection Architecture for Direct Issuance:**
   - Since the backend currently lacks a dedicated `/api/members` user directory endpoint, the frontend provides numeric `borrower_id` entry with an auto-populated `<datalist>` of borrowers encountered in existing loan records.
   - A dedicated Librarian-only `GET /api/members` endpoint is identified as an optional backend enhancement subject to approval.

**Rejected alternatives:**
- **Inline table action buttons executing state transitions without confirmation:** Accidental clicks could mistakenly mark equipment lost or prematurely close active loans.
- **Client-side overdue calculation overriding backend status:** Overdue status remains a strictly derived attribute computed from `status === 'issued' && due_date < now_utc`.

**Trade-offs:** Requiring explicit modal confirmation adds a single click per transition, but guarantees operational safety for institutional equipment assets.

## Decision 51: URL-Bound Server-Side Query State, Stale-Response Resiliency, and Non-Destructive Lifecycle Refresh

**Context:** Batch 13.7 implements loan search, filtering, sorting, and pagination across `/loans` and `/my-loans`. We must decide how query state is stored and synchronized, how race conditions from fast typing or network latency are handled, and how pagination and lifecycle mutations interact with active filters.

**Selected:**
1. **URL-Bound Query State via `useSearchParams`:**
   - Query parameters (`search`, `status`, `item_id`, `borrower_id`, `sort_by`, `sort_order`, `page`, `page_size`) are synchronized directly with the browser URL.
   - Preserves active search queries and filter selections across browser refreshes, shared links, and back/forward navigation.
   - Filter and search modifications reset `page` to 1, while page navigation preserves all active query filters.
2. **Resilient Stale-Response Invalidation (Vercel React Best Practices):**
   - Implemented a monotonic request ID counter (`requestIdRef.current`).
   - Every fetch increments the counter; responses verify that `currentReqId === requestIdRef.current` before updating React state.
   - Completely eliminates UI race conditions where a slower earlier query response overwrites a newer query result.
3. **Debounced Search with Immediate Clear Action:**
   - Search input is debounced by 300ms to minimize database load.
   - An explicit clear action (`X` button) immediately empties the search input and refreshes the query.
4. **Non-Destructive Post-Mutation Refresh:**
   - Following lifecycle state transitions (e.g. issuing a requested loan, returning an issued loan, or marking a loan lost), `fetchLoans()` refetches the current URL query parameters.
   - Prevents frustrating loss of the user's active filter configuration during repetitive operational workflows.

**Rejected alternatives:**
- **In-memory-only React component state:** Loses all search, filter, and pagination positions on page refresh or back navigation from `/loans/:id`.
- **Client-side pagination and sorting over the current page:** Fails to sort or filter the true institutional database dataset across unrendered pages.

**Trade-offs:** Storing query parameters in the URL makes URLs slightly longer, but provides standard web usability, deep linking, and zero state fragmentation.

## Decision 52: Restrained Audit Timeline Ledger, Actor Redaction, and Equipment Lending History Integration

**Context:** Batch 13.8 introduces loan audit event timelines on `/loans/:loanId` and equipment lending history tables on `/items/:itemId`. We must determine how to visualize immutable event streams, maintain role-based information security, and integrate lending history within the Technical Archive design system.

**Selected:**
1. **Restrained Vertical Audit Timeline (`AuditTimeline`):**
   - Implemented a clean, compact vertical audit timeline with a single continuous 2px slate-200 connecting line and small node markers for event transitions (`requested`, `issued`, `returned`, `lost`).
   - Avoids decorative gradients, nested cards, floating badges, or artificial animations (following Impeccable and Technical Archive guidelines).
   - Renders exact localized timestamps, event descriptions, and actor attribution.
2. **Multi-Layered Role-Based Data Redaction:**
   - Backend authoritative redaction: In `GET /api/loans/<loan_id>/timeline`, staff email is omitted and internal operational notes are set to `null` for Member requests.
   - Frontend defensive rendering: The notes card container is rendered strictly when `isLibrarian && event.notes` is truthy, ensuring zero layout artifacts or empty callouts for borrowing members.
   - Nonexistent or inaccessible loan timelines return 404 Not Found to prevent primary key enumeration.
3. **Equipment Lending History Table (`EquipmentDetail`):**
   - Integrated a full-width historical lending table displaying reverse-chronological loan records (`requested_at DESC, id DESC`).
   - Reuses standard `Table` components with 44px rows, monospace identifiers, status badges, tabular-numeral dates, and direct links to loan records.
   - Role-aware columns: Borrower emails are rendered exclusively to Librarians; Members view only their own borrowing records.
   - Preserved historical records on archived equipment: Archived items retain their full historical loan records for Librarians and relevant borrowing history for prior borrowers, while returning 404 to non-borrower members to avoid leaking archived inventory existence.

**Rejected alternatives:**
- **Complex interactive timeline widgets with editing capabilities:** Audit logs are strictly immutable and tamper-resistant; editing or manual entry creation is prohibited.
- **Client-side filtering of internal staff notes:** Risky pattern where sensitive operational notes could be sent across the wire and inspected in network tools.

**Trade-offs:** Rendering the equipment lending history table at full width requires scrolling on long histories, but provides clean tabular scannability and ample column spacing without horizontal truncation.

## Decision 53: Dedicated Deep-Linkable Custodian Routes and Exclusion-Filtered Assignment Controls

**Context:** Batch 13.9 implements the custodian management interfaces (`/custodians`, `/custodians/:custodianId`, and equipment detail assignment controls). We must decide how custodian assigned items are structured, how duplicate assignments are prevented in the UI, and how custodian removal confirmations are handled.

**Selected:**
1. **Dedicated Route for Custodian Details (`/custodians/:custodianId`):**
   - Implemented a dedicated deep-linkable custodian detail view instead of inline modal drawers.
   - Enables direct bookmarking, browser back/forward navigation, and deep linking from administrative references.
   - Reuses standard `Table` primitives to display assigned assets, active/archived badges, and direct links to equipment specifications.
2. **Pre-Submission Exclusion Filtering in Assignment Modal (`AssignCustodianModal`):**
   - The assignment modal fetches all eligible Librarians (`GET /api/custodians`) and excludes staff members already assigned to the target item (`!currentCustodianIds.has(c.id)`).
   - Prevents accidental duplicate submission attempts before network requests are dispatched, while maintaining backend 409 Conflict validation as an authoritative safety net.
3. **Defensive Association-Only Removal Semantics:**
   - Explicit confirmation dialog (`ConfirmDialog`) details that removing a custodian deletes only the stewardship bridge record, reassuring staff that the librarian account, equipment asset, and historical loans are fully preserved.

**Rejected alternatives:**
- **Inline collapsible table rows in `/custodians`:** Limits available horizontal space for equipment columns and breaks URL-based sharing and navigation.
- **Unfiltered librarian dropdown allowing duplicate selection:** Frustrates users by relying solely on backend 409 rejection rather than proactive UI filtering.

**Trade-offs:** Dedicated route requires navigation away from the main custodians table, but provides standard web usability, clean layout space for equipment tables, and zero state contention.

## Decision 54: Page-Scoped Bulk Loan Selection and Multi-Part Ingestion Outcome Reporting

**Context:** Batch 13.10 implements CSV import, CSV export, and bulk loan returns. We must determine how bulk selections are scoped across paginated datasets, how partial success states are visualized, and how file streaming/downloads are securely managed.

**Selected:**
1. **Current-Page Scope for Bulk Selection:**
   - Checkbox selection on `/loans` is strictly bounded to eligible `issued` loans rendered on the current active page.
   - Selection automatically resets when page, search query, or filter parameters change.
   - Prevents accidental bulk mutations on hidden, unreviewed records spanning across unseen pagination pages.
2. **Multi-Part Import and Return Outcome Rendering:**
   - Both `CsvImportModal` and `BulkReturnModal` treat partial success as a distinct first-class state with clear amber alerts and detailed row/loan ledgers, avoiding misleading all-or-nothing binary status banners.
   - Catalogue and loan datasets automatically synchronize upon any positive mutation count (`imported_count > 0` or `returned_count > 0`).
3. **In-Browser CSV Template and Safe Blob Handling:**
   - Header templates are generated in-memory via Blob URLs (`text/csv;charset=utf-8;`) and downloaded without server round-trips.
   - Server-exported CSV files preserve backend-specified filenames via `Content-Disposition` header parsing and immediately revoke object URLs after download to prevent memory leaks.

**Rejected alternatives:**
- **Cross-page selection persistence:** Risks accidental batch returns of off-screen loans matching older queries.
- **Client-side CSV parsing before submission:** Bypasses or duplicates backend validation rules and introduces unnecessary client-side dependencies.

**Trade-offs:** Page-scoped selection requires users to process bulk returns page-by-page, but eliminates catastrophic accidental bulk check-ins of off-screen loans.

## Decision 55: Shared Live Notification Context and Overdue Alert Dismissal Lifecycle

**Context:** Batch 13.11 implements overdue alerts management, dismissal workflows, and the navigation notification badge. We must establish how live notification badge counts are synchronized without overlapping requests or heavy polling overhead, how alert dismissals are communicated to avoid confusion regarding asset check-in, and how role boundaries are enforced.

**Selected:**
1. **Shared Live Notification Context (`NotificationContext`):**
   - Implemented a centralized React context (`NotificationProvider` and `useNotifications`) wrapping authenticated routes.
   - Provides an in-memory `overdueCount` state consumed by `AuthenticatedLayout` to power the `Sidebar` badge.
   - Implemented visibility-aware 60-second polling (`document.visibilityState === "visible"`) with deduplication locks (`inFlightRef`) to prevent overlapping background HTTP requests.
   - Listens to window `focus` and document `visibilitychange` events to instantly revalidate counts when staff switch back to the application tab.
   - Exposes `refreshOverdueCount()` for instant, event-driven cache invalidation across loan returns, mark lost actions, walk-in loans, and alert dismissals.
2. **Explicit Separation Between Dismissal and Equipment Check-in:**
   - Designed the dismissal confirmation dialog (`ConfirmDialog`) and page header guidance notice with explicit copy emphasizing that dismissing an alert silences notifications and badge counts, but does *not* return the equipment or mark it back in circulation.
   - Alert records are removed from the local alerts list only after backend HTTP 200 confirmation.
   - Empty state on `/alerts` clarifies that unreturned equipment may still be in active circulation under previously dismissed alerts.
3. **Role-Enforced Badge and Endpoint Isolation:**
   - Polling and badge fetching execute exclusively for authenticated users with role `librarian`.
   - Notification badge is completely hidden for Members and unauthenticated visitors.
   - Gated `/alerts` route with `<ProtectedRoute allowedRoles={["librarian"]}>`, preventing unauthorized Member navigation.

**Rejected alternatives:**
- **Local state within Sidebar:** Causes badge counts to become stale and prevents other pages (such as `/loans` or `/alerts`) from synchronizing the badge following check-ins or dismissals.
- **WebSocket / Server-Sent Events (SSE):** Over-engineering for a small-organization internal equipment portal where 60-second visibility-aware polling with mutation-driven invalidation satisfies real-time requirements with zero server state.
- **Automatically returning the loan upon alert dismissal:** Violates core circulation business rules; an overdue item cannot be assumed returned simply because staff acknowledged an operational delay.

**Trade-offs:** 60-second polling introduces a slight delay for alerts generated while a tab sits idle, but window focus events and mutation-driven refreshes ensure the badge is always accurate during active user interaction.

## Decision 56: Parallel Multi-Endpoint Dashboard Composition and Recharts Visualizations

**Context:** Batch 13.12 implements the Librarian-only `/dashboard` analytics surface. We must determine how operational metrics, loan status distributions, return trends, and custodian breakdowns are fetched, how individual section errors are isolated, how visualizations are rendered without AI slop or layout thrashing, and how data discrepancies are prevented.

**Selected:**
1. **Parallel Non-Blocking Fetching via `Promise.allSettled()`:**
   - The dashboard invokes all 3 endpoints (`/api/dashboard/kpis`, `/api/dashboard/breakdowns`, `/api/dashboard/return-trends`) concurrently on mount or refresh.
   - Using `Promise.allSettled()` rather than `Promise.all()` ensures fault isolation: if one endpoint encounters transient failure (e.g. trends calculation), the remaining sections (KPIs, status distributions, custodian tables) still render normally with local retry buttons.
2. **Recharts Integration with Restrained Styling:**
   - Selected `recharts` for 8-week return trends.
   - Disabled chart animation (`isAnimationActive={false}`) to eliminate layout shift, flickering on tab refocus, and performance overhead.
   - Implemented custom tooltip (`WeeklyTrendsTooltip`) presenting exact UTC calendar week boundaries (`YYYY-MM-DD to YYYY-MM-DD`) and return counts with tabular numerals without heavy drop shadows.
   - Differentiated the current in-progress week using a distinct emerald fill (`#34d399` vs `#059669`) and an asterisk indicator in X-axis labels.
3. **Structured Horizontal Distribution Bar for Loan Statuses:**
   - Visualizes loan distribution across all four lifecycle statuses (`requested`, `issued`, `returned`, `lost`) using a proportional segmented bar and discrete metrics cards.
   - Clarifies directly in card subheadings that overdue loans are included under `issued`.
4. **Tabular Custodian Breakdown with Mutual-Exclusivity Avoidance:**
   - Presented custodian workloads as an operational table rather than pie or donut charts, clearly communicating that equipment items may have multiple assigned custodians (non-mutually exclusive).
   - Surfaced the unassigned equipment count in a dedicated callout banner.

**Rejected alternatives:**
- **Single monolithic dashboard API endpoint:** Creates tight coupling and prevents independent caching or granular backend optimization across high-frequency KPIs and heavier trend aggregations.
- **Pie / donut chart for custodian workloads:** Misleads operators into assuming custodian assignments sum to 100% of catalogue assets when multi-custodianship and unassigned assets exist.
- **Fabricated percentage growth metrics:** Displaying "+12% vs last week" without a statistically valid long-term baseline violates Technical Archive design principles.

**Trade-offs:** Parallel requests issue 3 HTTP trips on page load, but complete in parallel with low latency and provide independent fault resilience.

## Decision 57: Restrained Elevation, Single-Border Table Scaffolding, and Micro-Interaction Audit

**Context:** Batch 14.1 conducts a visual consistency, typography, and anti-AI-slop refinement pass across all shared components and application surfaces. We must determine how table borders are scaffolded across compound views, how modal elevation is handled, how indicator animations are restrained, and how text contrast is preserved.

**Selected:**
1. **Configurable Single-Border Table Scaffolding (`bordered = true`):**
   - Added a `bordered` prop to `Table.jsx` defaulting to `true`.
   - On standalone views (`/items`, `/loans`, `/custodians`), tables retain their self-contained 1px solid slate-200 border and 6px rounded corners.
   - On compound views containing dedicated operational header bars (`/alerts`, `/dashboard`, bulk return modal, CSV import modal), `bordered={false}` is supplied, completely eliminating unsightly double-nested border outlines.
2. **Strict Elevation Declaration & Modal De-Bloat:**
   - Adhered to the core craft floor principle: *declare elevation once, border or shadow*.
   - Replaced `shadow-xl` on modal containers with crisp `shadow-md`, and removed the `backdrop-blur-xs` glassmorphic filter in favor of a clean, semi-opaque backdrop (`bg-slate-900/40`).
   - Standardized modal corners to `rounded-md` (6px) matching the centralized design tokens.
3. **Restrained Micro-Interactions (Removal of AI-Slop Animations):**
   - Removed the pulsing `animate-ping` effect on the header notification bell in favor of a static, high-contrast indicator dot (`h-2 w-2 rounded-full bg-red-600 ring-2 ring-white`).
   - Replaced decorative colored icon containers in `CustodianList` summary cards with clean typography and tabular numerals consistent with `KpiCard`.
4. **Accessible WCAG AA Text Contrast Baseline:**
   - Upgraded secondary helper labels from `text-slate-400` (~2.8:1 contrast on white) to `text-slate-500` (~4.6:1 contrast) across all card helpers, table notes, and pagination indicators.

**Rejected alternatives:**
- **Removing borders entirely from Table:** Forces every table consumer to write manual container wrappers.
- **Keeping `animate-ping` on header bell:** Causes persistent visual distraction in an operational environment where librarians may leave the window open for long durations.
- **Retaining colored icon containers:** Adds visual clutter and conflicts with the restrained Technical Archive identity.

**Trade-offs:** Muted text is slightly darker (`slate-500` vs `slate-400`), but guarantees readability across varied ambient lighting and monitor contrast settings.

## Decision 58: Mobile-Responsive Viewport Adaptations, Scroll-Safe Dialogs, and Touch Ergonomics

**Context:** Batch 14.2 audits and refines Tallyo's responsive layouts across 5 viewport widths (1440px desktop, 1024px laptop, 768px tablet, 390px mobile, 320px small mobile). We must determine how tables behave on mobile without converting them into cards, how dialog heights and primary action visibility are preserved on small viewports, and how touch target ergonomics are balanced with compact information density.

**Selected:**
1. **Isolated Table Container Scrolling (`min-w-[640px]`):**
   - Configured `Table.jsx` with a minimum width (`min-w-[640px]`) wrapped within `overflow-x-auto`.
   - Prevents table columns from collapsing into unreadable vertical slivers on small mobile screens while strictly confining horizontal scroll to the table itself.
   - Avoids converting data tables into card stacks, preserving the operational tabular scanability mandated by Technical Archive principles.
2. **Dynamic Viewport Height Dialog Constraints (`max-h-[calc(100dvh-...)]`):**
   - Refactored `Modal.jsx` using `dvh` units (`max-h-[calc(100dvh-1.5rem)] sm:max-h-[calc(100dvh-3rem)]`), a flex column scaffold (`flex flex-col`), and scrollable content bodies (`overflow-y-auto flex-1`).
   - Guarantees that dialog headers remain pinned, primary submit and cancel actions remain reachable, and form contents scroll safely even on mobile landscape viewports with limited vertical space.
3. **Responsive Toolbar & Pagination Reflow:**
   - Added `flex-wrap` to `PageHeader.jsx` action containers to allow multi-button administrative toolbars to wrap gracefully on mobile viewports.
   - Expanded mobile pagination controls (`LoanPagination.jsx`) to spread range summaries and next/prev buttons across full viewport widths on `<sm` screens.
4. **Touch Target Enlargement for Icon Controls:**
   - Enlarged mobile hamburger toggles, notification bell triggers, and sign-out buttons in `Header.jsx` to minimum touch target bounds (≥36px to 44px) with centered flex alignment.

**Rejected alternatives:**
- **Transforming tables into mobile cards:** Loses tabular alignment, increases vertical page length dramatically, and impairs fast serial scanning by library staff.
- **Fixed-height modals:** Causes buttons to be hidden below the mobile screen fold on small devices and virtual keyboard activation.

**Trade-offs:** Horizontal table scrolling requires a horizontal swipe gesture on narrow devices, but fully preserves column alignment, sort indicators, and operational actions.

## Decision 59: Accessible Focus Trapping, Skip Navigation, and Non-Visual Chart Equivalents

**Context:** Batch 14.3 evaluates and improves frontend accessibility and usability against WCAG 2.2 AA standards. We must determine how keyboard focus is trapped and restored during modal dialog lifecycles, how screen reader users bypass repetitive application navigation, how programmatic associations are formed on form validation errors, and how Recharts SVG data visualizations are rendered accessible to non-visual users.

**Selected:**
1. **Modal Focus Trapping and Focus Restoration:**
   - In `Modal.jsx`, implemented a ref-based focus trap listening to Tab and Shift+Tab key events.
   - On open, the active element (`previouslyFocusedElementRef.current`) is captured and initial focus is automatically shifted to the first interactive element inside the dialog via `requestAnimationFrame`.
   - Focus is kept within the dialog boundaries: pressing Tab on the last interactive element cycles focus back to the first; Shift+Tab on the first element cycles to the last.
   - On close or unmount, focus is restored to the triggering element (`previouslyFocusedElementRef.current?.focus()`).
   - Modal container has `tabIndex="-1"`, `role="dialog"`, `aria-modal="true"`, and `aria-labelledby="modal-title"`.
2. **Skip-to-Main-Content Navigation:**
   - In `AuthenticatedLayout.jsx`, added a skip link (`href="#main-content"`) styled with Tailwind's `sr-only focus:not-sr-only`.
   - On keyboard focus, the link becomes visible at the top-left corner with high-contrast slate-900 background and emerald-400 outline ring.
   - Main content container has `id="main-content"` and `tabIndex="-1"` to allow programmatic focus without visible outline rings.
3. **Form Error and Attribute Associations:**
   - In `Input.jsx`, linked validation error messages and hints via `aria-describedby={`${inputId}-error`}` and `${inputId}-hint`.
   - Applied `aria-invalid={error ? "true" : undefined}` and `aria-required={required ? "true" : undefined}` so assistive technology immediately announces validation failure upon focusing invalid inputs.
4. **Non-Visual Chart Data Equivalents:**
   - Recharts renders graphical data using SVG `<path>` and `<rect>` elements that screen readers cannot parse semantically.
   - In `Dashboard.jsx`, added a hidden semantic table (`sr-only`) containing caption, column headers (`Week Range`, `Returns`), and exact return counts for all 8 calendar weeks.
   - Added `aria-hidden="true"` to `ResponsiveContainer` to prevent screen reader stuttering on decorative SVG nodes.
5. **Multi-Sensory Status & State Indications:**
   - All badges, status pills, and alert banners combine semantic color tokens with distinct text labels and Lucide SVG icons (`Clock`, `CheckCircle2`, `AlertTriangle`, `RotateCcw`), guaranteeing that operational status is never conveyed by color alone.
   - Interactive buttons expose `aria-busy={isLoading ? "true" : undefined}` and decorative SVG spinners include `aria-hidden="true"`.
   - Sidebar navigation links declare `aria-current={isActive ? "page" : undefined}`.

**Rejected alternatives:**
- **External heavy accessibility libraries (e.g. Radix UI or Headless UI primitives):** Introduces major dependency bloat, breaks Technical Archive styling consistency, and risks version conflicts.
- **Relying solely on visual charts without text equivalents:** Inaccessible to blind or low-vision staff navigating the operational dashboard with screen readers.
- **Relying on browser-default dialog focus handling:** Inconsistent across browsers; allows keyboard tab focus to bleed through to underlying page links while modal is open.

**Trade-offs:** Implementing custom focus trapping and restoration requires careful query selector maintenance for interactive elements, but provides lightweight, zero-dependency WCAG AA compliance.

## Decision 60: Global Application Security Headers and Request Payload Ceiling (Revision of Decision 19)

**Context:** Decision 19 established security headers (`Cache-Control: no-store`) strictly at the blueprint level for authentication routes (`@auth_bp.after_request`). During the Module 16 security audit (Batch 16.3) and defect resolution (Batch 17.1), source review revealed that non-auth endpoints (`/api/items`, `/api/loans`, `/api/dashboard`, `/api/custodians`) and SPA routes lacked baseline defensive HTTP headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`). Furthermore, while CSV uploads enforced a 2 MB size limit within service code, Flask itself lacked a global request payload ceiling (`MAX_CONTENT_LENGTH`), leaving other endpoints exposed to potential memory exhaustion attacks from maliciously oversized payloads.

**Selected:**
1. **Application-Wide Response Hardening:** Replaced blueprint-only header scoping with a centralized `@app.after_request` handler on the Flask application instance in `app/__init__.py`. Uses `response.headers.setdefault(...)` to guarantee that all API responses and static file deliveries carry `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` without overriding custom headers (such as CSV download attachments or authentication cache-busting).
2. **Global Payload Boundary:** Configured `MAX_CONTENT_LENGTH = 16 * 1024 * 1024` (16 MB) in `Config` (`app/config.py`), establishing a framework-level defense-in-depth ceiling for unparsed request streams.

**Rejected alternatives:**
- **Retaining blueprint-only security headers:** Leaves general catalogue and lending endpoints without defensive MIME-sniffing or clickjacking protection.
- **Manually applying `@after_request` hooks to each blueprint independently:** Repetitive, error-prone, and fails to protect global 404 handlers or compiled static SPA file deliveries.
- **External reverse proxy (Nginx/Caddy) headers:** Adds external process dependencies contrary to the standalone modular monolith deployment model required for the assignment.

**Trade-offs:** Centralized `@app.after_request` adds negligible per-request overhead while ensuring complete application-wide defense-in-depth across all endpoints and SPA fallbacks.

---

*Status: Completed & Verified. All 60 engineering decisions documented with trade-offs and rationale; includes genuine revision of Decision 19 in Decision 60.*
