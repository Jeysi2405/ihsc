from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required
from services.audit import log_action

records_bp = Blueprint('records', __name__, url_prefix='/records')

@records_bp.route('/queue')
@records_bp.route('/dashboard')
@login_required
@roles_required('Medical Records', 'Administrator', 'General Manager')
def queue():
    db = get_db()
    search_q = request.args.get('q', '').strip()

    query = """
        SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
               p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
               COALESCE(a.agency_name, 'N/A') as agency_name, 
               COALESCE(mp.package_name, 'N/A') as package_name,
               pr.fit_status as physician_verdict,
               pr.fit_status as fit_assessment
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        LEFT JOIN agencies a ON p.agency_id = a.id
        LEFT JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
        WHERE e.workflow_status IN ('Awaiting Review', 'Ready for Release', 'Released', 'In Progress', 'Pending Result')
    """
    
    if search_q:
        query += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ? OR a.agency_name LIKE ?)"
        encounters = db.execute(query + " ORDER BY e.registered_at DESC", 
                                (f"%{search_q}%", f"%{search_q}%", f"%{search_q}%", f"%{search_q}%")).fetchall()
    else:
        encounters = db.execute(query + " ORDER BY e.registered_at DESC").fetchall()

    return render_template('records/queue.html', encounters=encounters, search_q=search_q)


@records_bp.route('/print_certificate/<int:encounter_id>')
@login_required
@roles_required('Medical Records', 'Administrator', 'General Manager')
def print_certificate(encounter_id):
    db = get_db()
    
    encounter = db.execute(
        """SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
                  p.*, 
                  COALESCE(a.agency_name, 'N/A') as agency_name, 
                  COALESCE(mp.package_name, 'N/A') as package_name,
                  pr.fit_status, pr.medical_remarks,
                  u.full_name as physician_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
           LEFT JOIN users u ON pr.physician_id = u.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Medical record not found.", "danger")
        return redirect(url_for('records.queue'))

    return render_template('print/final_certificate.html', encounter=encounter)


@records_bp.route('/release/<int:encounter_id>', methods=['POST'])
@login_required
@roles_required('Medical Records', 'Administrator', 'General Manager')
def release_encounter(encounter_id):
    db = get_db()

    encounter = db.execute(
        """SELECT e.id, e.workflow_status, p.patient_number, p.first_name, p.last_name, pr.fit_status
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('records.queue'))

    if not encounter['fit_status']:
        flash("Cannot release: Physician medical review and evaluation verdict have not been completed.", "danger")
        return redirect(url_for('records.queue'))

    user_id = session.get('user_id')
    recipient_type = request.form.get('recipient_type', 'Agency Liaison')
    received_by = request.form.get('received_by', '').strip() or f"{encounter['first_name']} {encounter['last_name']}"

    with db:
        db.execute(
            "UPDATE peme_encounters SET workflow_status = 'Released', completed_at = CURRENT_TIMESTAMP WHERE id = ?",
            (encounter_id,)
        )
        db.execute(
            """INSERT INTO release_records (encounter_id, released_by, released_to_recipient, release_channel)
               VALUES (?, ?, ?, ?)""",
            (encounter_id, user_id, received_by, recipient_type)
        )

    log_action('RELEASE_CERTIFICATE', 'Medical Records', f"Formally released medical clearance for Patient {encounter['patient_number']} to {received_by} ({recipient_type}).")
    flash(f"Medical certificate for Patient {encounter['patient_number']} successfully marked as RELEASED.", "success")
    return redirect(url_for('records.queue'))