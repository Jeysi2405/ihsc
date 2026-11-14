import time
import json
from flask import Blueprint, Response, request, session, current_app
from database.db import get_db
from services.workflow import batch_get_station_unlock_statuses

stream_bp = Blueprint('stream', __name__, url_prefix='/stream')

# Station code to authorized roles mapping (used as advisory reference)
STATION_ROLE_PERMISSIONS = {
    'LAB': {'Lab Tech', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'XRAY': {'X-ray Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'OPTICAL': {'Optical Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'VITALS': {'Vital Signs Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'ECG': {'ECG Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'AUDIO': {'Audiometry Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'DENTAL': {'Dental Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'},
    'PHYSICIAN': {'Physician', 'Administrator', 'General Manager', 'Medical Records'},
    'PE': {'Physician', 'Administrator', 'General Manager', 'Medical Records'},
    'PSYCH': {'Psychology Staff', 'Administrator', 'Physician', 'General Manager', 'Medical Records'}
}

def normalize_station_code(code: str) -> str:
    c = (code or '').strip().upper()
    if c == 'PE':
        return 'PHYSICIAN'
    return c

def is_user_authorized_for_station(role_name: str, station_code: str) -> bool:
    """
    Checks whether the user's role is authorized to view the station live queue.
    """
    if not role_name:
        return False
    norm_code = normalize_station_code(station_code)
    allowed_roles = STATION_ROLE_PERMISSIONS.get(norm_code)
    if not allowed_roles:
        return False
    return role_name in allowed_roles

def get_station_queue_marker(db, station_code: str) -> str:
    """Computes a lightweight string fingerprint of the station queue state."""
    norm_code = normalize_station_code(station_code)
    try:
        db.commit()
    except Exception:
        pass
    query = """
        SELECT 
            (SELECT MAX(id) FROM peme_encounters) AS max_enc_id,
            (SELECT MAX(id) FROM station_results WHERE station_code = ?) AS max_res_id,
            (SELECT MAX(cl.id) FROM clearance_logs cl JOIN stations s ON cl.station_id = s.id WHERE s.station_code = ?) AS max_cl_id,
            (SELECT MAX(recorded_at) FROM station_results WHERE station_code = ?) AS max_res_time,
            (SELECT MAX(validated_at) FROM clearance_logs cl JOIN stations s ON cl.station_id = s.id WHERE s.station_code = ?) AS max_cl_time,
            (SELECT COUNT(*) FROM peme_encounters WHERE workflow_status IN ('In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review')) AS active_count
    """
    row = db.execute(query, (norm_code, norm_code, norm_code, norm_code)).fetchone()
    if row:
        return ":".join(str(val if val is not None else '0') for val in row.values())
    return "0"

def fetch_station_queue_data(db, station_code: str, search_q: str = "") -> list:
    """Fetches the queue rows formatted as dicts, exposing only standard queue fields."""
    norm_code = normalize_station_code(station_code)
    search_q = (search_q or '').strip()

    if norm_code == 'LAB':
        base_query = """SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
                          p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                          COALESCE(a.agency_name, 'N/A') as agency_name, 
                          COALESCE(mp.package_name, 'N/A') as package_name,
                          sr.overall_status as lab_status,
                          (SELECT cl.status FROM clearance_logs cl 
                           JOIN stations s ON cl.station_id = s.id 
                           WHERE cl.encounter_id = e.id AND s.station_code = 'LAB'
                           ORDER BY cl.id DESC LIMIT 1) as lab_clearance_status
                   FROM peme_encounters e
                   JOIN patients p ON e.patient_id = p.id
                   LEFT JOIN agencies a ON p.agency_id = a.id
                   LEFT JOIN medical_packages mp ON e.package_id = mp.id
                   LEFT JOIN station_results sr ON (sr.encounter_id = e.id AND sr.station_code = 'LAB')
                   WHERE e.workflow_status IN ('In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review')"""
        
        if search_q:
            encounters_raw = db.execute(
                base_query + """ AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?)
                   ORDER BY e.registered_at ASC""",
                (f"%{search_q}%", f"%{search_q}%", f"%{search_q}%")
            ).fetchall()
        else:
            encounters_raw = db.execute(base_query + " ORDER BY e.registered_at ASC").fetchall()

        unlock_statuses = batch_get_station_unlock_statuses(db, encounters_raw, 'LAB')
        encounters = []
        for row in encounters_raw:
            item = dict(row)
            unlocked, lock_reason = unlock_statuses.get(row['encounter_id'], (True, ""))
            item['is_unlocked'] = unlocked
            item['is_locked'] = not unlocked
            item['lock_reason'] = lock_reason
            item['has_submitted_sample'] = bool(
                item.get('lab_clearance_status') or 
                item.get('workflow_status') in ('Sample Submitted', 'Pending Result', 'For Medical Review', 'Completed') or
                item.get('lab_status')
            )
            encounters.append(item)
        return encounters

    else:
        query = """
            SELECT e.id as encounter_id, e.workflow_status, e.registered_at,
                   p.patient_number, p.first_name, p.last_name, p.gender, p.dob,
                   COALESCE(a.agency_name, 'N/A') as agency_name, 
                   COALESCE(mp.package_name, 'N/A') as package_name,
                   sr.overall_status as station_result_status
            FROM peme_encounters e
            JOIN patients p ON e.patient_id = p.id
            LEFT JOIN agencies a ON p.agency_id = a.id
            LEFT JOIN medical_packages mp ON e.package_id = mp.id
            LEFT JOIN station_results sr ON (sr.encounter_id = e.id AND sr.station_code = ?)
            WHERE e.workflow_status IN ('In Progress', 'Sample Submitted', 'Pending Result', 'For Medical Review')
        """
        if search_q:
            query += " AND (p.patient_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?)"
            encounters_raw = db.execute(query + " ORDER BY e.registered_at ASC", (norm_code, f"%{search_q}%", f"%{search_q}%", f"%{search_q}%")).fetchall()
        else:
            encounters_raw = db.execute(query + " ORDER BY e.registered_at ASC", (norm_code,)).fetchall()

        unlock_statuses = batch_get_station_unlock_statuses(db, encounters_raw, norm_code)
        encounters = []
        for row in encounters_raw:
            item = dict(row)
            unlocked, lock_reason = unlock_statuses.get(row['encounter_id'], (True, ""))
            item['is_unlocked'] = unlocked
            item['is_locked'] = not unlocked
            item['lock_reason'] = lock_reason
            encounters.append(item)
        return encounters

@stream_bp.route('/queue/<station_code>/poll')
def station_queue_poll(station_code):
    """Fallback polling endpoint returning JSON queue data."""
    if 'user_id' not in session:
        return {"error": "Authentication required"}, 401
    
    role_name = session.get('role_name', '')
    if not is_user_authorized_for_station(role_name, station_code):
        return {"error": "Access denied for this workstation stream"}, 403

    db = get_db()
    search_q = request.args.get('q', '').strip()
    norm_station = normalize_station_code(station_code)
    data = fetch_station_queue_data(db, norm_station, search_q)
    return {
        "station_code": norm_station,
        "total": len(data),
        "encounters": data
    }, 200

@stream_bp.route('/queue/<station_code>')
def station_queue_stream(station_code):
    """Server-Sent Events (SSE) live queue feed for a clinic station workstation."""
    if 'user_id' not in session:
        return Response("event: error\ndata: {\"error\": \"Authentication required\"}\n\n",
                        status=401, mimetype="text/event-stream")

    role_name = session.get('role_name', '')
    if not is_user_authorized_for_station(role_name, station_code):
        return Response("event: error\ndata: {\"error\": \"Access denied for this station stream\"}\n\n",
                        status=403, mimetype="text/event-stream")

    search_q = request.args.get('q', '').strip()
    norm_station = normalize_station_code(station_code)
    app = current_app._get_current_object()

    def event_stream():
        last_heartbeat = time.time()
        last_marker = None
        max_duration = 300  # 5 minutes connection cycle to let clients reconnect cleanly

        start_time = time.time()

        with app.app_context():
            db = get_db()

            # 1. Immediately emit the initial queue payload upon connection
            initial_data = fetch_station_queue_data(db, norm_station, search_q)
            last_marker = get_station_queue_marker(db, norm_station)
            initial_payload = json.dumps({
                "station_code": norm_station,
                "total": len(initial_data),
                "encounters": initial_data,
                "initial": True
            }, default=str)
            yield f"event: queue_update\ndata: {initial_payload}\n\n"

            # 2. Polling loop checking lightweight marker every 2 seconds
            while True:
                now = time.time()
                if now - start_time > max_duration:
                    # Politely send reconnect notice so client reconnects
                    yield "event: reconnect\ndata: {\"reason\": \"cycling connection\"}\n\n"
                    break

                time.sleep(2.0)

                try:
                    current_marker = get_station_queue_marker(db, norm_station)
                    if current_marker != last_marker:
                        last_marker = current_marker
                        updated_data = fetch_station_queue_data(db, norm_station, search_q)
                        payload = json.dumps({
                            "station_code": norm_station,
                            "total": len(updated_data),
                            "encounters": updated_data,
                            "initial": False
                        }, default=str)
                        yield f"event: queue_update\ndata: {payload}\n\n"
                        last_heartbeat = now
                    elif now - last_heartbeat >= 10:
                        # Send heartbeat comment
                        yield f": heartbeat {int(now)}\n\n"
                        last_heartbeat = now
                except GeneratorExit:
                    # Client disconnected
                    break
                except Exception as ex:
                    app.logger.warning(f"Error in SSE stream for {norm_station}: {ex}")
                    break

    response = Response(event_stream(), mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache, no-transform'
    response.headers['X-Accel-Buffering'] = 'no'  # Disable Nginx proxy buffering
    response.headers['Connection'] = 'keep-alive'
    return response
