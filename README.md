# Tallyo

**Shared Equipment Lending Management System**

Tallyo replaces manual, error-prone equipment sign-out sheets with a centralized web application. Designed as a robust, single-origin modular monolith, Tallyo enables academic, laboratory, and media organizations to maintain authoritative inventory tracking, assign staff stewards, process borrowing requests, and monitor equipment lifecycles.

---

## Key Features

All ten mandatory assignment specifications are fully implemented and verified:

1. **Authentication & Role-Based Authorization:** Secure session authentication with Werkzeug `scrypt` password hashing, timing-safe error responses, and strict role separation (`Librarian` vs `Member`).
2. **Equipment Catalogue Lifecycle:** Equipment registration, specification editing, non-destructive soft archival with active-loan barriers, and instant catalogue restoration.
3. **Equipment Lending & Direct Issuance:** Member self-service borrowing requests, Librarian walk-in issuance with customizable due dates, and equipment lending history.
4. **Lifecycle State Machine & Concurrency Control:** State transitions (`requested → issued → returned | lost`), pessimistic row locking (`SELECT FOR UPDATE`), database partial unique index (`uq_loans_one_open_per_item`), and dynamic overdue computation.
5. **Multiple Custodian Stewardship:** Many-to-many librarian custodian assignments, stewardship metrics, and unassigned inventory tracking.
6. **Server-Side Loan Discovery:** Multi-parameter search, status filtering, allowlisted sorting with null-safe due dates, and bounded offset pagination.
7. **CSV Import, Bulk Returns & CSV Export:** Savepoint-isolated CSV item import with partial success reporting, atomic bulk check-ins, and formula-injection-safe CSV exports.
8. **Operational Dashboard & Visualizations:** Live KPI metrics, loan status distributions, custodian workload breakdown, and continuous 8-week return velocity trends.
9. **Immutable Audit Trail:** Database trigger (`trg_loan_events_immutable`) prohibiting updates or deletions, chronological timeline retrieval, and role-sensitive staff notes.
10. **Overdue Alerts & Queue Management:** Real-time overdue alerts, persistent header and sidebar navigation count badges, and individual alert dismissals.

---

## Technology Stack

| Layer | Technology | Version | Purpose |
|---|---|---|---|
| **Frontend** | React SPA | 18.3 | User interface with React Router 6 |
| **Tooling** | Vite | 6.0 | Build tool & local development proxy |
| **Styling** | Tailwind CSS | 3.4 | Technical Archive design system |
| **Backend** | Python / Flask | 3.12+ / 3.1 | Application factory, modular blueprints, REST API |
| **ORM & Migrations**| SQLAlchemy / Flask-Migrate | 2.0+ / 4.1 | Object relational mapping & Alembic migrations |
| **Database** | PostgreSQL | 16 | Relational store with constraints & triggers |
| **Driver** | Psycopg 3 (`psycopg[binary]`) | 3.2 | Native PostgreSQL driver for Python 3.12+ |
| **Authentication** | Flask-Login | 0.6 | Session management with HTTP-only cookies |
| **CSRF Protection** | Flask-WTF | 1.2 | Double-submit CSRF token validation |
| **Testing** | Pytest & Playwright | 8.3 / 1.65 | Backend regression & browser-based E2E tests |

---

## Project Structure

```
Tallyo/
├── backend/
│   ├── app/
│   │   ├── models/                # SQLAlchemy relational models & constraints
│   │   ├── routes/                # Blueprint controller endpoints
│   │   ├── services/              # Domain business logic & transaction handling
│   │   ├── utils/                 # RBAC decorators & security utilities
│   │   ├── __init__.py            # Flask app factory, static serving & error handlers
│   │   ├── config.py              # Environment configuration classes
│   │   ├── db_check.py            # Database connectivity health check utility
│   │   └── seed.py                # Reproducible demonstration dataset seeder
│   ├── migrations/                # Version-controlled Alembic database migrations
│   ├── tests/                     # Automated Pytest test suite (384 passing tests)
│   ├── .env.example               # Backend environment configuration template
│   ├── demo_sample_items.csv      # Sample CSV for demonstrating bulk import
│   ├── pytest.ini                 # Pytest runner configuration
│   ├── requirements.txt           # Python dependency manifest
│   └── wsgi.py                    # Application entry point
├── frontend/
│   ├── e2e/                       # Playwright browser end-to-end test specs
│   ├── src/
│   │   ├── api/                   # Native Fetch API client with CSRF handling
│   │   ├── components/            # Reusable UI controls, modals, tables & layouts
│   │   ├── context/               # AuthContext & NotificationContext providers
│   │   ├── pages/                 # Operational pages (Catalogue, Loans, Dashboard, etc.)
│   │   ├── App.jsx                # Application route topology
│   │   ├── index.css              # Tailwind base, components, and utilities
│   │   └── main.jsx               # React bootstrap entry point
│   ├── package.json               # Node.js dependencies & scripts
│   ├── package-lock.json          # Pinned dependency lockfile
│   ├── playwright.config.js       # Playwright E2E configuration
│   ├── tailwind.config.js         # Design tokens & color palette
│   └── vite.config.js             # Vite development proxy (:5173 -> :5000)
├── docs/                          # Comprehensive technical documentation
│   ├── ai-prompts.md              # Chronological record of prompts & AI outputs
│   ├── architecture.md            # System architecture, layers, & flows
│   ├── decisions.md               # Technical decisions, alternatives & trade-offs
│   ├── plan.md                    # Roadmap, session logs & estimated vs. actual time
│   └── schema.md                  # Database design, constraints & relationships
├── .gitignore                     # Git exclusion rules
├── pytest.ini                     # Root pytest runner configuration
└── README.md                      # Project overview & setup instructions
```

---

## Prerequisites

Ensure the following tools are installed on your host system:

- **Python:** 3.12 or 3.13 (`python --version`)
- **Node.js:** 20 or 22 LTS (`node --version`)
- **npm:** 10 or 11 (`npm --version`)
- **PostgreSQL:** 16 (`psql --version` or PostgreSQL server running on port 5432)
- **Git:** 2.x (`git --version`)

## Known Limitations

- **Offset-Based Pagination at Extreme Scale (>100k records):** Offset pagination (`LIMIT/OFFSET`) provides sub-5ms performance at the target organizational scale (<1,000 active loans). At extreme scale (100,000+ historical rows), deep offsets require sequential index tuple traversal; keyset (cursor-based) pagination is documented in `docs/schema.md` as the recommended mitigation if volume expands.
- **Full Trigram Text Search:** Partial search across item titles and user emails utilizes parameterized `ILIKE` queries, which execute in sub-millisecond times for small-to-medium datasets. For multi-million row deployments, adding PostgreSQL `pg_trgm` GIN indexes is recommended.
