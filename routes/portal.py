import datetime
import threading
import time
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from database.db import get_db
from services.audit import get_client_ip, log_action
from services.barcode import generate_qr_base64
from services.workflow import (
    PORTAL_STATION_METADATA,
    STATION_SEQUENCE,
    generate_patient_number,
    get_patient_portal_roadmap,
)

portal_bp = Blueprint('portal', __name__, url_prefix='/portal')

PORTAL_RATE_LIMIT_MAX_ATTEMPTS = 5
PORTAL_IP_RATE_LIMIT_MAX_ATTEMPTS = 20
PORTAL_RATE_LIMIT_WINDOW_SECONDS = 300
PORTAL_RATE_LIMIT_MAX_KEYS = 2000
_portal_track_failures: dict[tuple[str, str], list[float]] = {}
_portal_rate_lock = threading.Lock()

SAFE_PORTAL_STATION_KEYS = (
    'station_code',
    'station_name',
    'category',
    'icon',
    'status',
    'badge_label',
    'recorded',
    'recorded_at',
)


def reset_portal_rate_limit():
    """Clears in-memory portal verification rate-limit state (intended for tests)."""
    with _portal_rate_lock:
        _portal_track_failures.clear()


def _prune_portal_attempts_locked(rate_key: tuple[str, str], now: float) -> list[float]:
    cutoff = now - PORTAL_RATE_LIMIT_WINDOW_SECONDS
    if len(_portal_track_failures) > PORTAL_RATE_LIMIT_MAX_KEYS:
        stale_keys = [
            k for k, vals in _portal_track_failures.items()
            if not any(ts > cutoff for ts in vals)
        ]
        for k in stale_keys:
            _portal_track_failures.pop(k, None)
        while len(_portal_track_failures) > PORTAL_RATE_LIMIT_MAX_KEYS:
            _portal_track_failures.pop(next(iter(_portal_track_failures)), None)

    recent = [ts for ts in _portal_track_failures.get(rate_key, []) if ts > cutoff]
    if recent:
        _portal_track_failures[rate_key] = recent
    else:
        _portal_track_failures.pop(rate_key, None)
    return recent


def _is_portal_rate_limited(rate_key: tuple[str, str], ip_key: tuple[str, str], now: float) -> bool:
    with _portal_rate_lock:
        target_recent = _prune_portal_attempts_locked(rate_key, now)
        ip_recent = _prune_portal_attempts_locked(ip_key, now)
        return (
            len(target_recent) >= PORTAL_RATE_LIMIT_MAX_ATTEMPTS
            or len(ip_recent) >= PORTAL_IP_RATE_LIMIT_MAX_ATTEMPTS
        )


def _record_portal_failure(rate_key: tuple[str, str], ip_key: tuple[str, str], now: float) -> None:
    with _portal_rate_lock:
        target_recent = _prune_portal_attempts_locked(rate_key, now)
        target_recent.append(now)
        _portal_track_failures[rate_key] = target_recent

        ip_recent = _prune_portal_attempts_locked(ip_key, now)
        ip_recent.append(now)
        _portal_track_failures[ip_key] = ip_recent


def _clear_portal_failures(rate_key: tuple[str, str]) -> None:
    with _portal_rate_lock:
        _portal_track_failures.pop(rate_key, None)

PATIENT_FORM_FIELDS = (
    'first_name', 'middle_name', 'last_name', 'gender', 'dob',
    'passport_number', 'agency_id', 'destination_country', 'employer',
    'occupation', 'seafarer_rank', 'flag_state', 'civil_status', 'religion',
    'nationality', 'place_of_birth', 'seamans_book_no', 'contact_number',
    'email_address', 'permanent_address'
)


