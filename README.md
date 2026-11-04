# IHSC Clinic Management System

A web-based Clinic Management and Pre-Employment Medical Examination (PEME) workflow platform built with Python, Flask, and SQLite.

---

## Features

- **Role-Based Access Control (RBAC)**: Dedicated workstations for Reception, Cashier, Examination Stations (Lab, X-Ray, Vitals, ECG, Optical, Audio, Dental, Psych), Physician, Medical Records, and Administrator.
- **Workflow & Queue Management**: Patient intake, sequential station routing, and real-time live queue updates.
- **Automated Reference Ranges**: Evaluation of laboratory results against sex- and age-specific biological reference ranges.
- **Official Printable Forms**: DOH-standard medical clearance slips, laboratory slips, and examination records.
- **Patient Portal & QR Scanner**: Public self-registration and fast patient lookup via QR/barcode scanning.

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

## Default User Accounts

All default staff accounts are initialized with password: `<username>123` (e.g. `admin` / `admin123`).

| Username | Role | Workstation / Permissions |
| :--- | :--- | :--- |
| `admin` | Administrator | Full clinic management & system configuration |
| `receptionist` | Receptionist | Patient intake & queue verification |
| `cashier` | Cashier | Billing, payments & official receipts |
| `labtech` | Lab Tech | Laboratory specimen tests & results |
| `xray` | X-Ray Staff | Radiology examinations |
| `vitals` | Vital Signs Staff | Anthropometrics & vital signs |
| `physician` | Physician | Physical examination & clinical evaluation |
| `records` | Medical Records | Certificate release & completion ledger |
