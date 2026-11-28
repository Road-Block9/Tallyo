# Development Plan

## Sessions Overview

| Session | Focus | Estimated Time | Status |
|---------|-------|---------------|--------|
| 1 | Project Foundation | ~2 hours | 🟡 In Progress |
| 2 | Core Lending System | ~2 hours | ⬜ Not Started |
| 3 | Management Features | ~2 hours | ⬜ Not Started |
| 4 | Operations and Analytics | ~2 hours | ⬜ Not Started |
| 5 | Frontend Integration | ~2 hours | ⬜ Not Started |
| 6 | Quality and Submission | ~2 hours | ⬜ Not Started |

**Total estimated time:** 12 hours

## Session 1: Project Foundation

### Batch 1.1 — Project Initialization
- **Scope:** Workspace inspection, project structure, .gitignore, README, Git init, documentation stubs.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes

### Batch 1.2 — Database Schema and Models
- **Scope:** Database design, SQLAlchemy models, constraints, migrations, partial unique index, audit immutability.
- **Status:** ⬜ Not Started
- **Estimated time:** 45–60 minutes

### Backend Foundation (Batch 1.2 interim)
- **Scope:** Flask app factory, config classes, dependencies, WSGI entry point, health-check endpoint (`GET /api/health`), pytest suite.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes

### Frontend Foundation (Batch 1.3 interim)
- **Scope:** React 18 + Vite 6 setup, Tailwind CSS, React Router, native fetch API client, Vite dev proxy (`/api → :5000`), health-check verification screen, production build validation.
- **Status:** 🟢 Completed
- **Estimated time:** 20–30 minutes
- **Actual time:** ~20 minutes

### Batch 1.3 — Authentication and Role Permissions
- **Scope:** Flask-Login setup, registration, login/logout, CLI librarian provisioning, role-based decorators, CSRF.
- **Status:** ⬜ Not Started
- **Estimated time:** 45–60 minutes

## Session 2: Core Lending System

### Module 4 — Catalogue Management
- **Scope:** CRUD operations for items, archiving/restoring, code uniqueness validation.

### Module 5 — Loan Management
- **Scope:** Loan lifecycle (request → issue → return/lost), availability enforcement, concurrency protection, auto-archive on lost.

### Module 6 — Audit History
- **Scope:** Complete audit trail integration, timeline retrieval endpoints, verification of immutability.

## Session 3: Management Features

### Module 7 — Custodian Assignments
### Module 8 — Loan Search, Filters, Sorting, Pagination
### Module 9 — Overdue Alerts and Dismissals

## Session 4: Operations and Analytics

### Module 10 — CSV Import and Export
### Module 11 — Bulk Loan Returns
### Module 12 — Dashboard Analytics

## Session 5: Frontend Integration

### Module 13 — Frontend Integration with APIs
### Module 14 — Interface Refinement
### Module 15 — Error Handling and UX

## Session 6: Quality and Submission

### Module 16 — Integration and Security Testing
### Module 17 — Bug Fixes and Requirement Verification
### Module 18 — Final Documentation and Submission

## Scope Changes

*None yet. Changes will be recorded as they occur.*

---

*Status: This plan will be updated with actual durations and scope adjustments after each batch/module.*
