# IHSC Clinic Management System — System Context & Architecture Audit

> **Generated**: 2026-11-25  
> **Workspace**: `c:\Users\Jeyzi\Documents\IHSC\ihsc`  
> **Scope**: Complete read-only static, runtime, schema, template, security, and offline-LAN audit of the International Health Screening Corporation (IHSC) Clinic Management System.

---

## 1. Snapshot Metadata

| Property | Value / Observed State |
| :--- | :--- |
| **Git Branch (`git branch --show-current`)** | `UI-Improvements` (containing all commits from `main` and `patient-portal`) |
| **Git HEAD (`git rev-parse HEAD`)** | `5c5b80d1c53a014d9d02822cb50c41444bd269a0` |
| **Git Status (`git status --short`)** | ` D DESIGN_SYSTEM.md` (`[MISSING / NOT FOUND]` in working tree); ` D FILE_STRUCTURE.md` (`[MISSING / NOT FOUND]` in working tree) |
| **Python Version (`.venv\Scripts\python.exe --version`)** | `Python 3.12.10` |
| **Declared Dependencies (`requirements.txt`)** | `Flask==3.0.3`, `Werkzeug==3.0.3`, `Flask-WTF==1.3.0`, `qrcode>=8.0`, `pillow>=10.0.0`, `gunicorn==22.0.0` |
| **Installed `.venv` Packages (`pip list`)** | `Flask 3.0.3`, `Werkzeug 3.0.3`, `Flask-WTF 1.3.0`, `WTForms 3.3.2`, `Jinja2 3.1.6`, `MarkupSafe 3.0.4`, `itsdangerous 2.2.0`, `blinker 1.9.0`, `click 8.5.0`, `colorama 0.4.6`, `qrcode 8.2`, `pillow 13.0.0`, `pip 26.3` (`gunicorn` is absent from Windows `.venv` and used via `Procfile` in Linux/production) |
| **ORM Models (`SQLAlchemy` / `Peewee` / `SQLModel`)** | `[MISSING / NOT FOUND]` (custom raw SQL adapter over `sqlite3` in `database/db.py`) |
| **Socket.IO / WebSockets (`flask-socketio`)** | `[MISSING / NOT FOUND]` (uses Server-Sent Events `EventSource` + HTTP `fetch` polling fallback) |
| **`DESIGN_SYSTEM.md` / `DESIGN_SYSTEM.md.md`** | `[MISSING / NOT FOUND]` (deleted in working tree; referenced by comments in `static/css/clinic-theme.css` lines 73 and 653) |
| **`FILE_STRUCTURE.md`** | `[MISSING / NOT FOUND]` (deleted in working tree) |
| **`.env` File** | `[MISSING / NOT FOUND]` (template exists at `.env.example`) |
| **Automated Test Execution (`tests/test_portal.py`)** | `16/16` tests passed in `23.827s` via `.venv\Scripts\python.exe -m unittest tests.test_portal -v` (covers `/portal/*` only) |

---

## 2. Tech Stack & Offline LAN Readiness

### 2.1 Runtime, Entry Points & Core Stack
- **Web Framework**: Flask `3.0.3` with Jinja2 `3.1.6` templates and Flask-WTF `1.3.0` global CSRF protection (`CSRFProtect()`).
- **Database**: SQLite via Python stdlib `sqlite3` in WAL mode (`instance/clinic.db`, 225,280 bytes), wrapped by `database/db.py` (`DatabaseAdapter`, `CursorProxy`, `DictLikeRow`). `database/db.py` includes query placeholder adaptation (`?` to `%s`) for optional `postgresql://`/`postgres://` (`psycopg2`) or `mysql://`/`mysql+pymysql://` (`pymysql`) via `DATABASE_URL`, though neither driver is listed in `requirements.txt` and `schema.sql`/`migrations.py`/routes use SQLite-specific SQL (`AUTOINCREMENT`, `PRAGMA table_info`, `INSERT OR IGNORE`, `INSERT OR REPLACE`, `strftime`, `DATE('now', 'localtime')`, `RETURNING`).
- **QR Code & Imaging**: `qrcode>=8.0` (`8.2` installed) + `pillow>=10.0.0` (`13.0.0` installed) used in `services/barcode.py` to generate monochrome PNG QR codes as `data:image/png;base64,<base64_data>` strings.
- **Production Server (`Procfile`)**: `web: gunicorn wsgi:app --workers 1 --threads 16 --worker-class gthread --timeout 0 --bind 0.0.0.0:$PORT` (single worker with 16 threads and infinite timeout for SQLite WAL concurrency and persistent SSE streams).
- **WSGI & App Factory**:
  - `wsgi.py`: Exports `app = create_app()`.
  - `app.py`: Defines `create_app()`, loads `Config`, initializes `CSRFProtect()`, ensures `instance/` exists, registers `close_db` teardown, runs `init_db(app)`, registers all 9 blueprints (`auth_bp`, `admin_bp`, `portal_bp`, `billing_bp`, `station_bp`, `physician_bp`, `records_bp`, `reports_bp`, `stream_bp`), attaches `before_request` (`check_password_change_requirement`) and `context_processor` (`inject_user`), defines `/` and `/health`, defines error handlers (`CSRFError` 400, 403, 404, 500), and runs local dev server on `127.0.0.1:5000`.
  - `manage_db.py`: CLI database tool supporting `init`, `seed`, and `reset` (`reset` deletes `.db`, `.db-wal`, `.db-shm` and runs `init_db()`).
  - `README.md`: Project quickstart, 10-station workflow table (`RECEPTION` 0 through `PSYCH` 9), and 14 default staff accounts.
  - `.vscode/settings.json`: Empty JSON object `{}`.

### 2.2 Offline LAN Readiness Audit (`templates/`, `static/css/`, `static/js/`)
A full scan of all **52** files under `templates/`, **3** files under `static/css/`, and **4** files under `static/js/` found:

1. **CRITICAL External CDN Dependency (Breaks Pure Offline Print Rendering)**:
   - `static/css/print.css:1` **`[PRINT-PROTECTED]`**:
     `@import url('https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,100..900;1,14..32,100..900&display=swap');`
   - Loaded by all **18** `templates/print/*.html` templates. On an air-gapped or offline LAN, this `@import` stalls or fails to fetch Google Fonts CSS/woff2 and falls back to `system-ui` because `print.css` does not declare local `@font-face` rules pointing to `../fonts/inter-latin-{400,500,600,700}.woff2` (unlike `clinic-theme.css` and `main.css`).
2. **Static Printed Hyperlinks (Non-Asset HTML `<a>` Text, Offline-Safe)**:
   - `templates/print/lab_request_slip.html:32` **`[PRINT-PROTECTED]`**: `<a href="http://ihscphilippines.com" class="ihsc-slip-link">http://ihscphilippines.com</a>`
   - `templates/print/psych_initial_entry.html:32` **`[PRINT-PROTECTED]`**: `<a href="http://ihscphilippines.com" class="ihsc-slip-link">http://ihscphilippines.com</a>`
   - `templates/print/route_clearance.html:67` **`[PRINT-PROTECTED]`**: `<a href="http://ihscphilippines.com" class="ihsc-slip-link">http://ihscphilippines.com</a>`
3. **Non-Network XML Namespaces & Library Header Comments (Offline-Safe)**:
   - SVG XML namespace `http://www.w3.org/2000/svg` in `templates/print/audiometry_form022.html:132,167`, `static/css/clinic-theme.css:1317,1418`, `static/css/main.css:8387,8507,8523`, `static/js/main.js:1090`, and `static/js/html2canvas.min.js:20`.
   - Bundled comment headers in `static/js/html2canvas.min.js:2-3` (`https://html2canvas.hertzen.com`, `https://hertzen.com`).
4. **Application UI Compliance**:
   - **100% offline-compliant** across all interactive UI and portal views (`templates/base.html`, `auth/login.html`, `portal/*.html`, `station/*.html`, `billing/*.html`, `physician/*.html`, `records/*.html`, `reports/*.html`, `admin/*.html`, `errors/*.html`).
   - Zero external `<script>`, `<link>`, Bootstrap CDN, FontAwesome, Chart.js, Socket.IO CDN, or Lucide CDN calls exist. Inter `.woff2` fonts (`static/fonts/inter-latin-{400,500,600,700}.woff2`), Bootstrap-compatible utility CSS (`static/css/clinic-theme.css`), inline Lucide SVG paths (`static/js/main.js`), and `static/js/html2canvas.min.js` are all self-hosted locally.

### 2.3 Design System Tokens & Static Assets
- **`static/css/clinic-theme.css`** (50,284 bytes, 1,897 lines): Loads after `main.css`; declares local `@font-face` for `'Inter'` and legacy alias `'Plus Jakarta Sans'` (weights 400, 500, 600, 700, `font-display: swap` from `../fonts/inter-latin-*.woff2`); defines light-mode tokens (`--ihsc-navy: #1e3a8a`, `--ihsc-navy-dark: #172554`, `--ihsc-navy-light: #1e40af`, `--ihsc-blue: #0284c7`, `--ihsc-blue-hover: #0369a1`, `--ihsc-blue-soft: #e0f2fe`, `--ihsc-bg: #f8fafc`, `--ihsc-surface: #ffffff`, `--ihsc-border: #e2e8f0`, `--ihsc-text: #0f172a`, `--ihsc-muted: #64748b`, `--ihsc-radius: 8px`, `--sidebar-width: 240px !important`, `--header-height: 56px !important`, rail mode `68px` at `>=992px`), `.tabular-nums`, semantic status pills (`.badge-normal`, `.badge-cleared`, `.badge-paid`, `.badge-completed`, `.badge-fit`, `.badge-released`, `.badge-high`, `.badge-low`, `.badge-out-of-range`, `.badge-unfit`, `.badge-danger`, `.badge-pending-payment`, `.badge-route-locked`, `.badge-locked`, `.badge-warning`, `.badge-unpaid`, `.badge-in-progress`, `.badge-pending`, `.badge-info`, `.badge-registered`, `.badge-retest`, `.badge-pending-retest`, `.badge-releasing`, `.badge-notstarted`), `.input-flagged`, `.table-compact`, `.stream-status-dot`, `.ihsc-draft-banner`, and offline Bootstrap 5 grid/display/button/card/form/alert/nav/offcanvas/modal utilities. Contains zero `@media print` rules.
- **`static/css/main.css`** (139,003 bytes, 9,138 lines): Base clinical SaaS stylesheet (Ant Design-inspired light and `[data-theme="dark"]` palettes, local `@font-face` for `'Plus Jakarta Sans'` mapped to `../fonts/inter-latin-*.woff2`, 6 responsive breakpoints at `576px`, `768px`, `992px`, `1200px`, `1600px`, `2000px`, and `@media print { html, body { zoom: 1 !important; } }` at lines 6221–6231).
- **`static/css/print.css`** (17,573 bytes, 941 lines) **`[PRINT-PROTECTED]`**:
  - `@page { size: A4 portrait; margin: 12mm 15mm 12mm 15mm; }` (lines 7–10).
  - Enforces `-webkit-print-color-adjust: exact !important; print-color-adjust: exact !important;` on `body`, `.section-header`, and `.doc-title-box`.
  - `svg, svg * { stroke-width: 2.5px !important; }`.
  - `.signature-section` (lines 317–318), `.signature-three-col` (lines 929–930), and `.signature-two-col` (lines 938–939) enforce `page-break-inside: avoid; break-inside: avoid;`.
  - `@media print` (lines 422–475) locks `html, body { zoom: 1 !important; }`, forces `#ffffff` background and `#000000` text, hides `.btn-no-print` and `.print-toolbar`, strips `.print-page` borders/shadows/padding, and locks `.print-slip-page` to `width: 140mm !important; max-width: 140mm !important; page-break-after: avoid; break-after: avoid;` for 1:1 physical Forms 002, 003, 004 and Forms 007–022.
- **`static/fonts/*`** (4 files): `inter-latin-400.woff2` (23,692 B), `inter-latin-500.woff2` (24,368 B), `inter-latin-600.woff2` (24,304 B), `inter-latin-700.woff2` (24,352 B).
- **`static/images/*`** (10 files): `apple-touch-icon.png` (39,434 B), `favicon-192x192.png` (43,893 B), `favicon-32x32.png` (2,539 B), `favicon.ico` (844 B), `ihsc_favicon_circle.png` (607,426 B), `ihsc_favicon_transparent.png` (422,524 B — unused), `ihsc_favicon_white.png` (71,858 B), `ihsc_logo.png` (1,271,967 B), `ihsc_logo_transparent.png` (714,899 B — unused), `ihsc_logo_white.png` (117,883 B).

---

## 3. Complete Directory & File Map

> Total workspace files mapped: **107** (excluding `.git/`, `.venv/`, `__pycache__/`, `.playwright-mcp/`, and transient SQLite WAL sidecars `clinic.db-wal` / `clinic.db-shm`), plus **2** git-tracked files deleted in the working tree. All **18** files under `templates/print/` and `static/css/print.css` are flagged **`[PRINT-PROTECTED]`**.

