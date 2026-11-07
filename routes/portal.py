import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from database.db import get_db
from services.audit import log_action
from services.workflow import generate_patient_number

portal_bp = Blueprint('portal', __name__, url_prefix='/portal')

@portal_bp.route('/register', methods=['GET', 'POST'])
def register():
    db = get_db()
    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        middle_name = request.form.get('middle_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        gender = request.form.get('gender')
        dob = request.form.get('dob', '').strip()
        passport_number = request.form.get('passport_number', '').strip()
        agency_id = request.form.get('agency_id')
        new_agency_name = request.form.get('new_agency_name', '').strip()
        destination_country = request.form.get('destination_country', '').strip()
        employer = request.form.get('employer', '').strip()
        package_id = request.form.get('package_id')

        # Handle "Add new agency" or custom agency entry
        if agency_id == 'other' or not agency_id:
            if new_agency_name:
                # Check if agency already exists (case-insensitive)
                existing_agency = db.execute(
                    "SELECT id FROM agencies WHERE LOWER(agency_name) = LOWER(?)",
                    (new_agency_name,)
                ).fetchone()
                if existing_agency:
                    agency_id = str(existing_agency['id'])
                else:
                    cursor_agency = db.execute(
                        "INSERT INTO agencies (agency_name, is_active) VALUES (?, 1)",
                        (new_agency_name,)
                    )
                    agency_id = str(cursor_agency.lastrowid)

        # Field validation
        if not first_name or not last_name or not gender or not dob or not agency_id or not package_id or not destination_country or not employer:
            flash('Please complete all required fields.', 'danger')
            agencies = db.execute("SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC").fetchall()
            packages = db.execute("SELECT id, package_name, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC").fetchall()
            return render_template('portal/register.html', agencies=agencies, packages=packages), 400

        if gender not in ('Male', 'Female'):
            flash('Please select a valid gender (Male or Female).', 'danger')
            agencies = db.execute("SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC").fetchall()
            packages = db.execute("SELECT id, package_name, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC").fetchall()
            return render_template('portal/register.html', agencies=agencies, packages=packages), 400

        try:
            datetime.date.fromisoformat(dob)
        except ValueError:
            flash('Please enter a valid Date of Birth (YYYY-MM-DD).', 'danger')
            agencies = db.execute("SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC").fetchall()
            packages = db.execute("SELECT id, package_name, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC").fetchall()
            return render_template('portal/register.html', agencies=agencies, packages=packages), 400

        # Atomic patient insert and encounter creation
        try:
            with db:
                patient_number = generate_patient_number(db)
                cursor = db.execute(
                    """INSERT INTO patients (
                        patient_number, first_name, middle_name, last_name, gender, dob, 
                        passport_number, agency_id, destination_country, employer
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (patient_number, first_name, middle_name, last_name, gender, dob, passport_number, agency_id, destination_country, employer)
                )
                patient_id = cursor.lastrowid

                # Create initial PEME Encounter
                db.execute(
                    """INSERT INTO peme_encounters (patient_id, package_id, workflow_status, payment_status)
                       VALUES (?, ?, 'Not Started', 'Pending')""",
                    (patient_id, package_id)
                )

            log_action('SELF_REGISTER', 'Public Portal', f"Patient {patient_number} ({last_name}, {first_name}) self-registered.")
            flash(f"Registration successful! Your Patient ID is {patient_number}. Please save this ID to verify your status.", "success")
            return redirect(url_for('portal.track_patient', patient_number=patient_number, dob=dob, passport=passport_number))

        except Exception as e:
            flash(f"Registration error: Could not complete intake. Please verify your details.", 'danger')

    agencies = db.execute("SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC").fetchall()
    packages = db.execute("SELECT id, package_name, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC").fetchall()
    return render_template('portal/register.html', agencies=agencies, packages=packages)

@portal_bp.route('/track', methods=['GET', 'POST'])
@portal_bp.route('/track/<patient_number>', methods=['GET', 'POST'])
def track_patient(patient_number=None):
    db = get_db()
    
    # Check if inputs come from route parameter, query string, or POST form
    p_num = patient_number or request.args.get('patient_number') or request.form.get('patient_number', '').strip()
    verify_dob = request.args.get('dob') or request.form.get('dob', '').strip()
    verify_passport = request.args.get('passport') or request.form.get('passport', '').strip()

    if not p_num:
        return render_template('portal/track.html', patient=None, clearance_history=[])

    # Fetch patient record
    patient = db.execute(
        """SELECT p.*, a.agency_name, e.id as encounter_id, e.workflow_status, e.payment_status, e.payer_type, mp.package_name
           FROM patients p
           JOIN agencies a ON p.agency_id = a.id
           JOIN peme_encounters e ON p.id = e.patient_id
           JOIN medical_packages mp ON e.package_id = mp.id
           WHERE p.patient_number = ?
           ORDER BY e.id DESC LIMIT 1""",
        (p_num,)
    ).fetchone()

    if not patient:
        flash('Patient record not found. Please check your Patient ID Number.', 'danger')
        return render_template('portal/track.html', patient=None, clearance_history=[])

    # Enforce two-factor verification (DOB and Passport Number as answered in Question 4.4)
    # If passport is empty in database, check DOB match; if passport exists, check both
    dob_match = (str(patient['dob']) == verify_dob)
    db_pass = str(patient['passport_number'] or '').strip().upper()
    req_pass = verify_passport.strip().upper()
    pass_match = (db_pass == req_pass) if db_pass else True

    is_verified = dob_match and pass_match

    if not is_verified:
        if verify_dob or verify_passport:
            flash('Verification failed: Date of Birth and Passport Number did not match records for this Patient ID.', 'danger')
        return render_template('portal/track.html', patient=None, target_patient_number=p_num, needs_verification=True)

    clearance_history = db.execute(
        """SELECT cl.*, s.station_name, u.full_name as validator_name
           FROM clearance_logs cl
           JOIN stations s ON cl.station_id = s.id
           LEFT JOIN users u ON cl.validated_by = u.id
           WHERE cl.encounter_id = ?
           ORDER BY cl.validated_at ASC""",
        (patient['encounter_id'],)
    ).fetchall()

    return render_template('portal/track.html', patient=patient, clearance_history=clearance_history, is_verified=True)