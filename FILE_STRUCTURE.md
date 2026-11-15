# IHSC Project File Structure

Generated: 2026-11-15 | Root: `c:\Users\Jeyzi\Documents\IHSC\ihsc`

Excluded from listing: `.git`, `node_modules`, `__pycache__`, `venv`/`.venv`, `.next`, `dist`, `build`.

## Summary

| Directory | Purpose |
|---|---|
| `database/` | DB connection, schema, migrations, seed data |
| `instance/` | SQLite database files (`clinic.db`, `ihsc.db`) |
| `routes/` | Flask blueprints (admin, auth, billing, physician, portal, records, reports, station, stream) |
| `services/` | Business logic (audit, barcode, dashboard, lab, workflow) |
| `static/` | CSS, fonts, images, JavaScript |
| `templates/` | Jinja2 HTML templates, including printable forms in `print/` |
| `tests/` | Test suite (`test_portal.py`) |
| `.playwright-mcp/` | Playwright browser automation snapshots/screenshots |
| `.vscode/` | Editor settings |
| `scratch/` | Empty scratch folder |

## Tree

```text
ihsc/
├── .playwright-mcp/
│   ├── page-2026-11-09T08-58-41-863Z.yml (0.6 KB)
│   ├── page-2026-11-09T08-58-58-060Z.png (36.9 KB)
│   ├── page-2026-11-09T08-59-30-139Z.yml (0.7 KB)
│   ├── page-2026-11-09T09-00-12-938Z.png (37.4 KB)
│   ├── page-2026-11-09T09-00-22-371Z.yml (0.6 KB)
│   └── page-2026-11-09T09-00-46-014Z.png (37.5 KB)
├── .vscode/
│   └── settings.json (0 KB)
├── database/
│   ├── __init__.py (0 KB)
│   ├── db.py (12.6 KB)
│   ├── migrations.py (5.5 KB)
│   ├── schema.sql (7.8 KB)
│   └── seeders.py (8.7 KB)
├── instance/
│   ├── clinic.db (216 KB)
│   └── ihsc.db (0 KB)
├── routes/
│   ├── __init__.py (0 KB)
│   ├── admin.py (18.8 KB)
│   ├── auth.py (8.7 KB)
│   ├── billing.py (19 KB)
│   ├── physician.py (8.7 KB)
│   ├── portal.py (25.9 KB)
│   ├── records.py (6.5 KB)
│   ├── reports.py (6.8 KB)
│   ├── station.py (34.4 KB)
│   └── stream.py (11.5 KB)
├── scratch/
├── services/
│   ├── __init__.py (0 KB)
│   ├── audit.py (1 KB)
│   ├── barcode.py (0.7 KB)
│   ├── dashboard.py (5.3 KB)
│   ├── lab.py (2.1 KB)
│   └── workflow.py (41.8 KB)
├── static/
│   ├── css/
│   │   ├── main.css (135.7 KB)
│   │   └── print.css (17.2 KB)
│   ├── fonts/
│   │   ├── inter-latin-400.woff2 (23.1 KB)
│   │   ├── inter-latin-500.woff2 (23.8 KB)
│   │   ├── inter-latin-600.woff2 (23.7 KB)
│   │   └── inter-latin-700.woff2 (23.8 KB)
│   ├── images/
│   │   ├── apple-touch-icon.png (38.5 KB)
│   │   ├── favicon.ico (0.8 KB)
│   │   ├── favicon-192x192.png (42.9 KB)
│   │   ├── favicon-32x32.png (2.5 KB)
│   │   ├── ihsc_favicon_circle.png (593.2 KB)
│   │   ├── ihsc_favicon_transparent.png (412.6 KB)
│   │   ├── ihsc_favicon_white.png (70.2 KB)
│   │   ├── ihsc_logo.png (1242.2 KB)
│   │   ├── ihsc_logo_transparent.png (698.1 KB)
│   │   └── ihsc_logo_white.png (115.1 KB)
│   └── js/
│       ├── html2canvas.min.js (194 KB)
│       ├── live_queue.js (12.7 KB)
│       └── main.js (18 KB)
├── templates/
│   ├── admin/
│   │   ├── audit_logs.html (9 KB)
│   │   ├── index.html (39.2 KB)
│   │   └── reference_ranges.html (11.1 KB)
│   ├── auth/
│   │   ├── change_password.html (5.4 KB)
│   │   └── login.html (29.3 KB)
│   ├── billing/
│   │   ├── dashboard.html (8.8 KB)
│   │   ├── intake.html (3.9 KB)
│   │   ├── invoice.html (9.3 KB)
│   │   ├── receipt.html (7.3 KB)
│   │   └── verified.html (8.5 KB)
│   ├── errors/
│   │   ├── 403.html (3.2 KB)
│   │   ├── 404.html (3.1 KB)
│   │   ├── 500.html (3.2 KB)
│   │   └── csrf_error.html (3.4 KB)
│   ├── physician/
│   │   ├── queue.html (8.4 KB)
│   │   └── review.html (34.3 KB)
│   ├── portal/
│   │   ├── register.html (49.4 KB)
│   │   └── track.html (137.8 KB)
│   ├── print/
│   │   ├── alcohol_form015.html (5 KB)
│   │   ├── audiometry_form022.html (13.5 KB)
│   │   ├── blood_chem_form014.html (9.5 KB)
│   │   ├── executive_report.html (4.3 KB)
│   │   ├── fecalysis_form009.html (5.1 KB)
│   │   ├── final_certificate.html (5.5 KB)
│   │   ├── hematology_form012.html (9.5 KB)
│   │   ├── hepatitis_form016.html (6.8 KB)
│   │   ├── hiv_form008.html (7.7 KB)
│   │   ├── lab_form007.html (9.4 KB)
│   │   ├── lab_request_slip.html (6.2 KB)
│   │   ├── microbiology_form013.html (5.1 KB)
│   │   ├── pregnancy_form018.html (5.2 KB)
│   │   ├── psych_initial_entry.html (6.1 KB)
│   │   ├── route_clearance.html (8.9 KB)
│   │   ├── serology_form010.html (6.4 KB)
│   │   ├── urinalysis_form011.html (7.2 KB)
│   │   └── xray_form020.html (4.4 KB)
│   ├── records/
│   │   └── queue.html (20.1 KB)
│   ├── reports/
│   │   └── dashboard.html (14.9 KB)
│   ├── station/
│   │   ├── audio_entry.html (12.1 KB)
│   │   ├── dental_entry.html (5.6 KB)
│   │   ├── ecg_entry.html (6.5 KB)
│   │   ├── generic_queue.html (7.8 KB)
│   │   ├── lab_entry.html (29.9 KB)
│   │   ├── lab_queue.html (7.4 KB)
│   │   ├── optical_entry.html (8.9 KB)
│   │   ├── physical_entry.html (10.4 KB)
│   │   ├── psych_entry.html (8.7 KB)
│   │   ├── station_records.html (10 KB)
│   │   ├── vitals_entry.html (7.8 KB)
│   │   └── xray_entry.html (7.2 KB)
│   ├── base.html (26.6 KB)
│   └── dashboard.html (33 KB)
├── tests/
│   └── test_portal.py (51.4 KB)
├── .env.example (0.9 KB)
├── .gitignore (1.1 KB)
├── app.py (5.8 KB)
├── config.py (1.5 KB)
├── DESIGN_SYSTEM.md.md (2.4 KB)
├── manage_db.py (1.9 KB)
├── README.md (3.3 KB)
└── requirements.txt (0.1 KB)
```

> Note: `DESIGN_SYSTEM.md.md` has a doubled extension, likely a typo.
