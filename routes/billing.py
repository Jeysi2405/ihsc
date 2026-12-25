import math
import datetime
from services.workflow import get_encounter_slip_context
from services.barcode import generate_qr_base64
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required
from services.audit import log_action

billing_bp = Blueprint('billing', __name__, url_prefix='/billing')

def _next_sequence_value(db, seq_name: str) -> int:
    db.execute(
        "INSERT OR IGNORE INTO sequence_counters (seq_name, current_val) VALUES (?, 0)",
        (seq_name,)
    )
    row = db.execute(
        "UPDATE sequence_counters SET current_val = current_val + 1 WHERE seq_name = ? RETURNING current_val",
        (seq_name,)
    ).fetchone()
    return row['current_val'] if row else 1


def generate_invoice_number(db):
    """
    Atomically generates sequential invoice number: INV-YYYYMMDD-####
    """
    date_str = datetime.datetime.now().strftime('%Y%m%d')
    new_val = _next_sequence_value(db, f"invoice_{date_str}")
    return f"INV-{date_str}-{new_val:04d}"


def generate_receipt_number(db):
    """
    Atomically generates sequential official receipt number: OR-YYYYMMDD-#####
    """
    date_str = datetime.datetime.now().strftime('%Y%m%d')
    new_val = _next_sequence_value(db, f"receipt_{date_str}")
    return f"OR-{date_str}-{new_val:05d}"

@billing_bp.route('/dashboard')
@login_required
@roles_required('Cashier', 'Administrator', 'General Manager')
def dashboard():
    db = get_db()
    search_q = request.args.get('q', '').strip()
    status_filter = request.args.get('status', 'all').strip()

    # Base query for all patient encounters with billing information
    query = """
        SELECT e.id as encounter_id, e.workflow_status, e.payment_status, e.payer_type, e.registered_at,
               p.patient_number, p.first_name, p.middle_name, p.last_name, p.gender, p.dob,
               COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
               COALESCE(mp.package_name, 'Standard Medical Package') as package_name,
               COALESCE(mp.price, 0.0) as package_price,
               bp.invoice_number, bp.amount_paid, bp.payment_method, bp.official_receipt_number, bp.paid_at
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        LEFT JOIN agencies a ON p.agency_id = a.id
        LEFT JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN billing_payments bp ON bp.encounter_id = e.id
        WHERE 1=1
    """
    params = []

    if status_filter == 'pending':
        query += " AND (e.payment_status IS NULL OR e.payment_status = 'Pending')"
    elif status_filter == 'paid':
        query += " AND e.payment_status IN ('Paid', 'Cleared')"
    elif status_filter == 'company':
        query += " AND e.payment_status = 'Billed to Company'"

    if search_q:
        query += """ AND (
            p.patient_number LIKE ? OR 
            p.last_name LIKE ? OR 
            p.first_name LIKE ? OR 
            bp.invoice_number LIKE ? OR 
            bp.official_receipt_number LIKE ?
        )"""
        p_wild = f"%{search_q}%"
        params.extend([p_wild, p_wild, p_wild, p_wild, p_wild])

    query += " ORDER BY e.registered_at DESC"

    encounters = db.execute(query, params).fetchall()

    # Calculate Summary KPIs for Cashier
    kpi_pending_count = db.execute(
        "SELECT COUNT(*) FROM peme_encounters WHERE payment_status IS NULL OR payment_status = 'Pending'"
    ).fetchone()[0]

    kpi_paid_today_row = db.execute(
        """SELECT COUNT(*), COALESCE(SUM(amount_paid), 0.0)
           FROM billing_payments
           WHERE DATE(paid_at, 'localtime') = DATE('now', 'localtime') OR DATE(paid_at) = DATE('now')"""
    ).fetchone()
    kpi_paid_today_count = kpi_paid_today_row[0] if kpi_paid_today_row else 0
    kpi_paid_today_total = kpi_paid_today_row[1] if kpi_paid_today_row else 0.0

    kpi_total_revenue = db.execute(
        "SELECT COALESCE(SUM(amount_paid), 0.0) FROM billing_payments"
    ).fetchone()[0]

    stats = {
        'pending_count': kpi_pending_count,
        'paid_today_count': kpi_paid_today_count,
        'paid_today_total': kpi_paid_today_total,
        'total_revenue': kpi_total_revenue
    }

    return render_template(
        'billing/dashboard.html',
        encounters=encounters,
        search_q=search_q,
        status_filter=status_filter,
        stats=stats
    )


