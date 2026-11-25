# IHSC Clinic Management System

An offline-first, LAN-ready Clinic Management and Pre-Employment Medical Examination (PEME) workflow platform built with Python, Flask, and SQLite.

---

## Key Features

- **Role-Based Access Control (RBAC)**: Dedicated workstations and role-scoped landing pages for `Administrator`, `General Manager`, `Receptionist`, `Cashier`, all 9 Clinical/Diagnostic Stations (`Lab Tech`, `X-ray Staff`, `Optical Staff`, `Vital Signs Staff`, `ECG Staff`, `Audiometry Staff`, `Dental Staff`, `Physician`, `Psychology Staff`), and `Medical Records`.
- **Sequential Workflow & Real-Time Queues**: Patient intake verification, cashier/company payment gating, female pregnancy-test gate before X-ray, sequential station routing, physician re-test/correction loops, and live queue synchronization via Server-Sent Events (SSE) with automatic polling fallback.
- **Deterministic Lab Threshold Engine**: Evaluates Form 007 numeric assays against sex-specific biological `reference_ranges` (with deterministic fallback bounds for urinalysis pH/specific gravity, coagulation/protime, and BAC) plus qualitative abnormal checks (`serology_*`, `hep_hbeag_result`, `hep_ahbc_result`, `drug_*`, `pregnancy_result`, `urine_*`, `alcohol_remarks`, `stool_result`), while recognizing `hep_ahbs_result == 'REACTIVE'` as protective immunity.
- **Field-Level Encryption & Security Hardening**:
  - Sensitive laboratory fields (`serology_hiv`, `serology_hbsag`, `serology_vdrl`, `hep_ahbs_result`, `hep_hbeag_result`, `hep_ahbc_result`, `drug_thc`, `drug_met`, `pregnancy_result`) are encrypted at rest in SQLite using Fernet (`enc::` prefix via `services/crypto.py`).
  - Global CSRF protection (`Flask-WTF`), `POST`-only logout (`/auth/logout`), in-memory rate limiting on `/auth/login` and `/portal/track` (5 failed attempts / 5 minutes), `TRUST_PROXY`-gated audit IP extraction, and restricted access to confidential HIV/Serology/Hepatitis printouts.
- **100% Offline LAN & Official Print Suite**: Self-hosted Inter `.woff2` fonts, inline SVG icons, and local JS/CSS with zero external CDNs across all UI pages and 18 A4/140mm printable DOH/IHSC forms, including dynamic audiometry SVG plotting and authenticated physician account sign-off.
- **Patient Self-Service Portal**: Public registration (`/portal/register`), dual-mode identity-verified status tracking (`/portal/track`) with QR clinic pass, and privacy-safe status API (`/portal/api/status/<patient_number>`) that never exposes raw clinical `result_data`.

---

## Quick Start

### 1. Prerequisites
- Python 3.12+

### 2. Setup
```bash
# Clone the repository
git clone https://github.com/Jeysi2405/ihsc.git
cd ihsc

# Create and activate virtual environment
python -m venv .venv

# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Environment Configuration (Optional for Dev, Required in Production)
Copy `.env.example` to `.env` and configure:
- `FLASK_ENV` (`development` or `production`)
- `SECRET_KEY` (required in production)
- `DATA_ENCRYPTION_KEY` (Fernet key for `services/crypto.py`, required in production)
- `TRUST_PROXY` (`0` by default; set to `1` only behind a trusted reverse proxy)

### 4. Initialize Database
```bash
python manage_db.py init
```

### 5. Run Application
```bash
python app.py
```
Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your web browser.

For production (Linux / Gunicorn with SSE support):
```bash
gunicorn wsgi:app --workers 1 --threads 16 --worker-class gthread --timeout 0 --bind 0.0.0.0:5000
```

### 6. Run Automated Tests
```bash
# Windows:
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
Covers the Patient Self-Service Portal (`tests/test_portal.py`) and end-to-end clinical workflow, lab threshold flagging, Fernet encryption, RBAC/security controls, and offline LAN compliance (`tests/test_clinic_workflow.py`).

---

## Examination Workstations & Workflow Sequence

Patient encounters follow a structured station sequence:

| Station Code | Station Name | Sequence Order | Assigned Role |
| :--- | :--- | :---: | :--- |
| `RECEPTION` | Reception Station | 0 (Intake) | Receptionist |
| `LAB` | Laboratory Station | 1 | Lab Tech |
| `XRAY` | X-Ray Station | 2 | X-ray Staff |
| `OPTICAL` | Optical Station | 3 | Optical Staff |
| `VITALS` | Vital Signs Station | 4 | Vital Signs Staff |
| `ECG` | ECG Station | 5 | ECG Staff |
| `AUDIO` | Audiometry Station | 6 | Audiometry Staff |
| `DENTAL` | Dental Station | 7 | Dental Staff |
| `PHYSICIAN` | Physical Examination | 8 | Physician |
| `PSYCH` | Psychological Examination | 9 | Psychology Staff |

---

## Default Staff Accounts

All 14 seeded staff accounts are initialized with `must_change_password = 1` and should be updated after first login:

| Username | Password | Role | Landing Route / Permissions |
| :--- | :--- | :--- | :--- |
| `admin` | `admin123` | Administrator | `/` — Full clinic management, users, agencies, packages, reference ranges & audit logs |
| `generalmanager` | `generalmanager123` | General Manager | `/reports/` — Executive KPI analytics, reports & clinic-wide oversight |
| `receptionist` | `receptionist123` | Receptionist | `/billing/intake` — Patient intake verification & verified patient routing slips |
| `cashier` | `cashier123` | Cashier | `/billing/dashboard` — Billing, payments, official receipts & intake verification |
| `labtech` | `labtech123` | Lab Tech | `/station/lab` — Laboratory specimen receipt, Form 007 results & lab printouts |
| `xray` | `xray123` | X-ray Staff | `/station/queue/XRAY` — Chest X-ray examination & Form 020 |
| `optical` | `optical123` | Optical Staff | `/station/queue/OPTICAL` — Visual acuity & Ishihara color vision test |
| `vitals` | `vitals123` | Vital Signs Staff | `/station/queue/VITALS` — Anthropometrics & vital signs recording |
| `ecg` | `ecg123` | ECG Staff | `/station/queue/ECG` — Electrocardiogram examination recording |
| `audiometry` | `audiometry123` | Audiometry Staff | `/station/queue/AUDIO` — Hearing acuity & Form 022 audiogram |
| `dental` | `dental123` | Dental Staff | `/station/queue/DENTAL` — Dental and oral examination recording |
| `physician` | `physician123` | Physician | `/physician/queue` — Physical exam, clinical anomaly review & authenticated sign-off |
| `psychology` | `psychology123` | Psychology Staff | `/station/queue/PSYCH` — Psychological assessment recording |
| `records` | `records123` | Medical Records | `/records/queue` — Final certificate printing & release dispatch |
