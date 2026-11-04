from flask import Blueprint, request, redirect, url_for, flash, session, jsonify
from database.db import get_db
from routes.auth import login_required
from services.audit import log_action
from services.workflow import is_station_unlocked

scan_bp = Blueprint('scan', __name__)

STATION_ROLE_PERMISSIONS = {
    'LAB': {'Lab Tech', 'Administrator', 'Physician', 'General Manager'},
    'XRAY': {'X-ray Staff', 'Administrator', 'General Manager'},
    'OPTICAL': {'Optical Staff', 'Administrator', 'General Manager'},
    'VITALS': {'Vital Signs Staff', 'Administrator', 'General Manager'},
    'ECG': {'ECG Staff', 'Administrator', 'General Manager'},
    'AUDIO': {'Audiometry Staff', 'Administrator', 'General Manager'},
    'DENTAL': {'Dental Staff', 'Administrator', 'General Manager'},
    'PHYSICIAN': {'Physician', 'Administrator', 'General Manager'},
    'PE': {'Physician', 'Administrator', 'General Manager'},
    'PSYCH': {'Psychology Staff', 'Administrator', 'General Manager'}
}

ENDPOINT_MAP = {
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

def normalize_station_code(code: str) -> str:
    c = (code or '').strip().upper()
    if c == 'PE':
        return 'PHYSICIAN'
    return c

@scan_bp.route('/scan', methods=['POST'])
@login_required
def handle_scan():
    """Universal patient QR/Barcode scan route.
    Accepts raw barcode or QR content (Patient Number like IHSC-YYYY-#### or Encounter ID digits).
    Validates station permissions, prerequisites, and redirects to the station record entry.
    """
    raw_code = request.form.get('code') or (request.json.get('code') if request.is_json else '')
    station_code = request.form.get('station_code') or (request.json.get('station_code') if request.is_json else '')

    raw_code = (raw_code or '').strip()
    station_code = normalize_station_code(station_code)

    is_ajax = request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.headers.get('Accept') == 'application/json'

    # Fallback return URL if validation fails
    fallback_url = url_for('station.lab_queue') if station_code == 'LAB' else url_for('station.station_queue', station_code=station_code or 'VITALS')

    def respond_error(message: str, status_code: int = 400):
        if is_ajax:
            return jsonify({"status": "error", "message": message}), status_code
        flash(message, "danger")
        return redirect(fallback_url)

    if not raw_code:
        return respond_error("Empty scan code received. Please scan again.")

    if not station_code:
        return respond_error("Target workstation station code is required.")

    # Check Station Permission
    user_role = session.get('role_name', '')
    allowed_roles = STATION_ROLE_PERMISSIONS.get(station_code, {'Administrator', 'General Manager'})
    if user_role not in allowed_roles:
        return respond_error(f"Access Denied: Your account role ({user_role}) does not have permission to process {station_code} station scans.", 403)

    db = get_db()

    # Find patient encounter by Patient Number or ID
    encounter = None
    if raw_code.isdigit():
        encounter = db.execute(
            """SELECT e.id as encounter_id, e.workflow_status, e.payment_status,
                      p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender
               FROM peme_encounters e
               JOIN patients p ON e.patient_id = p.id
               WHERE e.id = ? OR p.id = ?""",
            (int(raw_code), int(raw_code))
        ).fetchone()

    if not encounter:
        encounter = db.execute(
            """SELECT e.id as encounter_id, e.workflow_status, e.payment_status,
                      p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender
               FROM peme_encounters e
               JOIN patients p ON e.patient_id = p.id
               WHERE UPPER(p.patient_number) = UPPER(?)""",
            (raw_code,)
        ).fetchone()

    if not encounter:
        return respond_error(f"Patient record not found for scanned code '{raw_code}'. Check that the routing slip belongs to this clinic database.")

    encounter_id = encounter['encounter_id']
    patient_name = f"{encounter['last_name']}, {encounter['first_name']}"
    patient_number = encounter['patient_number']

    # Check encounter workflow status
    if encounter['workflow_status'] in ('Not Started', 'Registered'):
        return respond_error(f"Patient {patient_name} ({patient_number}) has not been verified at Reception Intake yet. Please direct patient to Reception first.")

    if encounter['workflow_status'] in ('Released', 'Cancelled'):
        return respond_error(f"Patient {patient_name} ({patient_number}) workflow status is already '{encounter['workflow_status']}'. Cannot record new examination.")

    # Check station lock/prerequisite status
    unlocked, lock_reason = is_station_unlocked(db, encounter_id, station_code)
    if not unlocked:
        return respond_error(f"Prerequisite Incomplete for {patient_name}: {lock_reason}")

    # Check if station already recorded (Duplicate Scan Notice)
    existing_result = db.execute(
        "SELECT id, overall_status FROM station_results WHERE encounter_id = ? AND station_code = ?",
        (encounter_id, station_code)
    ).fetchone()

    # Log successful scan in audit trail
    log_action(
        'SCAN_PATIENT_QR',
        f'Station {station_code}',
        f"Scanned {patient_number} (Encounter #{encounter_id}) at {station_code} workstation."
    )

    # Determine destination URL
    target_endpoint = ENDPOINT_MAP.get(station_code)
    if not target_endpoint:
        return respond_error(f"No entry form configured for workstation {station_code}.")

    destination_url = url_for(target_endpoint, encounter_id=encounter_id)

    if existing_result:
        flash(f"Patient {patient_name} ({patient_number}) scanned! (Results previously recorded - editing mode).", "info")
    else:
        flash(f"Patient {patient_name} ({patient_number}) scanned successfully! Record loaded.", "success")

    if is_ajax:
        return jsonify({
            "status": "success",
            "redirect_url": destination_url,
            "patient_number": patient_number,
            "patient_name": patient_name,
            "is_duplicate": bool(existing_result)
        }), 200

    return redirect(destination_url)

