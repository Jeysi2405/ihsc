PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role_name TEXT UNIQUE NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role_id INTEGER NOT NULL,
    is_active INTEGER DEFAULT 1,
    must_change_password INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (role_id) REFERENCES roles(id)
);

CREATE TABLE IF NOT EXISTS agencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agency_name TEXT UNIQUE NOT NULL,
    contact_person TEXT,
    email TEXT,
    phone TEXT,
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS medical_packages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    package_name TEXT NOT NULL,
    description TEXT,
    price REAL DEFAULT 0.0,
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS stations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    station_code TEXT UNIQUE NOT NULL,
    station_name TEXT NOT NULL,
    sequence_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS package_stations (
    package_id INTEGER NOT NULL,
    station_id INTEGER NOT NULL,
    is_required INTEGER DEFAULT 1,
    PRIMARY KEY (package_id, station_id),
    FOREIGN KEY (package_id) REFERENCES medical_packages(id) ON DELETE CASCADE,
    FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reference_ranges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    station_code TEXT NOT NULL,
    parameter_name TEXT NOT NULL,
    gender TEXT CHECK(gender IN ('Male', 'Female', 'All')) DEFAULT 'All',
    min_value REAL,
    max_value REAL,
    unit TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_number TEXT UNIQUE NOT NULL,
    first_name TEXT NOT NULL,
    middle_name TEXT,
    last_name TEXT NOT NULL,
    gender TEXT NOT NULL CHECK(gender IN ('Male', 'Female')),
    dob DATE NOT NULL,
    passport_number TEXT,
    agency_id INTEGER NOT NULL,
    destination_country TEXT NOT NULL,
    employer TEXT NOT NULL,
    occupation TEXT,
    seafarer_rank TEXT,
    flag_state TEXT,
    civil_status TEXT,
    religion TEXT,
    nationality TEXT DEFAULT 'Filipino',
    place_of_birth TEXT,
    seamans_book_no TEXT,
    contact_number TEXT,
    email_address TEXT,
    permanent_address TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (agency_id) REFERENCES agencies(id)
);

CREATE TABLE IF NOT EXISTS peme_encounters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    package_id INTEGER NOT NULL,
    current_station_id INTEGER,
    workflow_status TEXT NOT NULL CHECK(workflow_status IN (
        'Not Started', 'In Progress', 'Sample Submitted', 'Pending Result', 
        'For Medical Review', 'Completed', 'Awaiting Result Review', 
        'Ready for Release', 'Released', 'Medical Hold'
    )) DEFAULT 'Not Started',
    payment_status TEXT DEFAULT 'Pending',
    payer_type TEXT DEFAULT 'Patient',
    is_locked INTEGER DEFAULT 0,
    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (patient_id) REFERENCES patients(id),
    FOREIGN KEY (package_id) REFERENCES medical_packages(id),
    FOREIGN KEY (current_station_id) REFERENCES stations(id)
);

CREATE TABLE IF NOT EXISTS station_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL,
    station_code TEXT NOT NULL,
    result_data TEXT NOT NULL,
    overall_status TEXT DEFAULT 'Within Range',
    recorded_by INTEGER NOT NULL,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_locked INTEGER DEFAULT 0,
    FOREIGN KEY (encounter_id) REFERENCES peme_encounters(id) ON DELETE CASCADE,
    FOREIGN KEY (recorded_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS clearance_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL,
    station_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('Pending', 'Passed', 'Failed', 'Hold')) DEFAULT 'Pending',
    validated_by INTEGER,
    validated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    remarks TEXT,
    FOREIGN KEY (encounter_id) REFERENCES peme_encounters(id) ON DELETE CASCADE,
    FOREIGN KEY (station_id) REFERENCES stations(id),
    FOREIGN KEY (validated_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS physician_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL UNIQUE,
    physician_id INTEGER NOT NULL,
    fit_status TEXT NOT NULL,
    clinical_findings TEXT,
    recommendations TEXT,
    medical_remarks TEXT,
    signature_data TEXT,
    review_decision TEXT DEFAULT 'Approved',
    validated_at TIMESTAMP,
    reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (encounter_id) REFERENCES peme_encounters(id) ON DELETE CASCADE,
    FOREIGN KEY (physician_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS release_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL UNIQUE,
    released_by INTEGER NOT NULL,
    release_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    release_to TEXT NOT NULL,
    dispatch_channel TEXT DEFAULT 'Personal Release',
    company_email TEXT,
    acknowledgement_notes TEXT,
    FOREIGN KEY (encounter_id) REFERENCES peme_encounters(id) ON DELETE CASCADE,
    FOREIGN KEY (released_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS sequence_counters (
    seq_name TEXT PRIMARY KEY,
    current_val INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action_type TEXT NOT NULL,
    target_module TEXT NOT NULL,
    details TEXT NOT NULL,
    ip_address TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS billing_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL UNIQUE,
    invoice_number TEXT UNIQUE NOT NULL,
    amount REAL NOT NULL,
    discount REAL DEFAULT 0.0,
    amount_paid REAL NOT NULL,
    payment_method TEXT DEFAULT 'Cash',
    official_receipt_number TEXT,
    cashier_id INTEGER,
    payment_status TEXT DEFAULT 'Paid',
    remarks TEXT,
    is_cleared INTEGER DEFAULT 1,
    processed_by INTEGER DEFAULT 1,
    paid_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    receipt_printed INTEGER DEFAULT 0,
    FOREIGN KEY (encounter_id) REFERENCES peme_encounters(id) ON DELETE CASCADE,
    FOREIGN KEY (processed_by) REFERENCES users(id)
);

-- Performance Indexes
CREATE INDEX IF NOT EXISTS idx_patients_number ON patients(patient_number);
CREATE INDEX IF NOT EXISTS idx_patients_passport ON patients(passport_number);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients(last_name, first_name);
CREATE INDEX IF NOT EXISTS idx_encounters_patient ON peme_encounters(patient_id);
CREATE INDEX IF NOT EXISTS idx_encounters_status ON peme_encounters(workflow_status);
CREATE INDEX IF NOT EXISTS idx_encounters_registered ON peme_encounters(registered_at);
CREATE INDEX IF NOT EXISTS idx_encounters_payment ON peme_encounters(payment_status);
CREATE INDEX IF NOT EXISTS idx_station_results_lookup ON station_results(encounter_id, station_code);
CREATE INDEX IF NOT EXISTS idx_station_results_code_time ON station_results(station_code, recorded_at);
CREATE INDEX IF NOT EXISTS idx_clearance_encounter_station ON clearance_logs(encounter_id, station_id);
CREATE INDEX IF NOT EXISTS idx_billing_paid_at ON billing_payments(paid_at);
CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON audit_logs(timestamp);
