import math


def evaluate_lab_results(db, gender, result_data):
    """
    Compares entered numerical lab values against configured reference ranges for station 'LAB'.
    Returns a dictionary with parameter statuses and overall evaluation:
    'Within Range' or 'For Medical Review'.
    """
    ref_rows = db.execute(
        """SELECT parameter_name, min_value, max_value, unit, gender
           FROM reference_ranges
           WHERE station_code = 'LAB' AND gender IN (?, 'All')""",
        (gender,)
    ).fetchall()

    ref_map = {row['parameter_name'].lower().strip(): row for row in ref_rows}
    
    flagged_parameters = []
    evaluated_data = {}

    for param, val_str in result_data.items():
        if param == 'csrf_token':
            continue
        val_clean = str(val_str).strip() if val_str is not None else ''
        evaluated_data[param] = {'value': val_str, 'status': 'Within Range'}

        if not val_clean:
            continue

        param_key = param.lower().strip()
        if param_key in ref_map:
            ref = ref_map[param_key]
            try:
                val_num = float(val_clean)
                if not math.isfinite(val_num):
                    continue
                min_val = ref['min_value']
                max_val = ref['max_value']

                if min_val is not None and val_num < min_val:
                    evaluated_data[param]['status'] = 'For Medical Review'
                    flagged_parameters.append(f"{param} ({val_num} < {min_val} {ref['unit']})")
                elif max_val is not None and val_num > max_val:
                    evaluated_data[param]['status'] = 'For Medical Review'
                    flagged_parameters.append(f"{param} ({val_num} > {max_val} {ref['unit']})")
            except ValueError:
                # Non-numeric parameter (e.g., 'NEGATIVE', 'POSITIVE', 'YELLOW')
                pass

    overall_status = 'For Medical Review' if len(flagged_parameters) > 0 else 'Within Range'
    return overall_status, flagged_parameters, evaluated_data