| Path | Category | Role / Purpose & Protection Status |
| :--- | :--- | :--- |
| `DESIGN_SYSTEM.md` | Missing Tracked | `[MISSING / NOT FOUND]` (deleted in working tree per `git status --short`) |
| `FILE_STRUCTURE.md` | Missing Tracked | `[MISSING / NOT FOUND]` (deleted in working tree per `git status --short`) |
| `.env` | Missing Config | `[MISSING / NOT FOUND]` (no `.env` file present in workspace root) |
| `.env.example` | Root & Config | Environment configuration template declaring 8 variables |
| `.gitignore` | Root & Config | Git ignore rules for Python, venv, `.env`, SQLite DBs, logs, IDE files, `.playwright-mcp/` |
| `.vscode/settings.json` | Root & Config | Empty VS Code workspace settings (`{}`) |
| `Procfile` | Root & Config | Gunicorn production web process definition (`wsgi:app`, 1 worker, 16 gthreads, timeout 0) |
| `README.md` | Root & Config | System overview, quickstart, 10-station sequence, and default staff account documentation |
| `app.py` | Root & Config | Flask app factory `create_app()`, middleware/hooks, error handlers, `/` and `/health` |
| `config.py` | Root & Config | `Config` class loading environment variables, cookie security flags, CSRF, and SQLite settings |
| `manage_db.py` | Root & Config | CLI tool (`init`, `seed`, `reset`) for SQLite schema initialization and seeding |
| `requirements.txt` | Root & Config | Python dependency pins (`Flask`, `Werkzeug`, `Flask-WTF`, `qrcode`, `pillow`, `gunicorn`) |
| `wsgi.py` | Root & Config | Production WSGI entrypoint exposing `app = create_app()` |
| `database/__init__.py` | Database | Package initializer docstring |
| `database/db.py` | Database | Portable DB abstraction (`DictLikeRow`, `CursorProxy`, `DatabaseAdapter`), SQLite PRAGMAs/converters, `get_db`, `init_db`, `close_db`, `transaction` |
| `database/migrations.py` | Database | Incremental SQLite `PRAGMA table_info` + `ALTER TABLE` migration runner (`run_migrations`) |
| `database/schema.sql` | Database | Canonical SQLite DDL defining all 16 tables and 12 explicit performance indexes |
| `database/seeders.py` | Database | Seeders for 14 roles, 10 stations, 14 default staff users, 3 agencies, 2 packages, `package_stations`, and 31 `LAB` reference ranges |
| `instance/clinic.db` | Instance DB | Active populated SQLite database file (225,280 bytes) |
| `instance/ihsc.db` | Instance DB | Empty 0-byte SQLite artifact (unused, 0 tables) |
| `routes/__init__.py` | Routes | Package initializer docstring |
| `routes/admin.py` | Routes | `admin_bp` (`/admin`) — user CRUD/password reset/toggle, agency CRUD, package CRUD, reference range CRUD, audit log viewer |
| `routes/auth.py` | Routes | `auth_bp` (`/auth`) — login, logout, password change, `login_required`, `roles_required`, `get_role_landing_url`, `is_safe_redirect_url` |
| `routes/billing.py` | Routes | `billing_bp` (`/billing`) — cashier dashboard, payment/invoice processing, official receipt, intake verification, verified list, print slips |
| `routes/physician.py` | Routes | `physician_bp` (`/physician`) — physician review queue, clinical review & fit validation, return-for-correction |
| `routes/portal.py` | Routes | `portal_bp` (`/portal`) — public patient self-registration, dual-mode tracking verification, pre-intake profile edit, JSON polling API, portal logout |
| `routes/records.py` | Routes | `records_bp` (`/records`) — medical records releasing queue, final medical certificate printing, personal/email result release |
| `routes/reports.py` | Routes | `reports_bp` (`/reports`) — executive KPI analytics dashboard and printable executive report |
| `routes/station.py` | Routes | `station_bp` (`/station`) — lab queue/specimen receipt/entry, generic station queues, station records/history, 8 clinical entry routes, 13-form print dispatcher |
| `routes/stream.py` | Routes | `stream_bp` (`/stream`) — SSE live queue stream (`/stream/queue/<station_code>`) and JSON polling fallback (`/stream/queue/<station_code>/poll`) |
| `services/__init__.py` | Services | Package initializer docstring |
| `services/audit.py` | Services | `get_client_ip` and `log_action` inserting into `audit_logs` |
| `services/barcode.py` | Services | `generate_qr_base64` returning monochrome PNG QR data URIs |
| `services/dashboard.py` | Services | `get_dashboard_metrics` computing clinic overview KPIs and patient queues |
| `services/lab.py` | Services | `evaluate_lab_results` comparing submitted numeric Form 007 values against `reference_ranges` |
| `services/workflow.py` | Services | `STATION_SEQUENCE`, atomic `generate_patient_number`, `is_station_unlocked`, `batch_get_station_unlock_statuses`, `are_all_prerequisite_stations_completed`, `get_encounter_slip_context`, `return_station_for_correction`, `get_patient_portal_roadmap` |
| `static/css/clinic-theme.css` | Static CSS | Local `@font-face` Inter declarations, IHSC navy/blue theme tokens, semantic badges, offline Bootstrap utilities |
| `static/css/main.css` | Static CSS | Core clinical SaaS layout, sidebar, cards, tables, forms, modals, toasts, responsive rules |
| `static/css/print.css` | Static CSS | **`[PRINT-PROTECTED]`** A4 `@page` print stylesheet & official IHSC/DOH form layout rules (contains external Google Fonts `@import` on line 1) |
| `static/fonts/inter-latin-400.woff2` | Static Font | Local Inter font weight 400 (23,692 B) |
| `static/fonts/inter-latin-500.woff2` | Static Font | Local Inter font weight 500 (24,368 B) |
| `static/fonts/inter-latin-600.woff2` | Static Font | Local Inter font weight 600 (24,304 B) |
| `static/fonts/inter-latin-700.woff2` | Static Font | Local Inter font weight 700 (24,352 B) |
| `static/images/apple-touch-icon.png` | Static Image | Apple touch icon (39,434 B) |
| `static/images/favicon-192x192.png` | Static Image | 192x192 PNG favicon (43,893 B) |
| `static/images/favicon-32x32.png` | Static Image | 32x32 PNG favicon (2,539 B) |
| `static/images/favicon.ico` | Static Image | ICO browser favicon (844 B) |
| `static/images/ihsc_favicon_circle.png` | Static Image | Circular IHSC favicon emblem (607,426 B) |
| `static/images/ihsc_favicon_transparent.png` | Static Image | Transparent IHSC favicon emblem (422,524 B — unused) |
| `static/images/ihsc_favicon_white.png` | Static Image | White IHSC favicon emblem (71,858 B) |
| `static/images/ihsc_logo.png` | Static Image | Primary IHSC clinic logo (1,271,967 B) |
| `static/images/ihsc_logo_transparent.png` | Static Image | Transparent IHSC clinic logo (714,899 B — unused) |
| `static/images/ihsc_logo_white.png` | Static Image | White IHSC clinic logo for dark surfaces (117,883 B) |
| `static/js/html2canvas.min.js` | Static JS | Bundled local `html2canvas 1.4.1` for client-side QR pass PNG export in `portal/track.html` |
| `static/js/lab-threshold.js` | Static JS | Form 007 spreadsheet keyboard navigation, live threshold checking, masking toggle, pre-commit summary, and `sessionStorage` draft auto-save |
| `static/js/live_queue.js` | Static JS | `LiveQueueManager` handling SSE (`/stream/queue/<station_code>`) with 5s polling fallback |
| `static/js/main.js` | Static JS | Global CSRF fetch interceptor, toast manager, `Ctrl+K` search, draft auto-save, BS5 modal/offcanvas polyfill, local Lucide SVG hydrator, stream status badge |
| `templates/base.html` | Template (Root) | Master staff layout shell (sidebar, topbar, flash container, CSRF meta, offline CSS/JS) |
| `templates/dashboard.html` | Template (Root) | Clinic overview dashboard with 5 interactive KPI views |
| `templates/admin/audit_logs.html` | Template (Admin) | Security & clinical audit trail viewer (latest 200 rows) |
| `templates/admin/index.html` | Template (Admin) | Unified Admin Console with Users, Agencies, and Packages tabs |
| `templates/admin/reference_ranges.html` | Template (Admin) | Biological reference range management page |
| `templates/auth/change_password.html` | Template (Auth) | Forced/voluntary password change form |
| `templates/auth/login.html` | Template (Auth) | Staff login page with public patient portal links |
| `templates/billing/dashboard.html` | Template (Billing) | Cashier billing queue, status filters, and AJAX offcanvas quick-verify drawer |
| `templates/billing/intake.html` | Template (Billing) | Patient intake and admissions verification queue |
| `templates/billing/invoice.html` | Template (Billing) | Cashier payment collection and discount/payer form |
| `templates/billing/receipt.html` | Template (Billing) | Official payment receipt view/print page |
| `templates/billing/verified.html` | Template (Billing) | Verified patients list with routing/lab/psych print slip links |
| `templates/errors/403.html` | Template (Error) | 403 Workstation Access Denied error page |
| `templates/errors/404.html` | Template (Error) | 404 Resource Not Found error page |
| `templates/errors/500.html` | Template (Error) | 500 Unexpected Server Exception error page |
| `templates/errors/csrf_error.html` | Template (Error) | 400 Form Session Expired / CSRF error page |
| `templates/physician/queue.html` | Template (Physician) | Physician medical review queue |
| `templates/physician/review.html` | Template (Physician) | Clinical portfolio review, fit verdict, authenticated sign-off modal, and return-for-correction modal |
| `templates/portal/register.html` | Template (Portal) | Public patient self-registration form (20 fields + package station preview) |
| `templates/portal/track.html` | Template (Portal) | Patient tracker, dual-mode verification gate, live roadmap, QR pass, and pre-intake profile editor |
| `templates/print/alcohol_form015.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 015 — Alcohol Test report |
| `templates/print/audiometry_form022.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 022 — Audiometry Report |
| `templates/print/blood_chem_form014.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 014 — Blood Chemistry Form |
| `templates/print/executive_report.html` | Template (Print) | **`[PRINT-PROTECTED]`** Printable Executive Analytics Report |
| `templates/print/fecalysis_form009.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 009 — Fecalysis Form |
| `templates/print/final_certificate.html` | Template (Print) | **`[PRINT-PROTECTED]`** Official Medical Examination Certificate |
| `templates/print/hematology_form012.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 012 — Hematology Form |
| `templates/print/hepatitis_form016.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 016 — Hepatitis Form |
| `templates/print/hiv_form008.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 008 — HIV Screening Test Certificate |
| `templates/print/lab_form007.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 007 — Master Laboratory Report |
| `templates/print/lab_request_slip.html` | Template (Print) | **`[PRINT-PROTECTED]`** Printable Laboratory Request Slip |
| `templates/print/microbiology_form013.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 013 — Microbiology Form |
| `templates/print/pregnancy_form018.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 018 — Pregnancy Test Form |
| `templates/print/psych_initial_entry.html` | Template (Print) | **`[PRINT-PROTECTED]`** Initial Data Entry Psychology Copy |
| `templates/print/route_clearance.html` | Template (Print) | **`[PRINT-PROTECTED]`** Patient Clearance Routing Slip with QR code |
| `templates/print/serology_form010.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 010 — Serology Form |
| `templates/print/urinalysis_form011.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 011 — Urinalysis Form |
| `templates/print/xray_form020.html` | Template (Print) | **`[PRINT-PROTECTED]`** IHSC Form 020 — X-Ray Result Form |
| `templates/records/queue.html` | Template (Records) | Medical Records releasing queue and release/email dispatch modal |
| `templates/reports/dashboard.html` | Template (Reports) | Executive operations, fit-rate, agency, and revenue analytics dashboard |
| `templates/station/audio_entry.html` | Template (Station) | Audiometry examination entry form |
| `templates/station/dental_entry.html` | Template (Station) | Dental examination entry form |
| `templates/station/ecg_entry.html` | Template (Station) | ECG examination entry form |
| `templates/station/generic_queue.html` | Template (Station) | Reusable workstation queue template for non-Lab stations |
| `templates/station/lab_entry.html` | Template (Station) | Laboratory Form 007 master result entry spreadsheet |
| `templates/station/lab_queue.html` | Template (Station) | Laboratory workstation queue with specimen reception action and multi-form print menu |
| `templates/station/optical_entry.html` | Template (Station) | Optical visual acuity & Ishihara entry form |
| `templates/station/physical_entry.html` | Template (Station) | Physician physical examination entry form |
| `templates/station/psych_entry.html` | Template (Station) | Psychological examination entry form |
| `templates/station/station_records.html` | Template (Station) | Completed station examination records and filterable history ledger |
| `templates/station/vitals_entry.html` | Template (Station) | Vital signs and anthropometrics entry form |
| `templates/station/xray_entry.html` | Template (Station) | X-Ray radiology result entry form |
| `tests/test_portal.py` | Tests | Automated `unittest` suite (1,112 lines, 16 tests) for Public Patient Portal |

---

## 4. Environment Variables & Configuration

- **`.env` file status**: `[MISSING / NOT FOUND]` (only `.env.example` exists in workspace root).

| Variable / Config Key | Where Defined / Used | Default / Fallback Behavior | Purpose |
| :--- | :--- | :--- | :--- |
| `FLASK_ENV` / `Config.ENV` | `config.py:6,12,26`; `.env.example:6` | `'development'` | Controls environment mode; triggers strict `SECRET_KEY` check and production `SESSION_COOKIE_SECURE` flag when `'production'`. |
| `FLASK_DEBUG` / `Config.DEBUG` | `config.py:7,26`; `.env.example:9`; `app.py:158` | `'1'` if `ENV == 'development'` else `'0'` (truthy for `'1'`, `'true'`, `'True'`) | Enables/disables Flask debug mode and influences `SESSION_COOKIE_SECURE`. |
| `SECRET_KEY` / `Config.SECRET_KEY` | `config.py:10-14`; `.env.example:12` | Raises `RuntimeError` if `ENV == 'production'`; otherwise dev fallback `'dev-clinic-secret-key-change-in-production-2026'` | Flask session signing and Flask-WTF CSRF token secret. |
| `DATABASE_PATH` / `Config.DATABASE` | `config.py:18`; `.env.example:15`; `manage_db.py:7`; `database/db.py:275,391`; `tests/test_portal.py:90-98` | `<BASE_DIR>/instance/clinic.db` | Filesystem path to the SQLite database file. |
| `DATABASE_URL` / `app.config['DATABASE_URL']` | `database/db.py:272` | `None` (falls back to SQLite via `Config.DATABASE` when unset or `sqlite:` scheme) | Optional connection URI supporting `sqlite:`, `postgresql:`/`postgres:` (`psycopg2`), or `mysql:`/`mysql+pymysql:` (`pymysql`). |
| `SQLITE_TIMEOUT` / `Config.SQLITE_TIMEOUT` | `config.py:21`; `.env.example:18`; `database/db.py:276,281,288` | `'30.0'` (`float`, 30.0s; `busy_timeout = int(timeout * 1000)` ms) | SQLite connection lock timeout and `PRAGMA busy_timeout`. |
| `SESSION_COOKIE_SECURE` / `Config.SESSION_COOKIE_SECURE` | `config.py:26`; `.env.example:21` | `'0'` (`False`), or `True` if `ENV == 'production' and not DEBUG` | Restricts session cookie transmission to HTTPS. |
| `SESSION_LIFETIME_HOURS` / `Config.PERMANENT_SESSION_LIFETIME` | `config.py:28`; `.env.example:22` | `'8'` (`timedelta(hours=8)`) | Permanent session expiration duration in hours. |
| `PORT` | `Procfile:1`; `.env.example:25` | `$PORT` (no code fallback in `Procfile`; `app.py:158` hardcodes `port=5000` for dev) | HTTP bind port for Gunicorn in production. |
| `Config.BASE_DIR` | `config.py:17` | `os.path.dirname(os.path.abspath(__file__))` | Project root directory used to resolve default `instance/clinic.db`. |
| `Config.SESSION_COOKIE_HTTPONLY` | `config.py:24` | `True` | Blocks client-side JS access to session cookie. |
| `Config.SESSION_COOKIE_SAMESITE` | `config.py:27` | `'Lax'` | Mitigates cross-site request forgery on session cookies. |
| `Config.MAX_CONTENT_LENGTH` | `config.py:29` | `16 * 1024 * 1024` (16 MB) | Maximum HTTP request payload size. |
| `Config.WTF_CSRF_ENABLED` | `config.py:32`; `app.py:24` | `True` | Enables global Flask-WTF CSRF protection. |
| `Config.WTF_CSRF_TIME_LIMIT` | `config.py:33` | `3600 * 8` (28,800s / 8 hours) | CSRF token expiration window matching session lifetime. |
| `TESTING` (test override) | `tests/test_portal.py:101` | `False` (set `True` in `PortalSuiteTestCase`) | Flask testing mode flag during automated unit tests. |

---

## 5. Database Schema & Clinical Reference Logic

### 5.1 Database Architecture & Connection Helpers
- **ORM Models (`SQLAlchemy` / `Peewee` / `SQLModel`)**: `[MISSING / NOT FOUND]`. All queries run raw parameterized SQL via `database/db.py`.
- **Database Paths**:
  - Active populated DB: `instance/clinic.db` (225,280 bytes).
  - Empty artifact: `instance/ihsc.db` (0 bytes, 0 tables).
- **Connection Layer (`database/db.py`)**:
  - Registers Python 3.12+ ISO `date` and `timestamp` adapters/converters (`_adapt_date_iso`, `_adapt_datetime_iso`, `_convert_date`, `_convert_timestamp`).
  - Exposes `DictLikeRow`, `CursorProxy` (adapting `?` placeholders to `%s` for Postgres/MySQL), `DatabaseAdapter`, `get_connection()`, `get_db()` (request-scoped `g.db` and `g._raw_db_conn`), `query_one()`, `query_all()`, `execute()`, `transaction()`, `close_db()`, `init_db(app)`.
- **SQLite PRAGMAs**:
  - `database/db.py:285-288`: `PRAGMA foreign_keys = ON;`, `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = NORMAL;`, `PRAGMA busy_timeout = <int(timeout*1000)>;` (default `30000` ms).
  - `manage_db.py:15-17`: `PRAGMA foreign_keys = ON;`, `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = NORMAL;` (uses `sqlite3.connect(db_path, timeout=30.0)` without `PRAGMA busy_timeout`).
  - `database/schema.sql:1`: `PRAGMA foreign_keys = ON;`.
