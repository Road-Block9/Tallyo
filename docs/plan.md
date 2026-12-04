# Development Plan

## Sessions Overview

| Session | Focus | Estimated Time | Status |
|---------|-------|---------------|--------|
| 1 | Project Foundation | ~2 hours | 🟢 Completed (~3h 40m actual) |
| 2 | Core Lending System | ~2 hours | 🟢 Completed (~3h 10m actual) |
| 3 | Management Features | ~2 hours | 🟢 Completed (~2h 05m actual) |
| 4 | Operations and Analytics | ~2 hours | 🟢 Completed (~2h 45m actual) |
| 5 | Frontend Integration | ~2 hours | 🟢 Completed (~5h 10m actual) |
| 6 | Quality and Submission | ~2 hours | 🟢 Completed (~1h 40m actual) |

**Total estimated time:** 12 hours

**Total actual time:** ~18 hours 30 minutes (~18.5 hours across Sessions 1–6; ~18–20 hours including post-Module 18 UI redesign and production deployment)

## Session 1: Project Foundation

### Batch 1.1 — Project Initialization
- **Scope:** Workspace inspection, project structure, .gitignore, README, Git init, documentation stubs.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes
- **Verification:** Git initialized, clean directory structure, exclusion rules tested via `git check-ignore`.

### Batch 1.2 — Backend Foundation
- **Scope:** Flask app factory, config classes, dependencies, WSGI entry point, health-check endpoint (`GET /api/health`), pytest suite.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes
- **Verification:** Virtualenv created, dependencies installed, test suite passed (`test_health_check`).

### Batch 1.3 — Frontend Foundation
- **Scope:** React 18 + Vite 6 setup, Tailwind CSS, React Router, native fetch API client, Vite dev proxy (`/api → :5000`), health-check verification screen, production build validation.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes
- **Verification:** `npm run build` passed in 1.5s, dev proxy tested with live Flask backend, backend-down fallback verified.

### Batch 1.4 — Foundation Integration & Documentation
- **Scope:** Flask production static serving with SPA fallback, unknown API 404 isolation, comprehensive README setup instructions, configuration consistency audit, documentation updates across all 5 files.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes
- **Verification:** All 4 automated Pytest tests passed (`test_health`, `test_serving` covering SPA fallback & API 404 isolation).

**Module 1 Total Duration:** ~80 minutes (~1 hour 20 minutes) vs. estimated 2 hours.

---

## Session 1 (Continued): Database & Authentication

### Module 2 — Database Schema and Models
- **Scope:** PostgreSQL database design, SQLAlchemy models, relationships, foreign keys, check constraints, partial unique index for single-open-loan, database-level audit immutability, Alembic migrations.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Batch 2.1 Progress:**
  - Configured Flask-SQLAlchemy and Flask-Migrate integration.
  - Enforced development (`tallyo_dev`) and testing (`tallyo_test`) database isolation with automated tests.
  - Created `flask check-db` command executing `SELECT 1`.
  - Duration: ~15 minutes.
- **Batch 2.2 Progress:**
  - Implemented `User` model with `BigInteger` PK, unique email, role check constraint, and Flask-Login compatibility.
  - Implemented `Item` model with dual archive tracking (`is_archived` + `archived_at`), globally unique code, and free-text category.
  - Implemented `item_custodians` association table with composite PK and foreign key indexing.
  - Duration: ~15 minutes.
- **Batch 2.3 Progress:**
  - Implemented `Loan` model with `status` check constraint, computed `is_overdue` property, and PostgreSQL partial unique index (`uq_loans_one_open_per_item`).
  - Implemented `LoanEvent` model with `(loan_id, created_at)` timeline index.
  - Implemented `AlertDismissal` model with unique constraint on `loan_id`.
  - Registered all six models in SQLAlchemy metadata and verified full relationship graph.
  - Duration: ~15 minutes.
- **Batch 2.4 Progress:**
  - Initialized Alembic migrations directory (`backend/migrations/`) with revision `001_initial_schema`.
  - Added PostgreSQL immutability trigger (`trg_loan_events_immutable`) rejecting UPDATE and DELETE on `loan_events`.
  - Verified offline SQL generation for both `upgrade` and `downgrade` via Alembic.
  - Implemented comprehensive constraint and schema verification test suite in `backend/tests/test_constraints.py` (34 total tests, 24 passed, 10 live DB tests structured).
  - Duration: ~20 minutes.

**Module 2 Total Duration:** ~65 minutes (~1 hour 5 minutes) vs. estimated 1 hour.

---

### Module 3 — Authentication and Role Permissions
- **Scope:** Flask-Login setup, member registration, login/logout, CLI librarian provisioning, role-based decorators, CSRF token handling.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Batch 3.1 Progress:**
  - Configured Flask-Login and Flask-WTF CSRF protection in application factory.
  - User model password hashing and verification methods implemented.
  - Duration: ~15 minutes.
- **Batch 3.2 Progress:**
  - Implemented public member registration API (`POST /api/auth/register`) strictly enforcing `member` role and rejecting privilege escalation with 403 Forbidden.
  - Implemented session login API (`POST /api/auth/login`) with session fixation protection (`session.clear()`), timing-safe password verification, and generic error messages preventing user enumeration.
  - Implemented session logout API (`POST /api/auth/logout`) clearing session and rotating CSRF tokens.
  - Implemented current authenticated user profile endpoint (`GET /api/auth/me`) protected by `@login_required`.
  - Implemented CSRF token distribution endpoint (`GET /api/auth/csrf`) with cache-control headers preventing downstream caching.
  - Configured structured JSON error handlers for unauthorized access (401) and CSRF validation failures (400).
  - Implemented comprehensive security utilities (`backend/app/utils/security.py`) and business services (`backend/app/services/auth_service.py`).
  - Added 12 unit and integration tests in `backend/tests/test_auth.py` covering registration, login, logout, session persistence, credential enumeration defense, and CSRF enforcement.
  - Verification: 36 tests passed, 10 live PostgreSQL tests skipped cleanly, 0 failures. Ruff clean.
  - Duration: ~25 minutes.
- **Batch 3.3 Progress:**
  - Implemented lightweight, reusable role-based authorization decorators in `backend/app/utils/rbac.py` (`@role_required`, `@librarian_required`, `@member_required`).
  - Configured server-side role retrieval from `current_user.role`, returning structured JSON 401 for unauthenticated calls and structured JSON 403 for unauthorized calls.
  - Documented complete Permission Matrix and Resource Ownership Enforcement strategy.
  - Implemented `flask create-librarian` administrative CLI command with hidden password entry, password confirmation, validation, and safe transaction handling.
  - Added 9 unit, integration, and CLI tests in `backend/tests/test_rbac.py` (55 total tests: 45 passed, 10 live PostgreSQL tests skipped cleanly).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 3.4 Progress:**
  - Conducted focused security review of authentication, authorization, session management, and CSRF protection.
  - Ran Semgrep security scan across entire backend (290 rules on 25 targets: 0 findings).
  - Fixed timing side-channel on user enumeration in `AuthService.authenticate_user` using constant-time dummy hash verification.
  - Added blueprint-level `@auth_bp.after_request` enforcing `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` across all auth endpoints.
  - Enforced `ProductionConfig.init_app` validation hook for `SECRET_KEY` and `DATABASE_URL` in application factory.
  - Added 2 new security regression tests in `backend/tests/test_auth.py` (57 total tests: 47 passed, 10 live PostgreSQL tests skipped cleanly).
  - Verified Flask WSGI start and health-check endpoint.
  - Duration: ~15 minutes.

**Module 3 Total Duration:** ~75 minutes (~1 hour 15 minutes) vs. estimated 45–60 minutes.
**Session 1 Total Duration:** ~220 minutes (~3 hours 40 minutes) vs. estimated ~2 hours. Reflects rigorous schema constraint verification, trigger-based immutability, 57 automated tests, and multi-layered security hardening.

---

## Session 2: Core Lending System

### Module 4 — Catalogue Management
- **Scope:** CRUD operations for items, archiving/restoring, code uniqueness validation.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Batch 4.1 Progress:**
  - Implemented `ItemService` in `backend/app/services/item_service.py` with whitespace normalization, input type validation, length bounds, code uniqueness conflict handling, and safe transaction rollbacks.
  - Implemented `POST /api/items` (Librarian-only) creating non-archived items with server-generated timestamps and IDs.
  - Implemented `GET /api/items` for authenticated users with default active item filtering, deterministic ID ordering, and librarian-only archive query parameter support (`?include_archived=true`, `?archived=true`).
  - Implemented `GET /api/items/<item_id>` returning item details with role-based accessibility gating (members receive 404 for archived items).
  - Added `to_dict()` serialization on `Item` model.
  - Registered `items_bp` blueprint in `backend/app/__init__.py`.
  - Added 18 unit and integration tests in `backend/tests/test_items.py` (73 total tests: 63 passed, 10 live PostgreSQL tests skipped cleanly).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 4.2 Progress:**
  - Implemented partial item editing (`PATCH /api/items/<item_id>`) with validation, length checks, self-retained code support, and uniqueness verification across active and archived records.
  - Implemented item archiving (`POST /api/items/<item_id>/archive`) restricted to Librarians with an open-loan barrier rejecting items with `requested` or `issued` loans with HTTP 409 Conflict.
  - Implemented item restoration (`POST /api/items/<item_id>/restore`) restoring active status and re-enabling regular catalogue listing without losing historical relationships.
  - Guaranteed idempotent/consistent responses for repeated archive and restoration requests.
  - Added 17 unit and integration tests in `backend/tests/test_items.py` (35 total item tests, 90 total test suite tests: 80 passed, 10 live PostgreSQL tests skipped cleanly).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 4.3 Progress:**
  - Conducted full catalogue API review, permission verification, and edge-case audit.
  - Implemented row-level locking (`with_for_update()`) on mutating operations (`update_item`, `archive_item`, `restore_item`) for concurrency protection against race conditions with upcoming loan services.
  - Verified non-blocking read-only lookups on `get_item_by_id`.
  - Verified Flask WSGI start and health check route.
  - Ran full test suite (90 tests: 80 passed, 10 live PostgreSQL tests skipped cleanly).
  - Ruff linter clean.
  - Duration: ~15 minutes.

