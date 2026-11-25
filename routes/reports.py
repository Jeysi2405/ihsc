from datetime import datetime
from flask import Blueprint, render_template, request
from database.db import get_db
from routes.auth import login_required, roles_required
from services.audit import log_action

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')

@reports_bp.route('/')
@login_required
@roles_required('General Manager', 'Administrator')
def dashboard():
    db = get_db()
    date_filter = request.args.get('date_filter', 'all')
    
    # Construct Date Filter Clause
    where_clause = ""
    if date_filter == 'today':
        where_clause = " WHERE DATE(e.registered_at) = DATE('now')"
    elif date_filter == 'this_week':
        where_clause = " WHERE e.registered_at >= DATE('now', '-7 days')"
    elif date_filter == 'this_month':
        where_clause = " WHERE e.registered_at >= DATE('now', '-30 days')"

    # Executive High-Level Metrics
    total_encounters = db.execute(f"SELECT COUNT(*) FROM peme_encounters e {where_clause}").fetchone()[0]
    
    fit_count_query = f"""
        SELECT COUNT(*) 
        FROM peme_encounters e 
        JOIN physician_reviews pr ON pr.encounter_id = e.id 
        {where_clause} {'AND' if where_clause else 'WHERE'} pr.fit_status = 'Fit for Employment'
    """
    fit_count = db.execute(fit_count_query).fetchone()[0]

    unfit_count_query = f"""
        SELECT COUNT(*) 
        FROM peme_encounters e 
        JOIN physician_reviews pr ON pr.encounter_id = e.id 
        {where_clause} {'AND' if where_clause else 'WHERE'} pr.fit_status = 'Unfit'
    """
    unfit_count = db.execute(unfit_count_query).fetchone()[0]

    pending_count_query = f"""
        SELECT COUNT(*) 
        FROM peme_encounters e 
        {where_clause} {'AND' if where_clause else 'WHERE'} e.workflow_status NOT IN ('Released', 'Completed')
    """
    pending_count = db.execute(pending_count_query).fetchone()[0]

    released_count_query = f"""
        SELECT COUNT(*) 
        FROM peme_encounters e 
        {where_clause} {'AND' if where_clause else 'WHERE'} e.workflow_status = 'Released'
    """
    released_count = db.execute(released_count_query).fetchone()[0]

    revenue_query = f"""
        SELECT SUM(mp.price) 
        FROM peme_encounters e 
        JOIN medical_packages mp ON e.package_id = mp.id 
        {where_clause}
    """
    total_revenue = db.execute(revenue_query).fetchone()[0] or 0.0

    fit_rate = (fit_count / total_encounters * 100) if total_encounters > 0 else 0.0

    # Agency Volume & Clearance Summary
    agency_summary_query = f"""
        SELECT a.agency_name, COUNT(e.id) as total_patients,
               SUM(CASE WHEN pr.fit_status = 'Fit for Employment' THEN 1 ELSE 0 END) as fit_patients,
               SUM(CASE WHEN pr.fit_status = 'Unfit' THEN 1 ELSE 0 END) as unfit_patients,
               SUM(CASE WHEN e.workflow_status = 'Released' THEN 1 ELSE 0 END) as released_patients,
               SUM(mp.price) as agency_revenue
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        JOIN agencies a ON p.agency_id = a.id
        JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
        {where_clause}
        GROUP BY a.id, a.agency_name
        ORDER BY total_patients DESC
    """
    agency_summary = db.execute(agency_summary_query).fetchall()

    # Package Volume Breakdown
    package_summary_query = f"""
        SELECT mp.package_name, COUNT(e.id) as volume, SUM(mp.price) as package_revenue
        FROM peme_encounters e
        JOIN medical_packages mp ON e.package_id = mp.id
        {where_clause}
        GROUP BY mp.id, mp.package_name
        ORDER BY volume DESC
    """
    package_summary = db.execute(package_summary_query).fetchall()

    metrics = {
        'total_encounters': total_encounters,
        'fit_count': fit_count,
        'unfit_count': unfit_count,
        'pending_count': pending_count,
        'released_count': released_count,
        'total_revenue': total_revenue,
        'fit_rate': fit_rate
    }

    return render_template(
        'reports/dashboard.html',
        metrics=metrics,
        agency_summary=agency_summary,
        package_summary=package_summary,
        date_filter=date_filter
    )


@reports_bp.route('/print/executive')
@login_required
@roles_required('General Manager', 'Administrator')
def print_executive_report():
    db = get_db()
    date_filter = request.args.get('date_filter', 'all')
    
    where_clause = ""
    if date_filter == 'today':
        where_clause = " WHERE DATE(e.registered_at) = DATE('now')"
    elif date_filter == 'this_week':
        where_clause = " WHERE e.registered_at >= DATE('now', '-7 days')"
    elif date_filter == 'this_month':
        where_clause = " WHERE e.registered_at >= DATE('now', '-30 days')"

    total_encounters = db.execute(f"SELECT COUNT(*) FROM peme_encounters e {where_clause}").fetchone()[0]
    fit_count = db.execute(f"SELECT COUNT(*) FROM peme_encounters e JOIN physician_reviews pr ON pr.encounter_id = e.id {where_clause} {'AND' if where_clause else 'WHERE'} pr.fit_status = 'Fit for Employment'").fetchone()[0]
    unfit_count = db.execute(f"SELECT COUNT(*) FROM peme_encounters e JOIN physician_reviews pr ON pr.encounter_id = e.id {where_clause} {'AND' if where_clause else 'WHERE'} pr.fit_status = 'Unfit'").fetchone()[0]
    released_count = db.execute(f"SELECT COUNT(*) FROM peme_encounters e {where_clause} {'AND' if where_clause else 'WHERE'} e.workflow_status = 'Released'").fetchone()[0]
    total_revenue = db.execute(f"SELECT SUM(mp.price) FROM peme_encounters e JOIN medical_packages mp ON e.package_id = mp.id {where_clause}").fetchone()[0] or 0.0

    agency_summary = db.execute(f"""
        SELECT a.agency_name, COUNT(e.id) as total_patients,
               SUM(CASE WHEN pr.fit_status = 'Fit for Employment' THEN 1 ELSE 0 END) as fit_patients,
               SUM(CASE WHEN pr.fit_status = 'Unfit' THEN 1 ELSE 0 END) as unfit_patients,
               SUM(CASE WHEN e.workflow_status = 'Released' THEN 1 ELSE 0 END) as released_patients,
               SUM(mp.price) as agency_revenue
        FROM peme_encounters e
        JOIN patients p ON e.patient_id = p.id
        JOIN agencies a ON p.agency_id = a.id
        JOIN medical_packages mp ON e.package_id = mp.id
        LEFT JOIN physician_reviews pr ON pr.encounter_id = e.id
        {where_clause}
        GROUP BY a.id, a.agency_name
        ORDER BY total_patients DESC
    """).fetchall()

    metrics = {
        'total_encounters': total_encounters,
        'fit_count': fit_count,
        'unfit_count': unfit_count,
        'released_count': released_count,
        'total_revenue': total_revenue,
        'fit_rate': (fit_count / total_encounters * 100) if total_encounters > 0 else 0.0
    }

    generated_date = datetime.now().strftime('%Y-%m-%d %H:%M')
    log_action('PRINT_EXECUTIVE_REPORT', 'Reports', f"Printed executive analytics report (filter: {date_filter}).")

    return render_template(
        'print/executive_report.html',
        metrics=metrics,
        agency_summary=agency_summary,
        date_filter=date_filter,
        generated_date=generated_date
    )