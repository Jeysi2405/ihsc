# IHSC Clinic Management System

A web-based Clinic Management and Pre-Employment Medical Examination (PEME) workflow platform built with Python, Flask, and SQLite.

---

## Features

- **Role-Based Access Control (RBAC)**: Dedicated workstations for Reception, Cashier, Examination Stations (Lab, X-Ray, Optical, Vitals, ECG, Audio, Dental, Physician, Psych), Medical Records, General Manager, and Administrator.
- **Workflow & Queue Management**: Patient intake, sequential station routing, and real-time live queue updates via Server-Sent Events (SSE).
- **Automated Reference Ranges**: Evaluation of laboratory results against sex- and age-specific biological reference ranges.
- **Official Printable Forms**: DOH-standard medical clearance slips, laboratory slips, and examination records.
- **Patient Portal**: Public self-registration and online status tracking with generated routing slips.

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

### 3. Initialize Database
```bash
python manage_db.py init
```

### 4. Run Application
```bash
python app.py
```
Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your web browser.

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

## Default User Accounts

All default staff accounts are initialized with password: `<username>123` (e.g. `admin` / `admin123`).

| Username | Role | Workstation / Permissions |
| :--- | :--- | :--- |
| `admin` | Administrator | Full clinic management & system configuration |
| `generalmanager` | General Manager | Management reporting and audit oversight |
| `receptionist` | Receptionist | Patient intake & queue verification |
| `cashier` | Cashier | Billing, payments & official receipts |
| `labtech` | Lab Tech | Laboratory specimen tests & results |
| `xray` | X-ray Staff | Radiology examinations |
| `optical` | Optical Staff | Visual acuity & Ishihara color vision test |
| `vitals` | Vital Signs Staff | Anthropometrics & vital signs recording |
| `ecg` | ECG Staff | Electrocardiogram examination recording |
| `audiometry` | Audiometry Staff | Hearing acuity & audiogram recording |
| `dental` | Dental Staff | Dental and oral examination recording |
| `physician` | Physician | Physical examination & clinical evaluation |
| `psychology` | Psychology Staff | Psychological assessment recording |
| `records` | Medical Records | Certificate release & completion ledger |