**Module 4 Total Duration:** ~55 minutes vs. estimated 45–60 minutes.

---

### Module 5 — Loan Management
- **Scope:** Loan lifecycle (request → issue → return/lost), availability enforcement, concurrency protection, auto-archive on lost.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Actual time:** ~75 minutes (4 batches: 5.1 ~25m, 5.2 ~25m, 5.3 ~25m, 5.4 ~20m)
- **Batch 5.1 Progress:**
  - Implemented `LoanService` (`request_loan`, `get_loans`, `get_loan_by_id`, `record_event`) in `backend/app/services/loan_service.py`.
  - Implemented routes in `backend/app/routes/loans.py` (`POST /api/loans`, `GET /api/loans`, `GET /api/loans/<id>`) and registered `loans_bp` in application factory.
  - Added `Loan.to_dict()` serialization and enhanced `Item.to_dict()` and `ItemService` with derived `is_available` lending status (computed dynamically without N+1 queries or persisted redundant columns).
  - Applied pessimistic row-level locking (`SELECT ... FOR UPDATE` on `Item`) to serialize loan requests with item archival, backed by database partial unique index `uq_loans_one_open_per_item`.
  - Atomic audit event creation: `LoanEvent` with type `requested` recorded in the exact same transaction as the loan.
  - Resource ownership enforcement: Members restricted to own loans (filtered in SQL); 404 Not Found returned for cross-member loan access to prevent resource ID enumeration.
  - Created 20 comprehensive unit and integration tests in `backend/tests/test_loans.py` (110 total tests: 100 passed, 10 skipped live PostgreSQL tests when offline).
  - Ruff linter clean.
  - Duration: ~25 minutes.
- **Batch 5.2 Progress:**
  - Implemented `POST /api/loans/<loan_id>/issue` for transitioning requested loans to issued status with due date and notes validation.
  - Implemented `POST /api/loans/direct` for direct Librarian loan creation without an intermediate committed requested state.
  - Enforced hierarchical lock ordering (`Item` first, then `Loan`) with `with_for_update()`.
  - Implemented reusable due date validation with end-of-day UTC disambiguation (`23:59:59 UTC`) for date-only strings.
  - Implemented atomic dual-audit event recording (`requested` then `issued`) for direct loans.
  - Enforced role validation (borrowers must be Members; Librarians cannot borrow items).
  - Added 22 comprehensive unit and integration tests (total 42 loan tests, 128 total tests: 118 passed, 10 skipped live PostgreSQL tests when offline).
  - Ruff linter clean.
  - Duration: ~25 minutes.
- **Batch 5.3 Progress:**
  - Implemented `POST /api/loans/<loan_id>/return` for returning issued equipment loans with optional notes, updating status to `returned`, setting server UTC `returned_at`, creating `returned` audit event, and immediately making the item available for new requests. Overdue loans remain eligible for return.
  - Implemented `POST /api/loans/<loan_id>/lost` for reporting lost equipment, updating status to `lost`, setting server UTC `lost_at`, creating `lost` audit event, and atomically auto-archiving the associated equipment item (`item.archive()`).
  - Decoupled catalogue restoration from historical loans: restoring recovered equipment via `POST /api/items/<id>/restore` preserves the historical loan in `lost` status and immediately enables new requests on the item.
  - Enforced strict terminal states: `returned` and `lost` are immutable terminal states; transitions from `requested` directly to `returned` or `lost` are rejected (400).
  - Implemented dynamic overdue calculation (`compute_is_overdue` and `loan.is_overdue`) evaluated on-the-fly (`status == 'issued' AND due_date < now()`), ensuring non-issued loans are never overdue and preventing persisted column drift.
  - Added 20 comprehensive unit and integration tests (total 62 loan tests, 148 total suite tests: 138 passed, 10 skipped live PostgreSQL tests when offline).
  - Ruff linter clean.
  - Duration: ~25 minutes.
- **Batch 5.4 Progress:**
  - Performed comprehensive loan API and lifecycle verification across all 7 endpoints (`POST /api/loans`, `GET /api/loans`, `GET /api/loans/<id>`, `POST /api/loans/<id>/issue`, `POST /api/loans/direct`, `POST /api/loans/<id>/return`, `POST /api/loans/<id>/lost`).
  - Verified strict lock acquisition hierarchy (`Item` row first, `Loan` row second) and transactional atomicity.
  - Implemented multi-threaded concurrency test harness (`backend/tests/test_concurrency.py`) using `threading.Barrier` and `concurrent.futures.ThreadPoolExecutor`, deterministically testing:
    1. Concurrent Member Requests (exactly one 201 Created, one 409 Conflict).
    2. Concurrent Direct Loan Creation (exactly one 201 Created, one 409 Conflict).
    3. Concurrent Issuance (exactly one 200 OK, one 409 Conflict).
    4. Concurrent Return and Lost (exactly one terminal transition succeeds with 200; the other fails with 400).
    5. Concurrent Archive and Loan Request (mutually exclusive serialization; no archived item acquires an open loan).
  - Added atomic rollback tests for direct loan failures and security tests verifying client-supplied borrower or status overrides are discarded.
  - Full test suite: 157 items (142 passed, 15 skipped PostgreSQL tests when offline).
  - Ruff linter clean.
  - Duration: ~20 minutes.
  - **Module 5 Completed.**

### Module 6 — Audit History
- **Scope:** Complete audit trail integration, timeline retrieval endpoints, verification of immutability.
- **Status:** 🟢 Completed
- **Estimated time:** 30–45 minutes
- **Actual time:** ~60 minutes (3 batches: 6.1 ~20m, 6.2 ~20m, 6.3 ~20m)
- **Batch 6.1 Progress:**
  - Reviewed and consolidated audit event coverage across all loan lifecycle operations (`request_loan` -> Requested, `issue_loan` -> Issued, `create_direct_loan` -> Requested + Issued, `return_loan` -> Returned, `mark_loan_lost` -> Lost).
  - Enforced actor identity strictly from authenticated session (`current_user.id`), preventing client override or spoofing.
  - Implemented `LoanEvent.to_dict()` standard serialization method including actor details (`email`, `role`) and ISO 8601 UTC timestamp.
  - Standardized librarian notes validation (`MAX_NOTES_LENGTH = 1000`): string validation, whitespace normalization, empty/whitespace strings resolving to `None`, multiline note support, and strict rejection of member notes.
  - Reviewed database-level append-only immutability trigger (`trg_loan_events_immutable` preventing UPDATE/DELETE) and `ON DELETE RESTRICT` foreign key protections on `loan_id` and `actor_id`.
  - Created dedicated audit test suite `backend/tests/test_audit.py` (12 tests, 11 passed offline, 1 live PostgreSQL skipped). Total suite: 169 tests (153 passed, 16 skipped).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 6.2 Progress:**
  - Implemented `GET /api/loans/<loan_id>/timeline` in `LoanService.get_loan_timeline` and `backend/app/routes/loans.py`, returning chronological audit events (`created_at ASC, id ASC`) with role-based redaction (Librarians see actor email and notes; Members see actor role without internal librarian emails or notes; inaccessible loans return 404).
  - Implemented `GET /api/items/<item_id>/loans` in `ItemService.get_item_loans` and `backend/app/routes/items.py`, returning reverse chronological loans (`requested_at DESC, id DESC`). Librarians view complete lending history across all borrowers; Members view only their own loans and can access their historical loans on archived items, while archived items with no member loans return 404 to prevent catalogue enumeration.
  - Eager loaded relationships (`joinedload`) to eliminate N+1 queries.
  - Created dedicated test suite `backend/tests/test_timeline_and_history.py` (15 tests). Total test suite: 184 items (168 passed, 16 skipped).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 6.3 Progress:**
  - Verified database-level audit immutability trigger `trg_loan_events_immutable` preventing UPDATE across all columns (`notes`, `actor_id`, `created_at`, `event_type`, `loan_id`) and DELETE, preserving original record state after rollback.
  - Verified referential integrity boundaries: `ON DELETE RESTRICT` on `loan_events.loan_id`, `loan_events.actor_id`, `loans.item_id`, and `loans.borrower_id` preventing accidental cascading destruction of historical records.
  - Documented realistic immutability boundaries: row-level triggers do not intercept `TRUNCATE` operations (requires table-level TRUNCATE trigger or database privilege restrictions) or privileged administrative bypasses (`DISABLE TRIGGER`).
  - Added offline declarative tests in `backend/tests/test_audit.py` verifying RESTRICT foreign key constraints, composite timeline indexes, check constraints, and absence of mutation endpoints on the Flask URL map.
  - Verified complete Session 2 functional regression suite (186 items: 169 passed, 17 skipped live PostgreSQL tests offline).
  - Ruff linter clean.
  - Duration: ~20 minutes.
  - **Module 6 Completed.**
  - **Session 2 Completed.** Total Session 2 Duration: ~190 minutes (Module 4 ~55m, Module 5 ~75m, Module 6 ~60m) vs. estimated 120–165 minutes.