@billing_bp.route('/invoice/<int:encounter_id>', methods=['GET', 'POST'])
@login_required
@roles_required('Cashier', 'Administrator', 'General Manager')
def process_payment(encounter_id):
    db = get_db()

    encounter = db.execute(
        """SELECT e.id as encounter_id, e.workflow_status, e.payment_status, e.payer_type, e.registered_at,
                  p.id as patient_id, p.patient_number, p.first_name, p.middle_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Medical Package') as package_name,
                  COALESCE(mp.description, 'Standard Pre-Employment Screening Package') as package_desc,
                  COALESCE(mp.price, 3500.0) as package_price,
                  bp.id as payment_id, bp.invoice_number, bp.amount, bp.discount, bp.amount_paid, 
                  bp.payment_method, bp.official_receipt_number, bp.paid_at, bp.remarks,
                  u.full_name as cashier_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           LEFT JOIN billing_payments bp ON bp.encounter_id = e.id
           LEFT JOIN users u ON bp.cashier_id = u.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Encounter record not found.", "danger")
        return redirect(url_for('billing.dashboard'))

    if request.method == 'POST':
        payer_type = request.form.get('payer_type', 'Patient').strip()
        if payer_type not in ('Patient', 'Company'):
            payer_type = 'Patient'
        is_company = (payer_type == 'Company')
        payment_status = 'Billed to Company' if is_company else 'Paid'
        
        payment_method = 'Company Account' if is_company else (request.form.get('payment_method', 'Cash').strip() or 'Cash')
        try:
            discount = float(request.form.get('discount', 0.0) or 0.0)
            if not math.isfinite(discount) or discount < 0:
                discount = 0.0
        except ValueError:
            discount = 0.0

        package_price = float(encounter['package_price'])
        if discount > package_price:
            flash(f"Discount cannot exceed package price (₱{package_price:,.2f}).", "danger")
            return redirect(url_for('billing.process_payment', encounter_id=encounter_id))

        amount_paid = max(0.0, package_price - discount)
        remarks = request.form.get('remarks', '').strip()

        with db:
            # Check if already recorded
            if encounter['payment_id']:
                # Update existing payment
                db.execute(
                    """UPDATE billing_payments
                       SET payment_method = ?, discount = ?, amount_paid = ?, remarks = ?, cashier_id = ?, payment_status = ?
                       WHERE id = ?""",
                    (payment_method, discount, amount_paid, remarks, session.get('user_id'), payment_status, encounter['payment_id'])
                )
                invoice_num = encounter['invoice_number']
                receipt_num = encounter['official_receipt_number']
            else:
                invoice_num = generate_invoice_number(db)
                receipt_num = generate_receipt_number(db)
                db.execute(
                    """INSERT INTO billing_payments (
                        encounter_id, invoice_number, amount, discount, amount_paid,
                        payment_method, official_receipt_number, cashier_id, payment_status, remarks
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        encounter_id, invoice_num, package_price, discount, amount_paid,
                        payment_method, receipt_num, session.get('user_id'), payment_status, remarks
                    )
                )

            # Update encounter payment status and payer type
            db.execute(
                "UPDATE peme_encounters SET payment_status = ?, payer_type = ? WHERE id = ?",
                (payment_status, payer_type, encounter_id)
            )

        log_action(
            'BILLING_PAYMENT',
            'Cashier / Billing',
            f"Processed payment (Payer: {payer_type}, Status: {payment_status}) for Patient {encounter['patient_number']} (Invoice: {invoice_num}, OR: {receipt_num})."
        )

        if is_company:
            flash(f"Medical cost successfully billed to {encounter['agency_name']}! Examination route unlocked for Patient {encounter['patient_number']}.", "success")
        else:
            flash(f"Payment of ₱{amount_paid:,.2f} recorded successfully! Official Receipt: {receipt_num}. Examination route unlocked.", "success")
        return redirect(url_for('billing.receipt', encounter_id=encounter_id))

    return render_template('billing/invoice.html', encounter=encounter)