- **Migrations (`database/migrations.py`)**:
  - Version history table (`alembic_version` / `schema_migrations`): `[MISSING / NOT FOUND]`.
  - `run_migrations(db)` uses SQLite-specific `PRAGMA table_info(<table>)` inside a single outer `try/except Exception` block to conditionally execute `ALTER TABLE <table> ADD COLUMN <col>` on `users`, `peme_encounters`, `station_results`, `billing_payments`, `physician_reviews`, and `release_records`.
- **Seeders (`database/seeders.py`)**:
  - `seed_roles_and_admin(db)`: 14 `roles`, 10 `stations` (`RECEPTION` seq 0 through `PSYCH` seq 9), 14 default staff `users` (`admin`, `generalmanager`, `receptionist`, `cashier`, `labtech`, `xray`, `optical`, `vitals`, `ecg`, `audiometry`, `dental`, `physician`, `psychology`, `records`) with `is_active=1`, `must_change_password=1`, hashed via `werkzeug.security.generate_password_hash`.
  - `seed_agencies_and_packages(db)`: 3 `agencies`, 2 `medical_packages` (`Landbased Overseas Medical Package` ₱3,500.00, `Seabased / Local Maritime Package` ₱4,200.00), and 18 `package_stations` links (all 9 non-`RECEPTION` stations linked with `is_required=1` for both packages).
  - `seed_reference_ranges(db)`: 31 `reference_ranges` rows for `station_code='LAB'`.

### 5.2 Complete Schema & Drift Audit (`database/schema.sql` — All 16 Tables)

| Table Name | Columns, SQL Types, Constraints & Defaults | Primary Key / Foreign Keys / Indexes |
| :--- | :--- | :--- |
| `roles` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `role_name TEXT UNIQUE NOT NULL`, `description TEXT` | PK: `id`; Autoindex: `sqlite_autoindex_roles_1` (`role_name`) |
| `users` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `username TEXT UNIQUE NOT NULL`, `password_hash TEXT NOT NULL`, `full_name TEXT NOT NULL`, `role_id INTEGER NOT NULL`, `is_active INTEGER DEFAULT 1`, `must_change_password INTEGER DEFAULT 0` *(migrated)*, `created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP` | PK: `id`; FK: `role_id -> roles(id)`; Autoindex: `sqlite_autoindex_users_1` (`username`) |
| `agencies` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `agency_name TEXT UNIQUE NOT NULL`, `contact_person TEXT`, `email TEXT`, `phone TEXT`, `is_active INTEGER DEFAULT 1` | PK: `id`; Autoindex: `sqlite_autoindex_agencies_1` (`agency_name`) |
| `medical_packages` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `package_name TEXT NOT NULL`, `description TEXT`, `price REAL DEFAULT 0.0`, `is_active INTEGER DEFAULT 1` | PK: `id` |
| `stations` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `station_code TEXT UNIQUE NOT NULL`, `station_name TEXT NOT NULL`, `sequence_order INTEGER NOT NULL` | PK: `id`; Autoindex: `sqlite_autoindex_stations_1` (`station_code`) |
| `package_stations` | `package_id INTEGER NOT NULL`, `station_id INTEGER NOT NULL`, `is_required INTEGER DEFAULT 1` | Composite PK: `(package_id, station_id)`; FKs: `package_id -> medical_packages(id) ON DELETE CASCADE`, `station_id -> stations(id) ON DELETE CASCADE`; Autoindex: `sqlite_autoindex_package_stations_1` |
| `reference_ranges` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `station_code TEXT NOT NULL`, `parameter_name TEXT NOT NULL`, `gender TEXT CHECK(gender IN ('Male', 'Female', 'All')) DEFAULT 'All'`, `min_value REAL`, `max_value REAL`, `unit TEXT`, `created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP` | PK: `id` *(no FK on `station_code`)* |
| `patients` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `patient_number TEXT UNIQUE NOT NULL`, `first_name TEXT NOT NULL`, `middle_name TEXT`, `last_name TEXT NOT NULL`, `gender TEXT NOT NULL CHECK(gender IN ('Male', 'Female'))`, `dob DATE NOT NULL`, `passport_number TEXT`, `agency_id INTEGER NOT NULL`, `destination_country TEXT NOT NULL`, `employer TEXT NOT NULL`, `occupation TEXT`, `seafarer_rank TEXT`, `flag_state TEXT`, `civil_status TEXT`, `religion TEXT`, `nationality TEXT DEFAULT 'Filipino'`, `place_of_birth TEXT`, `seamans_book_no TEXT`, `contact_number TEXT`, `email_address TEXT`, `permanent_address TEXT`, `created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP` | PK: `id`; FK: `agency_id -> agencies(id)`; Indexes: `idx_patients_number` (`patient_number`), `idx_patients_passport` (`passport_number`), `idx_patients_name` (`last_name, first_name`), `sqlite_autoindex_patients_1` (`patient_number`) |
| `peme_encounters` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `patient_id INTEGER NOT NULL`, `package_id INTEGER NOT NULL`, `current_station_id INTEGER`, `workflow_status TEXT NOT NULL CHECK(workflow_status IN ('Not Started', 'In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review', 'Completed', 'Awaiting Result Review', 'Ready for Release', 'Released', 'Medical Hold')) DEFAULT 'Not Started'`, `payment_status TEXT DEFAULT 'Pending'` *(migrated)*, `payer_type TEXT DEFAULT 'Patient'` *(migrated)*, `is_locked INTEGER DEFAULT 0`, `registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`, `completed_at TIMESTAMP` | PK: `id`; FKs: `patient_id -> patients(id)`, `package_id -> medical_packages(id)`, `current_station_id -> stations(id)`; Indexes: `idx_encounters_patient`, `idx_encounters_status`, `idx_encounters_registered`, `idx_encounters_payment` |
| `station_results` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `encounter_id INTEGER NOT NULL`, `station_code TEXT NOT NULL`, `result_data TEXT NOT NULL` *(migration fallback `TEXT DEFAULT ''`)*, `overall_status TEXT DEFAULT 'Within Range'` *(migrated)*, `recorded_by INTEGER NOT NULL` *(migration fallback `INTEGER DEFAULT 1`)*, `recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP` *(migrated)*, `is_locked INTEGER DEFAULT 0` *(migrated)* | PK: `id`; FKs: `encounter_id -> peme_encounters(id) ON DELETE CASCADE`, `recorded_by -> users(id)`; Indexes: `idx_station_results_lookup` (`encounter_id, station_code`), `idx_station_results_code_time` (`station_code, recorded_at`) |
| `clearance_logs` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `encounter_id INTEGER NOT NULL`, `station_id INTEGER NOT NULL`, `status TEXT NOT NULL CHECK(status IN ('Pending', 'Passed', 'Failed', 'Hold')) DEFAULT 'Pending'`, `validated_by INTEGER`, `validated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`, `remarks TEXT` | PK: `id`; FKs: `encounter_id -> peme_encounters(id) ON DELETE CASCADE`, `station_id -> stations(id)`, `validated_by -> users(id)`; Index: `idx_clearance_encounter_station` (`encounter_id, station_id`) |
| `physician_reviews` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `encounter_id INTEGER NOT NULL UNIQUE`, `physician_id INTEGER NOT NULL`, `fit_status TEXT NOT NULL`, `clinical_findings TEXT`, `recommendations TEXT`, `medical_remarks TEXT` *(migrated)*, `signature_data TEXT` *(migrated)*, `review_decision TEXT DEFAULT 'Approved'` *(migrated)*, `validated_at TIMESTAMP` *(migrated)*, `reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP` | PK: `id`; FKs: `encounter_id -> peme_encounters(id) ON DELETE CASCADE`, `physician_id -> users(id)`; Autoindex: `sqlite_autoindex_physician_reviews_1` (`encounter_id`) |
| `release_records` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `encounter_id INTEGER NOT NULL UNIQUE`, `released_by INTEGER NOT NULL`, `release_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP`, `release_to TEXT NOT NULL`, `dispatch_channel TEXT DEFAULT 'Personal Release'` *(migrated)*, `company_email TEXT` *(migrated)*, `acknowledgement_notes TEXT` | PK: `id`; FKs: `encounter_id -> peme_encounters(id) ON DELETE CASCADE`, `released_by -> users(id)`; Autoindex: `sqlite_autoindex_release_records_1` (`encounter_id`) |
| `sequence_counters` | `seq_name TEXT PRIMARY KEY`, `current_val INTEGER DEFAULT 0` | PK: `seq_name`; Autoindex: `sqlite_autoindex_sequence_counters_1` (`seq_name`) |
| `audit_logs` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `user_id INTEGER`, `action_type TEXT NOT NULL`, `target_module TEXT NOT NULL`, `details TEXT NOT NULL`, `ip_address TEXT`, `timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP` | PK: `id`; FK: `user_id -> users(id)`; Index: `idx_audit_logs_timestamp` (`timestamp`) |
| `billing_payments` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `encounter_id INTEGER NOT NULL UNIQUE`, `invoice_number TEXT UNIQUE NOT NULL`, `amount REAL NOT NULL`, `discount REAL DEFAULT 0.0`, `amount_paid REAL NOT NULL`, `payment_method TEXT DEFAULT 'Cash'`, `official_receipt_number TEXT` *(migrated)*, `cashier_id INTEGER` *(migrated, no FK)*, `payment_status TEXT DEFAULT 'Paid'` *(migrated)*, `remarks TEXT` *(migrated)*, `is_cleared INTEGER DEFAULT 1`, `processed_by INTEGER DEFAULT 1`, `paid_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`, `receipt_printed INTEGER DEFAULT 0` | PK: `id`; FKs: `encounter_id -> peme_encounters(id) ON DELETE CASCADE`, `processed_by -> users(id)` *(note: `cashier_id` has no FK)*; Indexes: `idx_billing_paid_at` (`paid_at`), `sqlite_autoindex_billing_payments_1` (`encounter_id`), `sqlite_autoindex_billing_payments_2` (`invoice_number`) |

#### Schema / Migration / DB-File Drift Findings
1. **`instance/ihsc.db`**: Empty 0-byte file with 0 tables/indexes (unused artifact alongside active `instance/clinic.db`).
2. **`instance/clinic.db` Column-Order Drift**: All 16 tables + `sqlite_sequence` and all 12 explicit indexes exist, with historical `ALTER TABLE` column-order differences: `peme_encounters.payer_type` at cid 9 (after `completed_at`), `physician_reviews.signature_data` and `review_decision` at cid 9–10 (after `reviewed_at`), and `release_records.dispatch_channel` and `company_email` at cid 6–7 (after `acknowledgement_notes`).
3. **`clinic.db` Seed Data Drift**: `roles` table holds 14 rows with IDs `1, 3..15` (`id=2` missing; `Receptionist` is `id=15`). `sequence_counters` holds `('patient_2026', 2)`, `('invoice_20261104', 2)`, `('receipt_20261104', 2)`.
4. **`database/migrations.py` vs `schema.sql` Drift**: `migrations.py` uses SQLite-only `PRAGMA table_info(<table>)`, adds `station_results.result_data` and `station_results.recorded_by` without `NOT NULL` or `FOREIGN KEY`, and omits `billing_payments.is_cleared`, `billing_payments.processed_by`, `billing_payments.receipt_printed`, `peme_encounters.current_station_id`, `peme_encounters.is_locked`, `physician_reviews.clinical_findings`, `physician_reviews.recommendations`, and maritime/contact columns on `patients`.
5. **Unused Schema Columns**: `peme_encounters.current_station_id`, `physician_reviews.clinical_findings`, `physician_reviews.recommendations`, `billing_payments.is_cleared`, `billing_payments.processed_by` (always defaults to `1` since `routes/billing.py` writes `cashier_id`), and `billing_payments.receipt_printed` are never written by routes.

### 5.3 Workflow & Status Enums
- **`pending_payment` / `pending_retest`**:
  - `pending_payment`: `[MISSING / NOT FOUND]` anywhere in DB schema, Python, JS, or templates.
  - `pending_retest`: `[MISSING / NOT FOUND]` as a DB or Python status value (exists only as CSS class `.badge-pending-retest` in `static/css/clinic-theme.css` and inline styles in 6 templates).
- **Seeded Roles (14)**: `Administrator`, `Receptionist`, `Cashier`, `Lab Tech`, `X-ray Staff`, `Optical Staff`, `Vital Signs Staff`, `ECG Staff`, `Audiometry Staff`, `Dental Staff`, `Physician`, `Psychology Staff`, `Medical Records`, `General Manager`. (Unseeded aliases referenced in `base.html` and `routes/admin.py`: `Nurse`, `Optometrist`, `Dentist`, `Physical Exam Staff`, `Psychologist`.)
- **Station Sequence (`services/workflow.py:3-14`)**:
  `RECEPTION (0) -> LAB (1) -> XRAY (2) -> OPTICAL (3) -> VITALS (4) -> ECG (5) -> AUDIO (6) -> DENTAL (7) -> PHYSICIAN (8) -> PSYCH (9)` (`portal` roadmap adds virtual `CASHIER` and `RELEASE` steps).
- **Unlock Gates (`services/workflow.py:60-266`)**:
  - Every clinical station (`sequence_order >= 1`) requires `payment_status` in `('Paid', 'Billed to Company', 'Company Covered', 'Waived')`.
  - `XRAY`..`PSYCH` (`sequence_order >= 2`) require `has_lab_sample` (`LAB` in `station_results`, or `LAB` in `clearance_logs`, or `workflow_status in ('Sample Submitted', 'Pending Result', 'For Medical Review', 'Completed', 'Awaiting Result Review')`).
  - Female `XRAY` additionally requires non-empty `pregnancy_result` in `LAB` `result_data`.
  - `OPTICAL`..`PSYCH` (`sequence_order >= 3`) require immediate predecessor (`sequence_order - 1`) present in `station_results`.
- **`peme_encounters.workflow_status` (`schema.sql` CHECK vs Code)**:
  - Canonical CHECK values: `'Not Started'`, `'In Progress'`, `'Sample Submitted'`, `'Pending Result'`, `'For Medical Review'`, `'Completed'`, `'Awaiting Result Review'`, `'Ready for Release'`, `'Released'`, `'Medical Hold'`.
  - Legacy/UI-only strings queried or checked in code/templates (rejected by DB CHECK if inserted): `'Registered'`, `'Pending Intake'` (`routes/billing.py:273,368`, `services/dashboard.py:18,34`), `'Awaiting Review'` (`routes/records.py:34`, `templates/physician/review.html:552`), `'Returned for Correction'`, `'Pending Re-Test'`, `'Pending Review'` (`templates/physician/review.html:550-552`).
  - Transitions:
    1. `portal.register`: `'Not Started'`, `payment_status='Pending'`.
    2. `billing.verify_patient`: `'In Progress'`, `RECEPTION` clearance `'Passed'`, sets `is_locked = 0` if `payment_status in ('Paid', 'Cleared', 'Billed to Company')` else `1`.
    3. `station.receive_specimen`: if `'Not Started'` or `'In Progress'`, transitions to `'Sample Submitted'` and inserts `LAB` clearance `'Pending'`.
    4. `station.lab_entry`: sets `'Pending Result'`.
    5. `station.handle_station_submission` (`PSYCH`, `PE`, `PHYSICIAN`): sets `'Awaiting Result Review'` (`XRAY`, `OPTICAL`, `VITALS`, `ECG`, `AUDIO`, `DENTAL` do not alter `workflow_status`).
    6. `physician.review_patient`: requires all 7 prereq stations (`LAB`, `XRAY`, `OPTICAL`, `VITALS`, `ECG`, `AUDIO`, `DENTAL`) in `station_results`; `'Fit for Employment'` -> `'Ready for Release'`, `'Unfit'`/`'Pending Clearance'` -> `'Medical Hold'`; locks all `station_results` (`is_locked=1`).
    7. `physician.return_for_correction` (`services/workflow.py:return_station_for_correction`): unlocks target `station_results` (`is_locked=0`, `overall_status='Needs Correction'`), sets `clearance_logs.status='Hold'`, reverts encounter to `'In Progress'`, sets `physician_reviews` (`fit_status='Pending Clearance'`, `review_decision='Returned for Correction'`).
    8. `records.release_encounter`: requires non-empty `physician_reviews.fit_status`; sets `'Released'` and `completed_at=CURRENT_TIMESTAMP`.
