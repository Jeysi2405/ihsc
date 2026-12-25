import json
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required, get_role_landing_url
from routes.billing import (
    CLEARANCE_PRINT_ROLES,
    LAB_REQUEST_PRINT_ROLES,
    PSYCH_ENTRY_PRINT_ROLES,
    render_clearance_slip,
    render_lab_request_slip,
    render_psych_entry_slip,
)
from services.lab import evaluate_lab_results
from services.crypto import encrypt_sensitive_dict, decrypt_sensitive_dict
from services.workflow import (
    STATION_ROLE_PERMISSIONS,
    are_all_prerequisite_stations_completed,
    batch_get_station_unlock_statuses,
    is_station_unlocked,
)
from services.audit import log_action

station_bp = Blueprint('station', __name__, url_prefix='/station')


def _safe_json_loads(raw_text):
    if not raw_text:
        return {}
    try:
        return json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        return {}


def _upsert_clearance_log(db, encounter_id, station_id, status, user_id, remarks):
    existing = db.execute(
        "SELECT id FROM clearance_logs WHERE encounter_id = ? AND station_id = ? ORDER BY id DESC LIMIT 1",
        (encounter_id, station_id)
    ).fetchone()
    if existing:
        db.execute(
            """UPDATE clearance_logs
               SET status = ?, validated_by = ?, remarks = ?, validated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (status, user_id, remarks, existing['id'])
        )
    else:
        db.execute(
            """INSERT INTO clearance_logs (encounter_id, station_id, status, validated_by, remarks)
               VALUES (?, ?, ?, ?, ?)""",
            (encounter_id, station_id, status, user_id, remarks)
        )

# Laboratory Workstation Queue
@station_bp.route('/lab')
@login_required
@roles_required('Lab Tech', 'Administrator', 'Physician', 'General Manager')
def lab_queue():
    db = get_db()
    search_q = request.args.get('q', '').strip()

    base_query = """SELECT e.id as encounter_id, e.workflow_status, e.registered_at, e.payment_status, e.payer_type,
                      p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                      COALESCE(a.agency_name, 'N/A') as agency_name, 
                      COALESCE(mp.package_name, 'N/A') as package_name,
                      sr.overall_status as lab_status,
                      (SELECT cl.status FROM clearance_logs cl 
                       JOIN stations s ON cl.station_id = s.id 
                       WHERE cl.encounter_id = e.id AND s.station_code = 'LAB'
                       ORDER BY cl.id DESC LIMIT 1) as lab_clearance_status
               FROM peme_encounters e
               JOIN patients p ON e.patient_id = p.id
               LEFT JOIN agencies a ON p.agency_id = a.id
               LEFT JOIN medical_packages mp ON e.package_id = mp.id
               LEFT JOIN station_results sr ON (sr.encounter_id = e.id AND sr.station_code = 'LAB')
               WHERE e.workflow_status IN ('In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review')"""

    if search_q:
        encounters_raw = db.execute(
            base_query + """ AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?)
               ORDER BY e.registered_at ASC""",
            (f"%{search_q}%", f"%{search_q}%", f"%{search_q}%")
        ).fetchall()
    else:
        encounters_raw = db.execute(
            base_query + " ORDER BY e.registered_at ASC"
        ).fetchall()

    unlock_statuses = batch_get_station_unlock_statuses(db, encounters_raw, 'LAB')
    encounters = []
    for row in encounters_raw:
        item = dict(row)
        unlocked, lock_reason = unlock_statuses.get(row['encounter_id'], (True, ""))
        item['is_unlocked'] = unlocked
        item['is_locked'] = not unlocked
        item['lock_reason'] = lock_reason
        item['has_submitted_sample'] = bool(
            item.get('lab_clearance_status') or 
            item.get('workflow_status') in ('Sample Submitted', 'Pending Result', 'For Medical Review', 'Completed') or
            item.get('lab_status')
        )
        encounters.append(item)

    return render_template('station/lab_queue.html', encounters=encounters, search_q=search_q)


# Quick Specimen Reception Action (Validates specimen collection immediately)
@station_bp.route('/lab/receive_specimen/<int:encounter_id>', methods=['POST'])
@login_required
@roles_required('Lab Tech', 'Administrator', 'Physician', 'General Manager')
def receive_specimen(encounter_id):
    db = get_db()
    encounter = db.execute(
        """SELECT e.id, e.workflow_status, p.patient_number, p.first_name, p.last_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('station.lab_queue'))

    unlocked, lock_reason = is_station_unlocked(db, encounter_id, 'LAB')
    if not unlocked:
        flash(f"Access Denied: {lock_reason}", "danger")
        return redirect(url_for('station.lab_queue'))

    if encounter['workflow_status'] in ('Ready for Release', 'Completed', 'Released'):
        flash("Cannot receive specimen for a finalized or released encounter.", "danger")
        return redirect(url_for('station.lab_queue'))

    user_id = session.get('user_id')
    lab_station = db.execute("SELECT id FROM stations WHERE station_code = 'LAB'").fetchone()

    with db:
        if lab_station:
            existing_clearance = db.execute(
                """SELECT id FROM clearance_logs 
                   WHERE encounter_id = ? AND station_id = ?""",
                (encounter_id, lab_station['id'])
            ).fetchone()

            if not existing_clearance:
                db.execute(
                    """INSERT INTO clearance_logs (encounter_id, station_id, status, validated_by, remarks)
                       VALUES (?, ?, 'Pending', ?, 'Laboratory specimen collected and received. Results pending analysis.')""",
                    (encounter_id, lab_station['id'], user_id)
                )

        if encounter['workflow_status'] == 'In Progress':
            db.execute(
                "UPDATE peme_encounters SET workflow_status = 'Sample Submitted' WHERE id = ?",
                (encounter_id,)
            )

    log_action('RECEIVE_LAB_SPECIMEN', 'Lab Station', f"Specimen received and logged for Patient {encounter['patient_number']}.")
    flash(f"Specimen for Patient {encounter['first_name']} {encounter['last_name']} marked as received. Route clearance validated!", "success")
    return redirect(url_for('station.lab_queue'))


