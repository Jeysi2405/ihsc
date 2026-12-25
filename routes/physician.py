import json
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required
from services.audit import log_action
from services.crypto import decrypt_sensitive_dict

physician_bp = Blueprint('physician', __name__, url_prefix='/physician')


@physician_bp.route('/queue')
@login_required
@roles_required('Physician', 'Administrator')
def queue():
    db = get_db()
    search_q = request.args.get('q', '').strip()

    query = """
        SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
               p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
               a.agency_name, mp.package_name,
               pr.fit_status
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        JOIN agencies a ON p.agency_id = a.id
        JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
        WHERE e.workflow_status IN ('Awaiting Result Review', 'For Medical Review', 'Medical Hold', 'Ready for Release', 'Completed', 'Released')
    """

    if search_q:
        query += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?)"
        encounters = db.execute(query + " ORDER BY e.registered_at ASC", (f"%{search_q}%", f"%{search_q}%", f"%{search_q}%")).fetchall()
    else:
        encounters = db.execute(query + " ORDER BY e.registered_at ASC").fetchall()

    return render_template('physician/queue.html', encounters=encounters, search_q=search_q)


@physician_bp.route('/review/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Physician', 'Administrator')
def review_patient(encounter_id):
    db = get_db()

    encounter = db.execute(
        """SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
                  p.*, a.agency_name, mp.package_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           JOIN agencies a ON p.agency_id = a.id
           JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash('Encounter record not found.', 'danger')
        return redirect(url_for('physician.queue'))

    # Fetch all station result records
    results_raw = db.execute(
        """SELECT sr.*, u.full_name as recorder_name
           FROM station_results sr
           LEFT JOIN users u ON sr.recorded_by = u.id
           WHERE sr.encounter_id = ?""",
        (encounter_id,)
    ).fetchall()

    station_results = {}
    flagged_anomalies = []

    for r in results_raw:
        try:
            data = json.loads(r['result_data']) if r['result_data'] else {}
        except (json.JSONDecodeError, TypeError):
            data = {}
        data = decrypt_sensitive_dict(data)
        code = r['station_code']
        status = r['overall_status']

        station_results[code] = {
            'data': data,
            'status': status,
            'recorded_by': r['recorder_name'],
            'recorded_at': r['recorded_at'],
            'is_locked': r['is_locked']
        }

        if status == 'For Medical Review':
            flagged_anomalies.append({
                'station': code,
                'details': data
            })

    existing_review = db.execute(
        "SELECT * FROM physician_reviews WHERE encounter_id = ?",
        (encounter_id,)
    ).fetchone()

    from services.workflow import are_all_prerequisite_stations_completed
    prereqs_complete, missing_stations = are_all_prerequisite_stations_completed(db, encounter_id)

    if request.method == 'POST':
        if not prereqs_complete:
            flash(f"Physician review blocked: Prerequisite station(s) incomplete ({', '.join(missing_stations)}).", 'danger')
            return redirect(url_for('physician.review_patient', encounter_id=encounter_id))

        fit_status = request.form.get('fit_status', '').strip()
        medical_remarks = request.form.get('medical_remarks', '').strip()
        user_id = session.get('user_id')

        allowed_fit_statuses = ('Fit for Employment', 'Unfit', 'Pending Clearance')
        if not fit_status or fit_status not in allowed_fit_statuses:
            flash(f"Please select a valid Fit Status assessment ({', '.join(allowed_fit_statuses)}).", 'danger')
            return redirect(url_for('physician.review_patient', encounter_id=encounter_id))

        # Workflow status: 'Fit for Employment' -> 'Ready for Release', 'Unfit'/'Pending Clearance' -> 'Medical Hold'
        new_workflow_status = 'Ready for Release' if fit_status == 'Fit for Employment' else 'Medical Hold'

        signature_data = request.form.get('signature_data', '').strip()
        review_decision = 'Approved'

        with db:
            if existing_review:
                db.execute(
                    """UPDATE physician_reviews
                       SET fit_status = ?, medical_remarks = ?, signature_data = COALESCE(NULLIF(?, ''), signature_data), review_decision = ?, physician_id = ?, validated_at = CURRENT_TIMESTAMP
                       WHERE encounter_id = ?""",
                    (fit_status, medical_remarks, signature_data, review_decision, user_id, encounter_id)
                )
            else:
                db.execute(
                    """INSERT INTO physician_reviews (encounter_id, physician_id, fit_status, medical_remarks, signature_data, review_decision)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (encounter_id, user_id, fit_status, medical_remarks, signature_data, review_decision)
                )

            # Lock station results
            db.execute(
                "UPDATE station_results SET is_locked = 1 WHERE encounter_id = ?",
                (encounter_id,)
            )

            # Transition PEME status
            db.execute(
                "UPDATE peme_encounters SET workflow_status = ? WHERE id = ?",
                (new_workflow_status, encounter_id)
            )

        log_action(
            'PHYSICIAN_VALIDATION',
            'Physician Review',
            f"Validated Encounter #{encounter_id} ({encounter['patient_number']}) as '{fit_status}'. Station results locked. Workflow status set to '{new_workflow_status}'."
        )

        flash(f"Patient clearance validated as '{fit_status}'. Results locked and moved to '{new_workflow_status}'.", 'success')
        return redirect(url_for('physician.queue'))

    ref_ranges = db.execute(
        """SELECT parameter_name, min_value, max_value, unit, gender
           FROM reference_ranges
           WHERE station_code = 'LAB' AND gender IN (?, 'All')
           ORDER BY CASE WHEN gender = 'All' THEN 0 ELSE 1 END ASC""",
        (encounter['gender'],)
    ).fetchall()
    ref_bounds = {}
    for r in ref_ranges:
        bound_entry = {'min': r['min_value'], 'max': r['max_value'], 'unit': r['unit']}
        ref_bounds[r['parameter_name']] = bound_entry
        ref_bounds[r['parameter_name'].lower().strip()] = bound_entry

    if request.method == 'GET':
        log_action(
            'VIEW_PHYSICIAN_REVIEW',
            'Physician Review',
            f"Viewed medical review for Encounter #{encounter_id} ({encounter['patient_number']})."
        )

    return render_template(
        'physician/review.html',
        encounter=encounter,
        station_results=station_results,
        flagged_anomalies=flagged_anomalies,
        existing_review=existing_review,
        prereqs_complete=prereqs_complete,
        missing_stations=missing_stations,
        ref_bounds=ref_bounds
    )