- **Other Enums**:
  - `peme_encounters.payer_type`: `'Patient'` (default), `'Company'`.
  - `clearance_logs.status`: `'Pending'`, `'Passed'`, `'Failed'` *(in CHECK only, never written)*, `'Hold'`.
  - `station_results.overall_status`: `'Within Range'`, `'For Medical Review'`, `'Needs Correction'` (`station.py` record filters also accept `'Normal'`, `'Passed'`).
  - `physician_reviews.fit_status`: `'Fit for Employment'`, `'Unfit'`, `'Pending Clearance'`.
  - `physician_reviews.review_decision`: `'Approved'`, `'Returned for Correction'`.
  - `release_records.dispatch_channel`: `'Personal Release'`, `'Email to Company'`.
  - Portal roadmap step statuses (`services/workflow.py:get_patient_portal_roadmap`): `'completed'`, `'ready'`, `'on_hold'`, `'locked'`, `'sample_submitted'`.

### 5.4 Field-Level Encryption Check & Audit Logging
- **Field-Level / At-Rest Encryption**: `[MISSING / NOT FOUND]`. No encryption libraries (`cryptography`, `Fernet`, `pycryptodome`, `AES`, `SQLCipher`) exist in `requirements.txt` or code. HIV, Hepatitis, VDRL, Drug Screen, and Pregnancy results are stored as plaintext JSON in `station_results.result_data`, and patient PII is stored in plaintext in `patients`.
- **Audit Logging (`services/audit.py` -> `audit_logs`)**:
  - `get_client_ip()` reads the first IP of `X-Forwarded-For` if present, else `request.remote_addr or '127.0.0.1'`.
  - `log_action(action_type, target_module, details)` records `user_id` (`session.get('user_id')`), `action_type`, `target_module`, `details`, `ip_address`, and commits via `get_db()` inside `try/except Exception: pass`.
  - **21 logged call sites**: `LOGIN`, `LOGOUT`, `CHANGE_PASSWORD` (`auth.py`); `CREATE_USER`, `RESET_PASSWORD`, `UPDATE_USER_STATUS`, `DEACTIVATE_USER`, `DELETE_USER`, `CREATE_AGENCY`, `DEACTIVATE_AGENCY`, `DELETE_AGENCY`, `CREATE_PACKAGE`, `DEACTIVATE_PACKAGE`, `DELETE_PACKAGE`, `ADD_REF_RANGE`, `DELETE_REF_RANGE` (`admin.py`); `SELF_REGISTER`, `UPDATE_PORTAL_PROFILE` (`portal.py`); `VERIFY_INTAKE`, `BILLING_PAYMENT` (`billing.py`); `RECEIVE_LAB_SPECIMEN`, `CREATE_LAB_RESULT`, `UPDATE_LAB_RESULT`, `SAVE_<STATION>_RESULT` (`station.py`); `PHYSICIAN_VALIDATION`, `PHYSICIAN_RETURN_CORRECTION` (`physician.py`); `DISPATCH_EMAIL_RESULT`, `RELEASE_CERTIFICATE` (`records.py`).

### 5.5 Deterministic Laboratory & Clinical Threshold Checking Logic

#### A. Server-Side Evaluation (`services/lab.py:4-52`, called by `routes/station.py:196`)
1. Queries `SELECT parameter_name, min_value, max_value, unit, gender FROM reference_ranges WHERE station_code = 'LAB' AND gender IN (?, 'All')` using `encounter['gender']`. **Age-based threshold rules**: `[MISSING / NOT FOUND]`.
2. Builds `ref_map = {row['parameter_name'].lower().strip(): row for row in ref_rows}`.
3. Iterates `result_data.items()`, skipping `csrf_token` and blank strings. Initializes each parameter as `'Within Range'`.
4. If `param.lower().strip()` is in `ref_map`, parses `val_num = float(val_clean)` with `math.isfinite(val_num)`:
   - `min_val is not None and val_num < min_val` -> `'For Medical Review'`, appends `"{param} ({val_num} < {min_val} {unit})"`.
   - `elif max_val is not None and val_num > max_val` -> `'For Medical Review'`, appends `"{param} ({val_num} > {max_val} {unit})"`.
   - Exact boundary equality (`val_num == min_val` or `val_num == max_val`) is considered `'Within Range'`.
   - Non-numeric values raise `ValueError` and are silently ignored (`pass`), remaining `'Within Range'`.
5. Returns `overall_status = 'For Medical Review' if len(flagged_parameters) > 0 else 'Within Range'`. `routes/station.py:223-225` maps `'Within Range'` to `clearance_logs.status = 'Passed'` (`"All parameters normal"`) and `'For Medical Review'` to `clearance_logs.status = 'Hold'` (`"Flagged: <list>"`).
6. **CRITICAL SERVER-SIDE EVALUATION GAPS**:
   - Qualitative tests (`urine_sugar`, `urine_albumin`, `stool_result`, `serology_vdrl`, `serology_hbsag`, `serology_hiv`, `hep_ahbs_result`, `hep_hbeag_result`, `hep_ahbc_result`, `alcohol_remarks`, `pregnancy_result`, `drug_thc`, `drug_met`) and numeric fields missing from `reference_ranges` (`urine_ph`, `urine_spgravity`, `protime_patient`, `protime_activity`, `protime_inr`, `protime_aptt`, `alcohol_bac` with `"% BAC"` suffix) are **NEVER flagged on the server** by `evaluate_lab_results()`. Submitting `'REACTIVE'` HIV or `'POSITIVE'` Drug Test results in `overall_status = 'Within Range'` and `clearance_logs.status = 'Passed'` unless a DB-backed numeric parameter is also out of range.
   - Non-Lab stations (`XRAY`, `OPTICAL`, `VITALS`, `ECG`, `AUDIO`, `DENTAL`, `PHYSICIAN`, `PSYCH`) perform zero server-side numeric evaluation; `handle_station_submission` (`routes/station.py:595`) saves `form_data.get('overall_status', 'Within Range')` directly.

#### B. Seeded Database `reference_ranges` (All 31 Rows in `database/seeders.py:125-157`, `station_code = 'LAB'`)

| Category | Parameter Name | Gender | Min Value | Max Value | Unit | Collected in `lab_entry.html`? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Hematology / CBC | `Hemoglobin` | `Male` | `140.0` | `180.0` | `g/dL` | Yes |
| Hematology / CBC | `Hemoglobin` | `Female` | `120.0` | `160.0` | `g/dL` | Yes |
| Hematology / CBC | `Hematocrit` | `Male` | `40.0` | `54.0` | `%` | Yes |
| Hematology / CBC | `Hematocrit` | `Female` | `36.0` | `47.0` | `%` | Yes |
| Hematology / CBC | `Erythrocyte count` | `Male` | `4.5` | `6.0` | `10^12/L` | Yes |
| Hematology / CBC | `Erythrocyte count` | `Female` | `4.0` | `5.5` | `10^12/L` | Yes |
| Hematology / CBC | `Leucocyte count` | `All` | `4.5` | `11.0` | `10^9/L` | Yes |
| Hematology / CBC | `Platelet count` | `All` | `150.0` | `400.0` | `10^9/L` | Yes |
| Hematology / CBC | `Erythrocyte sed. Rate` | `Male` | `0.0` | `15.0` | `mm/hr` | No |
| Hematology / CBC | `Erythrocyte sed. Rate` | `Female` | `0.0` | `20.0` | `mm/hr` | No |
| Hematology / CBC | `Bleeding Time` | `All` | `1.0` | `7.0` | `mins` | No |
| Hematology / CBC | `Clotting Time` | `All` | `3.0` | `6.0` | `mins` | No |
| Differential Count | `Neutrophils` | `All` | `0.51` | `0.67` | `ratio` | Yes |
| Differential Count | `Lymphocytes` | `All` | `0.21` | `0.35` | `ratio` | Yes |
| Differential Count | `Eosinophils` | `All` | `0.0` | `0.07` | `ratio` | Yes |
| Differential Count | `Monocytes` | `All` | `0.02` | `0.06` | `ratio` | No |
| Differential Count | `Basophils` | `All` | `0.0` | `0.04` | `ratio` | No |
| Differential Count | `Stabs` | `All` | `0.0` | `0.05` | `ratio` | No |
| Blood Chemistry | `BUN` | `All` | `1.66` | `8.3` | `mmol/L` | Yes |
| Blood Chemistry | `CREATININE` | `All` | `62.0` | `124.0` | `umol/L` | Yes |
| Blood Chemistry | `SGOT (AST)` | `Male` | `0.0` | `42.0` | `U/L` | Yes |
| Blood Chemistry | `SGOT (AST)` | `Female` | `0.0` | `32.0` | `U/L` | Yes |
| Blood Chemistry | `SGPT (ALT)` | `Male` | `0.0` | `42.0` | `U/L` | Yes |
| Blood Chemistry | `SGPT (ALT)` | `Female` | `0.0` | `32.0` | `U/L` | Yes |
| Blood Chemistry | `FBS` | `All` | `4.2` | `6.4` | `mmol/L` | Yes |
| Blood Chemistry | `Uric Acid` | `All` | `143.0` | `417.0` | `umol/L` | Yes |
| Blood Chemistry | `Cholesterol` | `All` | `3.62` | `5.2` | `mmol/L` | Yes |
| Blood Chemistry | `Triglyceride` | `All` | `0.4` | `1.86` | `mmol/L` | Yes |
| Blood Chemistry | `HDL` | `All` | `1.56` | `10.0` | `mmol/L` | No |
| Blood Chemistry | `LDL` | `All` | `0.0` | `2.87` | `mmol/L` | No |
| Blood Chemistry | `VLDL` | `All` | `0.0` | `0.77` | `mmol/L` | No |

#### C. Client-Side & Physician Review Threshold Layers (Advisory Only)
- **Form 007 Client-Side (`templates/station/lab_entry.html` + `static/js/lab-threshold.js`)**:
  - Uses DB `ref_bounds` with hardcoded template fallbacks for Hematology, Differential, Blood Chemistry, plus fallback-only numeric bounds: `urine_ph` (`4.5–8.0 pH`), `urine_spgravity` (`1.005–1.030 SG`), `protime_patient` (`10.0–14.0 secs`), `protime_activity` (`70–100 %`), `protime_inr` (`0.8–1.2 INR`), `protime_aptt` (`25.0–38.0 secs`), `alcohol_bac` (`0–0.02 % BAC`, `data-allow-unit-suffix="true"`).
  - Qualitative `data-normal-values`: `urine_sugar`/`urine_albumin` (`NEGATIVE,NEG,NONE`), `serology_vdrl`/`serology_hbsag`/`serology_hiv` (`NON-REACTIVE,NONREACTIVE,NEGATIVE`), `hep_ahbs_result`/`hep_hbeag_result`/`hep_ahbc_result` (`NON-REACTIVE` — flags `REACTIVE` Anti-HBs immunity as abnormal), `alcohol_remarks` (`NEGATIVE FOR ETHYL ALCOHOL`), `pregnancy_result` (`NEGATIVE`), `drug_thc`/`drug_met` (`NEGATIVE`).
  - Masked `.sensitive-field-wrap.is-masked` fields display `MASKED` (`abnormal: false`) until revealed; hidden `#drugTestSection` fields evaluate as `HIDDEN` (`abnormal: false`).
- **Physician Review (`templates/physician/review.html:480-535, 690-696, 846, 947, 954, 1223-1224`)**:
  - Hardcoded Jinja `lab_specs` (16 numeric params; ignores custom DB edits in `admin/reference-ranges`) and `qual_checks` (9 qualitative params; omits `hep_ahbs_result`, `urine_sugar`, `urine_albumin`), plus inline `stool_result` (`positive` or `seen` without `no `) check.
  - Vitals flags: `bp_systolic >= 140 or bp_diastolic >= 90`; `bmi > 0 and (bmi < 18.5 or bmi >= 30.0)`; `pulse_rate > 0 and (pulse_rate < 50 or pulse_rate > 100)`.
  - Optical flag: `ishihara_result` containing `'deficien'`, `'abnormal'`, or `'fail'`.
  - Audiometry flag: `db|int(0) > 25`.
- **Other Station Entry Forms (Visual Pills Only)**:
  - `vitals_entry.html:242-270`: BMI `<18.5` Underweight, `<=24.9` Normal, `<=29.9` Overweight, `>=30.0` Obese.
  - `ecg_entry.html:204-228`: ventricular rate `<60` `[LOW]`, `>100` `[HIGH]`, `60–100` `[NORMAL]`.
  - `audio_entry.html:320-342`: `.audio-db-input` `val > 25 || val < -10` (`250–8000 Hz`).

---

## 6. Backend Blueprints, Routes & RBAC Matrix

### 6.1 App-Level Hooks, Context Processors, Core Routes & Error Handlers (`app.py`)

| Blueprint | Route URL / Hook | Methods | Handler Function | Allowed Roles | Template / JSON Response | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `(app hook)` | `before_request` | `ALL` | `check_password_change_requirement` | Authenticated session (`user_id` in session) | Redirect to `auth.change_password` or JSON `403` for AJAX/`/stream/` when `must_change_password` is truthy (exempts `static`, `/auth/change-password`, `/auth/logout`) | Enforces forced password change on flagged accounts. |
| `(app hook)` | `after_request` | `—` | `[MISSING / NOT FOUND]` | `—` | `—` | No `after_request` hook defined. |
| `(app hook)` | `context_processor` | `—` | `inject_user` | All templates | Injects `current_user` dict (or `None`) and `get_role_landing_url` helper | Exposes session user info and role landing helper to Jinja2. |
| `(app hook)` | `teardown_appcontext` | `—` | `database.db.close_db` | All contexts | Closes `g.db` / `g._raw_db_conn` | Releases DB connection on request teardown. |
| `(app)` | `/` | `GET` | `dashboard` | `@login_required` (any authenticated role) | `dashboard.html` | Main clinic KPI overview and grouped queues (`stats`, `kpi_data`, `active_view`). |
| `(app)` | `/health` | `GET` | `health_check` | Public (no auth) | JSON `{"status": "healthy" or "unhealthy", "service": "ihsc-clinic-system"}` (`200`/`500`) | Liveness/readiness DB connectivity probe (`SELECT 1`). |
| `(error)` | `CSRFError` (400) | `ALL` | `handle_csrf_error` | Public / All | `errors/csrf_error.html` (`400`) or JSON `{"error": "CSRF validation failed", "message": <reason>, "status": 400}` | Handles invalid/expired Flask-WTF CSRF tokens. |
| `(error)` | `403` | `ALL` | `forbidden` | Public / All | `errors/403.html` (`403`) or JSON `{"error": "Forbidden", "status": 403}` | Renders 403 access denied page or JSON. |
| `(error)` | `404` | `ALL` | `page_not_found` | Public / All | `errors/404.html` (`404`) or JSON `{"error": "Not found", "status": 404}` | Renders 404 not found page or JSON. |
| `(error)` | `500` | `ALL` | `internal_server_error` | Public / All | `errors/500.html` (`500`) or JSON `{"error": "Internal server error", "status": 500}` | Logs exception and renders 500 error page or JSON. |

### 6.2 Blueprint Routes (`routes/*.py` — All 9 Blueprints)