@billing_bp.route('/receipt/<int:encounter_id>')
@login_required
@roles_required('Receptionist', 'Cashier', 'Administrator', 'General Manager', 'Medical Records')
def receipt(encounter_id):
    db = get_db()
    
    receipt_data = db.execute(
        """SELECT e.id as encounter_id, e.registered_at, e.payment_status,
                  p.patient_number, p.first_name, p.middle_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Medical Package') as package_name,
                  COALESCE(mp.price, 0.0) as package_price,
                  bp.invoice_number, bp.amount, bp.discount, bp.amount_paid,
                  bp.payment_method, bp.official_receipt_number, bp.paid_at, bp.remarks,
                  u.full_name as cashier_name
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           JOIN billing_payments bp ON bp.encounter_id = e.id
           LEFT JOIN users u ON bp.cashier_id = u.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not receipt_data:
        flash("Official receipt record not found or payment has not been processed yet.", "warning")
        return redirect(url_for('billing.dashboard'))

    return render_template('billing/receipt.html', r=receipt_data)


# ==============================================================================
# Patient Intake & Admission Verification (Integrated from Reception)
# ==============================================================================

@billing_bp.route('/intake')
@login_required
@roles_required('Receptionist', 'Cashier', 'Administrator', 'General Manager')
def intake():
    db = get_db()
    search_q = request.args.get('q', '').strip()

    sql = """SELECT e.id as encounter_id, e.workflow_status, e.registered_at, e.payment_status, e.payer_type,
                    p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                    COALESCE(a.agency_name, 'Direct Walk-In') as agency_name, 
                    COALESCE(mp.package_name, 'Standard Medical Package') as package_name,
                    COALESCE(mp.price, 0.0) as package_price
             FROM peme_encounters e
             JOIN patients p ON e.patient_id = p.id
             LEFT JOIN agencies a ON p.agency_id = a.id
             LEFT JOIN medical_packages mp ON e.package_id = mp.id
             WHERE e.workflow_status IN ('Not Started', 'Registered', 'Pending Intake')"""
    params = []

    if search_q:
        sql += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ? OR a.agency_name LIKE ?)"
        wildcard = f"%{search_q}%"
        params.extend([wildcard, wildcard, wildcard, wildcard])

    sql += " ORDER BY e.registered_at ASC"
    encounters = db.execute(sql, tuple(params)).fetchall()

    return render_template('billing/intake.html', encounters=encounters, search_q=search_q)


@billing_bp.route('/verify/<int:encounter_id>', methods=['POST'])
@login_required
@roles_required('Receptionist', 'Cashier', 'Administrator', 'General Manager')
def verify_patient(encounter_id):
    db = get_db()
    
    encounter = db.execute(
        """SELECT e.id, e.payment_status, e.payer_type, p.patient_number, p.first_name, p.last_name 
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           WHERE e.id = ?""",
        (encounter_id,)
    ).fetchone()

    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(url_for('billing.intake'))

    user_id = session.get('user_id')
    with db:
        if encounter['payment_status'] in ['Paid', 'Cleared', 'Billed to Company']:
            next_status = 'In Progress'
            is_locked = 0
        else:
            next_status = 'In Progress'
            is_locked = 1  # Locked until payment receipt is generated
            
        db.execute(
            "UPDATE peme_encounters SET workflow_status = ?, is_locked = ? WHERE id = ?",
            (next_status, is_locked, encounter_id)
        )
        
        reception_station = db.execute("SELECT id FROM stations WHERE station_code = 'RECEPTION'").fetchone()
        if reception_station:
            remark_text = 'Patient intake and identity verified at Cashier / Admissions.'
            existing_cl = db.execute(
                "SELECT id FROM clearance_logs WHERE encounter_id = ? AND station_id = ? ORDER BY id DESC LIMIT 1",
                (encounter_id, reception_station['id'])
            ).fetchone()
            if existing_cl:
                db.execute(
                    """UPDATE clearance_logs
                       SET status = 'Passed', validated_by = ?, remarks = ?, validated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (user_id, remark_text, existing_cl['id'])
                )
            else:
                db.execute(
                    """INSERT INTO clearance_logs (encounter_id, station_id, status, validated_by, remarks)
                       VALUES (?, ?, 'Passed', ?, ?)""",
                    (encounter_id, reception_station['id'], user_id, remark_text)
                )

    log_action('VERIFY_INTAKE', 'Admissions / Cashier', f"Verified intake for Patient {encounter['patient_number']}.")
    flash(f"Patient {encounter['first_name']} {encounter['last_name']} verified successfully! Ready for routing slips and examination clearance.", "success")
    return redirect(url_for('billing.verified'))