def _get_portal_catalog(db):
    """Returns active agencies, medical packages, and str(package_id) -> station list map."""
    agencies = db.execute(
        "SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY agency_name ASC"
    ).fetchall()
    packages = db.execute(
        "SELECT id, package_name, description, price FROM medical_packages WHERE is_active = 1 ORDER BY id ASC"
    ).fetchall()

    pkg_station_rows = db.execute(
        """SELECT ps.package_id, s.station_code, s.station_name
           FROM package_stations ps
           JOIN stations s ON ps.station_id = s.id
           JOIN medical_packages mp ON ps.package_id = mp.id
           WHERE mp.is_active = 1
             AND ps.is_required = 1
             AND UPPER(s.station_code) != 'RECEPTION'
           ORDER BY ps.package_id ASC, s.sequence_order ASC"""
    ).fetchall()

    grouped = {}
    seen_per_pkg = {}
    for row in pkg_station_rows:
        pkg_key = str(row['package_id'])
        raw_code = (row['station_code'] or '').strip().upper()
        code = 'PHYSICIAN' if raw_code == 'PE' else raw_code
        if code in ('RECEPTION', 'CASHIER', 'RELEASE'):
            continue
        seen = seen_per_pkg.setdefault(pkg_key, set())
        if code in seen:
            continue
        seen.add(code)
        meta_name = PORTAL_STATION_METADATA.get(code, {}).get('name') or row['station_name']
        grouped.setdefault(pkg_key, []).append({'code': code, 'name': meta_name})

    default_clinical = [
        {
            'code': code,
            'name': PORTAL_STATION_METADATA.get(code, {}).get('name') or name
        }
        for code, name, _ in STATION_SEQUENCE
        if code != 'RECEPTION'
    ]

    package_stations_map = {}
    for pkg in packages:
        pkg_key = str(pkg['id'])
        package_stations_map[pkg_key] = grouped.get(pkg_key) or list(default_clinical)

    return agencies, packages, package_stations_map


def _extract_portal_form_data(form):
    """Collects all 20 patient columns and package_id with standard portal defaults."""
    data = {field: (form.get(field) or '').strip() for field in PATIENT_FORM_FIELDS}
    data['package_id'] = (form.get('package_id') or '').strip()
    if not data['nationality']:
        data['nationality'] = 'Filipino'
    if not data['civil_status']:
        data['civil_status'] = 'Single'
    return data


def _validate_portal_payload(db, data):
    """Validates required fields, demographics, and active agency/package references."""
    if data['agency_id'] == 'other':
        return None, 'Please select a registered recruitment agency. Contact clinic admissions to add a new agency.'

    required_fields = (
        'first_name', 'last_name', 'gender', 'dob',
        'agency_id', 'package_id', 'destination_country', 'employer'
    )
    if any(not data[field] for field in required_fields):
        return None, 'Please complete all required fields.'

    if data['gender'] not in ('Male', 'Female'):
        return None, 'Please select a valid gender (Male or Female).'

    try:
        dob_date = datetime.date.fromisoformat(data['dob'])
        if dob_date > datetime.date.today():
            return None, 'Date of Birth cannot be in the future.'
    except ValueError:
        return None, 'Please enter a valid Date of Birth (YYYY-MM-DD).'

    try:
        agency_id_int = int(data['agency_id'])
        package_id_int = int(data['package_id'])
    except ValueError:
        return None, 'Invalid agency or medical package selection.'

    valid_agency = db.execute(
        "SELECT id FROM agencies WHERE id = ? AND is_active = 1",
        (agency_id_int,)
    ).fetchone()
    if not valid_agency:
        return None, 'Selected recruitment agency is not active or does not exist.'

    valid_package = db.execute(
        "SELECT id FROM medical_packages WHERE id = ? AND is_active = 1",
        (package_id_int,)
    ).fetchone()
    if not valid_package:
        return None, 'Selected medical package is not active or does not exist.'

    validated = dict(data)
    validated['agency_id_int'] = agency_id_int
    validated['package_id_int'] = package_id_int
    return validated, None


def _render_register_error(db, message, form_data=None):
    flash(message, 'danger')
    agencies, packages, package_stations_map = _get_portal_catalog(db)
    return render_template(
        'portal/register.html',
        agencies=agencies,
        packages=packages,
        package_stations_map=package_stations_map,
        form_data=form_data or {},
    ), 400


