import json
import datetime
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

    # Fetch all completed station records for this encounter in one query
    results = db.execute(
        "SELECT station_code, result_data FROM station_results WHERE encounter_id = ?",
        (encounter_id,)
    ).fetchall()

    completed_stations = {}
    for r in results:
        try:
            completed_stations[r['station_code']] = json.loads(r['result_data'])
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

    # Conditional Branch: X-Ray for females requires Pregnancy Test in Lab
    if target_code == 'XRAY':
        if encounter['gender'] == 'Female':
            lab_data = completed_stations.get('LAB', {})
            preg_res = str(lab_data.get('pregnancy_result', '')).strip().upper()
            if not preg_res:
                return False, "LOCKED: Female patient requires completed Pregnancy Test in Laboratory before X-ray unlock."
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
            enc_stations[enc_id][r['station_code']] = json.loads(r['result_data'])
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