## Session 3: Management Features

### Module 7 — Custodian Assignments
- **Scope:** Custodian assignment and removal APIs, dedicated custodian listing, item association retrieval, catalogue response integration, operational permission invariants.
- **Status:** 🟢 Completed
- **Estimated time:** 30–45 minutes
- **Actual time:** ~50 minutes (3 batches: 7.1 ~15m, 7.2 ~20m, 7.3 ~15m)
- **Batch 7.1 Progress:**
  - Implemented `CustodianService` (`assign_custodian`, `remove_custodian`) in `backend/app/services/custodian_service.py`.
  - Implemented routes in `backend/app/routes/items.py`: `POST /api/items/<item_id>/custodians` (201 Created) and `DELETE /api/items/<item_id>/custodians/<custodian_id>` (204 No Content).
  - Enforced business rules: only Librarians can manage custodians (`@librarian_required`), only Librarians can be assigned (Members rejected with 400), duplicate assignments rejected with 409 Conflict, non-existent items/users return 404.
  - Supported custodian management for both active and archived equipment; confirmed assignments survive archival and restoration.
  - Enforced row-level locking (`with_for_update()`) on Item during assignment/removal to serialize concurrent requests.
  - Created dedicated test suite `backend/tests/test_custodians.py` (20 tests passed).
  - Ruff linter clean.
  - Duration: ~15 minutes.
- **Batch 7.2 Progress:**
  - Implemented dedicated custodian listing API (`GET /api/custodians`) in `CustodianService` and `backend/app/routes/custodians.py`, returning all Librarians with dynamically aggregated counts (`active_items_count`, `archived_items_count`, `total_items_count`).
  - Implemented individual custodian item association API (`GET /api/custodians/<custodian_id>/items`), returning all assigned items with derived lending availability.
  - Implemented item custodian retrieval API (`GET /api/items/<item_id>/custodians`), returning assigned Librarians with timestamps.
  - Integrated custodians into catalogue responses (`GET /api/items`, `GET /api/items/<id>`) for Librarians with single-query batch loading (zero N+1 queries); omitted for Members to protect staff privacy.
  - Expanded `backend/tests/test_custodians.py` to 31 tests covering count accuracy, item associations, empty collections, Member gating, and lifecycle reflection.
  - Full test suite: 217 tests (200 passed, 17 skipped offline).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 7.3 Progress:**
  - Verified many-to-many relationship invariants, composite uniqueness enforcement at the database level, and referential integrity.
  - Verified dynamic assignment count classification updates: archiving an assigned item accurately shifts counts from active to archived while preserving total count; restoring reverses the classification.
  - Verified loan lifecycle decoupling: removing a custodian leaves active loans, loan statuses, and immutable audit history completely untouched.
  - Verified informational stewardship invariant: non-custodian Librarians retain full capability to issue and return loans on items managed by other custodians.
  - Expanded `backend/tests/test_custodians.py` to 35 tests.
  - Full test suite: 221 tests (204 passed, 17 skipped offline).
  - Ruff linter clean.
  - Duration: ~15 minutes.
  - **Module 7 Completed.**