def _fetch_portal_patient_by_number(db, patient_number: str):
    return db.execute(
        """SELECT p.*, COALESCE(a.agency_name, 'N/A') as agency_name,
                  e.id as encounter_id, e.package_id, e.workflow_status,
                  e.payment_status, e.payer_type, e.registered_at, e.completed_at,
                  COALESCE(mp.package_name, 'N/A') as package_name,
                  COALESCE(mp.price, 0.0) as package_price
           FROM patients p
           LEFT JOIN agencies a ON p.agency_id = a.id
           JOIN peme_encounters e ON p.id = e.patient_id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE UPPER(TRIM(p.patient_number)) = UPPER(TRIM(?))
           ORDER BY e.id DESC LIMIT 1""",
        (patient_number,)
    ).fetchone()


def _find_patient_for_name_lookup(db, first_name: str, last_name: str, dob: str, passport: str):
    base_select = """SELECT p.*, COALESCE(a.agency_name, 'N/A') as agency_name,
                            e.id as encounter_id, e.package_id, e.workflow_status,
                            e.payment_status, e.payer_type, e.registered_at, e.completed_at,
                            COALESCE(mp.package_name, 'N/A') as package_name,
                            COALESCE(mp.price, 0.0) as package_price
                     FROM patients p
                     LEFT JOIN agencies a ON p.agency_id = a.id
                     JOIN peme_encounters e ON p.id = e.patient_id
                     LEFT JOIN medical_packages mp ON e.package_id = mp.id"""

    if passport and first_name and last_name:
        return db.execute(
            base_select + """
            WHERE LOWER(TRIM(p.last_name)) = LOWER(TRIM(?))
              AND LOWER(TRIM(p.first_name)) = LOWER(TRIM(?))
              AND p.dob = ?
              AND p.passport_number IS NOT NULL
              AND TRIM(p.passport_number) != ''
              AND UPPER(TRIM(p.passport_number)) = UPPER(TRIM(?))
            ORDER BY e.id DESC LIMIT 1""",
            (last_name, first_name, dob, passport)
        ).fetchone()

    if passport:
        return db.execute(
            base_select + """
            WHERE p.passport_number IS NOT NULL
              AND TRIM(p.passport_number) != ''
              AND UPPER(TRIM(p.passport_number)) = UPPER(TRIM(?))
              AND p.dob = ?
            ORDER BY e.id DESC LIMIT 1""",
            (passport, dob)
        ).fetchone()

    return db.execute(
        base_select + """
        WHERE LOWER(TRIM(p.last_name)) = LOWER(TRIM(?))
          AND LOWER(TRIM(p.first_name)) = LOWER(TRIM(?))
          AND p.dob = ?
        ORDER BY e.id DESC LIMIT 1""",
        (last_name, first_name, dob)
    ).fetchone()


def _render_verified_tracker(db, patient):
    roadmap = get_patient_portal_roadmap(db, patient['encounter_id'])
    qr_code_base64 = generate_qr_base64(patient['patient_number'])
    clearance_history = db.execute(
        """SELECT cl.*, s.station_code, s.station_name, u.full_name as validator_name
           FROM clearance_logs cl
           JOIN stations s ON cl.station_id = s.id
           LEFT JOIN users u ON cl.validated_by = u.id
           WHERE cl.encounter_id = ?
           ORDER BY cl.validated_at ASC""",
        (patient['encounter_id'],)
    ).fetchall()
    agencies, packages, package_stations_map = _get_portal_catalog(db)

    return render_template(
        'portal/track.html',
        patient=patient,
        roadmap=roadmap,
        qr_code_base64=qr_code_base64,
        clearance_history=clearance_history,
        agencies=agencies,
        packages=packages,
        package_stations_map=package_stations_map,
        is_editable=(patient['workflow_status'] == 'Not Started'),
        is_verified=True,
        verified_patient_number=patient['patient_number'],
    )


@portal_bp.route('/', methods=['GET'])
def index():
    if session.get('portal_verified_patient'):
        return redirect(url_for('portal.track_patient'))
    return redirect(url_for('portal.register'))


