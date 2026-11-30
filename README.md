# NTH - ENCRYPT INC: Plugin Creator OS 

**An operating system for the modern creator economy** | Built for Creators, Freelancers, and Talent-First Agencies

---

## 🎯 Overview

Encrypt Inc. is a **Talent-First Agency OS** designed to solve operational challenges faced by content creators and talent-driven media agencies. Inspired by BuzzFeed and Vice, this platform implements fair compensation models, transparent vesting schedules, and robust financial ledger tracking.

### The Problem I Solve

Modern creator economies lack transparent, scalable infrastructure for:
- **Asset & IP Management**: Tracking ownership, vesting, and royalties across multiple projects
- **Fair Compensation**: Implementing tiered payment systems that prioritize talent while maintaining agency viability
- **Contract Enforcement**: Managing 7-year lease structures with vesting cliffs and exit clauses
- **Operational Scaling**: Maintaining the 1:5:10 admin:talent:project ratio across distributed teams

---
## 🎨 Design System

### Visual Identity

**Color Palette** (Navy + Tech Blue + Corporate Accents)
```
Primary Blues:
- Navy: #000814 (Primary background)
- Dark Navy: #001d3d
- Core Blue: #012F7B
- Tech Teal: #0da9c8

Neutrals:
- Light Blue: #bfdbf7
- Light Gray: #e1e5f2
- White: #ffffff

Status Indicators:
- Success: #2E7D32 (Green) → Completed tasks, positive ROI
- Warning: #F57C00 (Amber) → Pending status, warnings
- Critical: #D32F2F (Red) → Negative balances, blocked tasks
```

### Interface Guidelines

- **Typography**: Helvetica (UI), Fira Code (financial figures)
- **Target**: Desktop GUI (Terminal in MVP, Terminal + Web in v1+)
- **Interaction**: Text hover feature with underline
- **Aesthetic**: Utilitarian + Swiss UI | Patreon + T212 inspired
- **Accessibility**: High contrast, keyboard navigation

📐 **Figma Design Board**: [insert updated]

---

## 🚀 Development Roadmap

### Phase 1: MVP (v0) - Terminal-Based (Hardcoded) System

**Status**: COMPLETED 

**Technology Stack**
Frontend:        Terminal/CLI
Backend:         Python
Database:        SQLite3
Auth:            Bcrypt, Hashlib
Libraries:       NumPy, Pandas, Keyboard, Sys, OS

**Core Features (HARDCORDED)**
- ✅ Creator and freelancer records with full profiles
- ✅ Admin authentication + login system (Bcrypt hashing)
- ✅ Admin superiority: full CRUD + search capabilities
- ✅ Talent read-only access to assigned profiles
- ✅ Proposal submission and management (algorithmic priority queue)
- ✅ Immutable Audit logging for compliance
- ✅ Basic payroll calculations

**Key Files**
```
├── database.py        # SQLite schema & initialization
├── auth.py           # Bcrypt authentication & session management
├── engine.py         # Core business logic (proposals, payroll)
├── main.py           # CLI entry point
└── config.py         # Hardcoded Encrypt Inc. data
```

**Proposal Priority Algorithm**
```
Priority Score Calculation:
1. Project Type Weight: TV (100) > Video (75) > Films (50)
2. Budget Factor: -(Budget ÷ 500,000) × 30 points
3. Duration Penalty: -(Months ÷ 12) × 15 points
4. Genre Coefficient: Applied per category
5. Title Length Adjustment: Title char count ÷ 50
Final Score: Type + Budget + Duration + Genre + Title (Ascending = Higher Priority)
```

---

## Phase 2: Production MVP (v1) - Django Based System

**Status**: Django API and React proposal workflow implemented

Future phases will include:

Algorithmic Greenlighting System: Upgraded proposal system utilising machine learning to predict project success based on historical data and market trends. (on top of heap priority queue)

Analytics Dashboard: Real-time metrics for project performance, talent engagement, and financial health.

International Talent: Multi-currency support, tax compliance, and global payroll integration for international creators.