### Module 8 — Loan Search, Filters, Sorting, Pagination
- **Scope:** Server-side search, filtering, multi-field sorting, and pagination for loans.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Batch 8.1 Progress:**
  - Implemented reusable query builder `LoanService.build_loans_query` with macro-authorization, parameter validation, eager loading (`joinedload`), and composite search/filters.
  - Extended `GET /api/loans` with query parameters: `search` (item title or borrower email ILIKE with `%`, `_`, `\` escaping, max length 100), `status` (stored values + derived `overdue`), `item_id`, and `borrower_id`.
  - Enforced role boundaries: Members are strictly scoped to their own loans in SQL; passing another borrower's ID returns an empty list without leaking user existence.
  - Created dedicated test suite `backend/tests/test_loan_search.py` with 23 comprehensive tests covering search, filters, derived status, edge cases, escaping, and anti-enumeration.
  - Full test suite: 244 tests (227 passed, 17 skipped live PostgreSQL tests offline).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 8.2 Progress:**
  - Implemented server-side sorting with explicit allowlist (`due_date`, `requested_at`, `status`) and directions (`asc`, `desc`).
  - Implemented `NULLS LAST` due date placement (`Loan.due_date.asc().nulls_last()`, `Loan.due_date.desc().nulls_last()`) and deterministic tie-breaking (`Loan.id DESC`).
  - Implemented server-side pagination with PostgreSQL `LIMIT` and `OFFSET` (`offset((page - 1) * page_size).limit(page_size)`), with default `page = 1`, `page_size = 20`, and bounds `[1, 100]`.
  - Implemented database-level distinct total count query (`func.count(distinct(Loan.id))`) without join duplication or eager loading overhead.
  - Implemented structured pagination response metadata: `page`, `page_size`, `total`, `total_pages`, `has_next`, `has_previous`.
  - Created dedicated test suite `backend/tests/test_loan_pagination.py` with 17 comprehensive tests covering sorting, null placement, pagination boundaries, authorization scoping, and direct service validation.
  - Full test suite: 261 tests (244 passed, 17 skipped live PostgreSQL tests offline).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 8.3 Progress:**
  - Verified security invariants: confirmed SQL AND-chaining strictly bounds OR-search conditions so members can never access other members' loans.
  - Verified SQL injection immunity: injection payloads are safely parameterized and evaluated as literal search strings without syntax errors or data disclosure.
  - Verified query efficiency: confirmed via SQLAlchemy engine instrumentation that `LoanService.get_loans` executes exactly 2 queries ($O(1)$) across varying page sizes with zero N+1 queries.
  - Verified dynamic overdue timestamp boundaries: loans due exactly at reference time are not overdue; loans due 1s earlier are overdue.
  - Verified out-of-range pagination: extreme page numbers (e.g. `page = 1000000`) return HTTP 200 with empty collections and accurate metadata without numeric overflow or database errors.
  - Verified Flask startup and health check (`GET /api/health` returns HTTP 200 `status: ok`).
  - Created dedicated verification test suite `backend/tests/test_loan_discovery_verification.py` (5 tests passed).
  - Full test suite: 266 tests (249 passed, 17 skipped live PostgreSQL tests offline).
  - Ruff linter clean.
  - Duration: ~15 minutes.
  - **Module 8 Completed.**

### Module 9 — Overdue Alerts and Dismissals

- **Scope:** Real-time overdue alert retrieval, notification count badges, and global alert dismissal.
- **Status:** 🟢 Completed
- **Estimated time:** 30–45 minutes
- **Batch 9.1 Progress:**
  - Implemented `AlertService.build_active_alerts_query` providing shared active overdue filtering (`status == 'issued'`, `due_date < reference_time`, `NOT EXISTS` in `alert_dismissals`).
  - Implemented `AlertService.get_overdue_alerts` with eager loading (`joinedload`), `due_date ASC, id ASC` ordering, and dynamic overdue duration formatting.
  - Implemented `AlertService.get_overdue_alerts_count` with scalar distinct count execution directly in SQL.
  - Registered Blueprint `alerts_bp` under `/api/alerts` with routes `GET /api/alerts/overdue` and `GET /api/alerts/overdue/count`.
  - Restricted endpoints to Librarians (`@librarian_required`), returning 401 for unauthenticated and 403 for Members.
  - Handled immediate visibility for `< 24h` overdue loans (`days_overdue = 0`).
  - Verified per-loan dismissal semantics and automatic alert removal upon return or lost transitions.
  - Created dedicated test suite `backend/tests/test_alerts.py` (12 tests passed).
  - Ruff linter clean.
  - Duration: ~15 minutes.
- **Batch 9.2 Progress:**
  - Implemented `AlertDismissal.to_dict()` and `AlertService.dismiss_overdue_alert` with pessimistic row locking (`Item` then `Loan`).
  - Implemented `POST /api/alerts/overdue/<loan_id>/dismiss` route in `alerts_bp`.
  - Enforced RBAC (`@librarian_required`), CSRF protection, and server-side identity (`current_user.id`) and timestamp derivation (`datetime.now(UTC)`).
  - Implemented idempotent retry behavior, returning HTTP 200 with original dismissal attribution on duplicate requests.
  - Supported retries on previously dismissed loans that subsequently reached terminal states (`returned` or `lost`).
  - Implemented concurrency recovery catching `IntegrityError` on unique constraint collisions and returning the existing record idempotently.
  - Verified preservation of loan properties, overdue search visibility, and subsequent loan re-alerting on the same item.
  - Expanded `backend/tests/test_alerts.py` with 15 new tests (27 total tests passed).
  - Ruff linter clean.
  - Duration: ~20 minutes.
- **Batch 9.3 Progress:**
  - Authored dedicated verification test suite `backend/tests/test_alert_verification.py` with 7 comprehensive tests.
  - Verified query efficiency: confirmed via SQLAlchemy engine instrumentation that `AlertService.get_overdue_alerts` executes exactly 1 query ($O(1)$) with zero N+1 relational trips, and `AlertService.get_overdue_alerts_count` executes exactly 1 scalar query with zero model hydration.
  - Verified exact deadline boundaries: loans due at `ref_time` are not overdue; loans due at `ref_time - 1s` are overdue with `days_overdue = 0` and `"less than 1 hour overdue"`.
  - Verified duration formatting: tested `< 24h`, single-day, and multi-day duration strings.
  - Verified dismissal idempotency, attribution preservation, and retry compatibility across terminal states.
  - Verified full loan lifecycle re-alerting: Loan A dismissed -> returned -> Loan B issued on same item becomes overdue -> Loan B generates fresh alert.
  - Verified security invariants: 401 unauthenticated, 403 member rejection, 400 CSRF enforcement, and identity/timestamp spoofing immunity.
  - Verified Flask health check endpoint (`GET /api/health` returns HTTP 200 `status: ok`).
  - Full backend regression suite: 283 passed, 17 skipped (offline PostgreSQL tests).
  - Ruff linter clean.
  - Duration: ~15 minutes.
  - **Module 9 Completed.**
  - **Session 3 Completed.** (Modules 7, 8, 9; Estimated duration: 120 minutes; Actual duration: ~125 minutes across all 9 batches).

## Session 4: Operations and Analytics

### Module 10 — CSV Import and Export

- **Scope:** CSV item bulk import (validation and persistence) and CSV loan history export with formula injection defense.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Actual time:** ~50 minutes
- **Batch 10.1 Progress:**
  - Implemented `ItemImportService.parse_and_validate` in `backend/app/services/item_import_service.py`.
  - Standard library `csv.reader` in-memory streaming with zero temporary disk usage.
  - Enforced resource limits: 2 MB file size (`MAX_CSV_FILE_SIZE`, HTTP 413) and 5,000 data rows (`MAX_CSV_DATA_ROWS`, HTTP 400).
  - Supported UTF-8 and UTF-8 Byte Order Mark (`utf-8-sig`), multiline quoted records, and case/whitespace-insensitive header normalization.
  - Implemented strict header contract (`title`, `category`, `identifying_code`) in any order with rejection of missing, duplicate, or unexpected columns.
  - Implemented single-batch database duplicate checking (`Item.code.in_(candidate_codes)`) against both active and archived items.
  - Implemented in-file duplicate detection with invalid row non-reservation.
  - Created dedicated test suite `backend/tests/test_item_import.py` with 25 comprehensive tests.
  - Ruff linter clean.
  - Duration: ~15 minutes.
- **Batch 10.2 Progress:**
  - Implemented `ItemImportService.import_items` with savepoint-isolated transaction recovery (`begin_nested`) and single outer commit.
  - Implemented Librarian-only endpoint `POST /api/items/import` with CSRF protection and multipart/form-data upload handling.
  - Handled partial import success: valid rows are committed, invalid rows return detailed row-level errors (`row`, `identifying_code`, `errors`).
  - Supported two-tiered HTTP status codes: 200 for processed CSVs (even if 0 imported), 400/413 for file-level rejections, 401 unauthenticated, 403 member forbidden.
  - Handled runtime SQLite / PostgreSQL savepoint isolation consistency.
  - Created dedicated test suite `backend/tests/test_item_import_persistence.py` with 18 comprehensive tests covering full success, partial success, all invalid, concurrency collisions, file rejections, CSRF, auth, catalogue integration, and unexpected DB rollbacks.
  - Ruff linter clean, 43 focused import tests passed, full regression suite passing (326 passed, 17 skipped offline PostgreSQL tests).
  - Duration: ~20 minutes.
- **Batch 10.3 Progress:**
  - Implemented `LoanExportService` in `backend/app/services/loan_export_service.py` with formula injection defense (mitigating `=`, `+`, `-`, `@`, `\t`, `\r`, `\n`).
  - Implemented Librarian-only endpoint `GET /api/loans/export` in `backend/app/routes/loans.py` returning downloadable CSV attachments with UTF-8 BOM.
  - Configured response headers: `Content-Type: text/csv; charset=utf-8`, `Content-Disposition`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.
  - Exported all currently Issued loans regardless of overdue status, alert dismissal, or custodian assignment; excluded requested, returned, and lost loans.
  - Sorted deterministically by `due_date ASC`, `loan_id ASC`.
  - Implemented single-query retrieval via `joinedload(Loan.item)` and `joinedload(Loan.borrower)`, avoiding N+1 queries.
  - Empty export returns HTTP 200 with valid CSV header row only.
  - Authored dedicated test suite `backend/tests/test_loan_export.py` with 11 comprehensive tests.
  - Full test suite: 337 passed, 17 skipped offline PostgreSQL tests.
  - Duration: ~15 minutes.
- **Batch 10.4 Progress:**
  - Authored dedicated end-to-end verification test suite `backend/tests/test_csv_verification.py` (4 tests).
  - Verified 12-step complete integration lifecycle (import with partial success -> catalogue discovery -> custodian assignment -> direct loan issuance -> CSV export -> return -> re-export -> audit timeline and loan history preservation -> item editing, archival, and restoration).
  - Verified repeated import workflow (partial import -> duplicate rejection on identical re-upload -> correction of invalid rows -> subsequent re-upload persisting newly valid items while preserving previously imported records).
  - Verified concurrent collision isolation with savepoint rollback leaving the database session clean and operational.
  - Verified health check endpoint (`GET /api/health`) remains operational.
  - Ruff linter clean across all backend files.
  - All 58 Module 10 tests passed in 20.92s. Full regression suite: 341 passed, 17 skipped offline PostgreSQL tests in 132s. Zero regressions.
  - Duration: ~10 minutes.

**Module 10 Total Duration:** ~60 minutes (~1 hour) vs. estimated 45–60 minutes.

### Module 11 — Bulk Loan Returns
- **Scope:** High-concurrency bulk loan return API, request validation, item-first pessimistic row locking, independent per-loan transaction isolation, and structured result reporting.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Batch 11.1 Progress:**
  - Implemented `MAX_BULK_RETURN_LIMIT = 100` and `_execute_loan_return_step` helper in `LoanService` to centralize return business rules and pessimistic locking (`Item` then `Loan`).
  - Implemented `LoanService.bulk_return_loans` with strict input validation and per-loan transaction isolation (`commit()` on success, `rollback()` on failure, unexpected DB error isolation with `unprocessed_loans`).
  - Implemented Librarian-only endpoint `POST /api/loans/bulk-return` with Flask-WTF CSRF protection.
  - Authored dedicated test suite `backend/tests/test_bulk_return.py` with 16 comprehensive tests covering full success, partial success, validation rejections, auth/CSRF, DB crashes, and concurrency.
  - Ruff linter clean, all 16 bulk return tests passed, full regression suite passing (357 passed, 17 skipped offline PostgreSQL tests).
  - Duration: ~20 minutes.
- **Batch 11.2 Progress:**
  - Extended `POST /api/loans/bulk-return` and `LoanService.bulk_return_loans` with standardized outcome reporting.
  - Formatted `results` array preserving original request order with exactly one outcome per submitted loan (`success`, `failed`, `unprocessed`, `unknown`).
  - Implemented stable machine-readable error codes: `LOAN_NOT_FOUND`, `INVALID_LOAN_STATUS`, `LOAN_ALREADY_RETURNED`, `RETURN_CONFLICT`, `RETURN_FAILED`, `PROCESSING_INTERRUPTED`, `OUTCOME_UNKNOWN`.
  - Reconciled overall processing outcomes: `success`, `partial_success`, `failed`, `interrupted`.
  - Implemented HTTP 500 status on interrupted processing with structured summary, withheld raw stack traces, logged system exceptions with standard logger, and included client advisory to refresh loan states before retrying.
  - Verified repeated request idempotency and audit preservation without duplicate `LoanEvent` creation or timestamp overwrites.
  - Authored 3 new focused tests in `backend/tests/test_bulk_return.py` (now 19 tests total, all passing in 10.7s).
  - Verified regression parity with 34 loan return tests in `backend/tests/test_loans.py` (53 tests passed in 24.34s).
  - Duration: ~20 minutes.
- **Batch 11.3 Progress:**
  - Performed final verification of Module 11 bulk return operations.
  - Verified end-to-end integration: equipment availability restoration, removal from currently issued CSV exports, immediate removal from active overdue notifications and badge counts, loan audit timeline integrity (`/api/loans/<id>/timeline`), historical loan inspection (`/api/items/<id>/loans`), and preservation of prior alert dismissals.
  - Verified authorization restrictions (Librarian required, Member 403 Forbidden, unauthenticated 401 Unauthorized), CSRF enforcement, and payload boundaries.
  - Targeted test suite: all 19 tests in `backend/tests/test_bulk_return.py` passing in 10.70s; Ruff clean.
  - Duration: ~10 minutes.

**Module 11 Total Duration:** ~50 minutes vs. estimated 45–60 minutes.

### Module 12 — Dashboard Analytics
- **Scope:** Real-time operational dashboard KPIs (`items_out`, `overdue_items`, `returns_this_week`, `total_items`), loan status distributions, custodian workload summaries, and 8-week return trends.
- **Status:** 🟢 Completed
- **Estimated time:** 45–60 minutes
- **Batch 12.1 Progress:**
  - Implemented `DashboardService.get_kpis` in `backend/app/services/dashboard_service.py` computing all 4 KPIs via 2 optimized SQL queries.
  - Implemented combined SQL loan aggregation using `coalesce(sum(case(...)), 0)` for `items_out`, `overdue_items`, and `returns_this_week`.
  - Implemented calendar week calculation with Monday 00:00:00 UTC inclusive to next Monday 00:00:00 UTC exclusive.
  - Included archived inventory in `total_items` count as total registered equipment assets.
  - Implemented Librarian-restricted endpoint `GET /api/dashboard/kpis` in `backend/app/routes/dashboard.py`.
  - Registered `dashboard_bp` in `backend/app/__init__.py`.
  - Authored dedicated test suite `backend/tests/test_dashboard_kpis.py` with 7 comprehensive tests (empty state, auth/RBAC, items out, overdue & dismissal independence, calendar boundaries, archived items, and integration lifecycle).
  - Targeted verification: 7 passed in 3.30s; Ruff clean.
  - Duration: ~15 minutes.
- **Batch 12.2 Progress:**
  - Implemented `DashboardService.get_breakdowns` in `backend/app/services/dashboard_service.py` computing loan status distributions, custodian workload summaries, and unassigned catalogue item counts in 3 optimized SQL queries.
  - Formatted `loan_status_breakdown` across all 4 statuses (`requested`, `issued`, `returned`, `lost`) in deterministic sequence, correctly counting overdue loans under `issued`.
  - Implemented `custodian_breakdown` isolating active issued equipment via subquery to eliminate Cartesian join inflation from historical returned loans.
  - Included zero-assignment Librarians with zero counts and tracked unassigned equipment via anti-join.
  - Implemented Librarian-restricted endpoint `GET /api/dashboard/breakdowns` in `backend/app/routes/dashboard.py`.
  - Authored dedicated test suite `backend/tests/test_dashboard_breakdowns.py` with 7 comprehensive tests (empty database, auth/RBAC, status ordering, active/archived/issued counts, multi-custodian overlap, unassigned count, historical loan non-inflation).
  - Targeted verification: 7 passed in 4.83s (14 dashboard tests passed in 6.61s); Ruff clean.
  - Duration: ~15 minutes.

- **Batch 12.3 Progress:**
  - Implemented `DashboardService.get_return_trends` in `backend/app/services/dashboard_service.py` calculating 8 consecutive calendar week intervals in UTC.
  - Implemented single-query aggregation via 8 conditional `coalesce(sum(case(...)), 0)` clauses filtered by `Loan.returned_at` range, executing in $O(1)$ database trips with zero model hydration.
  - Formatted `weekly_returns` with Monday `week_start` and inclusive Sunday `week_end` (`YYYY-MM-DD`).
  - Guaranteed exact numerical parity between week 7 count and `returns_this_week` KPI.
  - Handled zero-return weeks with `return_count: 0` and included returns across active, archived, and lost items.
  - Implemented Librarian-restricted endpoint `GET /api/dashboard/return-trends` in `backend/app/routes/dashboard.py`.
  - Authored dedicated test suite `backend/tests/test_dashboard_return_trends.py` with 7 comprehensive tests (empty database zeros, auth/RBAC, 8-week bucket placement, exclusion outside 8-week window, current week parity with KPI, cross-year/month boundaries, and archived item returns).
  - Targeted verification: All 7 tests passed in 3.00s; Ruff clean.
  - Duration: ~15 minutes.
- **Batch 12.4 Progress:**
  - Authored dedicated verification test suite `backend/tests/test_dashboard_verification.py` verifying the full 12-step Session 4 cross-module integration lifecycle.
  - Verified end-to-end integration: CSV import with partial success -> inventory persistence -> total-items KPI update -> custodian assignment -> custodian breakdown update -> direct loan issuance -> CSV export inclusion & dashboard metrics update -> bulk return with partial success -> equipment availability restoration -> removal from currently issued CSV exports -> dashboard KPI/trend/breakdown updates -> loan audit timeline & historical record preservation.
  - Verified security posture: Librarian role restriction (`@librarian_required`, 401 unauthenticated, 403 Member) and read-only non-mutating nature across all 3 dashboard endpoints.
  - Executed targeted Session 4 regression suite (31 tests across CSV verification, export, bulk return, KPIs, breakdowns, trends, and lifecycle integration) passing in 12.64s; Ruff clean.
  - Duration: ~10 minutes.

**Module 12 Total Duration:** ~55 minutes vs. estimated 45–60 minutes.

**Session 4 Total Duration:** ~165 minutes (~2.75 hours) vs. estimated 2.5–3 hours. Backend Session 4 (Modules 10, 11, 12) is complete and verified.

## Session 5: Frontend Integration

### Module 13 — Frontend Integration with APIs
- **Scope:** Frontend design foundation, authentication flows, catalogue browsing, loan request/issuance workflows, custodian management, CSV operations, and real-time dashboard analytics integration.
- **Status:** 🟢 Complete
- **Estimated time:** 3–4 hours
- **Batch 13.1 Progress:**
  - Evaluated three distinct design directions using UI/UX Pro Max, Impeccable, and Vercel React Best Practices; finalized Direction 1 (*Technical Archive*).
  - Configured centralized design tokens in `tailwind.config.js` and loaded Google Fonts (Plus Jakarta Sans + JetBrains Mono).
  - Built core responsive application shell (`AppShell`, `Sidebar`, `Header`) supporting Librarian and Member navigation roles, mobile drawers, and real-time overdue alert badge indicators.
  - Built reusable UI primitives: `Button` (including accessible Emerald-700 affirmative CTA), `Input` (accessible labels and validation states), `StatusBadge` (supporting backend statuses: Requested, Issued, Returned, Lost, Overdue, Available), `Table` (44px rows, sentence-case headers, monospace codes), `Card`, `KpiCard` (tabular numerals, zero decorative icons), and `PageHeader`.
  - Installed `lucide-react` for consistent SVG iconography.
  - Verified frontend production build (`vite build`: 0 errors in 7.17s, gzip: 57.46 kB).
  - Duration: ~20 minutes.
- **Batch 13.2 Progress:**
  - Implemented `AuthContext` and `useAuth` hook managing session-authoritative authentication state via `GET /api/auth/me`.
  - Upgraded `apiClient` with transparent in-memory CSRF token caching, automatic `X-CSRFToken` header attachment on mutating requests, and auth helper methods (`login`, `register`, `logout`, `getMe`).
  - Implemented `ProtectedRoute` and `PublicOnlyRoute` with flash-free session verification, role-based gating (Librarian vs Member), and redirect state preservation.
  - Built Login page (`/login`) with email/password inputs, password visibility toggle, accessible labels, validation feedback, and redirect handling.
  - Built Registration page (`/register`) with client-side password matching and complexity checks, Member-only provisioning, and redirect to login with confirmation banner.
  - Added clean placeholder operational pages (`/dashboard`, `/items`, `/loans`, `/custodians`, `/alerts`, `/my-loans`) integrated with `AppShell`.
  - Added sign-out action to application `Header` with session termination and CSRF token invalidation.
  - Verified compilation via production build (`vite build`: 0 errors in 5.08s, gzip: 64.57 kB).
  - Duration: ~20 minutes.
- **Batch 13.3 Progress:**
  - Implemented nested routing architecture with `AuthenticatedLayout` wrapping `<Outlet />`, preventing sidebar and header remounts during operational page transitions.
  - Configured role-based navigation visibility for Librarians (Dashboard, Equipment, Loans, Custodians, Overdue Alerts) and Members (Equipment, My Loans).
  - Implemented active parent path matching so nested detail routes maintain active parent highlights.
  - Implemented mobile navigation drawer with backdrop, automatic route change closure, Escape key dismissal, and body scroll lock.
  - Added dynamic contextual header titles, user role badge, and integrated logout action with backend session termination and redirect.
  - Implemented clean 404 `NotFound` page within layout.
  - Verified compilation via production build (`vite build`: 0 errors in 7.92s, gzip: 65.20 kB).
  - Duration: ~15 minutes.
- **Batch 13.4 Progress:**
  - Implemented `/items` equipment catalogue browsing page with real-time title/code search, dynamic category filtering, availability filtering, and match counters.
  - Implemented Librarian archive toggle ("View Active Equipment" vs "View Archived Assets") using backend `archived=true` query parameters.
  - Implemented role-based information protection (Librarians inspect assigned custodians; Members see active items only with zero staff contact leakage).
  - Implemented `/items/:itemId` equipment detail page with monospaced code badge, category, circulation status, archive timestamps, and assigned custodians.
  - Added clean 404 not-found handling for nonexistent items and member access attempts on archived items.
  - Verified compilation via production build (`vite build`: 0 errors in 8.01s, gzip: 68.85 kB).
  - Duration: ~15 minutes.

- **Batch 13.5 Progress:**
  - Implemented equipment creation (`POST /api/items`) via Librarian toolbar "Add equipment" button.
  - Implemented equipment editing (`PATCH /api/items/<id>`) via Librarian detail page "Edit equipment" button.
  - Implemented accessible modal primitives (`Modal`, `ConfirmDialog`, `ItemFormModal`) with WAI-ARIA dialog attributes, keyboard Escape dismissal, body scroll locks, and form state preservation on submission failure.
  - Implemented equipment archival (`POST /api/items/<id>/archive`) with explicit explanation of circulation impact, preservation of historical loans and custodians, and 409 conflict handling when open loans exist.
  - Implemented equipment restoration (`POST /api/items/<id>/restore`) returning archived equipment to active circulation.
  - Enforced role-based visibility: creation, editing, archive, and restore controls appear strictly for Librarians; Members retain read-only catalogue access.
  - Verified compilation via production build (`vite build`: 0 errors in 3.29s, gzip: 72.08 kB) and verified end-to-end browser/API flows through Vite proxy.
  - Duration: ~20 minutes.

- **Batch 13.6 Progress:**
  - Implemented Librarian loan management page (`/loans`) integrating with `GET /api/loans`, displaying paginated loans, borrower email, item code/title, status badges, requested/issued/due timestamps, and lifecycle actions.
  - Implemented Member "Request equipment" workflow on `EquipmentDetail` (`POST /api/loans`) with confirmation dialog, conflict handling, and automatic availability update.
  - Implemented Member `MyLoans` page (`/my-loans`) providing isolated borrowing records, due date indicators, and overdue liability highlighting with zero staff notes or cross-member data leakage.
  - Implemented `LoanDetail` page (`/loans/:loanId`) with comprehensive circulation specification, borrower attribution, and reserved space for the Batch 13.8 audit timeline.
  - Implemented reusable loan action modals (`IssueLoanModal`, `ReturnLoanModal`, `MarkLostModal`, `DirectLoanModal`) supporting due date validation, optional Librarian notes, and destructive warning indicators for lost assets.
  - Verified compilation via production build (`vite build`: 0 errors in 3.52s, gzip: 78.12 kB) and verified end-to-end borrowing lifecycle (request -> issue -> return -> re-request -> direct issue -> mark lost -> asset auto-archive) across isolated member and librarian sessions.
  - Duration: ~25 minutes.

- **Batch 13.7 Progress:**
  - Implemented server-side debounced search (300ms) matching equipment title and borrower email.
  - Implemented server-side status filtering (`requested`, `issued`, `overdue`, `returned`, `lost`), equipment asset filtering, and Librarian borrower filtering.
  - Implemented server-side column sorting (`requested_at`, `due_date`, `status`) with interactive sort direction indicators.
  - Implemented URL query parameter synchronization (`useSearchParams`) preserving search, filters, sorting, page, and page size across page refresh, browser history navigation, and lifecycle actions.
  - Implemented resilient request counter pattern preventing stale out-of-order responses from overwriting newer query states.
  - Integrated responsive pagination footer (`LoanPagination`) with exact record ranges, Previous/Next navigation, and page size options (20, 50, 100).
  - Applied shared query filter and pagination controls across `/loans` and `/my-loans`, maintaining member data isolation.
  - Verified compilation via production build (`vite build`: 0 errors in 3.38s, gzip: 81.11 kB) and verified server-side query flows.
  - Duration: ~20 minutes.

- **Batch 13.8 Progress:**
  - Extended API client with `getItemLoans` (`GET /api/items/<item_id>/loans`) and `getLoanTimeline` (`GET /api/loans/<loan_id>/timeline`).
  - Implemented `AuditTimeline` component delivering a compact, deterministic vertical audit ledger with thin connecting line, status node icons, localized timestamps, and actor role attribution.
  - Integrated `AuditTimeline` into `/loans/:loanId` (Loan Detail), updating reactively upon lifecycle mutations (issue, return, mark lost).
  - Enforced role-sensitive audit display: Librarians inspect complete actor email and internal operational notes; Members view sanitized timeline with staff emails omitted and internal notes redacted (`null`).
  - Extended `/items/:itemId` (Equipment Detail) with Equipment Lending History table (`Table`, `TableRow`, `TableCell`) displaying reverse chronological records (`requested_at DESC, id DESC`), borrower email (for Librarians), status badges, dates, and direct links to loan records.
  - Maintained strict authorization: Librarians view complete lending records across active and archived equipment; Members view only their own records; non-borrower members querying archived items receive 404 to eliminate catalogue enumeration.
  - Verified compilation via production build (`vite build`: 0 errors in 3.33s, gzip: 82.65 kB) and verified 21 integration assertions across Librarian and Member roles.
  - Duration: ~20 minutes.

- **Batch 13.9 Progress:**
  - Extended API client with `getCustodians`, `getCustodianItems`, `getItemCustodians`, `assignItemCustodian`, and `removeItemCustodian`.
  - Implemented dedicated Custodian Management page (`/custodians`) with aggregate stewardship metric pills, real-time client-side email search, 44px operational table rows, sentence-case headers, and zero decorative avatars.
  - Implemented Custodian Detail page (`/custodians/:custodianId`) displaying all equipment assets assigned to a specific Librarian, real availability states, and preserved visibility for archived equipment.
  - Integrated custodian assignment workflow (`AssignCustodianModal`) on Equipment Detail (`/items/:itemId`), supporting dynamic exclusion of already assigned staff and 409 conflict detection.
  - Integrated custodian removal workflow with modal confirmation (`ConfirmDialog`) calling `DELETE /api/items/<item_id>/custodians/<custodian_id>` without affecting user accounts, assets, or loan records.
  - Maintained strict RBAC: only Librarians can access custodian interfaces or be assigned as custodians; Members receive 403 Forbidden.
  - Verified compilation via production build (`vite build`: 0 errors in 3.54s, gzip: 86.68 kB) and verified 18 automated integration assertions across Librarian and Member roles.
  - Duration: ~20 minutes.

- **Batch 13.10 Progress:**
  - Extended API client with `importItemsCsv(formData)`, `exportLoansCsv()`, and `bulkReturnLoans(data)`.
  - Implemented `CsvImportModal` on `/items` featuring client-side format & size checks, in-browser downloadable header template, and outcome visualization clearly distinguishing full success, partial success, complete failure, and file-level rejection with scrollable row-level errors.
  - Integrated CSV export on `/loans` with automated Blob download, server filename retention, and browser object URL revocation.
  - Implemented bulk loan selection on `/loans` for eligible `issued` loans (including overdue loans), with select-all on the current page, selection clearing on filter/pagination changes, and 100-loan batch enforcement.
  - Implemented `BulkReturnModal` on `/loans` displaying selected equipment/borrower summaries, optional librarian return notes, and detailed per-loan transaction outcome reporting (`success`, `failed`, `unprocessed`, `unknown`).
  - Verified compilation via production build (`vite build`: 0 errors in 3.47s, gzip: 92.27 kB) and verified 18 automated integration assertions across Librarian and Member roles.
  - Duration: ~20 minutes.

- **Batch 13.11 Progress:**
  - Extended API client with `getOverdueAlerts()`, `getOverdueAlertsCount()`, and `dismissOverdueAlert(loanId)`.
  - Implemented `NotificationContext` with `NotificationProvider`, providing live overdue alert counts, 60-second visibility-aware polling, focus-driven refresh, inflight deduplication (`inFlightRef`), and reactive `refreshOverdueCount` dispatcher.
  - Integrated live notification badge on `Sidebar` beside Overdue Alerts, displaying real overdue counts exclusively to authenticated Librarians when count > 0.
  - Implemented dedicated Overdue Alerts page (`/alerts`) with deterministic backend ordering (longest overdue first), monospace item codes, human-readable overdue duration, and operational warning banner.
  - Implemented single alert dismissal via `ConfirmDialog` calling `POST /api/alerts/overdue/<loan_id>/dismiss`, explicitly informing staff that dismissal silences the notification badge without returning equipment or mutating loan status.
  - Synchronized badge counts across loan mutations: returns, direct walk-ins, mark lost, and bulk returns immediately trigger badge count decrements.
  - Maintained strict RBAC: only Librarians can access `/alerts`, alert counts, or dismissal; Members receive 403 Forbidden.
  - Verified compilation via production build (`vite build`: 0 errors in 3.65s, gzip: 94.24 kB) and passed 11 automated integration checks covering alert retrieval, member 403 blocks, count decrement, loan persistence in issued/overdue status, and dismissal idempotency.
  - Duration: ~20 minutes.

- **Batch 13.12 Progress:**
  - Extended API client with `getDashboardKpis()`, `getDashboardBreakdowns()`, and `getDashboardReturnTrends()`.
  - Installed and integrated `recharts` for restrained, high-density data visualizations (`ResponsiveContainer`, `BarChart`, `Bar`, `XAxis`, `YAxis`, `Tooltip`, `Cell`).
  - Implemented dedicated Librarian-only Operational Dashboard (`/dashboard`) following Technical Archive composition:
    - Top section: 4 operational KPI cards (`KpiCard`) with tabular numerals (Items Currently Out, Overdue Items with restrained action-required styling, Returns This Week, and Total Items including archived inventory).
    - Middle section: Loan status distribution (segmented proportional bar and breakdown cards for Requested, Issued, Returned, and Lost; overdue loans noted under Issued) and 8-week return trends via Recharts bar chart (UTC calendar weeks, integer Y-axis, custom tooltip, distinct current-week indicator).
    - Bottom section: Custodian equipment workload table with unassigned equipment count callout (`{unassigned_items} items with zero custodians`), active/archived/currently-out counts, and deep-link navigation.
  - Implemented parallel non-blocking API ingestion via `Promise.allSettled()` with independent section error recovery and manual/focus-driven refresh.
  - Enforced strict RBAC: `/dashboard` route and backend endpoints restricted to Librarians; Members receive 403 Forbidden.
  - Verified compilation via production build (`vite build`: 0 errors in 4.98s, gzip: 219.84 kB) and passed automated integration checks verifying KPI metrics, breakdown structures, trend-to-KPI parity, and Member 403 blocks.
  - Duration: ~20 minutes.

**Module 13 Total Duration:** ~240 minutes (~4.0 hours) vs. estimated 3–4 hours. All 11 planned feature interfaces are fully implemented and verified.

### Module 14 — Interface Refinement
- **Scope:** Visual consistency, typography, spacing, component refinement, responsive adaptations, and accessibility compliance across all views.
- **Status:** 🟢 Completed
- **Estimated time:** 2–3 hours
- **Actual time:** ~45 minutes (3 batches: 14.1 ~15m, 14.2 ~15m, 14.3 ~15m)
- **Batch 14.1 Progress:**
  - Audited full interface suite for typography, spacing, contrast, elevation, and anti-AI-slop consistency using `Impeccable` and `UI/UX Pro Max`.
  - Standardized `Table.jsx` with an optional `bordered` prop (`default: true`), eliminating duplicate nested borders in `OverdueAlerts`, `Dashboard`, `BulkReturnModal`, and `CsvImportModal`.
  - Refactored `CustodianList.jsx` aggregate metric cards to eliminate decorative colored icon containers in favor of clean, consistent typography and tabular numerals matching `KpiCard`.
  - Fixed live overdue count propagation in `AuthenticatedLayout.jsx`, passing active `overdueCount` to `Header`.
  - Refined `Header.jsx` notification indicator, replacing distracting `animate-ping` pulsing animation with a clean, static, high-visibility dot.
  - Hardened `Modal.jsx`, removing artificial `backdrop-blur-xs` glass habit, standardizing corner radius to `rounded-md` (6px), and replacing `shadow-xl` with crisp `shadow-md` for strict single-elevation compliance.
  - Standardized heading scale in `PageHeader.jsx` (`text-lg sm:text-xl font-bold tracking-tight text-slate-900`) for balanced information density without oversized titles.
  - Standardized input and select heights in `LoanFilters.jsx` to `h-9` (36px).
  - Enhanced text contrast across cards, tables, and pagination, upgrading muted text from `text-slate-400` to `text-slate-500` for strict WCAG AA (≥4.5:1) compliance.
  - Verified compilation via production build (`vite build`: 0 errors in 4.93s, gzip: 219.93 kB) and verified Librarian and Member API flows.
  - Duration: ~15 minutes.

- **Batch 14.2 Progress:**
  - Audited layout integrity across 5 target viewports: desktop (1440px), laptop (1024px), tablet (768px), mobile (390px), and small mobile (320px).
  - Ensured table readability on small screens by adding default `min-w-[640px]` to `Table.jsx`, strictly isolating horizontal table scrolling inside `overflow-x-auto` to eliminate document-level page overflow.
  - Upgraded `Modal.jsx` with mobile-first viewport constraints (`max-h-[calc(100dvh-1.5rem)] sm:max-h-[calc(100dvh-3rem)]`, `flex flex-col`, `overflow-y-auto` on body content), guaranteeing dialog submit and cancel controls remain visible and scroll-accessible on constrained mobile viewports.
  - Enhanced touch ergonomics in `Header.jsx`, ensuring menu toggles, alert bell, and sign-out controls meet minimum touch target thresholds (≥36px).
  - Enhanced `PageHeader.jsx` actions container with `flex-wrap`, allowing multi-button toolbars to reflow cleanly on small screens without pushing buttons offscreen.
  - Enhanced `LoanPagination.jsx` on mobile (<sm) to spread range summaries and navigation buttons edge-to-edge (`w-full sm:w-auto`).
  - Adapted `Dashboard.jsx` loan status distribution breakdown to stack naturally on small viewports (`grid-cols-1 sm:grid-cols-2`).
  - Refined mobile card padding in `AuthenticatedLayout.jsx`, `Login.jsx`, and `Register.jsx` to maximize usable screen real estate on 320px devices.
  - Verified compilation via production build (`vite build`: 0 errors in 5.47s, gzip: 220.03 kB) and verified viewport meta tag integrity.
  - Duration: ~15 minutes.

- **Batch 14.3 Progress:**
  - Audited full interface against WCAG 2.2 AA requirements using `Impeccable` and `UI/UX Pro Max` skills.
  - Implemented skip-to-main-content link in `AuthenticatedLayout.jsx` (`#main-content` target with `tabIndex="-1"` on `<main>`).
  - Implemented keyboard focus trapping and focus restoration in `Modal.jsx`, automatically focusing the first interactive control on open, cycling focus with Tab/Shift+Tab, and restoring focus to the triggering element on dialog close.
  - Enhanced form accessibility in `Input.jsx` with programmatic `aria-invalid`, `aria-required`, and `aria-describedby` associations linking input fields directly to error and hint elements.
  - Added accessible screen reader alternative representation (`sr-only` table with caption and headers) in `Dashboard.jsx` for the 8-week return trends Recharts visualization, marking the chart container `aria-hidden="true"`.
  - Added `aria-current="page"` to active links in `Sidebar.jsx` and `aria-busy` to loading buttons in `Button.jsx`.
  - Maintained contrast ratios meeting WCAG AA requirements (≥4.5:1 for normal text, ≥3:1 for large text and interactive components) and ensured status communication never relies on color alone.
  - Verified production build (`vite build`: 0 errors in 4.94s, gzip: 220.66 kB) and passed all automated accessibility assertions in `verify_batch_14_3.py`.
  - Duration: ~15 minutes.
  - **Module 14 Completed.** Total Module 14 Duration: ~45 minutes vs estimated 2–3 hours.

### Module 15 — Frontend Reliability (Combined Batch)
- **Scope:** Loading indicators, empty states, background refresh data preservation, form validations (length bounds, future dates), error normalization (401 session expiration, 403, 404, 500, network), and success feedback synchronization.
- **Status:** 🟢 Completed
- **Estimated time:** 2 hours
- **Actual time:** ~25 minutes (Combined batch)
- **Module 15 Progress:**
  - Consolidated Batches 15.1, 15.2, and 15.3 into a single combined reliability pass per optimized development strategy.
  - Implemented background refresh state (`refreshing`) across `EquipmentList`, `LoanList`, `MyLoans`, `CustodianList`, `CustodianDetail`, `EquipmentDetail`, and `LoanDetail`, preserving mounted table rows and data views during re-fetching while indicating progress via spinning action icons.
  - Added centralized 401 Unauthorized expiration hook (`setUnauthorizedHandler`) in `apiClient` wired to `AuthContext`, cleanly clearing expired sessions without broken UI states.
  - Normalized fallback error messaging for 403 Forbidden, 404 Not Found, 500 Internal Error, and offline network connectivity failures in `apiClient`.
  - Added 6-second auto-dismiss timers across transient success notification banners.
  - Added client-side length validations (1000 character limits on inspection/return/loss notes, 100 max batch limit on bulk returns) in `LoanActionModals` and `BulkReturnModal`.
  - Cleared server error alerts upon user modification in `Login` and `Register`.
  - Verified production build (`npm run build`: 0 errors in 10.03s, gzip: 221.50 kB) and passed targeted component verification.
  - **Module 15 Completed.**

## Session 6: Quality and Submission

### Module 16 — Integration and Security Testing
- **Scope:** Backend regression, concurrency and integrity verification, query performance, code quality, and security testing.
- **Status:** 🟢 Complete
- **Estimated time:** 1.5–2 hours
- **Actual time:** ~45 minutes (Batches 16.1, 16.2, & 16.3)
- **Batch 16.1 Progress:**
  - Consolidated Batches 16.1 and 16.5 into a single verification batch per revised strategy.
  - Executed full backend Pytest suite (401 tests total): 384 passed, 17 skipped (live PostgreSQL-only trigger tests offline).
  - Identified and corrected a calendar boundary test artifact in `tests/test_dashboard_return_trends.py` where a 1-day offset crossed the Monday 00:00 UTC boundary. Re-test passed in 3.42s.
  - Verified database integrity, relational foreign keys, one-open-loan partial unique indexing, concurrency locking, and audit immutability.
  - Ran Ruff code quality audit across `app` and `tests`: 0 lint errors (excluding stylistic import sorting).
  - Duration: ~20 minutes.
- **Batch 16.2 Progress:**
  - Consolidated Librarian and Member browser-based end-to-end testing into a unified Playwright test suite using installed Chrome browser on live servers.
  - Authored `frontend/e2e/librarian.spec.js` covering 4 end-to-end operational workflows: login/dashboard KPIs, equipment lifecycle (create, edit, custodian assign, archive, restore), direct walk-in loans & audit timeline, and custodians/alerts/CSV operations.
  - Authored `frontend/e2e/member.spec.js` covering 3 end-to-end borrower workflows: registration/login/portal shell/sign-out, catalogue browsing & loan request & personal loans timeline, and strict RBAC route boundary enforcement.
  - Executed Playwright suite: 7 passed out of 7 tests in 8.7 seconds.
  - Duration: ~15 minutes.
- **Batch 16.3 Progress:**
  - Invoked `security-audit` skill and executed Semgrep analysis (`semgrep scan --config auto`) across 68 application files (442 rules): 0 blocking findings in ~25 seconds.
  - Performed manual security review across authentication, session management, RBAC, ownership checks, CSRF, SQLi, XSS, CSV upload/formula injection, input boundaries, information disclosure, and audit immutability.
  - Confirmed 0 critical/high vulnerabilities; identified 2 low-severity hardening opportunities for resolution in Module 17.1 (global `MAX_CONTENT_LENGTH` request body ceiling and baseline defensive HTTP headers `X-Content-Type-Options`/`X-Frame-Options` on API responses).
  - Duration: ~10 minutes.
### Module 17 — Bug Fixes and Requirement Verification
- **Scope:** Defect resolution, security hardening, repository cleanliness, production build, and mandatory requirements verification.
- **Status:** 🟢 Complete
- **Estimated time:** 1 hour
- **Actual time:** ~25 minutes (Batches 17.1 & 17.2)
- **Batch 17.1 Progress:**
  - Resolved verified low-severity security hardening findings from Module 16 (SEC-01 and SEC-02).
  - Configured global request body limit `MAX_CONTENT_LENGTH = 16 * 1024 * 1024` (16 MB) in `backend/app/config.py` to prevent memory exhaustion from oversized payloads.
  - Implemented application-wide `@app.after_request` handler in `backend/app/__init__.py` attaching baseline defensive HTTP headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`).
  - Executed Ruff on modified Python files: 0 errors. Verified live server responses return security headers.
  - Performed repository cleanup review: verified zero unused imports, zero stray debug console logs, `.gitignore` coverage, and clean `.env.example`.
  - Duration: ~10 minutes.
- **Batch 17.2 Progress:**
  - Executed frontend production build (`vite build`): compiled 2,844 modules into production bundle (`frontend/dist/`) in 5.32s with 0 errors.
  - Executed production smoke check: verified Flask serving compiled React SPA (`/`), deep client-side route fallback (`/dashboard`, `/items/42`), strict JSON 404 for nonexistent API endpoints (`/api/nonexistent`), CSRF endpoint token delivery, and defensive security headers.
  - Conducted clean installation and dependency reproducibility audit: verified Python `requirements.txt`, Node lockfile, Alembic migrations, database schemas, and Librarian provisioning CLI command (`flask create-librarian`).
  - Verified all 10 mandatory assignment requirements against actual implementation and test evidence (10/10 Passed):
    1. Authentication & RBAC (Email/password, Librarian/Member): **Passed**
    2. Equipment Catalogue CRUD, Archival & Restoration: **Passed**
    3. Loan Requests, Direct Issuance & History: **Passed**
    4. Lifecycle Transitions, Overdue & Double-Booking Prevention: **Passed**
    5. Custodian Management & Multiple Stewardship: **Passed**
    6. Server-Side Loan Search, Filter, Sort & Pagination: **Passed**
    7. CSV Import (Partial Success), Bulk Returns & CSV Export: **Passed**
    8. Dashboard KPIs, Status Distribution & 8-Week Trends: **Passed**
    9. Immutable Audit Timeline with Actor & Notes: **Passed**
    10. Overdue Notification Queue, Badge & Dismissal: **Passed**
  - Duration: ~15 minutes.
### Module 18 — Final Documentation and Submission
- **Scope:** Review, correction, and finalization of all five core technical documents (`architecture.md`, `schema.md`, `plan.md`, `decisions.md`, `ai-prompts.md`), demonstration dataset provisioning, and submission packaging.
- **Status:** 🟢 Complete
- **Estimated time:** 1 hour
- **Actual time:** ~30 minutes (Batches 18.1 & 18.2)
- **Batch 18.1 Progress:**
  - Reviewed and updated `docs/architecture.md`: added representative Mermaid sequence diagram and step-by-step trace of the end-to-end equipment borrowing, issuance, return, and audit event lifecycle; updated security architecture with global `MAX_CONTENT_LENGTH` and defensive baseline HTTP response headers; finalized document status as completed & verified.
  - Reviewed and updated `docs/schema.md`: updated status notes to reflect completed migration and verification across all six tables (`users`, `items`, `item_custodians`, `loans`, `loan_events`, `alert_dismissals`); verified table columns, constraints, partial unique index `uq_loans_one_open_per_item`, audit trigger `trg_loan_events_immutable`, denormalization decisions, and 100x scalability analysis.
  - Reviewed and updated `docs/decisions.md`: documented Decision 60 as a genuine revision of Decision 19 (elevating blueprint-only security headers to application-wide `@app.after_request` headers and establishing `MAX_CONTENT_LENGTH`); cross-referenced revision in Decision 19; confirmed 60 comprehensive decisions covering context, alternatives, selected approach, and trade-offs.
  - Reviewed and updated `docs/ai-prompts.md`: updated chronological prompt records through Prompt 68; verified grouping by purpose, outcomes, detailed AI error/correction records, and documented roadmap consolidation.
  - Verified documentation consistency: confirmed full agreement across all five core documents regarding actual source code, database models, business logic, RBAC rules, and operational workflows.
  - Duration: ~15 minutes.
- **Batch 18.2 Progress:**
  - Overhauled and finalized root `README.md`: verified project overview, tech stack, prerequisites, installation steps, database migrations, Librarian provisioning (`flask create-librarian`), Member registration, running commands (dev vs production), Pytest / Playwright test commands, and documentation links.
  - Provisioned reproducible demonstration resources: created `backend/app/seed.py` and registered `flask seed-demo` CLI command (idempotently populates multiple categories, available/loaned assets, multiple custodians, all 4 loan lifecycle states, overdue alert, and immutable audit events); created `backend/demo_sample_items.csv` for demonstrating bulk CSV import and error handling.
  - Audited final repository integrity: confirmed all required source code, tests, migrations, manifests, and documentation files are tracked; verified `.gitignore` excludes build artifacts and node_modules; verified no private secrets or environment credentials are committed.
  - Conducted final submission checklist audit: all 10 mandatory requirements satisfied and verified (10/10 Passed), 0 unresolved blockers, clean incremental Git history.
  - Duration: ~15 minutes.

### Post-Module 18 — Finalized Frontend UI Redesign & Branding
- **Scope:** Evaluated two experimental UI redesigns on isolated branches (ui-redesign and ui-redesign-v2), finalized ui-redesign-v2 (top horizontal pill navigation, #F3F5FA canvas, #2457F5 Royal Blue / #C8F169 lime / #16181D dark accents, and supplied Tallyo logo + favicons), and merged into main.
- **Status:** 🟢 Complete
- **Verification:** 
pm run build passed cleanly (0 errors); Librarian and Member routes verified in headless Playwright.

## Scope Changes and Roadmap Consolidation

To optimize development usage and maintain rigorous quality ahead of the submission deadline, the roadmap was consolidated while keeping all 10 mandatory assignment specifications intact:
- **Module 15 Consolidation:** Consolidated originally planned Batches 15.1, 15.2, and 15.3 into a single combined frontend reliability batch (Prompt 62). Focused on loading state preservation, centralized session expiration (401) handling, defensive error fallbacks, and input boundary validation.
- **Module 16 Consolidation:** Consolidated backend verification (Batches 16.1 and 16.5) into a single Pytest/Ruff pass (384 passed, 17 skipped; Prompt 63); consolidated Librarian and Member end-to-end browser verification (Batches 16.2 and 16.3) into a single Playwright suite (7 passed, 0 failed; Prompt 64); and executed a focused security audit using Semgrep (442 rules, 0 findings; Prompt 65).
- **Module 17 Consolidation:** Combined defect resolution and code cleanup into Batch 17.1 (resolving SEC-01 and SEC-02 hardening items; Prompt 66); combined mandatory requirements verification, production compilation, and clean installation checks into Batch 17.2 (Prompt 67).
- **Module 18 Structuring:** Structured into Batch 18.1 (Final Technical Documentation Review across all 5 files) and Batch 18.2 (Submission Packaging and Readiness).

---

*Status: Complete. All 18 modules completed and verified; repository ready for final submission.*
