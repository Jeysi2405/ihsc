"""
Dashboard service module.
Provides aggregate query execution and metrics computation for clinic overview.
"""
from typing import Dict, Tuple


def get_dashboard_metrics(db) -> Tuple[Dict[str, int], Dict[str, list]]:
    """
    Retrieves real-time operational statistics and grouped patient queues
    for the main clinic overview dashboard.
    """
    # 1. Patients Today
    patients_today = db.execute(
        """SELECT p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Package') as package_name,
                  COALESCE(e.workflow_status, 'Registered') as workflow_status,
                  COALESCE(e.registered_at, p.created_at) as registered_at
           FROM patients p
           LEFT JOIN peme_encounters e ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE DATE(COALESCE(e.registered_at, p.created_at), 'localtime') = DATE('now', 'localtime')
              OR DATE(COALESCE(e.registered_at, p.created_at)) = DATE('now')
           ORDER BY p.id DESC"""
    ).fetchall()

    if not patients_today:
        patients_today = db.execute(
            """SELECT p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                      COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                      COALESCE(mp.package_name, 'Standard Package') as package_name,
                      COALESCE(e.workflow_status, 'Registered') as workflow_status,
                      COALESCE(e.registered_at, p.created_at) as registered_at
               FROM patients p
               LEFT JOIN peme_encounters e ON e.patient_id = p.id
               LEFT JOIN agencies a ON p.agency_id = a.id
               LEFT JOIN medical_packages mp ON e.package_id = mp.id
               ORDER BY p.id DESC"""
        ).fetchall()

    # 2. Active Queue (In Progress / Lab / Stations)
    active_queue = db.execute(
        """SELECT p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Package') as package_name,
                  e.workflow_status, e.registered_at
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.workflow_status IN ('In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review')
           ORDER BY e.registered_at ASC"""
    ).fetchall()

    # 3. Pending (Doctor Review / Awaiting Result Review)
    pending_review = db.execute(
        """SELECT p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Package') as package_name,
                  e.workflow_status, e.registered_at
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.workflow_status = 'Awaiting Result Review'
           ORDER BY e.registered_at ASC"""
    ).fetchall()

    # 4. Releasing (Ready for Release)
    releasing = db.execute(
        """SELECT p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Package') as package_name,
                  e.workflow_status, e.registered_at
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.workflow_status = 'Ready for Release'
           ORDER BY e.registered_at ASC"""
    ).fetchall()

    # 5. Released Today / Released
    released_today = db.execute(
        """SELECT p.id as patient_id, p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                  COALESCE(a.agency_name, 'Direct Walk-In') as agency_name,
                  COALESCE(mp.package_name, 'Standard Package') as package_name,
                  e.workflow_status, COALESCE(e.completed_at, e.registered_at) as registered_at
           FROM peme_encounters e
           JOIN patients p ON e.patient_id = p.id
           LEFT JOIN agencies a ON p.agency_id = a.id
           LEFT JOIN medical_packages mp ON e.package_id = mp.id
           WHERE e.workflow_status = 'Released'
           ORDER BY COALESCE(e.completed_at, e.registered_at) DESC"""
    ).fetchall()

    stats = {
        'total_patients': len(patients_today),
        'in_progress': len(active_queue),
        'awaiting_review': len(pending_review),
        'ready_release': len(releasing),
        'released': len(released_today)
    }

    kpi_data = {
        'patient_today': patients_today,
        'active_queue': active_queue,
        'pending': pending_review,
        'releasing': releasing,
        'released_today': released_today
    }

    return stats, kpi_data
