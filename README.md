# Tallyo

**Shared Equipment Lending Management System**

Tallyo replaces manual, error-prone equipment sign-out sheets with a centralized web application. Librarians manage catalogue items, issue loans, process returns, mark lost items, and review overdue alerts. Members request equipment and track their personal borrowing history.

---

## Technology Stack

| Layer | Technology | Details |
| --- | --- | --- |
| **Frontend** | React 18, Vite 6, JavaScript | Single-page application with React Router 6 |
| **Styling** | Tailwind CSS 3 | Utility-first responsive design |
| **Backend** | Python 3.12+, Flask 3.1 | Layered modular monolith with application factory |
| **ORM & Migrations** | SQLAlchemy 2.1, Flask-Migrate | Relational models with Alembic migrations |
| **Database** | PostgreSQL 16 | Relational store with constraints & partial indexes |
| **DB Driver** | Psycopg 3 (`psycopg[binary]`) | Native PostgreSQL 16 driver for modern Python |
| **Authentication** | Flask-Login | Session-based authentication with secure cookies |
| **CSRF Protection** | Flask-WTF | CSRF tokens for state-changing endpoints |
| **Testing** | Pytest | Automated backend test suite |

---

## Project Structure

```
Tallyo/
├── backend/
│   ├── app/
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   └── health.py          # GET /api/health endpoint
│   │   ├── __init__.py            # Flask app factory, extensions & SPA serving
│   │   └── config.py              # Environment configuration classes
│   ├── tests/
│   │   ├── test_health.py         # Health endpoint tests
│   │   └── test_serving.py        # Static serving & SPA routing tests
│   ├── .env.example               # Backend environment template
│   ├── pytest.ini                 # Backend pytest configuration
│   ├── requirements.txt           # Python dependency manifest
│   └── wsgi.py                    # Application entry point
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   │   └── client.js          # Native fetch API client with session support
│   │   ├── App.jsx                # Landing verification interface
│   │   ├── index.css              # Tailwind base, components, utilities
│   │   └── main.jsx               # React entry point with BrowserRouter
│   ├── index.html                 # HTML template
│   ├── package.json               # Node.js dependencies & scripts
│   ├── package-lock.json          # Pinned dependency lockfile
│   ├── postcss.config.js          # PostCSS configuration
│   ├── tailwind.config.js         # Tailwind configuration
│   └── vite.config.js             # Vite development proxy to Flask (:5000)
├── docs/
│   ├── ai-prompts.md              # Chronological record of prompts & AI outputs
│   ├── architecture.md            # System architecture, layers, & flows
│   ├── decisions.md               # Technical decisions, alternatives & trade-offs
│   ├── plan.md                    # Roadmap, session logs & estimated vs. actual time
│   └── schema.md                  # Database design, constraints & relationships
├── .gitignore                     # Git exclusion rules
├── pytest.ini                     # Root pytest runner configuration
└── README.md
```

---

## Prerequisites

Ensure the following tools are installed on your system:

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

### 2. Backend Environment Setup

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

Install backend dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables:

```bash
# Copy the example environment file
cp .env.example .env     # Linux / macOS
copy .env.example .env   # Windows Command Prompt
Copy-Item .env.example .env  # Windows PowerShell
```

Edit `backend/.env` with your PostgreSQL credentials:

```ini
FLASK_CONFIG=development
FLASK_DEBUG=false
SECRET_KEY=your-secure-random-secret-key-here
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/tallyo_dev
TEST_DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/tallyo_test
```

### 3. Database Setup (PostgreSQL)

Create the development and test databases in PostgreSQL:

```sql
CREATE DATABASE tallyo_dev;
CREATE DATABASE tallyo_test;
```

Run Alembic migrations to establish the schema, constraints, partial unique index, and audit immutability trigger:

```bash
cd backend
flask db upgrade
```

To verify the migration offline or inspect the emitted PostgreSQL DDL:

```bash
flask db upgrade --sql
```

---

## Administrative Provisioning

Librarian accounts possess administrative capabilities (catalogue management, issuing loans, viewing overdue alerts) and cannot be registered publicly. To provision a Librarian account securely via the server CLI:

```bash
cd backend
.\.venv\Scripts\Activate.ps1   # Windows PowerShell
flask create-librarian
```

The command prompts interactively for:
1. **Librarian email:** Validates format and checks uniqueness.
2. **Librarian password:** Hidden input, minimum 8 characters.
3. **Confirm librarian password:** Requires exact match.

Passwords are encrypted with Werkzeug (`scrypt` / `pbkdf2:sha256`) before saving to PostgreSQL. Plaintext passwords cannot be passed as command-line arguments to prevent credential exposure in shell history or process trees.