Smart Financial Ledger and Waterfall Distribution: Automated royalty and revenue distribution based on vesting schedules, project contributions, and IP ownership. 

Escrow Management and Modelling: Secure handling of project funds, ensuring that payments are released only upon meeting predefined milestones and contractual obligations.


**Technology Stack**
- Backend: Django, Django REST Framework, PostgreSQL
- CLI: Django management command, sharing the Django models and services
- Frontend: React, Vite, Tailwind CSS
- Authentication: Django sessions, CSRF protection, secure-cookie production setting, PBKDF2

**Core Features**
- Tenant-scoped proposal submission, filtering, scoring, review, and project approval
- On-demand priority-score endpoint for hover reveal; scores are not returned in the queue
- Periodic employees (rotating subcontractors) replace the freelancer role
- Payroll records default to the UK (`GB`) jurisdiction and monthly pay frequency
- PostgreSQL is the default database; Django ORM and a tenant-scoped DAO isolate records

## 💻 Implementation / Simulation Guide

### Run locally

1. Copy `.env.example` to `.env`, then set your PostgreSQL connection values and a private `DJANGO_SECRET_KEY`. Django loads this file automatically. The default database engine is PostgreSQL, and `DB_SCHEMA` selects the schema used for Django tables.
2. Install Python dependencies with `pip install -r requirements.txt` and frontend dependencies with `cd frontend && npm install`. Set `DJANGO_DEBUG=true` only for local development; set `DJANGO_SECURE_COOKIES=true` behind HTTPS in production.
3. Apply the checked-in schema with `python manage.py migrate`.
4. Create an initial administrator with `python manage.py createsuperuser`, assign a tenant and the `ADMIN` role in `/admin/`, then run `python manage.py runserver`.
5. In another terminal run `cd frontend && npm run dev` for the React interface. The dev server proxies `/api` to Django.
6. Run the separate terminal interface with `python main.py` or `python manage.py cli`.

### Proposal API

- `POST /api/proposals/submit/` — authenticated tenant member submission.
- `GET /api/proposals/queue/` — tenant-admin queue; supports `project_type`, `genre`, `status`, `submitted_by`, `created_after`, and `created_before` filters.
- `GET /api/proposals/<id>/priority/` — tenant-admin score reveal, called by the frontend on hover/focus.
- `POST /api/proposals/<id>/review/` — approve/reject; approval creates the tenant project in the same transaction.
- `GET /api/auth/csrf/`, `POST /api/auth/login/`, `GET /api/auth/me/`, and `POST /api/auth/logout/` — session-auth flow.

The queue uses a max-priority heap (negative score plus a stable counter). Scores start at 100 and apply project-type deductions (TV, Video, Film), budget, duration, genre, and title-length adjustments. Proposal budgets are checked against the maximum existing project budget cap for that tenant. The CLI intentionally displays scores; the web queue reveals them only when hovered or keyboard-focused.

Payroll defaults to the 2026/27 UK tax year and the employee's configured UK nation. It calculates an estimate of standard PAYE income tax and employee Class 1 National Insurance (category A) for weekly or monthly gross pay, using the £12,570 personal allowance and the applicable Scotland or rest-of-UK income-tax bands. Pension contributions are recorded but are not applied as tax relief. This is not a full HMRC payroll engine: it does not handle cumulative year-to-date PAYE, non-standard tax codes, NI categories other than A, student loans, benefits, or other individual adjustments. Check the calculation against HMRC before using it to pay staff. Rates are sourced from [HMRC income-tax rates](https://www.gov.uk/income-tax-rates), [Scottish income-tax rates](https://www.gov.uk/scottish-income-tax), [National Insurance rates](https://www.gov.uk/national-insurance-rates-letters), and [NI category letters](https://www.gov.uk/national-insurance-rates-letters/category-letters).


---

## 📄 License

Proprietary - Notation 'NTH' Studios © 2026. All rights reserved.

---

## 📞 Contact & Support

- **Founder**: Daniel Onyeakazi 