# Laboratory Result Entry (Form 007)
@station_bp.route('/lab/entry/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Lab Tech', 'Administrator', 'Physician')
def lab_entry(encounter_id):
    db = get_db()
    encounter = db.execute(
        """SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
                  p.*, 
                  COALESCE(a.agency_name, 'N/A') as agency_name, 
                  COALESCE(mp.package_name, 'N/A') as package_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash('Patient encounter not found.', 'danger')
        return redirect(url_for('station.lab_queue'))

    unlocked, lock_reason = is_station_unlocked(db, encounter_id, 'LAB')
    if not unlocked:
        flash(f"Access Denied: {lock_reason}", 'danger')
        return redirect(url_for('station.lab_queue'))

    ref_ranges = db.execute(
        """SELECT parameter_name, min_value, max_value, unit, gender
           FROM reference_ranges
           WHERE station_code = 'LAB' AND gender IN (?, 'All')
           ORDER BY CASE WHEN gender = 'All' THEN 0 ELSE 1 END ASC""",
        (encounter['gender'],)
    ).fetchall()
    
    ref_bounds = {r['parameter_name']: {'min': r['min_value'], 'max': r['max_value'], 'unit': r['unit']} for r in ref_ranges}

    existing_result = db.execute(
        "SELECT * FROM station_results WHERE encounter_id = ? AND station_code = 'LAB'",
        (encounter_id,)
    ).fetchone()

    result_data = decrypt_sensitive_dict(_safe_json_loads(existing_result['result_data'])) if existing_result else {}

    if request.method == 'POST':
        form_data = request.form.to_dict()
        form_data.pop('csrf_token', None)
        overall_status, flagged, _ = evaluate_lab_results(db, encounter['gender'], form_data)
        json_payload = json.dumps(encrypt_sensitive_dict(form_data))
        user_id = session.get('user_id')

        if (existing_result and existing_result['is_locked']) or encounter['workflow_status'] in ('Ready for Release', 'Completed', 'Released'):
            flash('This laboratory record is locked and cannot be modified.', 'danger')
            return redirect(url_for('station.lab_entry', encounter_id=encounter_id))

        was_returned = bool(existing_result and existing_result['overall_status'] == 'Needs Correction')
        has_return_review = bool(db.execute(
            "SELECT 1 FROM physician_reviews WHERE encounter_id = ? AND review_decision = 'Returned for Correction' LIMIT 1",
            (encounter_id,)
        ).fetchone())

        with db:
            if existing_result:
                db.execute(
                    """UPDATE station_results 
                       SET result_data = ?, overall_status = ?, recorded_by = ?, recorded_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (json_payload, overall_status, user_id, existing_result['id'])
                )
                action_code = 'UPDATE_LAB_RESULT'
            else:
                db.execute(
                    """INSERT INTO station_results (encounter_id, station_code, result_data, overall_status, recorded_by)
                       VALUES (?, 'LAB', ?, ?, ?)""",
                    (encounter_id, json_payload, overall_status, user_id)
                )
                action_code = 'CREATE_LAB_RESULT'

            lab_station = db.execute("SELECT id FROM stations WHERE station_code = 'LAB'").fetchone()
            if lab_station:
                cl_status = 'Passed' if overall_status == 'Within Range' else 'Hold'
                cl_remarks = f"Flagged: {', '.join(flagged)}" if flagged else "All parameters normal"
                _upsert_clearance_log(db, encounter_id, lab_station['id'], cl_status, user_id, cl_remarks)

            pending_corrections = db.execute(
                "SELECT 1 FROM station_results WHERE encounter_id = ? AND overall_status = 'Needs Correction' LIMIT 1",
                (encounter_id,)
            ).fetchone()
            prereqs_done, _ = are_all_prerequisite_stations_completed(db, encounter_id)
            if (was_returned or has_return_review) and not pending_corrections and prereqs_done:
                db.execute("UPDATE peme_encounters SET workflow_status = 'Awaiting Result Review' WHERE id = ?", (encounter_id,))
            elif encounter['workflow_status'] in ('In Progress', 'Sample Submitted'):
                db.execute("UPDATE peme_encounters SET workflow_status = 'Pending Result' WHERE id = ?", (encounter_id,))

        log_action(action_code, 'Lab Station', f"Recorded Form 007 results for Patient {encounter['patient_number']}.")
        flash("Laboratory results saved successfully.", 'success')
        return redirect(url_for('station.lab_queue'))

    return render_template('station/lab_entry.html', encounter=encounter, result_data=result_data, ref_bounds=ref_bounds)