---

## Running the Application

From the project root, navigate to `frontend/` and install dependencies:

```bash
cd ../frontend
npm install
```

---

## Administrative Provisioning

Librarian accounts possess administrative capabilities (catalogue management, issuing loans, viewing overdue alerts) and cannot be registered publicly. To provision a Librarian account securely via the server CLI:

```bash
cd backend
.\.venv\Scripts\Activate.ps1   # Windows PowerShell
flask create-librarian
```

The command prompts interactively for:
1. **Librarian email:** Validates format and checks uniqueness.
2. **Librarian password:** Hidden input, minimum 8 characters.
3. **Confirm librarian password:** Requires exact match.

Passwords are encrypted with Werkzeug (`scrypt` / `pbkdf2:sha256`) before saving to PostgreSQL. Plaintext passwords cannot be passed as command-line arguments to prevent credential exposure in shell history or process trees.

---

## Running the Application

### Development Mode (Recommended)

In development, the backend and frontend run in separate processes. The Vite dev server proxies `/api` requests to Flask.

**Terminal 1 — Flask Backend:**
```bash
cd backend
.\.venv\Scripts\Activate.ps1   # Windows PowerShell
python wsgi.py
# Backend runs at http://127.0.0.1:5000
```

**Terminal 2 — React Frontend:**
```bash
cd frontend
npm run dev
# Frontend runs at http://127.0.0.1:5173
```

Open `http://127.0.0.1:5173` in your browser. The interface will connect to the backend through the Vite proxy and display the live health check status.

### Production Mode (Single Origin)

Flask can serve the compiled frontend as static files from a single origin:

1. **Build the React frontend:**
   ```bash
   cd frontend
   npm run build
   ```

2. **Start Flask:**
   ```bash
   cd ../backend
   python wsgi.py
   ```

3. Open `http://127.0.0.1:5000` in your browser. Flask serves the compiled SPA and all `/api` endpoints directly. Unknown `/api` routes return JSON 404s, while non-API paths support client-side routing.

---

## Testing & Verification

Run the automated Pytest suite from the project root:

```bash
# Run all tests using the backend virtual environment
.\backend\.venv\Scripts\python.exe -m pytest -v

# Or from inside backend/
cd backend
pytest -v
```

Verify backend health directly:

```bash
curl http://127.0.0.1:5000/api/health
# Response: {"service":"tallyo-backend","status":"ok"}
```

---

## Current Development Status

- 🟢 **Module 1 (Application Foundation):** Completed
  - Batch 1.1: Project initialization, structure, documentation stubs, and Git repository.
  - Batch 1.2: Flask application factory, environment configs, WSGI entry point, and health route.
  - Batch 1.3: React Vite frontend, Tailwind CSS, API client, dev proxy, and live health verification screen.
  - Batch 1.4: Production static serving with SPA fallback, comprehensive setup docs, and integration tests.
- 🟢 **Module 2 (Database Schema & Models):** Completed
  - Batch 2.1: PostgreSQL configuration, separate dev/test databases, and connectivity verification (`flask check-db`).
  - Batch 2.2: User, Item, and Custodian models with BigInteger PKs and foreign key indexes.
  - Batch 2.3: Loan, LoanEvent, and AlertDismissal models with partial unique index and timeline indexing.
  - Batch 2.4: Alembic migrations, database-level audit immutability triggers, and constraint verification tests.
- 🟢 **Module 3 (Authentication and Role Permissions):** Completed
  - Batch 3.1: Password hashing utilities, Flask-Login user loader, and CSRF protection configuration.
  - Batch 3.2: Member registration, session login/logout, CSRF rotation, timing-safe error responses, and session fixation defense.
  - Batch 3.3: Reusable RBAC decorators (`@role_required`, `@librarian_required`, `@member_required`), permission matrix, and CLI librarian provisioning (`flask create-librarian`).
- ⬜ **Module 4 (Catalogue Management):** Next up (CRUD operations for items, archiving/restoring, code uniqueness).
- ⬜ **Modules 5–18:** See [docs/plan.md](docs/plan.md) for the complete development roadmap.

---

## Documentation

Detailed architectural, schema, and development records are maintained in `docs/`:

- [docs/architecture.md](docs/architecture.md) — System architecture, communication flows, and layers.
- [docs/schema.md](docs/schema.md) — Logical database design, relationships, and constraints.
- [docs/plan.md](docs/plan.md) — Multi-session development roadmap, estimated vs. actual time logs.
- [docs/decisions.md](docs/decisions.md) — Engineering decisions, options considered, and trade-offs.
- [docs/ai-prompts.md](docs/ai-prompts.md) — Chronological log of AI prompts, responses, and corrections.