| Blueprint | Route URL | Methods | Handler Function | Allowed Roles | Template / JSON Response | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `auth` (`/auth`) | `/auth/login` | `GET`, `POST` | `login` | Public (redirects authenticated users to `get_role_landing_url`) | `auth/login.html` (`200`/`400`/`401`/`403`) or redirect to safe `next` / role landing URL | Staff authentication, `session.clear()`, audit `LOGIN`. |
| `auth` | `/auth/logout` | `GET`, `POST` | `logout` | Public / Any session | Redirect to `auth.login` | Logs `LOGOUT` (if logged in) and clears session. |
| `auth` | `/auth/change-password` | `GET`, `POST` | `change_password` | Authenticated (`user_id` in session; redirects to `auth.login` if not) | `auth/change_password.html` (`200`/`400`) or redirect to role landing URL | Validates old password, enforces >=8 chars and non-default password, clears `must_change_password`. |
| `admin` (`/admin`) | `/admin/` | `GET` | `index` | `Administrator` | `admin/index.html` | Admin console (Users, Agencies, Medical Packages tabs). |
| `admin` | `/admin/users` | `GET`, `POST` | `manage_users` | `Administrator` | Redirect to `admin.index(tab='users')` | Creates new staff user (`must_change_password = 1`, `>=8` char password). |
| `admin` | `/admin/users/<int:user_id>/reset-password` | `POST` | `reset_user_password` | `Administrator` | Redirect to `admin.index(tab='users')` | Resets staff password and sets `must_change_password = 1`. |
| `admin` | `/admin/users/<int:user_id>/toggle` | `POST` | `toggle_user_status` | `Administrator` | Redirect to `admin.index(tab='users')` | Toggles `users.is_active` (blocks self-deactivation). |
| `admin` | `/admin/users/<int:user_id>/delete` | `POST` | `delete_user` | `Administrator` | Redirect to `admin.index(tab='users')` | Hard-deletes user if no historical records, else soft-deactivates (`is_active = 0`). |
| `admin` | `/admin/agencies` | `GET`, `POST` | `manage_agencies` | `Administrator` | Redirect to `admin.index(tab='agencies')` | Registers new recruitment agency. |
| `admin` | `/admin/agencies/<int:agency_id>/delete` | `POST` | `delete_agency` | `Administrator` | Redirect to `admin.index(tab='agencies')` | Hard-deletes agency if no patients linked, else sets `is_active = 0`. |
| `admin` | `/admin/packages` | `GET`, `POST` | `manage_packages` | `Administrator` | Redirect to `admin.index(tab='packages')` | Creates new medical package with validated non-negative price. |
| `admin` | `/admin/packages/<int:package_id>/delete` | `POST` | `delete_package` | `Administrator` | Redirect to `admin.index(tab='packages')` | Hard-deletes package if unused, else sets `is_active = 0`. |
| `admin` | `/admin/reference-ranges` | `GET`, `POST` | `reference_ranges` | `Lab Tech`, `Physician`, `Vital Signs Staff`, `Nurse`, `Optical Staff`, `Optometrist`, `Audiometry Staff`, `Administrator` | `admin/reference_ranges.html` or redirect to `admin.reference_ranges` | Views/adds `reference_ranges`, filtered/locked to caller's `ROLE_STATION_MAP` station (unfiltered for `Administrator`). |
| `admin` | `/admin/reference-ranges/<int:range_id>/delete` | `POST` | `delete_reference_range` | `Administrator`, `Lab Tech`, `Physician`, `Vital Signs Staff`, `Nurse`, `Optical Staff`, `Optometrist`, `Audiometry Staff` | Redirect to `admin.reference_ranges` | Deletes a reference range (non-admins restricted to their mapped station). |
| `admin` | `/admin/audit-logs` | `GET` | `audit_logs` | `Administrator` | `admin/audit_logs.html` | Displays latest 200 rows from `audit_logs`. |
| `portal` (`/portal`) | `/portal/` | `GET` | `index` | Public | Redirect to `portal.track_patient` (if `portal_verified_patient` in session) else `portal.register` | Public portal entry redirector. |
| `portal` | `/portal/register` | `GET`, `POST` | `register` | Public | `portal/register.html` (`200`/`400`) or redirect to `portal.track_patient` | Self-registration of 20 patient fields and package, duplicate active guard, atomic patient/encounter creation. |
| `portal` | `/portal/track` | `GET`, `POST` | `track_patient` | Public (unlocked by `portal_verified_patient` session or DOB/Name/Passport verification) | `portal/track.html` | Dual-mode (`id` or `name`) identity verification gate, QR pass, live roadmap, and pre-intake edit form. |
| `portal` | `/portal/track/<patient_number>` | `GET`, `POST` | `track_patient` | Public (unlocked by `portal_verified_patient` session or DOB/Name/Passport verification) | `portal/track.html` | Patient-number prefilled tracking route for QR links and direct lookups. |
| `portal` | `/portal/update-profile` | `POST` | `update_profile` | Patient session (`portal_verified_patient` + `workflow_status == 'Not Started'`) | Redirect to `portal.track_patient` | Updates 20 patient fields and package before clinic intake begins. |
| `portal` | `/portal/api/status/<patient_number>` | `GET` | `api_patient_status` | Patient session (`portal_verified_patient == patient_number`) | JSON roadmap & status (`200`/`403`/`404`) | Live polling endpoint for patient tracker roadmap. |
| `portal` | `/portal/logout` | `POST` | `logout_portal` | Public / Patient session | Redirect to `portal.track_patient` | Pops `portal_verified_patient` from session. |
| `billing` (`/billing`) | `/billing/dashboard` | `GET` | `dashboard` | `Cashier`, `Administrator`, `General Manager` | `billing/dashboard.html` | Cashier billing queue, status filters (`all`/`pending`/`paid`/`company`), revenue KPIs. |
| `billing` | `/billing/invoice/<int:encounter_id>` | `GET`, `POST` | `process_payment` | `Cashier`, `Administrator`, `General Manager` | `billing/invoice.html` or redirect to `billing.receipt` / `billing.dashboard` | Collects payment or marks `Billed to Company`, generates atomic `INV-` & `OR-` numbers, unlocks stations. |
| `billing` | `/billing/receipt/<int:encounter_id>` | `GET` | `receipt` | `Cashier`, `Administrator`, `General Manager`, `Medical Records` | `billing/receipt.html` or redirect to `billing.dashboard` | Displays official payment receipt. |
| `billing` | `/billing/intake` | `GET` | `intake` | `Cashier`, `Administrator`, `General Manager` | `billing/intake.html` | Lists unverified encounters (`Not Started`, `Registered`, `Pending Intake`). |
| `billing` | `/billing/verify/<int:encounter_id>` | `POST` | `verify_patient` | `Cashier`, `Administrator`, `General Manager` | Redirect to `billing.verified` / `billing.intake` | Verifies intake, sets `workflow_status = 'In Progress'` (`is_locked` based on payment), logs `RECEPTION` `Passed`. |
| `billing` | `/billing/verified` | `GET` | `verified` | `Cashier`, `Administrator`, `General Manager` | `billing/verified.html` | Lists verified encounters with slip/form print links. |
| `billing` | `/billing/print/clearance/<int:encounter_id>` | `GET` | `print_clearance` | `Cashier`, `Administrator`, `General Manager`, `Medical Records` | `print/route_clearance.html` or redirect to `billing.verified` | Renders printable routing clearance slip with QR code. |
| `billing` | `/billing/print/lab_request/<int:encounter_id>` | `GET` | `print_lab_request` | `Cashier`, `Administrator`, `General Manager`, `Lab Tech`, `Medical Records` | `print/lab_request_slip.html` or redirect to `billing.verified` | Renders printable laboratory request slip. |
| `billing` | `/billing/print/psych_entry/<int:encounter_id>` | `GET` | `print_psych_entry` | `Cashier`, `Administrator`, `General Manager`, `Psychology Staff`, `Medical Records` | `print/psych_initial_entry.html` or redirect to `billing.verified` | Renders printable initial psychology entry copy. |
| `station` (`/station`) | `/station/lab` | `GET` | `lab_queue` | `Lab Tech`, `Administrator`, `Physician`, `General Manager` | `station/lab_queue.html` | Laboratory workstation queue with payment lock and specimen state. |
| `station` | `/station/lab/receive_specimen/<int:encounter_id>` | `POST` | `receive_specimen` | `Lab Tech`, `Administrator`, `Physician`, `General Manager` | Redirect to `station.lab_queue` | Logs `LAB` `Pending` clearance and transitions encounter to `Sample Submitted`. |
| `station` | `/station/lab/entry/<int:encounter_id>` | `GET`, `POST` | `lab_entry` | `Lab Tech`, `Administrator`, `Physician`, `General Manager` | `station/lab_entry.html` or redirect to `station.lab_queue` | Form 007 entry, runs `evaluate_lab_results`, upserts `station_results`/`clearance_logs`, sets `Pending Result`. |
| `station` | `/station/print/form/<form_code>/<int:encounter_id>` | `GET` | `print_official_form` | `@login_required` + `FORM_INFO_MAP` per-form roles (`form007`–`form018`: `Lab Tech`, `Administrator`, `Physician`, `General Manager`, `Medical Records`; `form020`: `X-ray Staff`, `Administrator`, `Physician`, `General Manager`, `Medical Records`; `form022`: `Audiometry Staff`, `Administrator`, `Physician`, `General Manager`, `Medical Records`) | Corresponding `print/*.html` template (`lab_form007`, `hiv_form008`, `fecalysis_form009`, `serology_form010`, `urinalysis_form011`, `hematology_form012`, `microbiology_form013`, `blood_chem_form014`, `alcohol_form015`, `hepatitis_form016`, `pregnancy_form018`, `xray_form020`, `audiometry_form022`) or redirect to `dashboard` | Dispatches 13 official printable IHSC clinical forms (26 `form_code` aliases). |
| `station` | `/station/print/<form_code>/<int:encounter_id>` | `GET` | `print_official_form` | Same `@login_required` + `FORM_INFO_MAP` per-form roles as above | Same corresponding `print/*.html` template as above | Alias URL pattern for `print_official_form`. |
| `station` | `/station/print/lab_form/<int:encounter_id>` | `GET` | `print_lab_form` | `@login_required` + delegates to `print_official_form('form007', encounter_id)` | `print/lab_form007.html` | Shortcut alias for IHSC Form 007. |
| `station` | `/station/print/form007/<int:encounter_id>` | `GET` | `print_lab_form` | `@login_required` + delegates to `print_official_form('form007', encounter_id)` | `print/lab_form007.html` | Shortcut alias for IHSC Form 007. |
| `station` | `/station/print/clearance/<int:encounter_id>` | `GET` | `print_clearance` | `Cashier`, `Administrator`, `General Manager`, `Medical Records`, `Physician` | `print/route_clearance.html` or redirect to `station.lab_queue` | Renders printable routing clearance slip with QR code. |
| `station` | `/station/print/lab_request/<int:encounter_id>` | `GET` | `print_lab_request` | `Cashier`, `Administrator`, `General Manager`, `Lab Tech`, `Medical Records` | `print/lab_request_slip.html` or redirect to `station.lab_queue` | Renders printable laboratory request slip. |
| `station` | `/station/print/psych_entry/<int:encounter_id>` | `GET` | `print_psych_entry` | `Cashier`, `Administrator`, `General Manager`, `Psychology Staff`, `Medical Records` | `print/psych_initial_entry.html` or redirect to `station.station_queue('PSYCH')` | Renders printable psychology initial entry slip. |
| `station` | `/station/queue/<station_code>` | `GET` | `station_queue` | `@login_required` + `STATION_ROLE_PERMISSIONS[actual_code]` (station staff role, `Administrator`, `Physician`, `General Manager`, `Medical Records`; redirects `LAB`->`station.lab_queue`, `RECEPTION`->`records.queue`) | `station/generic_queue.html` | Generic workstation queue with batch payment/sequence lock evaluation. |
| `station` | `/station/records/<station_code>` | `GET` | `station_records` | `@login_required` + `STATION_ROLE_PERMISSIONS[actual_code]` (redirects `LAB`->`station.lab_records`) | `station/station_records.html` | Filterable historical station examination ledger. |
| `station` | `/station/lab/records` | `GET` | `lab_records` | `Lab Tech`, `Administrator`, `Physician`, `General Manager` | `station/station_records.html` | Filterable historical laboratory examination ledger. |
| `station` | `/station/enter/<station_code>/<int:encounter_id>` | `GET` | `enter_exam` | `@login_required` (redirects to target station entry route which enforces role) | Redirect to station-specific entry endpoint or `dashboard` | Universal dispatcher mapping `station_code` (`LAB`, `XRAY`, `OPTICAL`, `VITALS`, `ECG`, `AUDIO`, `DENTAL`, `PE`/`PHYSICIAN`, `PSYCH`) to entry handler. |
| `station` | `/station/xray/<int:encounter_id>` | `GET`, `POST` | `xray_entry` | `X-ray Staff`, `Administrator`, `Physician`, `General Manager` | `station/xray_entry.html` or redirect to `station.station_queue` | Records X-Ray results (unlock requires paid + Lab sample + Pregnancy Test if Female). |
| `station` | `/station/optical/<int:encounter_id>` | `GET`, `POST` | `optical_entry` | `Optical Staff`, `Administrator`, `Physician`, `General Manager` | `station/optical_entry.html` or redirect to `station.station_queue` | Records Optical results via `handle_station_submission`. |
| `station` | `/station/vitals/<int:encounter_id>` | `GET`, `POST` | `vitals_entry` | `Vital Signs Staff`, `Administrator`, `Physician`, `General Manager` | `station/vitals_entry.html` or redirect to `station.station_queue` | Records Vital Signs results via `handle_station_submission`. |
| `station` | `/station/ecg/<int:encounter_id>` | `GET`, `POST` | `ecg_entry` | `ECG Staff`, `Administrator`, `Physician`, `General Manager` | `station/ecg_entry.html` or redirect to `station.station_queue` | Records ECG results via `handle_station_submission`. |
| `station` | `/station/audio/<int:encounter_id>` | `GET`, `POST` | `audio_entry` | `Audiometry Staff`, `Administrator`, `Physician`, `General Manager` | `station/audio_entry.html` or redirect to `station.station_queue` | Records Audiometry results via `handle_station_submission`. |
| `station` | `/station/dental/<int:encounter_id>` | `GET`, `POST` | `dental_entry` | `Dental Staff`, `Administrator`, `Physician`, `General Manager` | `station/dental_entry.html` or redirect to `station.station_queue` | Records Dental results via `handle_station_submission`. |
| `station` | `/station/physical/<int:encounter_id>` | `GET`, `POST` | `physical_entry` | `Physician`, `Administrator`, `General Manager` | `station/physical_entry.html` or redirect to `station.station_queue` | Records Physical Exam results; transitions encounter to `Awaiting Result Review`. |
| `station` | `/station/psych/<int:encounter_id>` | `GET`, `POST` | `psych_entry` | `@roles_required`: `Psychology Staff`, `Administrator`, `Physician`, `General Manager` *(unused `allowed_roles` arg omits `Physician`)* | `station/psych_entry.html` or redirect to `station.station_queue` | Records Psych results; transitions encounter to `Awaiting Result Review`. |
| `physician` (`/physician`) | `/physician/queue` | `GET` | `queue` | `Physician`, `Administrator` | `physician/queue.html` | Lists encounters awaiting/under medical review or cleared/released. |
| `physician` | `/physician/review/<int:encounter_id>` | `GET`, `POST` | `review_patient` | `Physician`, `Administrator` | `physician/review.html` or redirect to `physician.queue` | Reviews all station results; validates `Fit for Employment` -> `Ready for Release` or `Unfit`/`Pending Clearance` -> `Medical Hold`, locks `station_results`. |
| `physician` | `/physician/return/<int:encounter_id>` | `POST` | `return_for_correction` | `Physician`, `Administrator` | Redirect to `physician.queue` or `physician.review_patient` | Unlocks target station result (`Needs Correction`), sets clearance `Hold`, reverts encounter to `In Progress`. |
| `records` (`/records`) | `/records/queue` | `GET` | `queue` | `Medical Records`, `Administrator`, `General Manager` | `records/queue.html` | Medical Records release and dispatch ledger. |
| `records` | `/records/dashboard` | `GET` | `queue` | `Medical Records`, `Administrator`, `General Manager` | `records/queue.html` | Alias route for Medical Records release and dispatch ledger. |
| `records` | `/records/print_certificate/<int:encounter_id>` | `GET` | `print_certificate` | `Medical Records`, `Administrator`, `General Manager` | `print/final_certificate.html` or redirect to `records.queue` | Renders official final medical examination certificate. |
| `records` | `/records/release/<int:encounter_id>` | `POST` | `release_encounter` | `Medical Records`, `Administrator`, `General Manager` | Redirect to `records.queue` | Releases certificate (`Personal Release` or `Email to Company`) if `fit_status` exists, sets `Released`. |
| `reports` (`/reports`) | `/reports/` | `GET` | `dashboard` | `General Manager`, `Administrator` | `reports/dashboard.html` | Executive KPIs, fit rates, agency volume, package breakdown (`today`/`this_week`/`this_month`/`all`). |
| `reports` | `/reports/print/executive` | `GET` | `print_executive_report` | `General Manager`, `Administrator` | `print/executive_report.html` | Printable executive analytics report. |
| `stream` (`/stream`) | `/stream/queue/<station_code>/poll` | `GET` | `station_queue_poll` | Authenticated + `STATION_ROLE_PERMISSIONS` (`is_user_authorized_for_station`) | JSON `{"station_code", "total", "encounters"}` (`200`/`401`/`403`) | Polling fallback returning live station queue data. |
| `stream` | `/stream/queue/<station_code>` | `GET` | `station_queue_stream` | Authenticated + `STATION_ROLE_PERMISSIONS` (`is_user_authorized_for_station`) | `text/event-stream` SSE (`queue_update`, `reconnect`, `error`, heartbeats) (`200`/`401`/`403`) | Real-time SSE live queue feed (2s marker poll, 10s heartbeat, 300s cycle). |

