# Tallyo — Project Submission

## 1. Project Overview

**Tallyo** is an equipment lending library system that enables librarians to manage equipment, members, custodians, loans, returns, and overdue items. Members can browse available equipment, request loans, and track their borrowing activity.

## 2. Project Links

- **Live Application:** https://tallyo-lovat.vercel.app/
- **Backend API:** https://tallyo-backend.onrender.com/
- **GitHub Repository:** https://github.com/Road-Block9/Tallyo

## 3. Demo Credentials

The following accounts are provided for demonstration and evaluation purposes. The **Main Librarian** account is recommended for exploring the complete librarian dashboard and operational workflows.

| Role | Email | Password |
|---|---|---|
| Main Librarian | `librarian@tallyo.dev` | `LibrarianPass123!` |
| Demo Librarian | `librarian_demo@tallyo.local` | `DemoLibrarian123!` |
| Demo Member | `borrower_alice@tallyo.local` | `DemoMember123!` |

## 4. Demo Data

The deployed PostgreSQL database is populated with sufficient data to demonstrate Tallyo's functionality, workflows, and dashboard metrics:

- **27** user accounts
- **36** equipment records
- **8** equipment custodian records
- **31** loan records
- **73** loan events
- **1** alert dismissal record

## 5. Technology Stack and Deployment

- **Architecture:** Layered Modular Monolith

| Component | Technology | Hosting |
|---|---|---|
| Frontend | React, Vite | Vercel |
| Backend | Python, Flask | Render |
| Database | PostgreSQL | Neon |

## 6. Deployment Notes

- The backend is hosted on Render's free tier and may spin down during periods of inactivity; the initial request may take a minute or longer while the service wakes up.
- Neon database compute may also suspend during inactivity and resume automatically on the first query.
- Database connection strings, application secret keys, and infrastructure credentials are managed exclusively through platform environment variables and are not stored in the repository.

## Self-Assessment Against the 10 Project Goals

### 1. Accounts and Roles

**Status: Fully Met**

Implemented email and password authentication with separate librarian and member roles. Librarians have access to catalogue management, loan operations and administrative views, while members can request equipment and track their own loans. Role-based permissions are enforced on the backend rather than relying solely on frontend restrictions.

### 2. Catalogue Items

**Status: Fully Met**

Implemented catalogue creation, editing, archiving and restoration. Each item has a title, category and unique identifying code. Archived items are excluded from the default catalogue without removing their associated loan history.

### 3. Loans

**Status: Fully Met**

Members can request equipment, while librarians can create and manage loans directly. Each loan maintains its associated item, borrower, request date and applicable due date. Individual equipment pages provide access to their complete loan history.

### 4. Loan Lifecycle and Rules

**Status: Fully Met**

Implemented a controlled loan lifecycle covering Requested, Issued, Returned and Lost states. Overdue status is calculated dynamically using the due date rather than stored as a separate state. Backend validation prevents conflicting loan issuance and rejects invalid state transitions with explanatory error messages.

### 5. Custodians

**Status: Fully Met**

Implemented a many-to-many relationship between catalogue items and librarians. Multiple librarians can be assigned as custodians of an item, and librarians have a dedicated view of the equipment under their responsibility.

### 6. Finding Loans

**Status: Fully Met**

Implemented server-side searching, filtering, sorting and pagination for loan records. Librarians can search by item title or borrower, apply relevant filters, sort records and view the total number of matching results without loading the entire dataset into the browser.

### 7. Bulk Operations

**Status: Fully Met**

Implemented CSV-based catalogue imports with individual row validation and failure reporting. Bulk loan returns provide individual operation results, allowing successful operations to proceed independently of rejected ones. Currently issued equipment can also be exported as a CSV file containing borrower and due-date information.

### 8. Dashboard

**Status: Fully Met**

Developed a dashboard presenting key operational metrics, including equipment currently out, overdue items, loans returned during the current week and total catalogue items. It also provides loan breakdowns by status and custodian, alongside an eight-week return activity chart.

### 9. Immutable Loan History

**Status: Fully Met**

Implemented an append-only loan event history recording lifecycle changes, responsible users, timestamps and applicable notes. Historical events cannot be modified or deleted through the application. Database-level protection provides an additional safeguard against modification or deletion.

### 10. Overdue Loan Alerts

**Status: Fully Met**

Implemented dynamically generated overdue alerts with a navigation count badge. Librarians can dismiss individual alerts, with dismissals associated with specific loans rather than equipment items. A subsequent overdue loan involving the same equipment can therefore generate a new alert.

## Overall Self-Assessment

All ten project goals have been implemented. The application covers the complete equipment lending workflow, from catalogue management and loan requests to returns, historical tracking and overdue monitoring.

The project also includes a responsive interface, server-side authorization, database integrity constraints, input validation and a deployed PostgreSQL database populated with demonstration records.

## Time Spent

Approximately 18–20 hours, distributed across 4–5 days in multiple development sessions.

This included requirement analysis, architectural planning, database design, backend development, frontend implementation, UI refinement, testing, debugging, documentation and production deployment.