@portal_bp.route('/register', methods=['GET', 'POST'])
def register():
    db = get_db()
    if request.method == 'POST':
        form_data = _extract_portal_form_data(request.form)
        payload, error_msg = _validate_portal_payload(db, form_data)
        if error_msg:
            return _render_register_error(db, error_msg, form_data=form_data)

        # Duplicate Active Registration Guard
        if payload['passport_number']:
            existing = db.execute(
                """SELECT p.patient_number
                   FROM patients p
                   JOIN peme_encounters e ON p.id = e.patient_id
                   WHERE e.workflow_status NOT IN ('Completed', 'Released')
                     AND (
                         (LOWER(TRIM(p.first_name)) = LOWER(TRIM(?))
                          AND LOWER(TRIM(p.last_name)) = LOWER(TRIM(?))
                          AND p.dob = ?)
                         OR (p.passport_number IS NOT NULL
                             AND TRIM(p.passport_number) != ''
                             AND UPPER(TRIM(p.passport_number)) = UPPER(TRIM(?)))
                     )
                   ORDER BY e.id DESC LIMIT 1""",
                (payload['first_name'], payload['last_name'], payload['dob'], payload['passport_number'])
            ).fetchone()
        else:
            existing = db.execute(
                """SELECT p.patient_number
                   FROM patients p
                   JOIN peme_encounters e ON p.id = e.patient_id
                   WHERE e.workflow_status NOT IN ('Completed', 'Released')
                     AND LOWER(TRIM(p.first_name)) = LOWER(TRIM(?))
                     AND LOWER(TRIM(p.last_name)) = LOWER(TRIM(?))
                     AND p.dob = ?
                   ORDER BY e.id DESC LIMIT 1""",
                (payload['first_name'], payload['last_name'], payload['dob'])
            ).fetchone()

        if existing:
            flash(
                'An active registration matching these details already exists. Please verify your existing registration on the tracking portal.',
                'info'
            )
            return redirect(url_for('portal.track_patient'))

        # Atomic patient insert and encounter creation
        try:
            with db:
                patient_number = generate_patient_number(db)
                cursor = db.execute(
                    """INSERT INTO patients (
                        patient_number, first_name, middle_name, last_name, gender, dob,
                        passport_number, agency_id, destination_country, employer,
                        occupation, seafarer_rank, flag_state, civil_status, religion,
                        nationality, place_of_birth, seamans_book_no, contact_number,
                        email_address, permanent_address
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        patient_number,
                        payload['first_name'],
                        payload['middle_name'],
                        payload['last_name'],
                        payload['gender'],
                        payload['dob'],
                        payload['passport_number'],
                        payload['agency_id_int'],
                        payload['destination_country'],
                        payload['employer'],
                        payload['occupation'],
                        payload['seafarer_rank'],
                        payload['flag_state'],
                        payload['civil_status'],
                        payload['religion'],
                        payload['nationality'],
                        payload['place_of_birth'],
                        payload['seamans_book_no'],
                        payload['contact_number'],
                        payload['email_address'],
                        payload['permanent_address'],
                    )
                )
                patient_id = cursor.lastrowid

                # Create initial PEME Encounter
                db.execute(
                    """INSERT INTO peme_encounters (patient_id, package_id, workflow_status, payment_status)
                       VALUES (?, ?, 'Not Started', 'Pending')""",
                    (patient_id, payload['package_id_int'])
                )

            log_action(
                'SELF_REGISTER',
                'Public Portal',
                f"Patient {patient_number} ({payload['last_name']}, {payload['first_name']}) self-registered."
            )
            session['portal_verified_patient'] = patient_number
            flash(
                f"Registration successful! Your Patient ID is {patient_number}. Please save this ID to verify your status.",
                "success"
            )
            return redirect(url_for('portal.track_patient', patient_number=patient_number))

        except Exception:
            return _render_register_error(
                db,
                "Registration error: Could not complete intake. Please verify your details.",
                form_data=form_data
            )

    agencies, packages, package_stations_map = _get_portal_catalog(db)
    return render_template(
        'portal/register.html',
        agencies=agencies,
        packages=packages,
        package_stations_map=package_stations_map,
        form_data={},
    )


@portal_bp.route('/track', methods=['GET', 'POST'])
@portal_bp.route('/track/<patient_number>', methods=['GET', 'POST'])
def track_patient(patient_number=None):
    db = get_db()
    session_verified_num = session.get('portal_verified_patient')

    if request.method == 'POST':
        lookup_mode = request.form.get('lookup_mode', 'id').strip().lower()
        client_ip = get_client_ip()
        now = time.monotonic()

        if lookup_mode == 'name':
            first_name = request.form.get('first_name', '').strip()
            last_name = request.form.get('last_name', '').strip()
            verify_dob = request.form.get('dob', '').strip()
            verify_passport = (request.form.get('passport') or request.form.get('passport_number') or '').strip()

            identifier = f"name:{first_name.lower()}:{last_name.lower()}"
            rate_key = (client_ip, identifier)
            ip_key = (client_ip, '__ip__')
            if _is_portal_rate_limited(rate_key, ip_key, now):
                log_action('PORTAL_VERIFY_FAILED', 'Public Portal', f"Rate limit exceeded for name lookup ({identifier}).")
                flash('Too many failed verification attempts. Please wait 5 minutes before trying again.', 'danger')
                return render_template(
                    'portal/track.html',
                    patient=None,
                    clearance_history=[],
                    is_verified=False,
                    verified_patient_number=session_verified_num,
                    lookup_mode='name',
                ), 429

            if not verify_dob or (not verify_passport and (not first_name or not last_name)):
                _record_portal_failure(rate_key, ip_key, now)
                log_action('PORTAL_VERIFY_FAILED', 'Public Portal', "Name lookup failed: missing required fields.")
                flash(
                    'Please enter your Date of Birth along with your Full Name (First & Last) or Passport Number.',
                    'danger'
                )
                return render_template(
                    'portal/track.html',
                    patient=None,
                    clearance_history=[],
                    is_verified=False,
                    verified_patient_number=session_verified_num,
                    lookup_mode='name',
                )

            patient = _find_patient_for_name_lookup(db, first_name, last_name, verify_dob, verify_passport)
            if not patient:
                _record_portal_failure(rate_key, ip_key, now)
                log_action('PORTAL_VERIFY_FAILED', 'Public Portal', f"Name lookup failed for {last_name}, {first_name}.")
                flash(
                    'No matching patient record found. Please verify your details and Date of Birth.',
                    'danger'
                )
                return render_template(
                    'portal/track.html',
                    patient=None,
                    clearance_history=[],
                    is_verified=False,
                    verified_patient_number=session_verified_num,
                    lookup_mode='name',
                )

            _clear_portal_failures(rate_key)
            session['portal_verified_patient'] = patient['patient_number']
            log_action('PORTAL_VERIFY_SUCCESS', 'Public Portal', f"Patient {patient['patient_number']} verified via name lookup.")
            return _render_verified_tracker(db, patient)

        # Default lookup_mode == 'id'
        p_num = (patient_number or request.form.get('patient_number', '') or request.args.get('patient_number', '')).strip()
        verify_dob = request.form.get('dob', '').strip()
        verify_passport = (request.form.get('passport') or request.form.get('passport_number') or '').strip()
        verify_last_name = request.form.get('last_name', '').strip()

        rate_key = (client_ip, f"id:{p_num.upper()}")
        ip_key = (client_ip, '__ip__')
        if _is_portal_rate_limited(rate_key, ip_key, now):
            log_action('PORTAL_VERIFY_FAILED', 'Public Portal', f"Rate limit exceeded for Patient ID '{p_num}'.")
            flash('Too many failed verification attempts. Please wait 5 minutes before trying again.', 'danger')
            return render_template(
                'portal/track.html',
                patient=None,
                clearance_history=[],
                target_patient_number=p_num or None,
                is_verified=False,
                verified_patient_number=session_verified_num,
                lookup_mode='id',
            ), 429

        if not p_num:
            _record_portal_failure(rate_key, ip_key, now)
            log_action('PORTAL_VERIFY_FAILED', 'Public Portal', "ID lookup failed: missing Patient ID.")
            flash('Please enter your Patient ID Number and Date of Birth.', 'danger')
            return render_template(
                'portal/track.html',
                patient=None,
                clearance_history=[],
                is_verified=False,
                verified_patient_number=session_verified_num,
                lookup_mode='id',
            )

        patient = _fetch_portal_patient_by_number(db, p_num)
        if not patient:
            _record_portal_failure(rate_key, ip_key, now)
            log_action('PORTAL_VERIFY_FAILED', 'Public Portal', f"ID lookup failed: Patient ID '{p_num}' not found.")
            flash('Patient record not found. Please check your Patient ID Number.', 'danger')
            return render_template(
                'portal/track.html',
                patient=None,
                clearance_history=[],
                target_patient_number=p_num,
                is_verified=False,
                verified_patient_number=session_verified_num,
                lookup_mode='id',
            )

        dob_match = bool(verify_dob) and (str(patient['dob']).strip()[:10] == verify_dob)
        req_pass = verify_passport.strip().upper()
        db_pass = str(patient['passport_number'] or '').strip().upper()
        req_last = verify_last_name.strip().lower()
        db_last = str(patient['last_name'] or '').strip().lower()

        if db_pass:
            secondary_match = (bool(req_pass) and req_pass == db_pass) or (bool(req_last) and req_last == db_last)
        else:
            secondary_match = (not req_pass) and (not req_last or req_last == db_last)

        if not (dob_match and secondary_match):
            _record_portal_failure(rate_key, ip_key, now)
            log_action('PORTAL_VERIFY_FAILED', 'Public Portal', f"Verification failed for Patient ID '{patient['patient_number']}'.")
            flash('Verification failed: Date of Birth and Passport Number / Last Name did not match records for this Patient ID.', 'danger')
            return render_template(
                'portal/track.html',
                patient=None,
                clearance_history=[],
                target_patient_number=patient['patient_number'],
                needs_verification=True,
                is_verified=False,
                verified_patient_number=session_verified_num,
                lookup_mode='id',
            )

        _clear_portal_failures(rate_key)
        session['portal_verified_patient'] = patient['patient_number']
        log_action('PORTAL_VERIFY_SUCCESS', 'Public Portal', f"Patient {patient['patient_number']} verified via ID lookup.")
        return _render_verified_tracker(db, patient)

    # GET request
    p_num = (patient_number or request.args.get('patient_number') or '').strip()
    if not p_num and session_verified_num:
        p_num = session_verified_num

    if not p_num:
        return render_template(
            'portal/track.html',
            patient=None,
            clearance_history=[],
            is_verified=False,
            verified_patient_number=session_verified_num,
        )

    patient = _fetch_portal_patient_by_number(db, p_num)
    if not patient:
        if session_verified_num and p_num.upper() == session_verified_num.upper():
            session.pop('portal_verified_patient', None)
            session_verified_num = None
        flash('Patient record not found. Please check your Patient ID Number.', 'danger')
        return render_template(
            'portal/track.html',
            patient=None,
            clearance_history=[],
            is_verified=False,
            verified_patient_number=session_verified_num,
        )

    if session_verified_num and session_verified_num == patient['patient_number']:
        return _render_verified_tracker(db, patient)

    return render_template(
        'portal/track.html',
        patient=None,
        clearance_history=[],
        target_patient_number=patient['patient_number'],
        needs_verification=True,
        is_verified=False,
        verified_patient_number=session_verified_num,
    )


@portal_bp.route('/update-profile', methods=['POST'])
def update_profile():
    verified_pnum = session.get('portal_verified_patient')
    if not verified_pnum:
        flash('Please verify your identity before updating profile details.', 'danger')
        return redirect(url_for('portal.track_patient'))

    form_pnum = request.form.get('patient_number', '').strip()
    if form_pnum and form_pnum.upper() != verified_pnum.upper():
        flash('Unauthorized profile update request.', 'danger')
        return redirect(url_for('portal.track_patient', patient_number=verified_pnum))

    db = get_db()
    record = db.execute(
        """SELECT p.id as patient_id, p.patient_number, e.id as encounter_id, e.workflow_status
           FROM patients p
           JOIN peme_encounters e ON p.id = e.patient_id
           WHERE p.patient_number = ?
           ORDER BY e.id DESC LIMIT 1""",
        (verified_pnum,)
    ).fetchone()

    if not record:
        session.pop('portal_verified_patient', None)
        flash('Patient record not found.', 'danger')
        return redirect(url_for('portal.track_patient'))

    if record['workflow_status'] != 'Not Started':
        flash(
            'Profile editing is locked because clinic intake has already started. Please contact Reception for changes.',
            'warning'
        )
        return redirect(url_for('portal.track_patient', patient_number=verified_pnum))

    form_data = _extract_portal_form_data(request.form)
    payload, error_msg = _validate_portal_payload(db, form_data)
    if error_msg:
        flash(error_msg, 'danger')
        return redirect(url_for('portal.track_patient', patient_number=verified_pnum))

    with db:
        db.execute(
            """UPDATE patients
               SET first_name = ?, middle_name = ?, last_name = ?, gender = ?, dob = ?,
                   passport_number = ?, agency_id = ?, destination_country = ?, employer = ?,
                   occupation = ?, seafarer_rank = ?, flag_state = ?, civil_status = ?,
                   religion = ?, nationality = ?, place_of_birth = ?, seamans_book_no = ?,
                   contact_number = ?, email_address = ?, permanent_address = ?
               WHERE id = ?""",
            (
                payload['first_name'],
                payload['middle_name'],
                payload['last_name'],
                payload['gender'],
                payload['dob'],
                payload['passport_number'],
                payload['agency_id_int'],
                payload['destination_country'],
                payload['employer'],
                payload['occupation'],
                payload['seafarer_rank'],
                payload['flag_state'],
                payload['civil_status'],
                payload['religion'],
                payload['nationality'],
                payload['place_of_birth'],
                payload['seamans_book_no'],
                payload['contact_number'],
                payload['email_address'],
                payload['permanent_address'],
                record['patient_id'],
            )
        )
        db.execute(
            "UPDATE peme_encounters SET package_id = ? WHERE id = ? AND workflow_status = 'Not Started'",
            (payload['package_id_int'], record['encounter_id'])
        )

    log_action(
        'UPDATE_PORTAL_PROFILE',
        'Public Portal',
        f"Patient {verified_pnum} ({payload['last_name']}, {payload['first_name']}) updated profile before intake."
    )
    flash('Your profile details have been updated successfully.', 'success')
    return redirect(url_for('portal.track_patient', patient_number=verified_pnum))


@portal_bp.route('/api/status/<patient_number>', methods=['GET'])
def api_patient_status(patient_number):
    verified_pnum = session.get('portal_verified_patient')
    if not verified_pnum or verified_pnum != patient_number:
        return jsonify({'error': 'Forbidden. Patient session verification required.'}), 403

    db = get_db()
    row = db.execute(
        """SELECT p.patient_number, e.id as encounter_id, e.workflow_status,
                  e.payment_status, e.payer_type,
                  COALESCE(mp.package_name, 'N/A') as package_name
           FROM patients p
           JOIN peme_encounters e ON p.id = e.patient_id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE p.patient_number = ?
           ORDER BY e.id DESC LIMIT 1""",
        (patient_number,)
    ).fetchone()

    if not row:
        return jsonify({'error': 'Patient encounter not found.'}), 404

    roadmap = get_patient_portal_roadmap(db, row['encounter_id'])
    if isinstance(roadmap.get('medical_data_summary'), dict):
        stations = roadmap['medical_data_summary'].get('stations') or []
        roadmap['medical_data_summary']['stations'] = [
            {k: st.get(k) for k in SAFE_PORTAL_STATION_KEYS}
            for st in stations
            if isinstance(st, dict)
        ]

    return jsonify({
        'patient_number': row['patient_number'],
        'workflow_status': row['workflow_status'],
        'payment_status': row['payment_status'] or 'Pending',
        'payer_type': row['payer_type'] or 'Patient',
        'package_name': row['package_name'],
        'is_editable': (row['workflow_status'] == 'Not Started'),
        'roadmap': roadmap,
    }), 200


@portal_bp.route('/logout', methods=['POST'])
def logout_portal():
    session.pop('portal_verified_patient', None)
    flash('You have been signed out of the patient tracker.', 'info')
    return redirect(url_for('portal.track_patient'))