---

## 7. Frontend Templates & Jinja2 Contract Map

### 7.1 `templates/base.html` Deep-Dive
- **Jinja2 `{% block %}` Definitions (6 blocks)**:
  1. `title` (line 17; default `International Health Screening Corporation`)
  2. `extra_css` (line 37; inside `<head>`)
  3. `breadcrumbs` (line 673; inside `{% if current_user %}`)
  4. `content` (line 743; inside `{% if current_user %}`)
  5. `unauth_content` (line 755; inside `{% else %}`)
  6. `extra_js` (line 807; after `main.js` and inline clock script)
- **Meta Tags (lines 9–15)**: `<meta charset="UTF-8">`, `<meta name="viewport" content="width=device-width, initial-scale=1.0">`, `<meta name="theme-color" content="#1e3a8a">`, `<meta name="csrf-token" content="{{ csrf_token() }}">`.
- **Loaded Assets**:
  - Icons/Logos: `images/favicon.ico`, `favicon-32x32.png`, `favicon-192x192.png`, `ihsc_favicon_circle.png`, `apple-touch-icon.png`, `ihsc_logo_white.png`.
  - Stylesheets: `static/css/main.css?v=2.9` (line 33), `static/css/clinic-theme.css?v=1.0` (line 35) — both embed local `@font-face` rules loading `../fonts/inter-latin-{400,500,600,700}.woff2`.
  - JavaScript: `static/js/main.js?v=3.0` (line 763), plus 4 inline `<script>` blocks (forced `data-theme="light"`, toast `dismissToast` auto-dismiss, `ihsc_sidebar_rail` restore, `updateClock()` + `window.lucide.createIcons()`).
- **Flash Message Handling (lines 58–218)**: Reads `get_flashed_messages(with_categories=true)` inside `#globalFlashContainer[aria-live="polite"]` as `.saas-toast.<category>[role="alert"][data-category]`, mapping `success` -> `circle-check`, `danger`/`error` -> `circle-alert`, `warning` -> `triangle-alert`, default -> `info`, auto-dismissing after 3,500ms (max 6,500ms) with hover pause.
- **CSRF Usage**: `<meta name="csrf-token" content="{{ csrf_token() }}">` (line 15, consumed by `main.js` fetch interceptor) + hidden `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` (line 635) inside sidebar logout form.
- **Role-Locked Sidebar Navigation Matrix (`templates/base.html:246–635`)**:
  - Brand Home Link: `get_role_landing_url(current_user.role_name) if current_user else url_for('dashboard')`

| Exact Role Condition (`current_user.role_name`) | Nav Item Label | `url_for()` Target |
| :--- | :--- | :--- |
| `== 'Administrator'` | Dashboard | `url_for('dashboard')` |
| `in ['Cashier', 'Administrator', 'General Manager']` | Billing & Cashier | `url_for('billing.dashboard')` |
| `in ['Cashier', 'Administrator', 'General Manager']` | Patient Intake | `url_for('billing.intake')` |
| `in ['Cashier', 'Administrator', 'General Manager']` | Verified Patients | `url_for('billing.verified')` |
| `in ['Lab Tech', 'Physician']` | Laboratory Queue | `url_for('station.lab_queue')` |
| `in ['Lab Tech', 'Physician']` | Laboratory Records | `url_for('station.lab_records')` |
| `== 'X-ray Staff'` | X-Ray Queue | `url_for('station.station_queue', station_code='XRAY')` |
| `== 'X-ray Staff'` | X-Ray Records | `url_for('station.station_records', station_code='XRAY')` |
| `in ['Optical Staff', 'Optometrist']` | Optical Queue | `url_for('station.station_queue', station_code='OPTICAL')` |
| `in ['Optical Staff', 'Optometrist']` | Optical Records | `url_for('station.station_records', station_code='OPTICAL')` |
| `in ['Vital Signs Staff', 'Nurse']` | Vital Signs Queue | `url_for('station.station_queue', station_code='VITALS')` |
| `in ['Vital Signs Staff', 'Nurse']` | Vital Signs Records | `url_for('station.station_records', station_code='VITALS')` |
| `== 'ECG Staff'` | ECG Queue | `url_for('station.station_queue', station_code='ECG')` |
| `== 'ECG Staff'` | ECG Records | `url_for('station.station_records', station_code='ECG')` |
| `== 'Audiometry Staff'` | Audiometry Queue | `url_for('station.station_queue', station_code='AUDIO')` |
| `== 'Audiometry Staff'` | Audiometry Records | `url_for('station.station_records', station_code='AUDIO')` |
| `in ['Dentist', 'Dental Staff']` | Dental Queue | `url_for('station.station_queue', station_code='DENTAL')` |
| `in ['Dentist', 'Dental Staff']` | Dental Records | `url_for('station.station_records', station_code='DENTAL')` |
| `in ['Physician', 'Physical Exam Staff']` | Physical Exam Queue | `url_for('station.station_queue', station_code='PE')` |
| `in ['Physician', 'Physical Exam Staff']` | Physical Exam Records | `url_for('station.station_records', station_code='PE')` |
| `== 'Physician'` | Doctor Review | `url_for('physician.queue')` |
| `in ['Psychologist', 'Psychology Staff']` | Psychology Queue | `url_for('station.station_queue', station_code='PSYCH')` |
| `in ['Psychologist', 'Psychology Staff']` | Psychology Records | `url_for('station.station_records', station_code='PSYCH')` |
| `in ['Lab Tech', 'Physician', 'Vital Signs Staff', 'Nurse', 'Optical Staff', 'Optometrist', 'Audiometry Staff']` | Reference Ranges | `url_for('admin.reference_ranges')` |
| `in ['Medical Records', 'Administrator', 'General Manager']` | Medical Records | `url_for('records.queue')` |
| `in ['Administrator', 'General Manager']` | Executive Reports | `url_for('reports.dashboard')` |
| `== 'Administrator'` | Admin Control | `url_for('admin.index')` |
| `== 'Administrator'` | System Logs | `url_for('admin.audit_logs')` |
| Any authenticated `current_user` (sidebar footer) | Sign Out (`POST`) | `url_for('auth.logout')` |

### 7.2 Complete Template & Jinja2 Contract Table (All 52 `.html` Files)

> Templates with `Extends: base.html` inherit `static/js/main.js?v=3.0`, `static/css/main.css?v=2.9`, and `static/css/clinic-theme.css?v=1.0`. All **18** templates under `templates/print/` are standalone, load `static/css/print.css`, and are flagged **`[PRINT-PROTECTED]`**.

| Template Path | Extends | Expected Jinja2 Context Variables | Form Action / API Endpoints | Linked JS Files |
| :--- | :--- | :--- | :--- | :--- |
| `templates/base.html` | None (standalone) | Globals: `current_user`, `csrf_token()`, `get_flashed_messages()`, `get_role_landing_url()`, `request` | `POST url_for('auth.logout')`; role-gated sidebar links (see Section 7.1) | `static/js/main.js?v=3.0` + 4 inline `<script>` blocks |
| `templates/dashboard.html` | `base.html` | `active_view`, `kpi_data`, `stats` (+ `current_user`) | None (links/navigation via `base.html`) | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/admin/audit_logs.html` | `base.html` | `logs` | Link: `url_for('admin.index')` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/admin/index.html` | `base.html` | `active_tab`, `agencies`, `packages`, `roles`, `users` (+ `current_user`, `csrf_token()`) | `POST url_for('admin.manage_users')`, `POST url_for('admin.toggle_user_status', user_id=u.id)`, `POST url_for('admin.delete_user', user_id=u.id)`, `POST url_for('admin.manage_agencies')`, `POST url_for('admin.delete_agency', agency_id=a.id)`, `POST url_for('admin.manage_packages')`, `POST url_for('admin.delete_package', package_id=p.id)`, Modal JS `POST url_for('admin.reset_user_password', user_id=u.id)`; Links: `admin.reference_ranges`, `admin.audit_logs` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/admin/reference_ranges.html` | `base.html` | `assigned_station`, `ref_ranges` (+ `current_user`, `csrf_token()`) | `POST url_for('admin.reference_ranges')`, `POST url_for('admin.delete_reference_range', range_id=r.id)`; Link: `admin.index` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/auth/change_password.html` | `base.html` | `user` (+ `csrf_token()`) | `POST url_for('auth.change_password')`, `POST url_for('auth.logout')` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/auth/login.html` | None (standalone) | Globals: `csrf_token()`, `get_flashed_messages()`, `request` | `POST url_for('auth.login', next=request.args.get('next', ''))`; Links: `portal.register`, `portal.track_patient` | `static/js/main.js?v=3.0` + 4 inline `<script>` blocks |
| `templates/billing/dashboard.html` | `base.html` | `encounters`, `search_q`, `stats`, `status_filter` (+ `csrf_token()`) | `GET url_for('billing.dashboard')`; offcanvas JS `fetch` `POST /billing/invoice/<encounter_id>` (`url_for('billing.process_payment', encounter_id=e.encounter_id)`); Links: `billing.intake`, `billing.verified`, `billing.process_payment`, `billing.receipt` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/billing/intake.html` | `base.html` | `encounters`, `search_q` (+ `csrf_token()`) | `GET url_for('billing.intake')`, `POST url_for('billing.verify_patient', encounter_id=e.encounter_id)`; Links: `billing.dashboard`, `billing.verified` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/billing/invoice.html` | `base.html` | `encounter` (+ `csrf_token()`) | `POST url_for('billing.process_payment', encounter_id=encounter.encounter_id)`; Links: `billing.dashboard`, `billing.receipt` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/billing/receipt.html` | `base.html` | `r` | Links: `billing.dashboard`, `billing.process_payment(encounter_id=r.encounter_id)` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/billing/verified.html` | `base.html` | `encounters`, `search_q` | `GET url_for('billing.verified')`; Links: `billing.dashboard`, `billing.intake`, `billing.print_clearance`, `billing.print_lab_request`, `billing.print_psych_entry`, `billing.receipt` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/errors/403.html` | `base.html` | Globals: `current_user`, `request` (macro `render_403_flat`) | Link: `url_for('dashboard')` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/errors/404.html` | `base.html` | Globals: `request` (macro `render_404_flat`) | Link: `url_for('dashboard')` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/errors/500.html` | `base.html` | Globals: `request` (macro `render_500_flat`) | Link: `url_for('dashboard')` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/errors/csrf_error.html` | `base.html` | `reason` (+ `request`; macro `render_csrf_flat`) | Link: `url_for('dashboard')` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/physician/queue.html` | `base.html` | `encounters`, `search_q` | `GET url_for('physician.queue')`; Link: `physician.review_patient(encounter_id=e.encounter_id)` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/physician/review.html` | `base.html` | `encounter`, `existing_review`, `flagged_anomalies`, `missing_stations`, `prereqs_complete`, `station_results` (+ `current_user`, `csrf_token()`) | `POST url_for('physician.review_patient', encounter_id=encounter.encounter_id)` (2 forms), `POST url_for('physician.return_for_correction', encounter_id=encounter.encounter_id)`; Links: `physician.queue`, `station.print_lab_form` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/portal/register.html` | None (standalone) | `agencies`, `form_data`, `package_stations_map`, `packages` (+ `csrf_token()`, `get_flashed_messages()`) | `POST url_for('portal.register')`; Links: `portal.track_patient`, `auth.login` | None external; 2 inline `<script>` blocks (`#packageStationsData` JSON + preview script) |
| `templates/portal/track.html` | None (standalone) | `agencies`, `clearance_history`, `is_editable`, `is_verified`, `lookup_mode`, `needs_verification`, `package_stations_map`, `packages`, `patient`, `qr_code_base64`, `roadmap`, `target_patient_number` (+ `csrf_token()`, `get_flashed_messages()`) | `POST url_for('portal.track_patient')` (2 forms), `POST url_for('portal.logout_portal')`, `POST url_for('portal.update_profile')`; JS `fetch` polling `GET url_for('portal.api_patient_status', patient_number=patient.patient_number)` every 15s; Links: `portal.register`, `auth.login` | `static/js/html2canvas.min.js` (when `is_verified and patient`) + 2 inline `<script>` blocks |
| `templates/print/alcohol_form015.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/audiometry_form022.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/blood_chem_form014.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/executive_report.html` **`[PRINT-PROTECTED]`** | None (standalone) | `agency_summary`, `date_filter`, `metrics` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/fecalysis_form009.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/final_certificate.html` **`[PRINT-PROTECTED]`** | None (standalone) | `encounter` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/hematology_form012.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/hepatitis_form016.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/hiv_form008.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/lab_form007.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `overall_status`, `result` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/lab_request_slip.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `requested_tests`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/microbiology_form013.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/pregnancy_form018.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/psych_initial_entry.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/route_clearance.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `clearances`, `encounter`, `qr_code_base64`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/serology_form010.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/urinalysis_form011.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/print/xray_form020.html` **`[PRINT-PROTECTED]`** | None (standalone) | `age`, `encounter`, `result`, `today_str` | None (`window.print()`) | None (`static/css/print.css` only) |
| `templates/records/queue.html` | `base.html` | `encounters`, `search_q` (+ `csrf_token()`) | `GET url_for('records.queue')`, Modal JS `POST url_for('records.release_encounter', encounter_id=e.encounter_id)`; Link: `records.print_certificate` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/reports/dashboard.html` | `base.html` | `agency_summary`, `date_filter`, `metrics`, `package_summary` | Links: `reports.dashboard(date_filter=date_filter)`, `reports.print_executive_report(date_filter=date_filter)` | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/station/audio_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.audio_entry', encounter_id=encounter.encounter_id)`; Links: `station.station_queue(station_code='AUDIO')`, `station.print_official_form(form_code='form022', encounter_id=encounter.encounter_id)` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/dental_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.dental_entry', encounter_id=encounter.encounter_id)`; Link: `station.station_queue(station_code='DENTAL')` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/ecg_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.ecg_entry', encounter_id=encounter.encounter_id)`; Link: `station.station_queue(station_code='ECG')` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/generic_queue.html` | `base.html` | `encounters`, `search_q`, `station` | `GET url_for('station.station_queue', station_code=station.station_code or station.code)`; SSE `EventSource('/stream/queue/<station_code>')` & fallback `fetch('/stream/queue/<station_code>/poll')`; Links: `station.station_records`, `station.enter_exam`, `station.print_official_form` (`form020`/`form022`) | `static/js/main.js?v=3.0` (via `base.html`), `static/js/live_queue.js` + 1 inline `<script>` |
| `templates/station/lab_entry.html` | `base.html` | `encounter`, `ref_bounds`, `result_data` (+ `current_user`, `csrf_token()`; macros `numeric_lab_row`, `text_lab_row`, `sensitive_text_row`, `sensitive_select_row`) | `POST url_for('station.lab_entry', encounter_id=encounter.encounter_id)`; Links: `station.lab_queue`, `station.print_official_form(form_code='form007'..'form016','form018')` | `static/js/main.js?v=3.0` (via `base.html`), `static/js/lab-threshold.js` |
| `templates/station/lab_queue.html` | `base.html` | `encounters`, `search_q` (+ `csrf_token()`) | `GET url_for('station.lab_queue')`, `POST url_for('station.receive_specimen', encounter_id=e.encounter_id)`; SSE `EventSource('/stream/queue/LAB')` & fallback `fetch('/stream/queue/LAB/poll')`; Links: `station.lab_records`, `station.lab_entry`, `station.print_lab_request`, `station.print_lab_form` | `static/js/main.js?v=3.0` (via `base.html`), `static/js/live_queue.js` + 1 inline `<script>` |
| `templates/station/optical_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.optical_entry', encounter_id=encounter.encounter_id)`; Link: `station.station_queue(station_code='OPTICAL')` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/physical_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.physical_entry', encounter_id=encounter.encounter_id)`; Link: `station.station_queue(station_code='PHYSICIAN')` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/psych_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.psych_entry', encounter_id=encounter.encounter_id)`; Links: `station.station_queue(station_code='PSYCH')`, `station.print_psych_entry` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/station_records.html` | `base.html` | `is_lab`, `records`, `search_q`, `station`, `status_filter` (local `base_url` via `{% set %}`) | `GET {{ base_url }}` (`station.lab_records` or `station.station_records`); Links: `station.lab_queue`, `station.station_queue`, `station.lab_entry`, `station.print_lab_request`, `station.print_lab_form`, `station.enter_exam`, `station.print_official_form` (`form020`/`form022`) | `static/js/main.js?v=3.0` (via `base.html`) |
| `templates/station/vitals_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.vitals_entry', encounter_id=encounter.encounter_id)`; Link: `station.station_queue(station_code='VITALS')` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |
| `templates/station/xray_entry.html` | `base.html` | `encounter`, `result_data` (+ `csrf_token()`) | `POST url_for('station.xray_entry', encounter_id=encounter.encounter_id)`; Links: `station.station_queue(station_code='XRAY')`, `station.print_official_form(form_code='form020', encounter_id=encounter.encounter_id)` | `static/js/main.js?v=3.0` (via `base.html`) + 1 inline `<script>` |