# Official Form Printing Dispatcher for 13 IHSC Forms
FORM_INFO_MAP = {
    'form007': ('print/lab_form007.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'lab': ('print/lab_form007.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'form008': ('print/hiv_form008.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'hiv': ('print/hiv_form008.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'form009': ('print/fecalysis_form009.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'fecalysis': ('print/fecalysis_form009.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form010': ('print/serology_form010.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'serology': ('print/serology_form010.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'form011': ('print/urinalysis_form011.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'urinalysis': ('print/urinalysis_form011.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form012': ('print/hematology_form012.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'hematology': ('print/hematology_form012.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form013': ('print/microbiology_form013.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'microbiology': ('print/microbiology_form013.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form014': ('print/blood_chem_form014.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'blood_chem': ('print/blood_chem_form014.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form015': ('print/alcohol_form015.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'alcohol': ('print/alcohol_form015.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form016': ('print/hepatitis_form016.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'hepatitis': ('print/hepatitis_form016.html', 'LAB', ['Lab Tech', 'Physician', 'Administrator']),
    'form018': ('print/pregnancy_form018.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'pregnancy': ('print/pregnancy_form018.html', 'LAB', ['Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form020': ('print/xray_form020.html', 'XRAY', ['X-ray Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'xray': ('print/xray_form020.html', 'XRAY', ['X-ray Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'form022': ('print/audiometry_form022.html', 'AUDIO', ['Audiometry Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
    'audio': ('print/audiometry_form022.html', 'AUDIO', ['Audiometry Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records']),
}

@station_bp.route('/print/form/<form_code>/<int:encounter_id>')
@station_bp.route('/print/<form_code>/<int:encounter_id>')
@login_required
def print_official_form(form_code, encounter_id):
    normalized_code = form_code.lower()
    config = FORM_INFO_MAP.get(normalized_code)
    if not config:
        flash(f"Requested official form '{form_code}' not recognized.", "danger")
        return redirect(url_for('dashboard'))

    template_file, station_code, allowed_roles = config
    user_role = session.get('role_name')
    if user_role not in allowed_roles:
        flash(f"Unauthorized: Access to {form_code.upper()} printout requires {', '.join(allowed_roles)}.", "danger")
        return redirect(get_role_landing_url(user_role))

    db = get_db()
    from services.workflow import get_encounter_slip_context
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('dashboard'))

    st_res = db.execute(
        "SELECT * FROM station_results WHERE encounter_id = ? AND station_code = ?",
        (encounter_id, station_code)
    ).fetchone()
    result = decrypt_sensitive_dict(_safe_json_loads(st_res['result_data'])) if st_res else {}
    overall_status = st_res['overall_status'] if st_res else 'Pending'

    log_action('PRINT_OFFICIAL_FORM', 'Official Form Printout', f"Printed {form_code.upper()} ({station_code}) for Encounter #{encounter_id} ({encounter['patient_number']}).")

    return render_template(
        template_file,
        encounter=encounter,
        age=age,
        result=result,
        overall_status=overall_status,
        today_str=today_str
    )

@station_bp.route('/print/lab_form/<int:encounter_id>')
@station_bp.route('/print/form007/<int:encounter_id>')
@login_required
def print_lab_form(encounter_id):
    return print_official_form('form007', encounter_id)
@station_bp.route('/print/clearance/<int:encounter_id>')
@login_required
@roles_required(*CLEARANCE_PRINT_ROLES)
def print_clearance(encounter_id):
    return render_clearance_slip(encounter_id, url_for('station.lab_queue'))

@station_bp.route('/print/lab_request/<int:encounter_id>')
@login_required
@roles_required(*LAB_REQUEST_PRINT_ROLES)
def print_lab_request(encounter_id):
    return render_lab_request_slip(encounter_id, url_for('station.lab_queue'))

@station_bp.route('/print/psych_entry/<int:encounter_id>')
@login_required
@roles_required(*PSYCH_ENTRY_PRINT_ROLES)
def print_psych_entry(encounter_id):
    return render_psych_entry_slip(encounter_id, url_for('station.station_queue', station_code='PSYCH'))


# Generic Station Queue Dispatcher
@station_bp.route('/queue/<station_code>')
@login_required
def station_queue(station_code):
    db = get_db()
    st_code = (station_code or '').strip().upper()
    
    if st_code == 'LAB':
        return redirect(url_for('station.lab_queue', q=request.args.get('q', '')))

    if st_code == 'RECEPTION':
        return redirect(url_for('records.queue', q=request.args.get('q', '')))
    
    # Strictly handle PE/PHYSICIAN alias vs other stations
    if st_code in ['PE', 'PHYSICIAN']:
        station_info = db.execute("SELECT * FROM stations WHERE station_code IN ('PE', 'PHYSICIAN')").fetchone()
    else:
        station_info = db.execute("SELECT * FROM stations WHERE station_code = ?", (st_code,)).fetchone()

    if not station_info:
        flash("Invalid station workstation requested.", "danger")
        return redirect(url_for('dashboard'))

    search_q = request.args.get('q', '').strip()
    actual_code = station_info['station_code']
    role_name = session.get('role_name')
    allowed = STATION_ROLE_PERMISSIONS.get(actual_code, set())
    if role_name not in allowed:
        flash('Access denied. You do not have permission to access this workstation.', 'danger')
        return redirect(get_role_landing_url(role_name))
    
    query = """
        SELECT e.id as encounter_id, e.workflow_status, e.registered_at, e.payment_status, e.payer_type,
               p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
               COALESCE(a.agency_name, 'N/A') as agency_name, 
               COALESCE(mp.package_name, 'N/A') as package_name,
               sr.overall_status as station_result_status
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        LEFT JOIN agencies a ON p.agency_id = a.id
        LEFT JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN station_results sr ON (sr.encounter_id = e.id AND sr.station_code = ?)
        WHERE e.workflow_status IN ('In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review')
    """
    
    if search_q:
        query += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?)"
        encounters_raw = db.execute(query + " ORDER BY e.registered_at ASC", (actual_code, f"%{search_q}%", f"%{search_q}%", f"%{search_q}%")).fetchall()
    else:
        encounters_raw = db.execute(query + " ORDER BY e.registered_at ASC", (actual_code,)).fetchall()

    unlock_statuses = batch_get_station_unlock_statuses(db, encounters_raw, actual_code)
    encounters = []
    for row in encounters_raw:
        item = dict(row)
        unlocked, lock_reason = unlock_statuses.get(row['encounter_id'], (True, ""))
        item['is_unlocked'] = unlocked
        item['is_locked'] = not unlocked
        item['lock_reason'] = lock_reason
        encounters.append(item)

    return render_template('station/generic_queue.html', encounters=encounters, station=station_info, search_q=search_q)

# Station Records & Examination History
@station_bp.route('/records/<station_code>')
@login_required
def station_records(station_code):
    db = get_db()
    st_code = (station_code or '').strip().upper()

    if st_code == 'LAB':
        return redirect(url_for('station.lab_records', q=request.args.get('q', ''), status=request.args.get('status', '')))

    if st_code in ['PE', 'PHYSICIAN']:
        station_info = db.execute("SELECT * FROM stations WHERE station_code IN ('PE', 'PHYSICIAN')").fetchone()
    else:
        station_info = db.execute("SELECT * FROM stations WHERE station_code = ?", (st_code,)).fetchone()

    if not station_info:
        flash("Invalid station requested.", "danger")
        return redirect(url_for('dashboard'))

    actual_code = station_info['station_code']
    role_name = session.get('role_name')
    allowed = STATION_ROLE_PERMISSIONS.get(actual_code, set())
    if role_name not in allowed:
        flash('Access denied. You do not have permission to access this workstation records.', 'danger')
        return redirect(get_role_landing_url(role_name))
    search_q = request.args.get('q', '').strip()
    status_filter = request.args.get('status', '').strip()

    base_query = """
        SELECT sr.id as result_id, sr.encounter_id, sr.station_code, sr.overall_status as station_result_status,
               sr.recorded_at, sr.is_locked,
               e.workflow_status, e.registered_at,
               p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
               COALESCE(a.agency_name, 'N/A') as agency_name,
               COALESCE(mp.package_name, 'N/A') as package_name,
               COALESCE(u.full_name, 'Clinic Staff') as recorded_by_name
        FROM station_results sr
        JOIN peme_encounters e ON sr.encounter_id = e.id
        JOIN patients p ON e.patient_id = p.id
        LEFT JOIN agencies a ON p.agency_id = a.id
        LEFT JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN users u ON sr.recorded_by = u.id
        WHERE sr.station_code = ?
    """
    params = [actual_code]

    if status_filter:
        if status_filter == 'Within Range':
            base_query += " AND sr.overall_status IN ('Within Range', 'Normal', 'Passed')"
        elif status_filter == 'Flagged':
            base_query += " AND sr.overall_status NOT IN ('Within Range', 'Normal', 'Passed')"

    if search_q:
        base_query += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ? OR a.agency_name LIKE ?)"
        params.extend([f"%{search_q}%", f"%{search_q}%", f"%{search_q}%", f"%{search_q}%"])

    base_query += " ORDER BY sr.recorded_at DESC"
    records = db.execute(base_query, tuple(params)).fetchall()

    return render_template(
        'station/station_records.html',
        records=records,
        station=station_info,
        search_q=search_q,
        status_filter=status_filter,
        is_lab=False
    )


@station_bp.route('/lab/records')
@login_required
@roles_required('Lab Tech', 'Administrator', 'Physician', 'General Manager')
def lab_records():
    db = get_db()
    station_info = db.execute("SELECT * FROM stations WHERE station_code = 'LAB'").fetchone() or {'station_code': 'LAB', 'station_name': 'Laboratory Station'}
    search_q = request.args.get('q', '').strip()
    status_filter = request.args.get('status', '').strip()

    base_query = """
        SELECT sr.id as result_id, sr.encounter_id, sr.station_code, sr.overall_status as station_result_status,
               sr.recorded_at, sr.is_locked,
               e.workflow_status, e.registered_at,
               p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
               COALESCE(a.agency_name, 'N/A') as agency_name,
               COALESCE(mp.package_name, 'N/A') as package_name,
               COALESCE(u.full_name, 'Lab Staff') as recorded_by_name
        FROM station_results sr
        JOIN peme_encounters e ON sr.encounter_id = e.id
        JOIN patients p ON e.patient_id = p.id
        LEFT JOIN agencies a ON p.agency_id = a.id
        LEFT JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN users u ON sr.recorded_by = u.id
        WHERE sr.station_code = 'LAB'
    """
    params = []

    if status_filter:
        if status_filter == 'Within Range':
            base_query += " AND sr.overall_status IN ('Within Range', 'Normal', 'Passed')"
        elif status_filter == 'Flagged':
            base_query += " AND sr.overall_status NOT IN ('Within Range', 'Normal', 'Passed')"

    if search_q:
        base_query += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ? OR a.agency_name LIKE ?)"
        params.extend([f"%{search_q}%", f"%{search_q}%", f"%{search_q}%", f"%{search_q}%"])

    base_query += " ORDER BY sr.recorded_at DESC"
    records = db.execute(base_query, tuple(params)).fetchall()

    return render_template(
        'station/station_records.html',
        records=records,
        station=station_info,
        search_q=search_q,
        status_filter=status_filter,
        is_lab=True
    )


# Universal Examination Entry Dispatcher
@station_bp.route('/enter/<station_code>/<int:encounter_id>')
@login_required
def enter_exam(station_code, encounter_id):
    st_code = station_code.upper()
    endpoint_map = {
        'XRAY': 'station.xray_entry',
        'OPTICAL': 'station.optical_entry',
        'VITALS': 'station.vitals_entry',
        'ECG': 'station.ecg_entry',
        'AUDIO': 'station.audio_entry',
        'DENTAL': 'station.dental_entry',
        'PHYSICIAN': 'station.physical_entry',
        'PE': 'station.physical_entry',
        'PSYCH': 'station.psych_entry',
        'LAB': 'station.lab_entry'
    }
    target = endpoint_map.get(st_code)
    if target:
        return redirect(url_for(target, encounter_id=encounter_id))
    flash("Station examination route not found.", "danger")
    return redirect(url_for('dashboard'))

# Helper Function para sa Station Result Submissions
def handle_station_submission(encounter_id, station_code, redirect_route, template_file, allowed_roles):
    db = get_db()
    st_code = station_code.upper()
    
    if st_code in ['PE', 'PHYSICIAN']:
        stn_db = db.execute("SELECT station_code FROM stations WHERE station_code IN ('PE', 'PHYSICIAN')").fetchone()
        actual_code = stn_db['station_code'] if stn_db else 'PE'
    else:
        actual_code = st_code

    unlocked, lock_reason = is_station_unlocked(db, encounter_id, actual_code)
    if not unlocked:
        flash(f"Access Denied: {lock_reason}", "danger")
        return redirect(url_for('station.station_queue', station_code=actual_code))

    encounter = db.execute(
        """SELECT e.id as encounter_id, e.workflow_status, p.*, 
                  COALESCE(a.agency_name, 'N/A') as agency_name, 
                  COALESCE(mp.package_name, 'N/A') as package_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('station.station_queue', station_code=actual_code))

    existing_res = db.execute(
        "SELECT * FROM station_results WHERE encounter_id = ? AND station_code = ?", 
        (encounter_id, actual_code)
    ).fetchone()
    
    result_data = decrypt_sensitive_dict(_safe_json_loads(existing_res['result_data'])) if existing_res else {}

    if request.method == 'POST':
        form_data = request.form.to_dict()
        form_data.pop('csrf_token', None)
        overall_status = form_data.get('overall_status', 'Within Range')
        json_payload = json.dumps(encrypt_sensitive_dict(form_data))
        user_id = session.get('user_id')

        if (existing_res and existing_res['is_locked']) or encounter['workflow_status'] in ('Ready for Release', 'Completed', 'Released'):
            flash(f"This {actual_code} examination record is locked and cannot be modified.", "danger")
            return redirect(url_for('station.station_queue', station_code=actual_code))

        was_returned = bool(existing_res and existing_res['overall_status'] == 'Needs Correction')
        has_return_review = bool(db.execute(
            "SELECT 1 FROM physician_reviews WHERE encounter_id = ? AND review_decision = 'Returned for Correction' LIMIT 1",
            (encounter_id,)
        ).fetchone())

        with db:
            if existing_res:
                db.execute(
                    """UPDATE station_results 
                       SET result_data = ?, overall_status = ?, recorded_by = ?, recorded_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (json_payload, overall_status, user_id, existing_res['id'])
                )
            else:
                db.execute(
                    """INSERT INTO station_results (encounter_id, station_code, result_data, overall_status, recorded_by)
                       VALUES (?, ?, ?, ?, ?)""",
                    (encounter_id, actual_code, json_payload, overall_status, user_id)
                )

            # Log clearance
            stn = db.execute("SELECT id FROM stations WHERE station_code = ?", (actual_code,)).fetchone()
            if stn:
                cl_status = 'Passed' if overall_status == 'Within Range' else 'Hold'
                _upsert_clearance_log(db, encounter_id, stn['id'], cl_status, user_id, f"Station {actual_code} result logged.")

            pending_corrections = db.execute(
                "SELECT 1 FROM station_results WHERE encounter_id = ? AND overall_status = 'Needs Correction' LIMIT 1",
                (encounter_id,)
            ).fetchone()
            prereqs_done, _ = are_all_prerequisite_stations_completed(db, encounter_id)
            if actual_code in ['PSYCH', 'PE', 'PHYSICIAN'] or (
                (was_returned or has_return_review) and not pending_corrections and prereqs_done
            ):
                db.execute("UPDATE peme_encounters SET workflow_status = 'Awaiting Result Review' WHERE id = ?", (encounter_id,))

        log_action(f'SAVE_{actual_code}_RESULT', 'Station Workstation', f"Logged {actual_code} examination for Patient {encounter['patient_number']}.")
        flash(f"{actual_code} examination recorded successfully.", "success")
        return redirect(url_for('station.station_queue', station_code=actual_code))

    return render_template(template_file, encounter=encounter, result_data=result_data, station_code=actual_code)

# Individual Station Form Entry Routes
@station_bp.route('/xray/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('X-ray Staff', 'Administrator', 'Physician', 'General Manager')
def xray_entry(encounter_id):
    return handle_station_submission(encounter_id, 'XRAY', 'station.station_queue', 'station/xray_entry.html', ['X-ray Staff', 'Administrator', 'Physician', 'General Manager'])

@station_bp.route('/optical/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Optical Staff', 'Administrator', 'Physician', 'General Manager')
def optical_entry(encounter_id):
    return handle_station_submission(encounter_id, 'OPTICAL', 'station.station_queue', 'station/optical_entry.html', ['Optical Staff', 'Administrator', 'Physician', 'General Manager'])

@station_bp.route('/vitals/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Vital Signs Staff', 'Administrator', 'Physician', 'General Manager')
def vitals_entry(encounter_id):
    return handle_station_submission(encounter_id, 'VITALS', 'station.station_queue', 'station/vitals_entry.html', ['Vital Signs Staff', 'Administrator', 'Physician', 'General Manager'])

@station_bp.route('/ecg/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('ECG Staff', 'Administrator', 'Physician', 'General Manager')
def ecg_entry(encounter_id):
    return handle_station_submission(encounter_id, 'ECG', 'station.station_queue', 'station/ecg_entry.html', ['ECG Staff', 'Administrator', 'Physician', 'General Manager'])

@station_bp.route('/audio/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Audiometry Staff', 'Administrator', 'Physician', 'General Manager')
def audio_entry(encounter_id):
    return handle_station_submission(encounter_id, 'AUDIO', 'station.station_queue', 'station/audio_entry.html', ['Audiometry Staff', 'Administrator', 'Physician', 'General Manager'])

@station_bp.route('/dental/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Dental Staff', 'Administrator', 'Physician', 'General Manager')
def dental_entry(encounter_id):
    return handle_station_submission(encounter_id, 'DENTAL', 'station.station_queue', 'station/dental_entry.html', ['Dental Staff', 'Administrator', 'Physician', 'General Manager'])

@station_bp.route('/physical/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Physician', 'Administrator', 'General Manager')
def physical_entry(encounter_id):
    db = get_db()
    stn = db.execute("SELECT station_code FROM stations WHERE station_code IN ('PE', 'PHYSICIAN')").fetchone()
    code = stn['station_code'] if stn else 'PE'
    return handle_station_submission(encounter_id, code, 'station.station_queue', 'station/physical_entry.html', ['Physician', 'Administrator', 'General Manager'])

@station_bp.route('/psych/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Psychology Staff', 'Administrator', 'Physician', 'General Manager')
def psych_entry(encounter_id):
    return handle_station_submission(encounter_id, 'PSYCH', 'station.station_queue', 'station/psych_entry.html', ['Psychology Staff', 'Administrator', 'General Manager'])