# ==============================================================================
# Verified Patients Module (Slip & Form Downloads)
# ==============================================================================

@billing_bp.route('/verified')
@login_required
@roles_required('Receptionist', 'Cashier', 'Administrator', 'General Manager')
def verified():
    db = get_db()
    search_q = request.args.get('q', '').strip()

    sql = """SELECT e.id as encounter_id, e.workflow_status, e.registered_at, e.payment_status, e.payer_type,
                    p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                    COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                    COALESCE(mp.package_name, 'Standard Medical Package') as package_name,
                    COALESCE(mp.price, 0.0) as package_price,
                    COALESCE(bp.official_receipt_number, '') as receipt_no,
                    COALESCE(bp.invoice_number, '') as invoice_no
             FROM peme_encounters e
             JOIN patients p ON e.patient_id = p.id
             LEFT JOIN agencies a ON p.agency_id = a.id
             LEFT JOIN medical_packages mp ON e.package_id = mp.id
             LEFT JOIN billing_payments bp ON bp.encounter_id = e.id
             WHERE e.workflow_status NOT IN ('Not Started', 'Registered', 'Pending Intake')"""
    params = []

    if search_q:
        sql += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ? OR a.agency_name LIKE ?)"
        wildcard = f"%{search_q}%"
        params.extend([wildcard, wildcard, wildcard, wildcard])

    sql += " ORDER BY e.id DESC"
    encounters = db.execute(sql, tuple(params)).fetchall()

    return render_template('billing/verified.html', encounters=encounters, search_q=search_q)


# ==============================================================================
# Official Printable Slips & Examination Forms (Shared Helpers + Routes)
# ==============================================================================

CLEARANCE_PRINT_ROLES = ('Receptionist', 'Cashier', 'Administrator', 'General Manager', 'Medical Records', 'Physician')
LAB_REQUEST_PRINT_ROLES = ('Receptionist', 'Cashier', 'Administrator', 'General Manager', 'Lab Tech', 'Medical Records')
PSYCH_ENTRY_PRINT_ROLES = ('Receptionist', 'Cashier', 'Administrator', 'General Manager', 'Psychology Staff', 'Medical Records')
DEFAULT_LAB_REQUEST_TESTS = ['urinalysis', 'fecalysis', 'cbc', 'blood_chem', 'alcohol', 'hbsag', 'vdrl', 'hiv']


def render_clearance_slip(encounter_id, fallback_url):
    db = get_db()
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(fallback_url)
    qr_code_base64 = generate_qr_base64(encounter['patient_number'])
    return render_template(
        'print/route_clearance.html',
        encounter=encounter,
        age=age,
        clearances=clearances,
        today_str=today_str,
        qr_code_base64=qr_code_base64,
    )


def render_lab_request_slip(encounter_id, fallback_url):
    db = get_db()
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(fallback_url)
    return render_template(
        'print/lab_request_slip.html',
        encounter=encounter,
        age=age,
        requested_tests=DEFAULT_LAB_REQUEST_TESTS,
        today_str=today_str,
    )


def render_psych_entry_slip(encounter_id, fallback_url):
    db = get_db()
    encounter, age, clearances, today_str = get_encounter_slip_context(db, encounter_id)
    if not encounter:
        flash("Patient encounter record not found.", "danger")
        return redirect(fallback_url)
    return render_template(
        'print/psych_initial_entry.html',
        encounter=encounter,
        age=age,
        today_str=today_str,
    )


@billing_bp.route('/print/clearance/<int:encounter_id>')
@login_required
@roles_required(*CLEARANCE_PRINT_ROLES)
def print_clearance(encounter_id):
    return render_clearance_slip(encounter_id, url_for('billing.verified'))


@billing_bp.route('/print/lab_request/<int:encounter_id>')
@login_required
@roles_required(*LAB_REQUEST_PRINT_ROLES)
def print_lab_request(encounter_id):
    return render_lab_request_slip(encounter_id, url_for('billing.verified'))


@billing_bp.route('/print/psych_entry/<int:encounter_id>')
@login_required
@roles_required(*PSYCH_ENTRY_PRINT_ROLES)
def print_psych_entry(encounter_id):
    return render_psych_entry_slip(encounter_id, url_for('billing.verified'))
