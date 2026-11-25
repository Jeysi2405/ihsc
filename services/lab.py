import math
import re


FALLBACK_NUMERIC_BOUNDS = {
    'urine_ph': (4.5, 8.0, ''),
    'urine_spgravity': (1.005, 1.030, ''),
    'protime_patient': (10.0, 14.0, 'sec'),
    'protime_activity': (70.0, 100.0, '%'),
    'protime_inr': (0.8, 1.2, 'INR'),
    'protime_aptt': (25.0, 38.0, 'sec'),
    'alcohol_bac': (0.0, 0.02, '% BAC'),
}

QUALITATIVE_NORMAL_SETS = {
    'serology_hiv': {'NON-REACTIVE', 'NONREACTIVE', 'NEGATIVE'},
    'serology_hbsag': {'NON-REACTIVE', 'NONREACTIVE', 'NEGATIVE'},
    'serology_vdrl': {'NON-REACTIVE', 'NONREACTIVE', 'NEGATIVE'},
    'hep_hbeag_result': {'NON-REACTIVE', 'NONREACTIVE', 'NEGATIVE'},
    'hep_ahbc_result': {'NON-REACTIVE', 'NONREACTIVE', 'NEGATIVE'},
    'drug_thc': {'NEGATIVE'},
    'drug_met': {'NEGATIVE'},
    'pregnancy_result': {'NEGATIVE'},
    'urine_sugar': {'NEGATIVE', 'NEG', 'NONE'},
    'urine_albumin': {'NEGATIVE', 'NEG', 'NONE'},
    'alcohol_remarks': {'NEGATIVE FOR ETHYL ALCOHOL'},
}


def evaluate_lab_results(db, gender, result_data):
    """
    Compares entered numerical and qualitative lab values against configured
    reference ranges for station 'LAB' and deterministic fallback rules.
    Returns (overall_status, flagged_parameters, evaluated_data).
    """
    ref_rows = db.execute(
        """SELECT parameter_name, min_value, max_value, unit, gender
           FROM reference_ranges
           WHERE station_code = 'LAB' AND gender IN (?, 'All')
           ORDER BY CASE WHEN gender = 'All' THEN 0 ELSE 1 END ASC""",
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

        if param_key == 'hep_ahbs_result':
            # Protective Anti-HBs immunity ('REACTIVE') is not abnormal.
            continue

        if param_key == 'stool_result':
            val_lower = val_clean.lower()
            if 'positive' in val_lower or ('seen' in val_lower and 'no ' not in val_lower):
                evaluated_data[param]['status'] = 'For Medical Review'
                flagged_parameters.append(f"{param} ({val_clean})")
            continue

        if param_key in QUALITATIVE_NORMAL_SETS:
            val_upper = val_clean.upper()
            if val_upper not in QUALITATIVE_NORMAL_SETS[param_key]:
                evaluated_data[param]['status'] = 'For Medical Review'
                flagged_parameters.append(f"{param} ({val_clean})")
            continue

        min_val = None
        max_val = None
        unit = ''
        if param_key in ref_map:
            ref = ref_map[param_key]
            min_val = ref['min_value']
            max_val = ref['max_value']
            unit = ref['unit'] or ''
        elif param_key in FALLBACK_NUMERIC_BOUNDS:
            min_val, max_val, unit = FALLBACK_NUMERIC_BOUNDS[param_key]
        else:
            continue

        num_text = val_clean
        if param_key == 'alcohol_bac':
            num_text = re.sub(r'\s*(?:%\s*BAC|%|BAC)\s*$', '', num_text, flags=re.IGNORECASE).strip()

        try:
            val_num = float(num_text)
            if not math.isfinite(val_num):
                continue

            if min_val is not None and val_num < min_val:
                evaluated_data[param]['status'] = 'For Medical Review'
                flagged_parameters.append(f"{param} ({val_num} < {min_val} {unit})".replace(" )", ")"))
            elif max_val is not None and val_num > max_val:
                evaluated_data[param]['status'] = 'For Medical Review'
                flagged_parameters.append(f"{param} ({val_num} > {max_val} {unit})".replace(" )", ")"))
        except ValueError:
            # Non-numeric parameter
            pass

    overall_status = 'For Medical Review' if len(flagged_parameters) > 0 else 'Within Range'
    return overall_status, flagged_parameters, evaluated_data