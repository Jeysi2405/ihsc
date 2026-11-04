"""
Database seeders for reference data, default credentials, stations, agencies, and lab ranges.
"""
from werkzeug.security import generate_password_hash


def seed_roles_and_admin(db) -> None:
    """Populates standard clinic roles, station sequences, and default staff credentials."""
    roles = [
        ('Administrator', 'Full system management and configuration access'),
        ('Receptionist', 'Information, patient registration, and workflow checking'),
        ('Cashier', 'Payment confirmation and billing clearance'),
        ('Lab Tech', 'Laboratory specimen processing and result recording'),
        ('X-ray Staff', 'Radiology examination and status recording'),
        ('Optical Staff', 'Visual acuity and Ishihara test recording'),
        ('Vital Signs Staff', 'Vital signs and anthropometric measurement recording'),
        ('ECG Staff', 'Electrocardiogram examination recording'),
        ('Audiometry Staff', 'Hearing acuity test recording'),
        ('Dental Staff', 'Dental status and oral examination recording'),
        ('Physician', 'Physical examination, anomaly review, and medical validation'),
        ('Psychology Staff', 'Psychological assessment recording'),
        ('Medical Records', 'Completion verification and certificate release'),
        ('General Manager', 'Management reporting and audit oversight')
    ]

    for role_name, description in roles:
        existing = db.execute("SELECT id FROM roles WHERE role_name = ?", (role_name,)).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO roles (role_name, description) VALUES (?, ?)",
                (role_name, description)
            )

    # Official station sequence (RECEPTION = 0 as intake checkpoint)
    stations = [
        ('RECEPTION', 'Reception Station', 0),
        ('LAB', 'Laboratory Station', 1),
        ('XRAY', 'X-Ray Station', 2),
        ('OPTICAL', 'Optical Station', 3),
        ('VITALS', 'Vital Signs Station', 4),
        ('ECG', 'ECG Station', 5),
        ('AUDIO', 'Audiometry Station', 6),
        ('DENTAL', 'Dental Station', 7),
        ('PHYSICIAN', 'Physical Examination', 8),
        ('PSYCH', 'Psychological Examination', 9)
    ]
    for code, name, seq in stations:
        existing = db.execute("SELECT id FROM stations WHERE station_code = ?", (code,)).fetchone()
        if existing:
            db.execute("UPDATE stations SET sequence_order = ?, station_name = ? WHERE station_code = ?", (seq, name, code))
        else:
            db.execute("INSERT INTO stations (station_code, station_name, sequence_order) VALUES (?, ?, ?)", (code, name, seq))

    # Default Staff Accounts
    default_users = [
        ('admin', 'admin123', 'System Administrator', 'Administrator'),
        ('generalmanager', 'generalmanager123', 'General Manager', 'General Manager'),
        ('receptionist', 'receptionist123', 'Clinic Receptionist', 'Receptionist'),
        ('cashier', 'cashier123', 'Billing Cashier', 'Cashier'),
        ('labtech', 'labtech123', 'Laboratory Technician', 'Lab Tech'),
        ('xray', 'xray123', 'X-Ray Staff', 'X-ray Staff'),
        ('optical', 'optical123', 'Optical Staff', 'Optical Staff'),
        ('vitals', 'vitals123', 'Vital Signs Staff', 'Vital Signs Staff'),
        ('ecg', 'ecg123', 'ECG Staff', 'ECG Staff'),
        ('audiometry', 'audiometry123', 'Audiometry Staff', 'Audiometry Staff'),
        ('dental', 'dental123', 'Dental Staff', 'Dental Staff'),
        ('physician', 'physician123', 'Attending Physician', 'Physician'),
        ('psychology', 'psychology123', 'Psychology Staff', 'Psychology Staff'),
        ('records', 'records123', 'Medical Records Staff', 'Medical Records')
    ]

    for uname, pwd, fname, rolename in default_users:
        r_row = db.execute("SELECT id FROM roles WHERE role_name = ?", (rolename,)).fetchone()
        if r_row:
            existing_user = db.execute("SELECT id FROM users WHERE username = ?", (uname,)).fetchone()
            if not existing_user:
                db.execute(
                    """INSERT INTO users (username, password_hash, full_name, role_id, is_active, must_change_password)
                       VALUES (?, ?, ?, ?, 1, 1)""",
                    (uname, generate_password_hash(pwd), fname, r_row['id'])
                )