---

## 8. Client-Side JS & Real-Time Socket.IO Events

### 8.1 Real-Time / Socket.IO Event Map
- **Socket.IO / `flask-socketio` / WebSockets**: `[MISSING / NOT FOUND]` (absent from `requirements.txt`, `app.py`, `routes/stream.py`, `static/js/*`, and `templates/**/*.html`).
- **Active Real-Time Transports**: Server-Sent Events (`EventSource`) with automatic 5s `fetch()` JSON polling fallback for clinic workstation queues (`static/js/live_queue.js`), 15s `fetch()` JSON polling on the patient self-service portal (`templates/portal/track.html`), and AJAX `fetch()` submit on Cashier quick-verify (`templates/billing/dashboard.html`).

| Transport | Endpoint | Event Name / Trigger | Emitter (Backend) | Listener (Frontend) | Exact Payload Keys |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SSE (`EventSource`)** | `GET /stream/queue/<station_code>` (optional `?q=`) | `queue_update` (initial emit + on 2s `get_station_queue_marker()` change) | `routes/stream.py:160-235` (`station_queue_stream` -> `event_stream`) | `static/js/live_queue.js:87,101-109` (`LiveQueueManager.connectSSE`, instantiated in `generic_queue.html` and `lab_queue.html`) | Top-level: `station_code`, `total`, `encounters` (array), `initial` (`true`/`false`). Each `encounters[]` item: `encounter_id`, `workflow_status`, `registered_at`, `patient_number`, `first_name`, `last_name`, `gender`, `dob`, `agency_name`, `package_name`, `is_unlocked`, `is_locked`, `lock_reason`. When `station_code == 'LAB'`: adds `lab_status`, `lab_clearance_status`, `has_submitted_sample`. Non-`LAB`: adds `station_result_status`. |
| **SSE (`EventSource`)** | `GET /stream/queue/<station_code>` (optional `?q=`) | `reconnect` (sent after `max_duration = 300`s) | `routes/stream.py:200-203` | `static/js/live_queue.js:111-114` (calls `connectSSE()` after 4,000ms) | `reason` (`"cycling connection"`) |
| **SSE (`EventSource`)** | `GET /stream/queue/<station_code>` (optional `?q=`) | `error` (`401` unauth / `403` unauthorized / drop) | `routes/stream.py:163-170` | `static/js/live_queue.js:116-122` (`onerror` closes SSE and starts `startPolling()`) | `error` (`"Authentication required"` or `"Access denied for this station stream"`) |
| **SSE Comment** | `GET /stream/queue/<station_code>` (optional `?q=`) | `: heartbeat <unix_ts>` (every 10s idle) | `routes/stream.py:220-223` | Browser `EventSource` keep-alive (ignored by JS handlers) | N/A (comment frame) |
| **Polling (`fetch`, 5,000ms)** | `GET /stream/queue/<station_code>/poll` (optional `?q=`) | `setInterval(poll, 5000)` fallback when `EventSource` missing or errors | `routes/stream.py:140-158` (`station_queue_poll`) | `static/js/live_queue.js:142-165` (`LiveQueueManager.startPolling`) | `200`: `station_code`, `total`, `encounters` (same item schema as SSE `queue_update`, no `initial` key). `401`/`403`: `error`. |
| **Polling (`fetch`, 15,000ms)** | `GET /portal/api/status/<patient_number>` | `window.setInterval(pollPatientStatus, 15000)` on verified tracker | `routes/portal.py:592-623` (`api_patient_status`) | `templates/portal/track.html:1275-1322` (`pollPatientStatus` -> `syncTrackerDom`) | Top-level: `patient_number`, `workflow_status`, `payment_status`, `payer_type`, `package_name`, `is_editable`, `roadmap` (`encounter_id`, `workflow_status`, `payment_status`, `payer_type`, `steps[]`, `current_station`, `progress` [`completed_count`, `total_count`, `percent`], `medical_data_summary` [`recorded_stations_count`, `total_clinical_stations`, `fit_status`, `review_decision`, `medical_remarks`, `physician_name`, `validated_at`, `is_released`, `release_date`, `release_to`, `dispatch_channel`, `stations[]` containing `station_code`, `station_name`, `category`, `icon`, `status`, `badge_label`, `overall_status`, `recorded`, `recorded_at`, `recorded_by`, `is_locked`, `remarks`, `result_data`]). `403`/`404`: `error`. |
| **AJAX (`fetch`, on submit)** | `POST /billing/invoice/<encounter_id>` | Quick Verify Offcanvas Drawer submit (`application/x-www-form-urlencoded`) | `routes/billing.py:121-218` (`process_payment` returns `302` redirect to `/billing/receipt/<id>`) | `templates/billing/dashboard.html:642-786` (`DOMParser` parses receipt HTML) | Request keys: `csrf_token`, `payer_type`, `payment_method`, `discount`, `remarks`. Response HTML parsed for `#receiptInvoiceNumber` (`data-invoice-number`), `#receiptOfficialNumber` (`data-or-number`), `#receiptAmountPaid` (`data-amount-paid`). |

### 8.2 Client-Side JS Inventory & DOM / Storage Bindings
- **Static JS Files (`static/js/*`, all 4 files)**:
  1. **`static/js/main.js`** (1,218 lines; loaded in `templates/base.html:763` and `templates/auth/login.html:804` as `?v=3.0`):
     - `initFastUI()` / `toggleLowSpecMode()` / `applyLowSpecMode()` / `toggleAppTheme()`: enforces `data-theme="light"`, clears legacy `localStorage` keys (`ihsc_low_spec_mode`, `ihsc_theme`), restores `ihsc_sidebar_rail`.
     - `initCsrfInterceptor()`: wraps `window.fetch` to inject `X-CSRFToken` from `meta[name="csrf-token"]` on `POST`/`PUT`/`PATCH`/`DELETE`.
     - `toggleDesktopSidebar()` / `toggleMobileSidebar()`: `Ctrl+B`/`Cmd+B` shortcut and mobile drawer.
     - `FlashNotificationManager` (`window.flashManager.showToast`, `window.dismissToast`): toast stack with 3,500ms auto-dismiss and `.textContent` insertion.
     - `initDropdowns()` & `initFormValidationUX()`: dropdown menus and HTML5 `invalid` validation tooltips.
     - `initGlobalPatientSearch()` / `filterLiveQueueRows()` / `filterRecordsRows()`: `Ctrl+K`/`Cmd+K` search (`#globalPatientSearch`) with `MutationObserver` on `#queueTableBody` (skips `[data-no-global-search]`, `.lab-entry-table`, `.audio-threshold-table`, `#preCommitTable`).
     - `initConfirmForms()`: intercepts `submit` on `[data-confirm-message]` and calls `window.confirm()`.
     - `initFormDraftAutosave()`: `sessionStorage` draft auto-save (250ms debounce) for `form[data-autosave="true"], form[data-patient-uid]` (skips `labEntryForm` when `data-autosave-managed="custom"`, skips `GET`, `csrf_token`, `hidden`/`password`/`file`/`submit`/`button`/`reset`/`image`, `[data-no-autosave]`). Key: `ihsc_draft:<uid>:<pathname>:<formScope>`.
     - Vanilla Bootstrap 5 compatibility layer (`window.bootstrap.Offcanvas`, `window.bootstrap.Modal`).
     - `hydrateLucideIcons()` (`window.lucide.createIcons`) + `MutationObserver`: replaces `[data-lucide]` with inline SVGs from `LUCIDE_ICON_PATHS` (zero CDN).
     - `window.setStreamStatus(state)`: updates `#liveStreamStatusDot` (`data-state`) and `#liveStreamStatusLabel` using `navigator.onLine` / `online` / `offline` globally.
  2. **`static/js/live_queue.js`** (449 lines; loaded in `generic_queue.html:179` and `lab_queue.html:185`):
     - `LiveQueueManager` class: manages SSE + 5s polling fallback, `tr[data-encounter-id]` tracking, `.queue-count-pill` updates, non-blocking arrival toasts via `window.flashManager.showToast`, `escapeHtml()` row building (`buildLabRow`, `buildGenericRow`), inline fallback SVGs.
  3. **`static/js/lab-threshold.js`** (643 lines; loaded in `lab_entry.html:1178`):
     - Vertical keyboard navigation (`Enter`, `ArrowUp`, `ArrowDown`) across `.lab-nav-input`.
     - Live non-blocking threshold checking via `data-min`, `data-max`, `data-allow-unit-suffix="true"`, and `data-normal-values`.
     - Sensitive HIV/Hepatitis masking (`[data-sensitive-toggle]`, `#toggleAllSensitiveBtn`, `.sensitive-field-wrap.is-masked`, `data-orig-tabindex` / `tabindex="-1"`).
     - Sticky `#preCommitTableBody` with `[data-verif-filter]` (`all`/`abnormal`), `#toggleDrugTest` -> `#drugTestSection` / `#drug_test_required_val`, and custom `sessionStorage` draft auto-save (`ihsc_lab_draft:<patientUid>:<pathname>`).
  4. **`static/js/html2canvas.min.js`** (`html2canvas 1.4.1`, MIT; loaded ONLY in `templates/portal/track.html:1221` when `is_verified and patient`):
     - Called by `window.downloadQrPass()` (`templates/portal/track.html:1261-1272`) to capture `#digitalQrPassCard` at `{ scale: 2, backgroundColor: '#ffffff' }` as `<patient_number>-qr-pass.png`.
- **Inline `<script>` Blocks (28 blocks across 21 templates)**:
  - `templates/base.html:43,110,226,765` (4 blocks: theme light, toast scheduler, rail restore, live clock + Lucide init)
  - `templates/dashboard.html:831` (`switchKpiCategory`, `filterPatientTable`, `history.replaceState`)
  - `templates/admin/audit_logs.html:230` (`filterFullAuditLogs`)
  - `templates/admin/index.html:578` (`switchAdminTab`, `filterTableRows`, `openResetPasswordModal`, `closeFallbackResetModal`)
  - `templates/admin/reference_ranges.html:355` (`syncParameterSuggestions`, `filterRanges`)
  - `templates/auth/login.html:21,653,805,914` (4 blocks: theme light, toast dismiss, `togglePasswordVisibility`, Lucide init)
  - `templates/billing/dashboard.html:468` (`openBillingVerifyDrawer`, `syncDrawerPayer`, `updateDrawerNetTotal`, AJAX `fetch` `POST /billing/invoice/<id>` + `DOMParser`)
  - `templates/billing/invoice.html:243` (`togglePayer`, `updateTotalDue`)
  - `templates/physician/queue.html:382` (`applyQueueFilters`, `filterLiveQueueRows`, `filterByWorkflowGroup`)
  - `templates/physician/review.html:1544` (`toggleSensitiveFields`, modal helpers, `openRetestForStation`)
  - `templates/portal/register.html:658,659` (`#packageStationsData` JSON + `updatePackagePreview`)
  - `templates/portal/track.html:1220,1224` (`#packageStationsData` JSON + `switchLookupMode`, `filterRoadmapSteps`, `downloadQrPass`, `syncTrackerDom`, `pollPatientStatus` 15s interval)
  - `templates/records/queue.html:275` (`openReleaseModal`, `closeReleaseModal`, `toggleDispatchFields`, `filterRecordsTable`)
  - `templates/station/generic_queue.html:180` (`new LiveQueueManager({isLab: false})`)
  - `templates/station/lab_queue.html:186` (`new LiveQueueManager({stationCode: 'LAB', tableBodyId: 'labTableBody', emptyStateId: 'labEmptyState', isLab: true})`)
  - `templates/station/audio_entry.html:319` (`evaluateAudioThresholds`, `syncClearancePill`)
  - `templates/station/vitals_entry.html:241` (`calcBMI`, `syncClearancePill`)
  - `templates/station/ecg_entry.html:203` (`syncRatePill`, `syncClearancePill`)
  - `templates/station/dental_entry.html:196`, `optical_entry.html:235`, `physical_entry.html:286`, `psych_entry.html:224`, `xray_entry.html:231` (`syncPill` / `syncClearancePill`)
- **Key `data-*` Attributes & Storage Keys**:
  - Lab thresholds & masking: `data-min`, `data-max`, `data-unit`, `data-param`, `data-label`, `data-allow-unit-suffix`, `data-normal-values`, `data-sensitive`, `data-sensitive-toggle`, `data-sensitive-toggle-all`, `data-verif-filter`, `data-orig-tabindex`, `data-sensitive-value`, `data-masked-label`.
  - Auto-save & search: `data-autosave`, `data-autosave-managed`, `data-patient-uid`, `data-no-autosave`, `data-no-global-search`, `data-patient-table`, `data-confirm-message`.
  - Workflow/drawer metadata: `data-encounter-id`, `data-workflow-group`, `data-patient-number`, `data-patient-name`, `data-agency-name`, `data-agency-email`, `data-package-name`, `data-package-price`, `data-payer-type`, `data-payment-method`, `data-discount`, `data-remarks`, `data-payment-status`, `data-had-payment`, `data-amount-paid`, `data-invoice-url`, `data-receipt-url`, `data-release-url`, `data-or-number`, `data-invoice-number`, `data-step-status`, `data-station-code`.
  - `sessionStorage` keys: `ihsc_draft:<uid>:<pathname>:<formScope>` (`main.js:505`), `ihsc_lab_draft:<patientUid>:<pathname>` (`lab-threshold.js:17`).
  - `localStorage` keys: `ihsc_sidebar_rail` (`base.html:228`, `main.js:21,84`); `ihsc_low_spec_mode` and `ihsc_theme` are purged on load (`main.js:18-19`).