@physician_bp.route('/return/<int:encounter_id>', methods=['POST'])
@login_required
@roles_required('Physician', 'Administrator')
def return_for_correction(encounter_id):
    db = get_db()
    encounter = db.execute(
        "SELECT e.id, p.patient_number FROM peme_encounters e JOIN patients p ON e.patient_id = p.id WHERE e.id = ?",
        (encounter_id,)
    ).fetchone()
    if not encounter:
        flash("Encounter record not found.", "danger")
        return redirect(url_for('physician.queue'))

    station_code = request.form.get('station_code', '').strip().upper()
    doctor_remarks = request.form.get('doctor_remarks', '').strip()

    if not station_code or not doctor_remarks:
        flash("Please specify both the workstation and the reason for correction.", "danger")
        return redirect(url_for('physician.review_patient', encounter_id=encounter_id))

    norm_station = 'PHYSICIAN' if station_code == 'PE' else station_code
    valid_station = db.execute(
        "SELECT station_code FROM stations WHERE station_code = ? AND station_code != 'RECEPTION'",
        (norm_station,)
    ).fetchone()
    if not valid_station:
        flash(f"Invalid workstation '{station_code}' specified.", "danger")
        return redirect(url_for('physician.review_patient', encounter_id=encounter_id))

    from services.workflow import return_station_for_correction
    with db:
        return_station_for_correction(db, encounter_id, norm_station, doctor_remarks, session.get('user_id'))

    pat_num = encounter['patient_number']

    log_action(
        'PHYSICIAN_RETURN_CORRECTION',
        'Physician Review',
        f"Returned Encounter #{encounter_id} ({pat_num}) to {norm_station} for correction. Reason: {doctor_remarks}"
    )

    flash(f"Patient {pat_num} successfully returned to {norm_station} for follow-up/correction. Station results unlocked.", "warning")
    return redirect(url_for('physician.queue'))
