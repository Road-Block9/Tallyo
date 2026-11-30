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

---

## Local Development Setup

### 1. Clone the Repository

```bash
git clone https://github.com/Road-Block9/Tallyo.git
cd Tallyo
```

### 2. Backend Setup

Create and activate a Python virtual environment:

```bash
# Windows (PowerShell)
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Linux / macOS
cd backend
python3 -m venv .venv
source .venv/bin/activate
```

Install Python dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables:

```bash
# Windows PowerShell
Copy-Item .env.example .env

# Linux / macOS
cp .env.example .env
```

Edit `backend/.env` with your local PostgreSQL credentials:

```ini
FLASK_CONFIG=development
FLASK_DEBUG=false
SECRET_KEY=change-in-production-secure-random-key
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/tallyo_dev
TEST_DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/tallyo_test
```

### 3. Database Initialization & Migrations

Create the development and test databases in PostgreSQL:

```sql
CREATE DATABASE tallyo_dev;
CREATE DATABASE tallyo_test;
```

Apply database migrations to establish all tables, partial indexes, and audit triggers:

```bash
cd backend
flask db upgrade
```

### 4. Frontend Setup

From the repository root, install Node dependencies:

```bash
cd frontend
npm install
```

---

## User Provisioning & Demonstration Data

### 1. Provision an Administrative Librarian Account

Librarians possess administrative authority (inventory management, loan issuance, overdue monitoring) and cannot self-register through public forms. Provision a Librarian account securely via the CLI:

```bash
cd backend
flask create-librarian
```

The interactive prompt securely captures:
- Librarian email address (format validated)
- Password (minimum 8 characters, input masked)
- Confirmation password

### 2. Register a Member Account

Borrower Member accounts can self-register directly through the web application interface:
- Navigate to `http://127.0.0.1:5173/register` (in development) or `http://127.0.0.1:5000/register` (in production).
- Complete the registration form with email and password.
- Newly registered members can immediately log in and browse the equipment catalogue.

### 3. Optional Demonstration Dataset

To quickly populate the database with realistic sample data across all equipment categories, loan states, custodians, and audit histories, run the demonstration seeder:

```bash
cd backend
flask seed-demo
```

This command populates:
- **Accounts:**
  - `librarian_demo@tallyo.local` (Password: `DemoLibrarian123!`)
  - `staff_curator@tallyo.local` (Password: `DemoLibrarian123!`)
  - `borrower_alice@tallyo.local` (Password: `DemoMember123!`)
  - `borrower_bob@tallyo.local` (Password: `DemoMember123!`)
- **Equipment Assets:** Multiple categories (Audio/Visual, Computing, Lab Equipment, Optics, Photography, Audio).
- **Loan States:** Active on-time loans, active overdue loans, pending requests, historical returned loans, and auto-archived lost loans.
- **Sample Import File:** `backend/demo_sample_items.csv` is provided to demonstrate CSV bulk item import, partial success handling, and collision validation.

---

## Running the Application

### Option A: Development Mode (Recommended for Local Dev)

In development mode, the Flask backend and Vite dev server run concurrently. Vite proxies all `/api` traffic to Flask.

**Terminal 1 — Backend Daemon:**
```bash
cd backend
# Windows:
.\.venv\Scripts\Activate.ps1
python wsgi.py

# Linux/macOS:
source .venv/bin/activate
python wsgi.py
# Backend runs at http://127.0.0.1:5000
```

**Terminal 2 — Frontend Dev Server:**
```bash
cd frontend
npm run dev
# Frontend runs at http://127.0.0.1:5173
```

Open `http://127.0.0.1:5173` in your browser.

### Option B: Production Mode (Single Origin)

In production mode, Flask serves the compiled React single-page application directly from `frontend/dist`:

1. **Compile the React production bundle:**
   ```bash
   cd frontend
   npm run build
   ```

2. **Start the Flask application:**
   ```bash
   cd ../backend
   python wsgi.py
   ```

3. Open `http://127.0.0.1:5000` in your browser. Flask serves static assets, provides client-side SPA routing fallback, handles all API endpoints, and enforces baseline defensive security headers.

---

## Testing & Verification

### Backend Pytest Suite

Run the comprehensive backend test suite against the isolated test database:

```bash
cd backend
pytest -v
```

All 384 tests pass, covering authentication, CSRF, catalogue CRUD, loan concurrency, audit immutability triggers, search/pagination, bulk returns, CSV operations, alerts, and dashboard calculations.

### Browser End-to-End Suite (Playwright)

Execute browser-based end-to-end tests against running servers:

```bash
cd frontend
npx playwright test
```

All 7 end-to-end scenarios pass across Librarian and Member user journeys in under 10 seconds.

---

## Technical Documentation

Detailed architectural, schema, planning, and development records are maintained in `docs/`:

- [docs/architecture.md](docs/architecture.md) — Layered Modular Monolith architecture, sequence diagrams, request lifecycles, and security controls.
- [docs/schema.md](docs/schema.md) — Relational schema design, constraints, partial unique index, audit immutability triggers, and 100x scalability analysis.
- [docs/plan.md](docs/plan.md) — Multi-session development roadmap, estimated vs. actual time logs, batch consolidation rationale, and mandatory requirements checklist.
- [docs/decisions.md](docs/decisions.md) — 60 documented engineering decisions with alternatives, trade-offs, and genuine decision revisions (Decision 60 revising Decision 19).
- [docs/ai-prompts.md](docs/ai-prompts.md) — Chronological log of all 68 AI development prompts, responses, outcomes, and documented AI errors with their exact corrections.

---

## Known Limitations

- **Offset-Based Pagination at Extreme Scale (>100k records):** Offset pagination (`LIMIT/OFFSET`) provides sub-5ms performance at the target organizational scale (<1,000 active loans). At extreme scale (100,000+ historical rows), deep offsets require sequential index tuple traversal; keyset (cursor-based) pagination is documented in `docs/schema.md` as the recommended mitigation if volume expands.
- **Full Trigram Text Search:** Partial search across item titles and user emails utilizes parameterized `ILIKE` queries, which execute in sub-millisecond times for small-to-medium datasets. For multi-million row deployments, adding PostgreSQL `pg_trgm` GIN indexes is recommended.
