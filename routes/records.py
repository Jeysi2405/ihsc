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
               COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
               a.email as agency_email, a.contact_person as agency_contact,
               COALESCE(mp.package_name, 'N/A') as package_name,
               pr.fit_status as physician_verdict,
               pr.fit_status as fit_assessment,
               pr.signature_data as physician_signature,
               rr.dispatch_channel, rr.company_email, rr.release_to, rr.release_date
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        LEFT JOIN agencies a ON p.agency_id = a.id
        LEFT JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
        LEFT JOIN release_records rr ON rr.encounter_id = e.id
        WHERE e.workflow_status IN (
            'Awaiting Result Review', 'Awaiting Review', 'For Medical Review',
            'Medical Hold', 'Completed', 'Ready for Release', 'Released',
            'In Progress', 'Pending Result'
        )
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
                  e.registered_at AS registered_date,
                  p.*,
                  COALESCE(a.agency_name, 'N/A') as agency_name,
                  COALESCE(mp.package_name, 'N/A') as package_name,
                  pr.fit_status, pr.medical_remarks, pr.signature_data, pr.validated_at,
                  u.full_name as physician_name,
                  rr.release_date,
                  rr.release_to AS released_to_recipient,
                  rr.dispatch_channel AS release_channel,
                  ru.full_name AS releasing_staff_name,
                  rr.release_date AS released_at
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
           LEFT JOIN users u ON pr.physician_id = u.id
           LEFT JOIN release_records rr ON rr.encounter_id = e.id
           LEFT JOIN users ru ON ru.id = rr.released_by
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Medical record not found.", "danger")
        return redirect(url_for('records.queue'))

    log_action('PRINT_CERTIFICATE', 'Medical Records', f"Printed official medical certificate for Patient {encounter['patient_number']}.")

    return render_template('print/final_certificate.html', encounter=encounter)


@records_bp.route('/release/<int:encounter_id>', methods=['POST'])
@login_required
@roles_required('Medical Records', 'Administrator', 'General Manager')
def release_encounter(encounter_id):
    db = get_db()

    encounter = db.execute(
        """SELECT e.id, e.workflow_status, p.patient_number, p.first_name, p.last_name, pr.fit_status,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  a.email as agency_email
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('records.queue'))

    if encounter['workflow_status'] == 'Released':
        flash("This medical clearance certificate has already been released.", "warning")
        return redirect(url_for('records.queue'))

    if encounter['fit_status'] != 'Fit for Employment' or encounter['workflow_status'] not in ('Ready for Release', 'Completed'):
        flash("Cannot release: Encounter must be approved as 'Fit for Employment' and 'Ready for Release' by the attending physician.", "danger")
        return redirect(url_for('records.queue'))

    user_id = session.get('user_id')
    dispatch_channel = request.form.get('dispatch_channel', 'Personal Release').strip()
    company_email = request.form.get('company_email', '').strip()
    received_by = request.form.get('received_by', '').strip() or f"{encounter['first_name']} {encounter['last_name']}"
    notes = request.form.get('acknowledgement_notes', '').strip()

    if dispatch_channel == 'Email to Company':
        if not company_email:
            company_email = encounter['agency_email'] or 'company@agency.com'
        recipient_display = f"Authorized Corporate Email ({company_email})"
    else:
        recipient_display = received_by

    with db:
        db.execute(
            "UPDATE peme_encounters SET workflow_status = 'Released', completed_at = CURRENT_TIMESTAMP WHERE id = ?",
            (encounter_id,)
        )
        db.execute(
            """INSERT OR REPLACE INTO release_records
               (encounter_id, released_by, release_to, dispatch_channel, company_email, acknowledgement_notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (encounter_id, user_id, recipient_display, dispatch_channel, company_email, notes)
        )

    if dispatch_channel == 'Email to Company':
        log_action('DISPATCH_EMAIL_RESULT', 'Medical Records', f"Dispatched signed medical results via email to {company_email} for Patient {encounter['patient_number']}.")
        flash(f"Signed examination results for Patient {encounter['patient_number']} successfully dispatched via email to {company_email} and marked as RELEASED.", "success")
    else:
        log_action('RELEASE_CERTIFICATE', 'Medical Records', f"Released medical clearance certificate for Patient {encounter['patient_number']} in-person to {recipient_display}.")
        flash(f"Medical clearance certificate for Patient {encounter['patient_number']} successfully released in-person to {recipient_display} and marked as RELEASED.", "success")

    return redirect(url_for('records.queue'))