def seed_agencies_and_packages(db) -> None:
    """Seeds default maritime and landbased recruitment agencies and medical packages."""
    agencies = [
        ('ATLANTIC MARITIME AGENCY', 'Capt. Rodrigo Santos', 'atlantic@maritime.ph', '+63 2 8521 1234'),
        ('GLOBAL LANDBASED RECRUITMENT INC.', 'Maria Corazon', 'info@globallandbased.com', '+63 2 8888 5678'),
        ('PACIFIC SEAFARERS CORP.', 'Engr. Manuel Gomez', 'crewing@pacificseafarers.ph', '+63 2 8333 9999')
    ]
    for name, contact, email, phone in agencies:
        existing = db.execute("SELECT id FROM agencies WHERE agency_name = ?", (name,)).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO agencies (agency_name, contact_person, email, phone) VALUES (?, ?, ?, ?)",
                (name, contact, email, phone)
            )

    packages = [
        ('Landbased Overseas Medical Package', 'DOH Approved Package for Landbased Overseas Workers (Form 005B)', 3500.00),
        ('Seabased / Local Maritime Package', 'DOH Accredited Package for Seafarers & Local Maritime Workers (Form 005A)', 4200.00)
    ]
    for pkg_name, desc, price in packages:
        existing = db.execute("SELECT id FROM medical_packages WHERE package_name = ?", (pkg_name,)).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO medical_packages (package_name, description, price) VALUES (?, ?, ?)",
                (pkg_name, desc, price)
            )

    pkgs = db.execute("SELECT id FROM medical_packages").fetchall()
    stns = db.execute("SELECT id FROM stations WHERE station_code != 'RECEPTION'").fetchall()
    for p in pkgs:
        for s in stns:
            existing_ps = db.execute("SELECT package_id FROM package_stations WHERE package_id = ? AND station_id = ?", (p['id'], s['id'])).fetchone()
            if not existing_ps:
                db.execute(
                    "INSERT INTO package_stations (package_id, station_id, is_required) VALUES (?, ?, 1)",
                    (p['id'], s['id'])
                )


def seed_reference_ranges(db) -> None:
    """Populates standard laboratory biological reference ranges."""
    ranges = [
        ('LAB', 'Hemoglobin', 'Male', 140.0, 180.0, 'g/dL'),
        ('LAB', 'Hemoglobin', 'Female', 120.0, 160.0, 'g/dL'),
        ('LAB', 'Hematocrit', 'Male', 40.0, 54.0, '%'),
        ('LAB', 'Hematocrit', 'Female', 36.0, 47.0, '%'),
        ('LAB', 'Erythrocyte count', 'Male', 4.5, 6.0, '10^12/L'),
        ('LAB', 'Erythrocyte count', 'Female', 4.0, 5.5, '10^12/L'),
        ('LAB', 'Leucocyte count', 'All', 4.5, 11.0, '10^9/L'),
        ('LAB', 'Platelet count', 'All', 150.0, 400.0, '10^9/L'),
        ('LAB', 'Erythrocyte sed. Rate', 'Male', 0.0, 15.0, 'mm/hr'),
        ('LAB', 'Erythrocyte sed. Rate', 'Female', 0.0, 20.0, 'mm/hr'),
        ('LAB', 'Bleeding Time', 'All', 1.0, 7.0, 'mins'),
        ('LAB', 'Clotting Time', 'All', 3.0, 6.0, 'mins'),
        ('LAB', 'Neutrophils', 'All', 0.51, 0.67, 'ratio'),
        ('LAB', 'Lymphocytes', 'All', 0.21, 0.35, 'ratio'),
        ('LAB', 'Eosinophils', 'All', 0.00, 0.07, 'ratio'),
        ('LAB', 'Monocytes', 'All', 0.02, 0.06, 'ratio'),
        ('LAB', 'Basophils', 'All', 0.00, 0.04, 'ratio'),
        ('LAB', 'Stabs', 'All', 0.00, 0.05, 'ratio'),
        ('LAB', 'BUN', 'All', 1.66, 8.30, 'mmol/L'),
        ('LAB', 'CREATININE', 'All', 62.0, 124.0, 'umol/L'),
        ('LAB', 'SGOT (AST)', 'Male', 0.0, 42.0, 'U/L'),
        ('LAB', 'SGOT (AST)', 'Female', 0.0, 32.0, 'U/L'),
        ('LAB', 'SGPT (ALT)', 'Male', 0.0, 42.0, 'U/L'),
        ('LAB', 'SGPT (ALT)', 'Female', 0.0, 32.0, 'U/L'),
        ('LAB', 'FBS', 'All', 4.20, 6.40, 'mmol/L'),
        ('LAB', 'Uric Acid', 'All', 143.0, 417.0, 'umol/L'),
        ('LAB', 'Cholesterol', 'All', 3.62, 5.20, 'mmol/L'),
        ('LAB', 'Triglyceride', 'All', 0.40, 1.86, 'mmol/L'),
        ('LAB', 'HDL', 'All', 1.56, 10.0, 'mmol/L'),
        ('LAB', 'LDL', 'All', 0.00, 2.87, 'mmol/L'),
        ('LAB', 'VLDL', 'All', 0.00, 0.77, 'mmol/L'),
    ]
    for station_code, param, gender, min_val, max_val, unit in ranges:
        existing = db.execute(
            "SELECT id FROM reference_ranges WHERE station_code = ? AND parameter_name = ? AND gender = ?",
            (station_code, param, gender)
        ).fetchone()
        if not existing:
            db.execute(
                """INSERT INTO reference_ranges (station_code, parameter_name, gender, min_value, max_value, unit)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (station_code, param, gender, min_val, max_val, unit)
            )
