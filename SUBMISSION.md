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
