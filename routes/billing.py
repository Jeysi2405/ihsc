import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required
from services.audit import log_action

billing_bp = Blueprint('billing', __name__, url_prefix='/billing')

def generate_invoice_number(db):
    """
    Atomically generates sequential invoice number: INV-YYYYMMDD-####
    """
    date_str = datetime.datetime.now().strftime('%Y%m%d')
    seq_name = f"invoice_{date_str}"
    db.execute(
        "INSERT OR IGNORE INTO sequence_counters (seq_name, current_val) VALUES (?, 0)",
        (seq_name,)
    )
    cur_val_row = db.execute(
        "SELECT current_val FROM sequence_counters WHERE seq_name = ?",
        (seq_name,)
    ).fetchone()
    cur_val = cur_val_row['current_val'] if cur_val_row else 0
    new_val = cur_val + 1
    db.execute(
        "UPDATE sequence_counters SET current_val = ? WHERE seq_name = ?",
        (new_val, seq_name)
    )
    return f"INV-{date_str}-{new_val:04d}"

def generate_receipt_number(db):
    """
    Atomically generates sequential official receipt number: OR-YYYYMMDD-#####
    """
    date_str = datetime.datetime.now().strftime('%Y%m%d')
    seq_name = f"receipt_{date_str}"
    db.execute(
        "INSERT OR IGNORE INTO sequence_counters (seq_name, current_val) VALUES (?, 0)",
        (seq_name,)
    )
    cur_val_row = db.execute(
        "SELECT current_val FROM sequence_counters WHERE seq_name = ?",
        (seq_name,)
    ).fetchone()
    cur_val = cur_val_row['current_val'] if cur_val_row else 0
    new_val = cur_val + 1
    db.execute(
        "UPDATE sequence_counters SET current_val = ? WHERE seq_name = ?",
        (new_val, seq_name)
    )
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
        SELECT e.id as encounter_id, e.workflow_status, e.payment_status, e.registered_at,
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
        """SELECT e.id as encounter_id, e.workflow_status, e.payment_status, e.registered_at,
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
        payment_method = request.form.get('payment_method', 'Cash').strip()
        try:
            discount = float(request.form.get('discount', 0.0) or 0.0)
            if discount < 0:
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
            # Check if already paid
            if encounter['payment_id']:
                # Update existing payment
                db.execute(
                    """UPDATE billing_payments
                       SET payment_method = ?, discount = ?, amount_paid = ?, remarks = ?, cashier_id = ?
                       WHERE id = ?""",
                    (payment_method, discount, amount_paid, remarks, session.get('user_id'), encounter['payment_id'])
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
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Paid', ?)""",
                    (
                        encounter_id, invoice_num, package_price, discount, amount_paid,
                        payment_method, receipt_num, session.get('user_id'), remarks
                    )
                )

            # Update encounter payment status
            db.execute(
                "UPDATE peme_encounters SET payment_status = 'Paid' WHERE id = ?",
                (encounter_id,)
            )

        log_action(
            'BILLING_PAYMENT',
            'Cashier / Billing',
            f"Collected payment ₱{amount_paid:,.2f} via {payment_method} for Patient {encounter['patient_number']} (Invoice: {invoice_num}, OR: {receipt_num})."
        )

        flash(f"Payment of ₱{amount_paid:,.2f} recorded successfully! Official Receipt: {receipt_num}", "success")
        return redirect(url_for('billing.receipt', encounter_id=encounter_id))

    return render_template('billing/invoice.html', encounter=encounter)


@billing_bp.route('/receipt/<int:encounter_id>')
@login_required
@roles_required('Cashier', 'Administrator', 'General Manager', 'Medical Records')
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
