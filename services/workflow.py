import json
import datetime
from services.crypto import decrypt_sensitive_dict
STATION_SEQUENCE = [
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

STATION_ROLE_PERMISSIONS = {
    'LAB': {'Lab Tech', 'Administrator', 'Physician', 'General Manager'},
    'XRAY': {'X-ray Staff', 'Administrator', 'Physician', 'General Manager'},
    'OPTICAL': {'Optical Staff', 'Administrator', 'Physician', 'General Manager'},
    'VITALS': {'Vital Signs Staff', 'Administrator', 'Physician', 'General Manager'},
    'ECG': {'ECG Staff', 'Administrator', 'Physician', 'General Manager'},
    'AUDIO': {'Audiometry Staff', 'Administrator', 'Physician', 'General Manager'},
    'DENTAL': {'Dental Staff', 'Administrator', 'Physician', 'General Manager'},
    'PHYSICIAN': {'Physician', 'Administrator', 'General Manager'},
    'PE': {'Physician', 'Administrator', 'General Manager'},
    'PSYCH': {'Psychology Staff', 'Administrator', 'Physician', 'General Manager'},
}


def normalize_station_code(code: str) -> str:
    c = (code or '').strip().upper()
    if c == 'PE':
        return 'PHYSICIAN'
    return c


def is_user_authorized_for_station(role_name: str, station_code: str) -> bool:
    """Checks whether the user's role is authorized to access the given station."""
    if not role_name:
        return False
    allowed_roles = STATION_ROLE_PERMISSIONS.get(normalize_station_code(station_code))
    return bool(allowed_roles and role_name in allowed_roles)

def generate_patient_number(db) -> str:
    """
    Atomically generates the official patient number in IHSC-YYYY-#### format.
    Uses sequence_counters table with atomic row update to prevent concurrency collisions.
    """
    current_year = datetime.datetime.now().year
    seq_name = f"patient_{current_year}"

    # Ensure counter exists
    db.execute(
        "INSERT OR IGNORE INTO sequence_counters (seq_name, current_val) VALUES (?, 0)",
        (seq_name,)
    )

    # Seed counter from existing patients if counter is still at 0
    prefix = f"IHSC-{current_year}-"
    cur_val_row = db.execute(
        "SELECT current_val FROM sequence_counters WHERE seq_name = ?",
        (seq_name,)
    ).fetchone()
    if cur_val_row and cur_val_row['current_val'] == 0:
        last_pat = db.execute(
            "SELECT patient_number FROM patients WHERE patient_number LIKE ? ORDER BY id DESC LIMIT 1",
            (f"{prefix}%",)
        ).fetchone()
        if last_pat:
            try:
                seed_val = int(last_pat['patient_number'].split('-')[-1])
                db.execute(
                    "UPDATE sequence_counters SET current_val = ? WHERE seq_name = ? AND current_val = 0",
                    (seed_val, seq_name)
                )
            except (ValueError, IndexError):
                pass

    # Atomically increment and retrieve the new value
    row = db.execute(
        "UPDATE sequence_counters SET current_val = current_val + 1 WHERE seq_name = ? RETURNING current_val",
        (seq_name,)
    ).fetchone()
    new_val = row['current_val'] if row else 1
    return f"{prefix}{new_val:04d}"


def is_station_unlocked(db, encounter_id, target_station_code):
    """
    Evaluates whether target_station_code is unlocked for the given encounter.
    Enforces strict payment gate, intake, female pregnancy requirement before X-ray, and sequence order.
    Returns (is_unlocked: bool, lock_reason: str).
    """
    encounter = db.execute(
        """SELECT e.id, p.gender, e.workflow_status, e.payment_status, e.payer_type
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        return False, "Patient encounter record not found."

    target_code = target_station_code.upper()
    if target_code in ('PE', 'PHYSICIAN'):
        target_code = 'PHYSICIAN'

    # Strict Payment Gate: Clinical stations are held/locked until payment is settled
    if target_code != 'RECEPTION':
        pay_status = encounter['payment_status'] or 'Pending'
        is_paid = pay_status in ('Paid', 'Billed to Company', 'Company Covered', 'Waived')
        if not is_paid:
            return False, "LOCKED: Payment Pending. Patient must settle billing at Cashier or confirm Company coverage before proceeding."
        if encounter['workflow_status'] == 'Not Started':
            return False, "LOCKED: Reception intake verification must be completed before proceeding."

    # Fetch all completed station records for this encounter in one query
    results = db.execute(
        "SELECT station_code, result_data FROM station_results WHERE encounter_id = ?",
        (encounter_id,)
    ).fetchall()

    completed_stations = {}
    for r in results:
        try:
            parsed = json.loads(r['result_data'])
            if r['station_code'] == 'LAB' and isinstance(parsed, dict):
                parsed = decrypt_sensitive_dict(parsed)
            completed_stations[r['station_code']] = parsed
        except Exception:
            completed_stations[r['station_code']] = {}

    # Station 0: RECEPTION is always unlocked
    if target_code == 'RECEPTION':
        return True, ""

    # Station 1: LAB is unlocked once intake has begun (not 'Not Started')
    if target_code == 'LAB':
        return True, ""

    # Check if patient has completed lab or submitted specimen (Sample Submitted / Pending Result)
    lab_clearance = db.execute(
        """SELECT cl.status FROM clearance_logs cl
           JOIN stations s ON cl.station_id = s.id
           WHERE cl.encounter_id = ? AND s.station_code = 'LAB'""",
        (encounter_id,)
    ).fetchone()

    has_lab_sample = (
        ('LAB' in completed_stations) or
        (lab_clearance is not None) or
        (encounter['workflow_status'] in ('Sample Submitted', 'Pending Result', 'For Medical Review', 'Completed', 'Awaiting Result Review'))
    )

    # Prerequisite: Laboratory specimen must be collected/submitted before subsequent stations
    if not has_lab_sample:
        return False, "Prerequisite: Laboratory specimen must be submitted first."

    # Conditional Branch: X-Ray for females requires a NEGATIVE Pregnancy Test in Lab
    if target_code == 'XRAY':
        if encounter['gender'] == 'Female':
            lab_data = completed_stations.get('LAB', {})
            preg_res = str(lab_data.get('pregnancy_result', '')).strip().upper()
            if not preg_res:
                return False, "LOCKED: Female patient requires completed Pregnancy Test in Laboratory before X-ray unlock."
            if preg_res != 'NEGATIVE':
                return False, "LOCKED: Positive or non-negative Pregnancy Test result — Chest X-ray is contraindicated and requires Physician review."
        return True, ""

    # Strict Sequence for remaining examination stations
    sequence_map = {item[0]: item[2] for item in STATION_SEQUENCE}
    target_seq = sequence_map.get(target_code)

    if target_seq is None:
        return False, "Invalid station code."

    # Find the required predecessor station
    predecessor_code = None
    for code, name, seq in STATION_SEQUENCE:
        if seq == target_seq - 1:
            predecessor_code = code
            break

    # If predecessor is LAB, having submitted the sample/pending result satisfies the predecessor requirement
    if predecessor_code == 'LAB':
        if not has_lab_sample:
            return False, "LOCKED: Prerequisite Laboratory specimen must be submitted first."
    elif predecessor_code and predecessor_code not in completed_stations:
        predecessor_name = next((item[1] for item in STATION_SEQUENCE if item[0] == predecessor_code), predecessor_code)
        return False, f"LOCKED: Prerequisite station '{predecessor_name}' has not been completed."

    return True, ""


def batch_get_station_unlock_statuses(db, encounters_raw, target_station_code):
    """
    Optimizes queue queries by batch loading station_results and clearances for all encounters in one query,
    avoiding N+1 queries in queue dispatchers.
    Returns dict mapping encounter_id -> (is_unlocked: bool, lock_reason: str).
    """
    if not encounters_raw:
        return {}

    target_code = target_station_code.upper()
    if target_code in ('PE', 'PHYSICIAN'):
        target_code = 'PHYSICIAN'

    encounter_ids = [row['encounter_id'] for row in encounters_raw]
    placeholders = ','.join(['?'] * len(encounter_ids))

    results = db.execute(
        f"SELECT encounter_id, station_code, result_data FROM station_results WHERE encounter_id IN ({placeholders})",
        encounter_ids
    ).fetchall()

    enc_stations = {}
    for r in results:
        enc_id = r['encounter_id']
        if enc_id not in enc_stations:
            enc_stations[enc_id] = {}
        try:
            parsed = json.loads(r['result_data'])
            if r['station_code'] == 'LAB' and isinstance(parsed, dict):
                parsed = decrypt_sensitive_dict(parsed)
            enc_stations[enc_id][r['station_code']] = parsed
        except Exception:
            enc_stations[enc_id][r['station_code']] = {}

    # Batch load clearance logs for LAB
    lab_clearances_raw = db.execute(
        f"""SELECT cl.encounter_id FROM clearance_logs cl
            JOIN stations s ON cl.station_id = s.id
            WHERE cl.encounter_id IN ({placeholders}) AND s.station_code = 'LAB'""",
        encounter_ids
    ).fetchall()
    enc_with_lab_clearance = {r['encounter_id'] for r in lab_clearances_raw}

    sequence_map = {item[0]: item[2] for item in STATION_SEQUENCE}
    target_seq = sequence_map.get(target_code)

    predecessor_code = None
    predecessor_name = None
    if target_seq is not None:
        for code, name, seq in STATION_SEQUENCE:
            if seq == target_seq - 1:
                predecessor_code = code
                predecessor_name = name
                break

    statuses = {}
    for row in encounters_raw:
        enc_id = row['encounter_id']
        gender = row['gender']
        wf_status = row['workflow_status'] if 'workflow_status' in row.keys() else None
        completed = enc_stations.get(enc_id, {})

        # Strict Payment Gate: Clinical stations held until paid or company covered
        if target_code != 'RECEPTION':
            pay_status = row['payment_status'] if 'payment_status' in row.keys() else 'Pending'
            is_paid = (pay_status or 'Pending') in ('Paid', 'Billed to Company', 'Company Covered', 'Waived')
            if not is_paid:
                statuses[enc_id] = (False, "LOCKED: Payment Pending. Patient must settle billing at Cashier or confirm Company coverage before proceeding.")
                continue
            if wf_status == 'Not Started':
                statuses[enc_id] = (False, "LOCKED: Reception intake verification must be completed before proceeding.")
                continue

        if target_code == 'RECEPTION' or target_code == 'LAB':
            statuses[enc_id] = (True, "")
            continue

        has_lab_sample = (
            ('LAB' in completed) or
            (enc_id in enc_with_lab_clearance) or
            (wf_status in ('Sample Submitted', 'Pending Result', 'For Medical Review', 'Completed', 'Awaiting Result Review'))
        )

        if not has_lab_sample:
            statuses[enc_id] = (False, "Prerequisite: Laboratory specimen must be submitted first.")
            continue

        if target_code == 'XRAY':
            if gender == 'Female':
                lab_data = completed.get('LAB', {})
                preg_res = str(lab_data.get('pregnancy_result', '')).strip().upper()
                if not preg_res:
                    statuses[enc_id] = (False, "LOCKED: Female patient requires completed Pregnancy Test in Laboratory before X-ray unlock.")
                    continue
                if preg_res != 'NEGATIVE':
                    statuses[enc_id] = (False, "LOCKED: Positive or non-negative Pregnancy Test result — Chest X-ray is contraindicated and requires Physician review.")
                    continue
            statuses[enc_id] = (True, "")
            continue

        if target_seq is None:
            statuses[enc_id] = (False, "Invalid station code.")
            continue

        if predecessor_code == 'LAB':
            if not has_lab_sample:
                statuses[enc_id] = (False, "LOCKED: Prerequisite Laboratory specimen must be submitted first.")
                continue
        elif predecessor_code and predecessor_code not in completed:
            statuses[enc_id] = (False, f"LOCKED: Prerequisite station '{predecessor_name}' has not been completed.")
            continue

        statuses[enc_id] = (True, "")

    return statuses


def are_all_prerequisite_stations_completed(db, encounter_id):
    """
    Checks if all clinical stations prior to Physician Review (LAB, XRAY, OPTICAL, VITALS, ECG, AUDIO, DENTAL)
    have recorded station results and clearance logs.
    """
    required_stations = ['LAB', 'XRAY', 'OPTICAL', 'VITALS', 'ECG', 'AUDIO', 'DENTAL']
    
    rows = db.execute(
        """SELECT station_code FROM station_results
           WHERE encounter_id = ? AND station_code IN ('LAB', 'XRAY', 'OPTICAL', 'VITALS', 'ECG', 'AUDIO', 'DENTAL')""",
        (encounter_id,)
    ).fetchall()
    
    completed = {r['station_code'] for r in rows}
    missing = [st for st in required_stations if st not in completed]
    return len(missing) == 0, missing


def get_encounter_slip_context(db, encounter_id):
    """
    Retrieves complete patient encounter context, calculated age, clearance stamps,
    and requested tests formatted for physical print slip templates (Form 002, 003, 004).
    """
    from datetime import datetime, date

    encounter = db.execute(
        """SELECT e.id as encounter_id, e.workflow_status, e.payment_status,
                  strftime('%Y-%m-%d', e.registered_at) as registered_date,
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
        return None, '', {}, ''

    age = ''
    if encounter['dob']:
        try:
            born = datetime.strptime(str(encounter['dob']), '%Y-%m-%d').date()
            today = date.today()
            age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        except Exception:
            age = ''

    clearance_rows = db.execute(
        """SELECT cl.*, s.station_code, s.station_name, u.full_name as validated_by_name
           FROM clearance_logs cl
           JOIN stations s ON cl.station_id = s.id
           LEFT JOIN users u ON cl.validated_by = u.id
           WHERE cl.encounter_id = ?
           ORDER BY cl.validated_at ASC""",
        (encounter_id,)
    ).fetchall()
    clearances = {r['station_code']: r for r in clearance_rows}
    
    today_str = date.today().strftime('%Y-%m-%d')
    return encounter, age, clearances, today_str


def return_station_for_correction(db, encounter_id, target_station_code, doctor_remarks, user_id):
    """
    Handles Doctor / Physician 'Return for Follow-up / Correction'.
    Unlocks station results for target_station_code, marks clearance as Hold,
    and updates encounter workflow_status back to 'In Progress'.
    """
    target_code = target_station_code.upper()
    if target_code in ('PE', 'PHYSICIAN'):
        target_code = 'PHYSICIAN'

    # Unlock the station results so the station staff can re-record / edit
    db.execute(
        "UPDATE station_results SET is_locked = 0, overall_status = 'Needs Correction' WHERE encounter_id = ? AND station_code = ?",
        (encounter_id, target_code)
    )

    # Update clearance logs for this station if exists, otherwise insert
    station = db.execute("SELECT id FROM stations WHERE station_code = ?", (target_code,)).fetchone()
    if station:
        remark_text = f"Returned by Physician: {doctor_remarks}"
        existing_cl = db.execute(
            "SELECT id FROM clearance_logs WHERE encounter_id = ? AND station_id = ? ORDER BY id DESC LIMIT 1",
            (encounter_id, station['id'])
        ).fetchone()
        if existing_cl:
            db.execute(
                """UPDATE clearance_logs
                   SET status = 'Hold', validated_by = ?, remarks = ?, validated_at = CURRENT_TIMESTAMP
                   WHERE id = ?""",
                (user_id, remark_text, existing_cl['id'])
            )
        else:
            db.execute(
                """INSERT INTO clearance_logs (encounter_id, station_id, status, validated_by, remarks)
                   VALUES (?, ?, 'Hold', ?, ?)""",
                (encounter_id, station['id'], user_id, remark_text)
            )

    # Revert encounter workflow status to In Progress
    db.execute(
        "UPDATE peme_encounters SET workflow_status = 'In Progress' WHERE id = ?",
        (encounter_id,)
    )

    # Record review decision in physician_reviews without wiping existing clinical notes
    existing_rev = db.execute(
        "SELECT id FROM physician_reviews WHERE encounter_id = ?",
        (encounter_id,)
    ).fetchone()
    if existing_rev:
        db.execute(
            """UPDATE physician_reviews
               SET physician_id = ?, fit_status = 'Pending Clearance', medical_remarks = ?,
                   review_decision = 'Returned for Correction', validated_at = CURRENT_TIMESTAMP
               WHERE encounter_id = ?""",
            (user_id, doctor_remarks, encounter_id)
        )
    else:
        db.execute(
            """INSERT INTO physician_reviews
               (encounter_id, physician_id, fit_status, medical_remarks, review_decision, validated_at)
               VALUES (?, ?, 'Pending Clearance', ?, 'Returned for Correction', CURRENT_TIMESTAMP)""",
            (encounter_id, user_id, doctor_remarks)
        )


PORTAL_STATION_METADATA = {
    'RECEPTION': {
        'name': 'Reception & Intake',
        'category': 'Admissions',
        'icon': 'how_to_reg',
        'description': 'Identity verification, admission check-in, and routing slip assignment.'
    },
    'CASHIER': {
        'name': 'Cashier & Billing',
        'category': 'Billing',
        'icon': 'payments',
        'description': 'Package payment settlement or corporate billing clearance.'
    },
    'LAB': {
        'name': 'Laboratory Station',
        'category': 'Diagnostics',
        'icon': 'biotech',
        'description': 'Blood chemistry, hematology, urinalysis, fecalysis, and serology screening.'
    },
    'XRAY': {
        'name': 'X-Ray Station',
        'category': 'Diagnostics',
        'icon': 'radiology',
        'description': 'Chest radiography imaging and radiological evaluation.'
    },
    'OPTICAL': {
        'name': 'Optical Station',
        'category': 'Diagnostics',
        'icon': 'visibility',
        'description': 'Visual acuity testing and Ishihara color vision screening.'
    },
    'VITALS': {
        'name': 'Vital Signs Station',
        'category': 'Clinical',
        'icon': 'monitor_heart',
        'description': 'Blood pressure, heart rate, height, weight, and BMI measurements.'
    },
    'ECG': {
        'name': 'ECG Station',
        'category': 'Diagnostics',
        'icon': 'ecg_heart',
        'description': 'Electrocardiogram recording and cardiac rhythm screening.'
    },
    'AUDIO': {
        'name': 'Audiometry Station',
        'category': 'Diagnostics',
        'icon': 'hearing',
        'description': 'Pure-tone hearing acuity assessment across frequency thresholds.'
    },
    'DENTAL': {
        'name': 'Dental Station',
        'category': 'Clinical',
        'icon': 'dentistry',
        'description': 'Oral examination and dental clearance assessment.'
    },
    'PHYSICIAN': {
        'name': 'Physical Examination',
        'category': 'Medical Review',
        'icon': 'stethoscope',
        'description': 'Comprehensive physical examination and attending physician evaluation.'
    },
    'PSYCH': {
        'name': 'Psychological Examination',
        'category': 'Clinical',
        'icon': 'psychology',
        'description': 'Psychological screening and psychometric evaluation.'
    },
    'RELEASE': {
        'name': 'Certificate Release',
        'category': 'Completion',
        'icon': 'verified',
        'description': 'Final Medical Records verification and PEME certificate release.'
    }
}

PORTAL_PAID_STATUSES = ('Paid', 'Cleared', 'Billed to Company', 'Company Covered', 'Waived')


def _normalize_portal_station_code(station_code: str) -> str:
    code = (station_code or '').strip().upper()
    if code == 'PE':
        return 'PHYSICIAN'
    return code


def _strip_locked_prefix(reason: str) -> str:
    text = (reason or '').strip()
    if text.upper().startswith('LOCKED:'):
        text = text[7:].strip()
    return text


def _format_portal_timestamp(value):
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, datetime.date):
        return value.isoformat()
    return str(value)


def _make_portal_step(
    step_number: int,
    station_code: str,
    fallback_name: str,
    status: str,
    badge_label: str,
    *,
    lock_reason: str = '',
    remarks: str = '',
    validated_at=None,
    validator_name=None,
    overall_status=None,
    is_clinical: bool = False
) -> dict:
    meta = PORTAL_STATION_METADATA.get(station_code, {})
    return {
        'step_number': step_number,
        'station_code': station_code,
        'station_name': meta.get('name') or fallback_name or station_code,
        'category': meta.get('category', 'Clinical'),
        'icon': meta.get('icon', 'medical_services'),
        'description': meta.get('description', ''),
        'status': status,
        'badge_label': badge_label,
        'lock_reason': lock_reason,
        'remarks': remarks,
        'validated_at': _format_portal_timestamp(validated_at),
        'validator_name': validator_name,
        'overall_status': overall_status,
        'is_clinical': is_clinical,
    }


def _build_completed_spotlight(steps: list, release_row) -> dict:
    return {
        'step_number': len(steps),
        'station_code': 'COMPLETED',
        'station_name': 'All Examinations Completed & Released',
        'category': 'Completion',
        'status': 'completed',
        'badge_label': 'Completed',
        'icon': 'verified',
        'banner_tone': 'success',
        'headline': 'Medical Examination Complete',
        'instruction': (
            'All required medical examinations are finished and your PEME medical clearance certificate has been released.'
        ),
        'lock_reason': '',
        'remarks': (
            release_row['acknowledgement_notes']
            if release_row and release_row['acknowledgement_notes']
            else ''
        ),
        'validated_at': _format_portal_timestamp(release_row['release_date']) if release_row else None,
        'validator_name': release_row['released_by_name'] if release_row else None,
        'overall_status': 'Released',
        'is_clinical': False,
    }


def _build_current_station_spotlight(steps: list, review_row, release_row) -> dict:
    release_step = next((s for s in steps if s['station_code'] == 'RELEASE'), None)
    if release_step and release_step['status'] == 'completed':
        return _build_completed_spotlight(steps, release_row)

    first_hold = next((s for s in steps if s['status'] == 'on_hold'), None)
    if first_hold:
        spotlight = dict(first_hold)
        code = first_hold['station_code']
        if code == 'CASHIER':
            spotlight['banner_tone'] = 'warning'
            spotlight['headline'] = 'Payment Settlement Required'
            spotlight['instruction'] = (
                'Proceed to the Cashier counter to settle your examination fee or confirm corporate billing coverage.'
            )
        elif code == 'RELEASE':
            fit_status = review_row['fit_status'] if review_row else ''
            spotlight['banner_tone'] = 'danger' if fit_status == 'Unfit' else 'warning'
            spotlight['headline'] = 'Medical Evaluation On Hold'
            spotlight['instruction'] = (
                first_hold['remarks']
                or 'Please coordinate with the attending physician or Medical Records for further instructions.'
            )
        elif first_hold['overall_status'] == 'Needs Correction':
            spotlight['banner_tone'] = 'danger'
            spotlight['headline'] = f"Follow-up Required at {first_hold['station_name']}"
            spotlight['instruction'] = (
                first_hold['remarks']
                or f"Please return to {first_hold['station_name']} for follow-up or correction."
            )
        else:
            spotlight['banner_tone'] = 'warning'
            spotlight['headline'] = f"{first_hold['station_name']} Flagged for Review"
            spotlight['instruction'] = (
                first_hold['remarks']
                or f"Your {first_hold['station_name']} findings require clinical review. Please check with clinic staff."
            )
        return spotlight

    first_ready = next((s for s in steps if s['status'] == 'ready'), None)
    if first_ready:
        spotlight = dict(first_ready)
        code = first_ready['station_code']
        if code == 'RECEPTION':
            spotlight['banner_tone'] = 'info'
            spotlight['headline'] = 'Proceed to Reception & Intake'
            spotlight['instruction'] = (
                'Present your Patient ID or QR pass at Reception to confirm your identity and start your medical route.'
            )
        elif code == 'CASHIER':
            spotlight['banner_tone'] = 'info'
            spotlight['headline'] = 'Proceed to Cashier & Billing'
            spotlight['instruction'] = (
                'Proceed to the Cashier window to settle your package fee or confirm corporate billing coverage.'
            )
        elif code == 'RELEASE':
            spotlight['banner_tone'] = 'success'
            spotlight['headline'] = 'Ready for Certificate Release'
            spotlight['instruction'] = (
                'All medical evaluations are complete. Proceed to Medical Records to claim your PEME certificate.'
            )
        else:
            spotlight['banner_tone'] = 'info'
            spotlight['headline'] = f"Next Station: {first_ready['station_name']}"
            spotlight['instruction'] = (
                f"You are cleared to proceed to {first_ready['station_name']}. Present your Patient ID QR pass to station staff."
            )
        return spotlight

    sample_step = next((s for s in steps if s['status'] == 'sample_submitted'), None)
    if sample_step:
        spotlight = dict(sample_step)
        spotlight['banner_tone'] = 'info'
        spotlight['headline'] = 'Laboratory Results Pending'
        spotlight['instruction'] = (
            'Your laboratory specimen has been received and is being processed. Please wait while results are finalized.'
        )
        return spotlight

    return _build_completed_spotlight(steps, release_row)


def get_patient_portal_roadmap(db, encounter_id: int) -> dict:
    """
    Computes the real-time patient portal station roadmap, active step spotlight,
    completion progress, and medical data summary for an encounter.
    """
    encounter = db.execute(
        """SELECT e.id, e.patient_id, e.package_id, e.workflow_status, e.payment_status, e.payer_type,
                  p.gender, p.patient_number
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        return {
            'encounter_id': encounter_id,
            'workflow_status': '',
            'payment_status': '',
            'payer_type': '',
            'steps': [],
            'current_station': None,
            'progress': {'completed_count': 0, 'total_count': 0, 'percent': 0},
            'medical_data_summary': {
                'recorded_stations_count': 0,
                'total_clinical_stations': 0,
                'fit_status': None,
                'review_decision': None,
                'is_released': False,
                'stations': [],
            },
        }

    workflow_status = encounter['workflow_status'] or 'Not Started'
    payment_status = encounter['payment_status'] or 'Pending'
    payer_type = encounter['payer_type'] or 'Patient'

    pkg_rows = db.execute(
        """SELECT s.station_code, s.station_name, s.sequence_order
           FROM package_stations ps
           JOIN stations s ON ps.station_id = s.id
           WHERE ps.package_id = ?
             AND ps.is_required = 1
             AND UPPER(s.station_code) != 'RECEPTION'
           ORDER BY s.sequence_order ASC""",
        (encounter['package_id'],)
    ).fetchall()

    clinical_defs = []
    seen_codes = set()
    if pkg_rows:
        for row in pkg_rows:
            norm = _normalize_portal_station_code(row['station_code'])
            if norm in ('RECEPTION', 'CASHIER', 'RELEASE') or norm in seen_codes:
                continue
            seen_codes.add(norm)
            clinical_defs.append((norm, row['station_name']))
    else:
        for code, name, _ in STATION_SEQUENCE:
            norm = _normalize_portal_station_code(code)
            if norm == 'RECEPTION' or norm in seen_codes:
                continue
            seen_codes.add(norm)
            clinical_defs.append((norm, name))

    sr_rows = db.execute(
        """SELECT sr.station_code, sr.overall_status, sr.recorded_at, sr.is_locked,
                  u.full_name as recorded_by_name
           FROM station_results sr
           LEFT JOIN users u ON sr.recorded_by = u.id
           WHERE sr.encounter_id = ?""",
        (encounter_id,)
    ).fetchall()
    results_by_code = {}
    for row in sr_rows:
        norm = _normalize_portal_station_code(row['station_code'])
        results_by_code[norm] = row

    cl_rows = db.execute(
        """SELECT cl.status, cl.validated_at, cl.remarks, s.station_code,
                  u.full_name as validator_name
           FROM clearance_logs cl
           JOIN stations s ON cl.station_id = s.id
           LEFT JOIN users u ON cl.validated_by = u.id
           WHERE cl.encounter_id = ?
           ORDER BY cl.validated_at ASC, cl.id ASC""",
        (encounter_id,)
    ).fetchall()
    clearances_by_code = {}
    for row in cl_rows:
        norm = _normalize_portal_station_code(row['station_code'])
        clearances_by_code[norm] = row

    billing_row = db.execute(
        """SELECT bp.invoice_number, bp.official_receipt_number, bp.payment_method,
                  bp.payment_status, bp.amount_paid, bp.paid_at, bp.remarks,
                  u.full_name as cashier_name
           FROM billing_payments bp
           LEFT JOIN users u ON bp.cashier_id = u.id
           WHERE bp.encounter_id = ?
           ORDER BY bp.id DESC LIMIT 1""",
        (encounter_id,)
    ).fetchone()

    review_row = db.execute(
        """SELECT pr.*, u.full_name as physician_name
           FROM physician_reviews pr
           LEFT JOIN users u ON pr.physician_id = u.id
           WHERE pr.encounter_id = ?""",
        (encounter_id,)
    ).fetchone()

    release_row = db.execute(
        """SELECT rr.*, u.full_name as released_by_name
           FROM release_records rr
           LEFT JOIN users u ON rr.released_by = u.id
           WHERE rr.encounter_id = ?""",
        (encounter_id,)
    ).fetchone()

    steps = []

    # Step 1: RECEPTION
    reception_cl = clearances_by_code.get('RECEPTION')
    reception_completed = (
        (reception_cl is not None and reception_cl['status'] == 'Passed')
        or (workflow_status != 'Not Started')
    )
    if reception_completed:
        steps.append(_make_portal_step(
            1,
            'RECEPTION',
            'Reception Station',
            'completed',
            'Completed',
            remarks=(reception_cl['remarks'] if reception_cl and reception_cl['remarks'] else 'Intake and identity verified.'),
            validated_at=(reception_cl['validated_at'] if reception_cl else None),
            validator_name=(reception_cl['validator_name'] if reception_cl else None),
            overall_status='Passed',
            is_clinical=False,
        ))
    else:
        steps.append(_make_portal_step(
            1,
            'RECEPTION',
            'Reception Station',
            'ready',
            'Ready',
            remarks=(reception_cl['remarks'] if reception_cl and reception_cl['remarks'] else 'Present your Patient ID at Reception for intake verification.'),
            overall_status='Pending',
            is_clinical=False,
        ))

    # Step 2: CASHIER
    is_paid = payment_status in PORTAL_PAID_STATUSES
    if is_paid:
        cashier_remarks = f"Payment status: {payment_status}."
        if billing_row:
            receipt_no = billing_row['official_receipt_number'] or billing_row['invoice_number'] or ''
            method = billing_row['payment_method'] or 'Cash'
            cashier_remarks = f"Cleared via {method}" + (f" (Ref: {receipt_no})." if receipt_no else ".")
        steps.append(_make_portal_step(
            2,
            'CASHIER',
            'Cashier & Billing',
            'completed',
            'Completed',
            remarks=cashier_remarks,
            validated_at=(billing_row['paid_at'] if billing_row else None),
            validator_name=(billing_row['cashier_name'] if billing_row else None),
            overall_status=payment_status,
            is_clinical=False,
        ))
    elif reception_completed:
        steps.append(_make_portal_step(
            2,
            'CASHIER',
            'Cashier & Billing',
            'on_hold',
            'Payment Pending',
            remarks='Please settle billing at Cashier or confirm company coverage to unlock clinical stations.',
            overall_status=payment_status,
            is_clinical=False,
        ))
    else:
        steps.append(_make_portal_step(
            2,
            'CASHIER',
            'Cashier & Billing',
            'ready',
            'Ready',
            remarks='Proceed to Cashier to settle billing after Reception check-in.',
            overall_status=payment_status,
            is_clinical=False,
        ))

    # Check if Physician has already given final Fit clearance for release
    physician_approved_for_release = (
        workflow_status in ('Ready for Release', 'Completed', 'Released')
        and review_row is not None
        and review_row['fit_status'] == 'Fit for Employment'
    )

    # Steps 3..N-1: Clinical stations
    medical_stations = []
    for idx, (code, db_name) in enumerate(clinical_defs, start=3):
        sr = results_by_code.get(code)
        cl = clearances_by_code.get(code)
        cl_status = cl['status'] if cl else None
        sr_overall = sr['overall_status'] if sr else None

        validated_at = (cl['validated_at'] if cl and cl['validated_at'] else None) or (sr['recorded_at'] if sr and sr['recorded_at'] else None)
        validator_name = (cl['validator_name'] if cl and cl['validator_name'] else None) or (sr['recorded_by_name'] if sr and sr['recorded_by_name'] else None)
        overall_status = sr_overall or cl_status or 'Pending'
        remarks = (cl['remarks'] if cl and cl['remarks'] else '') or ''
        lock_reason = ''

        if sr_overall == 'Needs Correction':
            status = 'on_hold'
            badge_label = 'Needs Correction'
            if not remarks:
                remarks = 'Station returned by physician for follow-up or correction.'
        elif cl_status == 'Hold' and not (physician_approved_for_release and sr_overall != 'Needs Correction'):
            status = 'on_hold'
            badge_label = 'On Hold'
            if not remarks:
                remarks = 'Findings flagged for medical review.'
        elif cl_status == 'Failed':
            status = 'on_hold'
            badge_label = 'On Hold'
            if not remarks:
                remarks = 'Station clearance requires medical follow-up.'
        elif code == 'LAB' and sr is None and (cl_status == 'Pending' or workflow_status == 'Sample Submitted'):
            status = 'sample_submitted'
            badge_label = 'Sample Submitted'
            if not remarks:
                remarks = 'Laboratory specimen collected and received. Results pending analysis.'
        elif sr is not None or cl_status == 'Passed':
            status = 'completed'
            badge_label = 'Completed'
            if cl_status == 'Hold' and physician_approved_for_release:
                remarks = 'Reviewed and cleared by attending physician.'
            elif not remarks:
                remarks = 'Examination completed.'
        else:
            unlocked, raw_reason = is_station_unlocked(db, encounter_id, code)
            clean_reason = _strip_locked_prefix(raw_reason)
            if unlocked and not reception_completed:
                unlocked = False
                clean_reason = 'Reception intake verification must be completed before proceeding.'
            if unlocked:
                status = 'ready'
                badge_label = 'Ready'
            else:
                status = 'locked'
                badge_label = 'Locked'
                lock_reason = clean_reason or 'Prerequisite requirement not yet completed.'

        step = _make_portal_step(
            idx,
            code,
            db_name,
            status,
            badge_label,
            lock_reason=lock_reason,
            remarks=remarks,
            validated_at=validated_at,
            validator_name=validator_name,
            overall_status=overall_status,
            is_clinical=True,
        )
        steps.append(step)

        medical_stations.append({
            'station_code': step['station_code'],
            'station_name': step['station_name'],
            'category': step['category'],
            'icon': step['icon'],
            'status': step['status'],
            'badge_label': step['badge_label'],
            'recorded': sr is not None,
            'recorded_at': _format_portal_timestamp(sr['recorded_at']) if sr else None,
        })

    # Final Step: RELEASE
    release_step_num = len(steps) + 1
    is_released = (workflow_status == 'Released') or (release_row is not None)
    if is_released:
        release_remarks = 'PEME medical clearance certificate released.'
        if release_row:
            channel = release_row['dispatch_channel'] or 'Personal Release'
            release_remarks = f"Released to {release_row['release_to']} via {channel}."
        steps.append(_make_portal_step(
            release_step_num,
            'RELEASE',
            'Certificate Release',
            'completed',
            'Completed',
            remarks=release_remarks,
            validated_at=(release_row['release_date'] if release_row else None),
            validator_name=(release_row['released_by_name'] if release_row else None),
            overall_status='Released',
            is_clinical=False,
        ))
    elif workflow_status in ('Completed', 'Ready for Release'):
        steps.append(_make_portal_step(
            release_step_num,
            'RELEASE',
            'Certificate Release',
            'ready',
            'Ready',
            remarks='Medical evaluation approved. Proceed to Medical Records for certificate release.',
            validated_at=(review_row['validated_at'] if review_row else None),
            validator_name=(review_row['physician_name'] if review_row else None),
            overall_status=(review_row['fit_status'] if review_row else workflow_status),
            is_clinical=False,
        ))
    elif workflow_status == 'Medical Hold':
        hold_remarks = (
            review_row['medical_remarks']
            if review_row and review_row['medical_remarks']
            else 'Encounter placed on Medical Hold pending physician clearance.'
        )
        steps.append(_make_portal_step(
            release_step_num,
            'RELEASE',
            'Certificate Release',
            'on_hold',
            'Medical Hold',
            remarks=hold_remarks,
            validated_at=(review_row['validated_at'] if review_row else None),
            validator_name=(review_row['physician_name'] if review_row else None),
            overall_status=(review_row['fit_status'] if review_row else 'Medical Hold'),
            is_clinical=False,
        ))
    else:
        steps.append(_make_portal_step(
            release_step_num,
            'RELEASE',
            'Certificate Release',
            'locked',
            'Locked',
            lock_reason='Complete all required clinical examinations and physician evaluation before release.',
            overall_status=workflow_status,
            is_clinical=False,
        ))

    total_count = len(steps)
    completed_count = sum(1 for s in steps if s['status'] in ('completed', 'sample_submitted'))
    percent = int(round((completed_count / total_count) * 100)) if total_count > 0 else 0

    current_station = _build_current_station_spotlight(steps, review_row, release_row)

    medical_data_summary = {
        'recorded_stations_count': sum(1 for st in medical_stations if st['recorded']),
        'total_clinical_stations': len(medical_stations),
        'fit_status': review_row['fit_status'] if review_row else None,
        'review_decision': review_row['review_decision'] if review_row else None,
        'medical_remarks': review_row['medical_remarks'] if review_row else None,
        'physician_name': review_row['physician_name'] if review_row else None,
        'validated_at': _format_portal_timestamp(review_row['validated_at']) if review_row else None,
        'is_released': is_released,
        'release_date': _format_portal_timestamp(release_row['release_date']) if release_row else None,
        'release_to': release_row['release_to'] if release_row else None,
        'dispatch_channel': release_row['dispatch_channel'] if release_row else None,
        'stations': medical_stations,
    }

    return {
        'encounter_id': encounter_id,
        'workflow_status': workflow_status,
        'payment_status': payment_status,
        'payer_type': payer_type,
        'steps': steps,
        'current_station': current_station,
        'progress': {
            'completed_count': completed_count,
            'total_count': total_count,
            'percent': percent,
        },
        'medical_data_summary': medical_data_summary,
    }
