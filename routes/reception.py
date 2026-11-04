from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required
from services.audit import log_action
from services.workflow import get_encounter_slip_context
from services.barcode import generate_qr_base64

reception_bp = Blueprint('reception', __name__, url_prefix='/reception')

@reception_bp.route('/dashboard')
@login_required
@roles_required('Receptionist', 'Administrator', 'General Manager')
def dashboard():
    db = get_db()
    search_q = request.args.get('q', '').strip()

    sql = """SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
                    p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                    COALESCE(a.agency_name, 'N/A') as agency_name, 
                    COALESCE(mp.package_name, 'N/A') as package_name
             FROM peme_encounters e
             JOIN patients p ON e.patient_id = p.id
             LEFT JOIN agencies a ON p.agency_id = a.id
             LEFT JOIN medical_packages mp ON e.package_id = mp.id
             WHERE e.workflow_status IN ('Not Started', 'Registered')"""
    params = []

    if search_q:
        sql += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?)"
        wildcard = f"%{search_q}%"
        params.extend([wildcard, wildcard, wildcard])

    sql += " ORDER BY e.registered_at ASC"
    encounters = db.execute(sql, tuple(params)).fetchall()

    return render_template('reception/dashboard.html', encounters=encounters, search_q=search_q)


@reception_bp.route('/verify/<int:encounter_id>', methods=['POST'])
@login_required
@roles_required('Receptionist', 'Administrator', 'General Manager')
def verify_patient(encounter_id):
    db = get_db()
    
    encounter = db.execute(
        """SELECT e.id, p.patient_number, p.first_name, p.last_name 
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('reception.dashboard'))

    user_id = session.get('user_id')
    with db:
        db.execute(
            "UPDATE peme_encounters SET workflow_status = 'In Progress' WHERE id = ?",
            (encounter_id,)
        )
        
        reception_station = db.execute("SELECT id FROM stations WHERE station_code = 'RECEPTION'").fetchone()
        if reception_station:
            db.execute(
                """INSERT OR REPLACE INTO clearance_logs (encounter_id, station_id, status, validated_by, remarks)
                   VALUES (?, ?, 'Passed', ?, 'Patient intake and identity verified at reception.')""",
                (encounter_id, reception_station['id'], user_id)
            )

    log_action('VERIFY_INTAKE', 'Reception Station', f"Verified intake for Patient {encounter['patient_number']}.")
    flash(f"Patient {encounter['first_name']} {encounter['last_name']} verified successfully! Routed to examination stations.", "success")
    return redirect(url_for('reception.dashboard'))


# --- Official Printable Slips (Form 004, Form 003, Form 002) ---

@reception_bp.route('/print/clearance/<int:encounter_id>')
@login_required
@roles_required('Receptionist', 'Administrator', 'General Manager', 'Medical Records')
def print_clearance(encounter_id):
    db = get_db()
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('reception.dashboard'))
    
    qr_code_base64 = generate_qr_base64(encounter['patient_number'])
    return render_template('print/route_clearance.html', encounter=encounter, age=age, clearances=clearances, today_str=today_str, qr_code_base64=qr_code_base64)


@reception_bp.route('/print/lab_request/<int:encounter_id>')
@login_required
@roles_required('Receptionist', 'Administrator', 'General Manager', 'Lab Tech', 'Medical Records')
def print_lab_request(encounter_id):
    db = get_db()
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('reception.dashboard'))
    requested_tests = ['urinalysis', 'fecalysis', 'cbc', 'blood_chem', 'alcohol', 'hbsag', 'vdrl', 'hiv']
    return render_template('print/lab_request_slip.html', encounter=encounter, age=age, requested_tests=requested_tests, today_str=today_str)


@reception_bp.route('/print/psych_entry/<int:encounter_id>')
@login_required
@roles_required('Receptionist', 'Administrator', 'General Manager', 'Psychology Staff', 'Medical Records')
def print_psych_entry(encounter_id):
    db = get_db()
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('reception.dashboard'))
    return render_template('print/psych_initial_entry.html', encounter=encounter, age=age, today_str=today_str)
