import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from services.audit import log_action
from services.workflow import generate_patient_number

portal_bp = Blueprint('portal', __name__, url_prefix='/portal')


def _render_register_error(db, message):
    flash(message, 'danger')
    agencies = db.execute("SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC").fetchall()
    packages = db.execute("SELECT id, package_name, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC").fetchall()
    return render_template('portal/register.html', agencies=agencies, packages=packages), 400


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
        agency_id = request.form.get('agency_id', '').strip()
        destination_country = request.form.get('destination_country', '').strip()
        employer = request.form.get('employer', '').strip()
        package_id = request.form.get('package_id', '').strip()

        if agency_id == 'other':
            return _render_register_error(
                db,
                'Please select a registered recruitment agency. Contact clinic admissions to add a new agency.'
            )

        # Field validation
        if not first_name or not last_name or not gender or not dob or not agency_id or not package_id or not destination_country or not employer:
            return _render_register_error(db, 'Please complete all required fields.')

        if gender not in ('Male', 'Female'):
            return _render_register_error(db, 'Please select a valid gender (Male or Female).')

        try:
            dob_date = datetime.date.fromisoformat(dob)
            if dob_date > datetime.date.today():
                return _render_register_error(db, 'Date of Birth cannot be in the future.')
        except ValueError:
            return _render_register_error(db, 'Please enter a valid Date of Birth (YYYY-MM-DD).')

        try:
            agency_id_int = int(agency_id)
            package_id_int = int(package_id)
        except ValueError:
            return _render_register_error(db, 'Invalid agency or medical package selection.')

        valid_agency = db.execute(
            "SELECT id FROM agencies WHERE id = ? AND is_active = 1",
            (agency_id_int,)
        ).fetchone()
        if not valid_agency:
            return _render_register_error(db, 'Selected recruitment agency is not active or does not exist.')

        valid_package = db.execute(
            "SELECT id FROM medical_packages WHERE id = ? AND is_active = 1",
            (package_id_int,)
        ).fetchone()
        if not valid_package:
            return _render_register_error(db, 'Selected medical package is not active or does not exist.')

        # Atomic patient insert and encounter creation
        try:
            with db:
                patient_number = generate_patient_number(db)
                cursor = db.execute(
                    """INSERT INTO patients (
                        patient_number, first_name, middle_name, last_name, gender, dob,
                        passport_number, agency_id, destination_country, employer
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (patient_number, first_name, middle_name, last_name, gender, dob, passport_number, agency_id_int, destination_country, employer)
                )
                patient_id = cursor.lastrowid

                # Create initial PEME Encounter
                db.execute(
                    """INSERT INTO peme_encounters (patient_id, package_id, workflow_status, payment_status)
                       VALUES (?, ?, 'Not Started', 'Pending')""",
                    (patient_id, package_id_int)
                )

            log_action('SELF_REGISTER', 'Public Portal', f"Patient {patient_number} ({last_name}, {first_name}) self-registered.")
            session['portal_verified_patient'] = patient_number
            flash(f"Registration successful! Your Patient ID is {patient_number}. Please save this ID to verify your status.", "success")
            return redirect(url_for('portal.track_patient', patient_number=patient_number))

        except Exception:
            flash("Registration error: Could not complete intake. Please verify your details.", 'danger')

    agencies = db.execute("SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC").fetchall()
    packages = db.execute("SELECT id, package_name, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC").fetchall()
    return render_template('portal/register.html', agencies=agencies, packages=packages)


@portal_bp.route('/track', methods=['GET', 'POST'])
@portal_bp.route('/track/<patient_number>', methods=['GET', 'POST'])
def track_patient(patient_number=None):
    db = get_db()

    # Patient number may come from route, query string, or POST form; DOB/passport only from POST form
    p_num = (patient_number or request.args.get('patient_number') or request.form.get('patient_number', '')).strip()
    verify_dob = request.form.get('dob', '').strip()
    verify_passport = request.form.get('passport', '').strip()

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

    # Allow one-time immediate post-registration view via session token, otherwise require POST verification
    session_verified = (session.pop('portal_verified_patient', None) == p_num)
    if session_verified:
        is_verified = True
    else:
        dob_match = bool(verify_dob) and (str(patient['dob']) == verify_dob)
        db_pass = str(patient['passport_number'] or '').strip().upper()
        req_pass = verify_passport.strip().upper()
        pass_match = (db_pass == req_pass) if db_pass else (req_pass == '')
        is_verified = dob_match and pass_match

    if not is_verified:
        if request.method == 'POST' and (verify_dob or verify_passport):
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