---

## 9. Security, Privacy & Compliance Audit (RA 10173)

1. **CSRF Protection**:
   - Globally enabled via `CSRFProtect().init_app(app)` (`app.py:17,24`), `WTF_CSRF_ENABLED = True`, `WTF_CSRF_TIME_LIMIT = 3600 * 8` (`config.py:32-33`).
   - Exemptions: `[MISSING / NOT FOUND]` (zero `@csrf.exempt` decorators). All **35** `<form method="POST">` elements include `csrf_token`, and `main.js:43-74` injects `X-CSRFToken` on AJAX `POST`/`PUT`/`PATCH`/`DELETE`.
   - **Finding**: `routes/auth.py:128` exposes `/auth/logout` on `methods=['GET', 'POST']`, allowing trivial logout CSRF via `GET` navigation or `<img>` tags (unlike `/portal/logout`, which is `POST`-only).
2. **RBAC & Access Control**:
   - `@roles_required` (`routes/auth.py:56-58`) flashes an error and redirects `302` to `get_role_landing_url()` rather than returning HTTP `403` (`templates/errors/403.html` is unused by `@roles_required`).
   - **Finding — Unscoped `/` Dashboard (`app.py:89-104`)**: Protected only by `@login_required` (missing `@roles_required`). Any authenticated station staff can access `/` and read all clinic patient records (`patient_number`, name, gender, DOB, agency, package) across all 5 KPI lists.
   - **Finding — Over-Broad Sensitive Form Print Access (`routes/station.py:237-263`)**: `FORM_INFO_MAP` permits `General Manager` and `Medical Records` to print `form008` (HIV Certificate), `form016` (Hepatitis), `form010` (Serology), and `form007` (Master Lab), bypassing the UI masking restriction in `templates/station/lab_entry.html:509` (`Lab Tech`, `Physician`, `Administrator`).
   - **Finding — Station Queue vs Entry RBAC Skew (`routes/station.py:12-23`, `routes/stream.py:10-21`)**: `Medical Records` is allowed to read all clinical `station_queue`, `station_records`, and `/stream/queue/*` endpoints despite being barred from station entry routes.
   - **Finding — Duplicate Print Route RBAC Skew**: `/billing/print/clearance/<id>` (`routes/billing.py:386`) omits `'Physician'`, whereas `/station/print/clearance/<id>` (`routes/station.py:309`) includes `'Physician'`.
3. **Password Hashing, Policy & Rate Limiting**:
   - Hashing uses `werkzeug.security.generate_password_hash` / `check_password_hash` (`Werkzeug 3.0.3` default `scrypt:32768:8:1`).
   - `auth.change_password` enforces `>= 8` characters, `!= current_password`, and blocks `DEFAULT_PASSWORDS` (`routes/auth.py:136-180`), with no complexity rules or max length.
   - `admin.manage_users` and `admin.reset_user_password` (`routes/admin.py:57,63,92-93`) call `.strip()` on passwords (while `auth.login` does not) and fail to reject `DEFAULT_PASSWORDS`.
   - **Stale Comment vs Active Enforcement**: `routes/auth.py:116` claims password change on login is disabled, but `app.py:47-74` (`check_password_change_requirement`) actively enforces `must_change_password = 1`.
   - **Brute-Force Rate Limiting / Lockout**: `[MISSING / NOT FOUND]` on `/auth/login` and `/portal/track`.
4. **Session & Cookie Security (`config.py:10-33`)**:
   - `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = 'Lax'`, `SESSION_COOKIE_SECURE` defaults to `False` unless `SESSION_COOKIE_SECURE` env is truthy or `ENV == 'production' and not DEBUG`, `PERMANENT_SESSION_LIFETIME = timedelta(hours=8)`.
   - Staff login calls `session.clear()` and sets `session.permanent = True` (`routes/auth.py:105,111`); portal verification (`routes/portal.py`) does not set `session.permanent = True` and does not isolate staff vs portal session keys.
   - `SECRET_KEY` raises `RuntimeError` if unset when `ENV == 'production'`; falls back to dev string when `ENV != 'production'`.
5. **SQL Injection & XSS**:
   - **SQL Injection**: None found; user-supplied values use parameterized `?` bindings across `routes/*.py` and `services/*.py`.
   - **XSS**: Zero `|safe` filters and zero `markupsafe.Markup` calls across `templates/` and Python code. Dynamic client `innerHTML` (`static/js/live_queue.js`, `templates/billing/dashboard.html`) passes dynamic fields through `escapeHtml` / `escapeBillingHtml` or `.textContent`.
6. **RA 10173 Data Privacy Act & RA 11166 (HIV/AIDS Privacy) Findings**:
   - **CRITICAL — No Encryption at Rest (`[MISSING / NOT FOUND]`)**: Sensitive health data (`serology_hiv`, `serology_hbsag`, `hep_*`, `drug_thc`, `drug_met`, `pregnancy_result`) and patient PII are stored in plaintext in SQLite.
   - **CRITICAL — Portal API Leaks Raw Lab & Station Results (`services/workflow.py:918-944`, `routes/portal.py:614-623`)**: `get_patient_portal_roadmap()` copies all non-empty keys from `station_results.result_data` (only stripping `csrf_token`) into `medical_data_summary['stations'][i]['result_data']`, returned in JSON by `GET /portal/api/status/<patient_number>`. Any verified portal session can read raw HIV, Hepatitis, VDRL, Drug Test, Pregnancy, and Psych values via the API even though `portal/track.html` does not display them.
   - **CRITICAL — Duplicate Guard Auto-Authenticates Existing Patient on `/portal/register` (`routes/portal.py:255-291`)**: Submitting an existing active patient's `first_name + last_name + dob` OR `passport_number` alone on public `/portal/register` immediately sets `session['portal_verified_patient']` to that patient's `patient_number` and redirects to `/portal/track/<patient_number>`.
   - **HIGH — Weak Portal Verification Gate (`routes/portal.py:445`)**: In `lookup_mode == 'id'`, `passport` is optional (`pass_match = (db_pass == req_pass) if req_pass else True`). Because `patient_number` is sequential (`IHSC-YYYY-####`), knowing or enumerating `patient_number` + `dob` grants full portal and API access with zero rate limiting.
   - **MEDIUM — Client-Side Only Masking & `sessionStorage` Persistence**: `lab_entry.html` and `physician/review.html` embed plaintext HIV/Hepatitis values in DOM attributes (`value`, `data-sensitive-value`); `main.js` and `lab-threshold.js` cache unencrypted clinical form inputs in `sessionStorage` until submit or tab close.
   - **MEDIUM — Simulated Corporate Email Dispatch (`routes/records.py:112-115`)**: `Email to Company` logs dispatch (`company_email` defaulting to `'company@agency.com'`) without sending an encrypted/authenticated email.
7. **Audit Logging Gaps (`services/audit.py`)**:
   - Unlogged events (`[MISSING / NOT FOUND]`): failed logins (`401`/`403` in `routes/auth.py`), RBAC denials (`roles_required`, `stream.py`), PHI views/printouts (`physician/review`, `station.print_official_form` including HIV Form 008 / Hepatitis Form 016, `records.print_certificate`, `reports.print_executive_report`), and all Portal verifications, API status reads, and logouts.
   - `services/audit.py:6-10` unconditionally trusts `X-Forwarded-For` (spoofable on direct LAN connections), swallows DB exceptions silently (`except Exception: pass`), and `routes/admin.py:411` limits display to `LIMIT 200` with no pagination or export.

---

## 10. Bugs, Mismatches & Deprecated Feature Check

### 10.1 Route, Template & Clinical Logic Bugs / Mismatches
- **Broken `url_for()` Endpoints**: `[MISSING / NOT FOUND]` (all template and route `url_for()` calls resolve cleanly in `app.url_map`).
1. **`templates/print/final_certificate.html` **`[PRINT-PROTECTED]`** vs `routes/records.py:56-77`**:
   - `final_certificate.html:42,84-90,98` expects `encounter.release_date`, `encounter.registered_date`, `encounter.released_to_recipient`, `encounter.release_channel`, `encounter.releasing_staff_name`, and `encounter.released_at`. None are selected by `records.py:print_certificate` (which does not join `release_records` or releasing `users`, and selects `e.registered_at` instead of `registered_date`), so release metadata renders fallback placeholders or `None`.
   - `final_certificate.html:104-107` renders `<img src="{{ encounter.signature_data }}" alt="Physician E-Signature">`, whereas `templates/physician/review.html:1422,1520` stores plain text `"AUTHENTICATED_SIGN_OFF:<name>"`, producing a broken `<img>` request (`404`).
   - `final_certificate.html:54` hardcodes `NATIONALITY: FILIPINO` instead of `encounter.nationality`.
2. **`templates/print/hiv_form008.html:45` **`[PRINT-PROTECTED]`** vs `patients` Schema**:
   - Reads `encounter.address`, whereas the `patients` column is `permanent_address`, causing address to always fall back to `'Metro Manila, Philippines'`.
3. **`templates/print/route_clearance.html:118,188` **`[PRINT-PROTECTED]`**:
   - Checks `clearances.get('PICTURE')` (no `'PICTURE'` station exists in `stations`) and checks `encounter.workflow_status == 'Completed'` instead of `'Released'` for the final RELEASED stamp.
4. **`templates/print/audiometry_form022.html:150-192` **`[PRINT-PROTECTED]`**:
   - Right Ear and Left Ear `<svg>` `<polyline>` and markers are hardcoded static coordinates (`15–20 dB`) and do not plot `result.get('air_r_*')` or `result.get('air_l_*')`.
5. **`templates/print/executive_report.html:37` **`[PRINT-PROTECTED]`**:
   - Hardcodes `<code class="font-mono">2026-10-13</code>` for report generation date instead of the current date.
6. **Lab Evaluation & Print Form Key Mismatches (`lab_entry.html` vs `services/lab.py`, `database/seeders.py`, `templates/print/*.html`)**:
   - `lab_entry.html` validates `urine_ph`, `urine_spgravity`, `protime_*`, `alcohol_bac`, and qualitative serology/HIV/Hep/drug/pregnancy fields client-side, while server-side `services/lab.py:evaluate_lab_results()` skips all of them.
   - `seeders.py` seeds 8 `reference_ranges` parameters (`HDL`, `LDL`, `VLDL`, `Bleeding Time`, `Clotting Time`, `Monocytes`, `Basophils`, `Stabs`) absent from `lab_entry.html` inputs, and print forms (`form007`–`form018`, `form022`) reference numerous additional keys (`hiv_lot`, `hiv_expiry`, `serology_hcv`, `serology_tpha`, `bone_r_*`, `bone_l_*`, `masking_level`, etc.) not collected in entry forms.
7. **Role Nomenclature Drift (`seeders.py` vs `auth.py`, `admin.py`, `base.html`)**:
   - Seeded role `'Receptionist'` (`receptionist` user) has no entry in `get_role_landing_url()` (`routes/auth.py:31-45`), no sidebar links in `templates/base.html`, and no access to `billing.intake`.
   - `templates/base.html` and `routes/admin.py:11-19` reference unseeded aliases (`'Nurse'`, `'Optometrist'`, `'Dentist'`, `'Physical Exam Staff'`, `'Psychologist'`).
8. **JS DOM & Status Indicator Mismatches**:
   - `static/js/main.js:409,455` attaches its `MutationObserver` to `#queueTableBody`, while `templates/station/lab_queue.html:91` uses `id="labTableBody"` (mitigated by `live_queue.js:236` calling `reapplyActiveFilter()`).
   - `templates/base.html:697` and `static/js/main.js:1185-1192` display `#liveStreamStatusLabel` (`"Live"`) on all staff pages based on `navigator.onLine`, even where no SSE stream is connected.

### 10.2 Blocking `alert()`, `confirm()`, and `prompt()` Calls
- **`alert()`**: `[MISSING / NOT FOUND]` (0 calls).
- **`prompt()`**: `[MISSING / NOT FOUND]` (0 calls).
- **`confirm()` / `window.confirm()`**: 1 JS call at `static/js/main.js:470` (`if (!window.confirm(form.dataset.confirmMessage)) { e.preventDefault(); }`), triggered via `data-confirm-message` at:
  1. `templates/admin/index.html:378` (Delete staff user)
  2. `templates/admin/index.html:456` (Delete agency)
  3. `templates/admin/index.html:530` (Delete medical package)
  4. `templates/admin/reference_ranges.html:336` (Delete reference range)

### 10.3 Dead Code, Unused Assets & Test Coverage Gaps
- **Unused Files**: `instance/ihsc.db` (0-byte empty file), `static/images/ihsc_favicon_transparent.png`, `static/images/ihsc_logo_transparent.png`.
- **Unused Context & Parameters**:
  - `routes/station.py:233`: passes unused `ref_bounds_json=json.dumps(ref_bounds)` to `templates/station/lab_entry.html`.
  - `routes/station.py:554`: `handle_station_submission(encounter_id, station_code, redirect_route, template_file, allowed_roles)` never uses `redirect_route` or `allowed_roles`.
  - `routes/station.py:276`: reads `session.get('user_role')` (never set anywhere; session stores `role_name`).
  - `routes/auth.py:137`: `DEFAULT_PASSWORDS` includes unused entry for a `'developer'` account (no `'developer'` user is seeded).
  - `static/js/main.js:27-33`: `toggleLowSpecMode`, `applyLowSpecMode`, `toggleAppTheme` are empty compatibility stubs.
- **Test Coverage Gaps**: `tests/test_portal.py` passes `16/16` (`23.827s`), covering `/portal/*` only (and line 906 inserts legacy `'INV-2026-0001'` / `'OR-2026-0001'` fixture strings vs `billing.py`'s `'INV-YYYYMMDD-####'` / `'OR-YYYYMMDD-#####'` format). Automated test suites for `auth`, `admin`, `billing`, `station`, `physician`, `records`, `reports`, and `stream` are `[MISSING / NOT FOUND]`.

### 10.4 Deprecated / Removed Feature Grep Check
1. **(a) Staff-Assisted Inquiry Escalation / Chatbot**: `[MISSING / NOT FOUND]` (cleanly removed; zero matches for `chatbot`, `inquiry`, `inquiries`, `escalat`, `helpdesk`, `staff-assist`).
2. **(b) Electronic Signature Canvases (`<canvas>`, `e-sign`, `signaturePad`)**:
   - Interactive `<canvas>` drawing pads and JS signature libraries (`signaturePad`, `e-sign`): `[MISSING / NOT FOUND]` (replaced by authenticated confirmation modal in `templates/physician/review.html:1411`).
   - **Leftovers found**:
     - `database/schema.sql:146` and `database/migrations.py:63,72-74`: `physician_reviews.signature_data TEXT` column.
     - `routes/physician.py:119,126,132` and `templates/physician/review.html:1361,1422,1520`: submits/displays plain string `"AUTHENTICATED_SIGN_OFF:<full_name_or_username>"` in `signature_data`.
     - `routes/records.py:25,61` and `templates/print/final_certificate.html:104-108`: broken `<img src="{{ encounter.signature_data }}" alt="Physician E-Signature">` expectation.
     - *(Note: `templates/print/*.html` contain static paper wet-ink `.signature-line` / `.signature-block` CSS layout rules only.)*
3. **(c) Agency Web Portal (`agency_portal`, `employer_portal`, `/agency`)**: `[MISSING / NOT FOUND]` (cleanly removed; `agencies` and `employer` appear solely as internal clinic metadata, patient registration fields, company billing type, and email release targets).
