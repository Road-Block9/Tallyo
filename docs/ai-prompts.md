# AI Prompts

This document records actual AI-assisted development prompts in chronological order, grouped by purpose.

## Planning and Context Setting

### Prompt 1: Project Context and Requirements
- **Purpose:** Establish the complete project context, all ten mandatory requirements, assessment criteria, and development methodology.
- **Outcome:** AI acknowledged the requirements and identified eight ambiguities requiring clarification:
  1. Account creation and registration flow
  2. Catalogue item code uniqueness scope
  3. Direct loan creation lifecycle semantics
  4. Due date assignment responsibility
  5. Alert dismissal scope (per-librarian vs. global)
  6. Custodian permission implications
  7. CSV import duplicate handling
  8. "Current week" definition for reporting

### Prompt 2: Business Decision Clarifications
- **Purpose:** Resolve the eight identified ambiguities plus two additional business rules.
- **Decisions provided:** Self-registration for members, CLI for librarians, global code uniqueness, atomic direct loans, manual due dates, global alert dismissal, reject CSV duplicates, Monday-Sunday weeks, one open loan per item, auto-archive on lost.
- **Outcome:** AI confirmed all decisions. Noted the interaction between auto-archive-on-lost and one-open-loan-per-item (restoring an archived item allows new loans since Lost is terminal).

### Prompt 3: Technical Configuration and Roadmap
- **Purpose:** Define the technology stack, architecture layers, database design, development roadmap, and all operational rules.
- **Outcome:** AI identified five additional technical clarifications needed:
  1. Frontend serving strategy (dev vs. production)
  2. CSRF protection approach
  3. Database testing strategy (PostgreSQL vs. SQLite)
  4. Alert dismissal edge case (reappearance policy)
  5. Requested date source (server vs. user)

### Prompt 4: Final Technical Clarifications
- **Purpose:** Resolve remaining technical decisions before implementation.
- **Decisions provided:** Flask serves Vite build in production, Flask-WTF for CSRF, PostgreSQL test database, permanent per-loan alert dismissal, server-generated requested date, preferred versions (Python 3.12, Node 24, PostgreSQL 16), README-based setup.
- **Outcome:** All technical decisions confirmed. No remaining ambiguities.

## Implementation

### Prompt 5: Module 1 Batch 1.1 — Project Initialization
- **Purpose:** Create the project structure, documentation foundation, Git repository, and .gitignore.
- **Scope restrictions:** No application code, no dependencies, no database models.
- **Outcome:** Clean project structure created, Git repository initialized on branch `main`, .gitignore validated (including exclusion rules and `.env.example` negation rule), core documentation stubs established, and workspace inspected.

## AI Errors and Corrections

*No AI errors identified yet. Genuine errors will be recorded as they occur during development.*

---

*This document will be updated after each development prompt with the actual prompts used, their outcomes, and any AI-generated errors that were identified and corrected.*
