import datetime
import gc
import json
import os
import re
import shutil
import tempfile
import unittest
from html.parser import HTMLParser


class _FormFieldParser(HTMLParser):
    """Lightweight HTML parser to inspect form field names, CSRF tokens, and tab attributes."""

    def __init__(self):
        super().__init__()
        self.csrf_tokens = []
        self.meta_csrf = None
        self.field_names = set()
        self.elements_by_id = {}
        self.anchors = []
        self.package_stations_json = None
        self._capture_pkg_json = False
        self._pkg_json_chunks = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        el_id = attr_map.get('id')
        if el_id:
            self.elements_by_id[el_id] = {
                'tag': tag,
                'attrs': attr_map,
                'has_hidden': any(k == 'hidden' for k, _ in attrs),
            }

        if tag == 'meta' and attr_map.get('name') == 'csrf-token':
            self.meta_csrf = attr_map.get('content')

        if tag == 'input':
            name = attr_map.get('name')
            if name:
                self.field_names.add(name)
                if name == 'csrf_token' and attr_map.get('value'):
                    self.csrf_tokens.append(attr_map['value'])
        elif tag in ('select', 'textarea'):
            name = attr_map.get('name')
            if name:
                self.field_names.add(name)

        if tag == 'a' and attr_map.get('href'):
            self.anchors.append(attr_map['href'])

        if tag == 'script' and el_id == 'packageStationsData':
            self._capture_pkg_json = True
            self._pkg_json_chunks = []

    def handle_data(self, data):
        if self._capture_pkg_json:
            self._pkg_json_chunks.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self._capture_pkg_json:
            self._capture_pkg_json = False
            self.package_stations_json = ''.join(self._pkg_json_chunks).strip()


def _parse_html(response_data) -> _FormFieldParser:
    html_text = response_data.decode('utf-8') if isinstance(response_data, bytes) else response_data
    parser = _FormFieldParser()
    parser.feed(html_text)
    parser.close()
    return parser


def _extract_csrf(response_data) -> str:
    parser = _parse_html(response_data)
    if parser.csrf_tokens:
        return parser.csrf_tokens[0]
    if parser.meta_csrf:
        return parser.meta_csrf
    raise AssertionError("Expected a CSRF token in HTML response, but none was found.")


class PortalSuiteTestCase(unittest.TestCase):
    """Automated verification suite for the Patient Self-Service Portal (Phase 4)."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix='ihsc_portal_test_')
        self.temp_db_path = os.path.join(self.temp_dir, 'test_clinic.db')
        self._orig_database_path = os.environ.get('DATABASE_PATH')
        os.environ['DATABASE_PATH'] = self.temp_db_path

        import config as config_module
        import app as app_module

        self._orig_config_database = config_module.Config.DATABASE
        config_module.Config.DATABASE = self.temp_db_path
        app_module.Config.DATABASE = self.temp_db_path

        self.app = app_module.create_app()
        self.app.config['TESTING'] = True
        self.assertEqual(self.app.config['DATABASE'], self.temp_db_path)
        self.assertTrue(self.app.config['WTF_CSRF_ENABLED'])
        self.client = self.app.test_client()

        from routes.auth import reset_login_rate_limit
        from routes.portal import reset_portal_rate_limit
        reset_login_rate_limit()
        reset_portal_rate_limit()

    def tearDown(self):
        import config as config_module
        import app as app_module

        config_module.Config.DATABASE = self._orig_config_database
        app_module.Config.DATABASE = self._orig_config_database

        if self._orig_database_path is None:
            os.environ.pop('DATABASE_PATH', None)
        else:
            os.environ['DATABASE_PATH'] = self._orig_database_path

        self.client = None
        self.app = None
        gc.collect()
        shutil.rmtree(self.temp_dir, ignore_errors=False)

    # ------------------------------------------------------------------
    # Database & Fixture Helpers
    # ------------------------------------------------------------------

    def _query_one(self, sql, params=()):
        from database.db import get_db
        with self.app.app_context():
            return get_db().execute(sql, params).fetchone()

    def _query_all(self, sql, params=()):
        from database.db import get_db
        with self.app.app_context():
            return get_db().execute(sql, params).fetchall()

    def _execute(self, sql, params=()):
        from database.db import get_db
        with self.app.app_context():
            db = get_db()
            with db:
                db.execute(sql, params)

    def _get_seeded_ids(self):
        agencies = self._query_all(
            "SELECT id, agency_name FROM agencies WHERE is_active = 1 ORDER BY id ASC"
        )
        packages = self._query_all(
            "SELECT id, package_name FROM medical_packages WHERE is_active = 1 ORDER BY id ASC"
        )
        self.assertGreaterEqual(len(agencies), 2, "Expected at least 2 seeded agencies.")
        self.assertGreaterEqual(len(packages), 2, "Expected at least 2 seeded packages.")
        return agencies, packages

    def _build_full_patient_payload(
        self,
        *,
        agency_id=None,
        package_id=None,
        first_name='Juan',
        middle_name='Santos',
        last_name='Dela Cruz',
        gender='Male',
        dob='1993-05-14',
        passport_number='P8821345B',
        destination_country='Norway',
        employer='Nordic Maritime Lines',
        occupation='Marine Engineer',
        seafarer_rank='Second Engineer',
        flag_state='Panama',
        civil_status='Married',
        religion='Roman Catholic',
        nationality='Filipino',
        place_of_birth='Cebu City',
        seamans_book_no='SIRB-2026-9910',
        contact_number='+63 917 555 0199',
        email_address='juan.delacruz@example.com',
        permanent_address='123 Mabini St., Lahug, Cebu City',
    ):
        if agency_id is None or package_id is None:
            agencies, packages = self._get_seeded_ids()
            agency_id = agency_id or agencies[0]['id']
            package_id = package_id or packages[0]['id']

        return {
            'first_name': first_name,
            'middle_name': middle_name,
            'last_name': last_name,
            'gender': gender,
            'dob': dob,
            'passport_number': passport_number,
            'agency_id': str(agency_id),
            'destination_country': destination_country,
            'employer': employer,
            'occupation': occupation,
            'seafarer_rank': seafarer_rank,
            'flag_state': flag_state,
            'civil_status': civil_status,
            'religion': religion,
            'nationality': nationality,
            'place_of_birth': place_of_birth,
            'seamans_book_no': seamans_book_no,
            'contact_number': contact_number,
            'email_address': email_address,
            'permanent_address': permanent_address,
            'package_id': str(package_id),
        }

    def _register_patient(self, client=None, include_payer_type=False, **overrides):
        target_client = client or self.client
        get_resp = target_client.get('/portal/register')
        self.assertEqual(get_resp.status_code, 200)
        csrf_token = _extract_csrf(get_resp.data)

        payload = self._build_full_patient_payload(**overrides)
        post_data = dict(payload)
        post_data['csrf_token'] = csrf_token
        if include_payer_type:
            post_data['payer_type'] = 'Applicant'

        resp = target_client.post('/portal/register', data=post_data, follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        location = resp.headers['Location']
        match = re.search(r'/portal/track/(IHSC-\d{4}-\d+)$', location)
        self.assertIsNotNone(match, f"Expected redirect to /portal/track/<pnum>, got {location}")
        return match.group(1), payload, resp

    def _get_station_id(self, station_code: str) -> int:
        row = self._query_one(
            "SELECT id FROM stations WHERE UPPER(station_code) = UPPER(?)",
            (station_code,),
        )
        self.assertIsNotNone(row, f"Station '{station_code}' not found in seeded stations table.")
        return row['id']

    def _set_clearance(self, encounter_id: int, station_code: str, status: str, remarks: str = '', user_id: int = 1):
        station_id = self._get_station_id(station_code)
        existing = self._query_one(
            "SELECT id FROM clearance_logs WHERE encounter_id = ? AND station_id = ? ORDER BY id DESC LIMIT 1",
            (encounter_id, station_id),
        )
        if existing:
            self._execute(
                """UPDATE clearance_logs
                   SET status = ?, validated_by = ?, remarks = ?, validated_at = CURRENT_TIMESTAMP
                   WHERE id = ?""",
                (status, user_id, remarks, existing['id']),
            )
        else:
            self._execute(
                """INSERT INTO clearance_logs (encounter_id, station_id, status, validated_by, remarks)
                   VALUES (?, ?, ?, ?, ?)""",
                (encounter_id, station_id, status, user_id, remarks),
            )

    def _set_station_result(
        self,
        encounter_id: int,
        station_code: str,
        result_dict: dict,
        overall_status: str = 'Within Range',
        recorded_by: int = 1,
        is_locked: int = 0,
    ):
        payload_json = json.dumps(result_dict)
        existing = self._query_one(
            "SELECT id FROM station_results WHERE encounter_id = ? AND station_code = ?",
            (encounter_id, station_code),
        )
        if existing:
            self._execute(
                """UPDATE station_results
                   SET result_data = ?, overall_status = ?, recorded_by = ?,
                       recorded_at = CURRENT_TIMESTAMP, is_locked = ?
                   WHERE id = ?""",
                (payload_json, overall_status, recorded_by, is_locked, existing['id']),
            )
        else:
            self._execute(
                """INSERT INTO station_results (encounter_id, station_code, result_data, overall_status, recorded_by, is_locked)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (encounter_id, station_code, payload_json, overall_status, recorded_by, is_locked),
            )

    def _get_encounter_for_patient(self, patient_number: str):
        return self._query_one(
            """SELECT e.*, p.patient_number
               FROM peme_encounters e
               JOIN patients p ON e.patient_id = p.id
               WHERE p.patient_number = ?
               ORDER BY e.id DESC LIMIT 1""",
            (patient_number,),
        )

    # ------------------------------------------------------------------
    # 1. Landing Redirect & Auth Login Shortcuts
    # ------------------------------------------------------------------

    def test_landing_redirect_unverified_and_verified(self):
        unverified_resp = self.client.get('/portal/', follow_redirects=False)
        self.assertEqual(unverified_resp.status_code, 302)
        self.assertTrue(unverified_resp.headers['Location'].endswith('/portal/register'))

        pnum, _, _ = self._register_patient()
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('portal_verified_patient'), pnum)

        verified_resp = self.client.get('/portal/', follow_redirects=False)
        self.assertEqual(verified_resp.status_code, 302)
        self.assertTrue(verified_resp.headers['Location'].endswith('/portal/track'))

        followed_resp = self.client.get('/portal/', follow_redirects=True)
        self.assertEqual(followed_resp.status_code, 200)
        html = followed_resp.data.decode('utf-8')
        self.assertIn(pnum, html)
        self.assertIn('id="sessionPatientNumber"', html)
        self.assertIn('id="roadmapStepsList"', html)

    def test_auth_login_renders_portal_shortcuts(self):
        resp = self.client.get('/auth/login')
        self.assertEqual(resp.status_code, 200)
        parsed = _parse_html(resp.data)
        self.assertIn('/portal/register', parsed.anchors)
        self.assertIn('/portal/track', parsed.anchors)

    # ------------------------------------------------------------------
    # 2. Registration, 20 Fields, CSRF & Duplicate Guard
    # ------------------------------------------------------------------

    def test_register_get_renders_all_20_fields_catalog_json_and_csrf(self):
        from routes.portal import PATIENT_FORM_FIELDS

        resp = self.client.get('/portal/register')
        self.assertEqual(resp.status_code, 200)

        parsed = _parse_html(resp.data)
        self.assertEqual(len(PATIENT_FORM_FIELDS), 20)
        for field in PATIENT_FORM_FIELDS:
            self.assertIn(field, parsed.field_names, f"Missing rendered input for {field}")
        self.assertIn('package_id', parsed.field_names)

        self.assertTrue(parsed.csrf_tokens, "Expected CSRF hidden input in registration form.")
        self.assertIsNotNone(parsed.meta_csrf, "Expected CSRF meta tag in registration page.")

        html = resp.data.decode('utf-8')
        agencies, packages = self._get_seeded_ids()
        for agency in agencies:
            self.assertIn(agency['agency_name'], html)
        for pkg in packages:
            self.assertIn(pkg['package_name'], html)

        self.assertIsNotNone(parsed.package_stations_json)
        pkg_stations_map = json.loads(parsed.package_stations_json)
        for pkg in packages:
            pkg_key = str(pkg['id'])
            self.assertIn(pkg_key, pkg_stations_map)
            codes = [item['code'] for item in pkg_stations_map[pkg_key]]
            self.assertIn('LAB', codes)
            self.assertIn('PHYSICIAN', codes)
            self.assertNotIn('RECEPTION', codes)
            self.assertNotIn('CASHIER', codes)
            self.assertNotIn('RELEASE', codes)

    def test_register_post_without_csrf_returns_400(self):
        payload = self._build_full_patient_payload()
        resp = self.client.post('/portal/register', data=payload, follow_redirects=False)
        self.assertEqual(resp.status_code, 400)
        count_row = self._query_one("SELECT COUNT(*) as cnt FROM patients")
        self.assertEqual(count_row['cnt'], 0)

    def test_register_post_persists_all_20_fields_and_active_encounter(self):
        from routes.portal import PATIENT_FORM_FIELDS

        pnum, payload, _ = self._register_patient(include_payer_type=True)
        year_str = str(datetime.date.today().year)
        self.assertRegex(pnum, rf'^IHSC-{year_str}-\d{{4}}$')

        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('portal_verified_patient'), pnum)

        patient_row = self._query_one("SELECT * FROM patients WHERE patient_number = ?", (pnum,))
        self.assertIsNotNone(patient_row)
        for field in PATIENT_FORM_FIELDS:
            actual = patient_row[field]
            if field == 'agency_id':
                self.assertEqual(int(actual), int(payload['agency_id']), f"Mismatch for {field}")
            elif field == 'dob':
                self.assertEqual(str(actual)[:10], payload['dob'], f"Mismatch for {field}")
            else:
                self.assertEqual(actual, payload[field], f"Mismatch for {field}")

        encounter_row = self._query_one(
            "SELECT * FROM peme_encounters WHERE patient_id = ? ORDER BY id DESC LIMIT 1",
            (patient_row['id'],),
        )
        self.assertIsNotNone(encounter_row)
        self.assertEqual(int(encounter_row['package_id']), int(payload['package_id']))
        self.assertEqual(encounter_row['workflow_status'], 'Not Started')
        self.assertEqual(encounter_row['payment_status'], 'Pending')
        self.assertEqual(encounter_row['payer_type'], 'Patient')

        tracker_resp = self.client.get(f'/portal/track/{pnum}')
        self.assertEqual(tracker_resp.status_code, 200)
        tracker_html = tracker_resp.data.decode('utf-8')
        self.assertIn(pnum, tracker_html)
        self.assertIn('data:image/png;base64,', tracker_html)

    def test_register_duplicate_guard_active_name_dob_and_passport(self):
        pnum, payload, _ = self._register_patient(
            first_name='Maria',
            last_name='Reyes',
            gender='Female',
            dob='1995-08-20',
            passport_number='P7712345C',
        )

        # Duplicate match by case-insensitive First + Last + DOB from a fresh session
        client_name_dup = self.app.test_client()
        get_1 = client_name_dup.get('/portal/register')
        csrf_1 = _extract_csrf(get_1.data)
        dup_by_name = dict(payload)
        dup_by_name['csrf_token'] = csrf_1
        dup_by_name['first_name'] = '  maria '
        dup_by_name['last_name'] = 'REYES '
        dup_by_name['passport_number'] = ''

        resp_1 = client_name_dup.post('/portal/register', data=dup_by_name, follow_redirects=False)
        self.assertEqual(resp_1.status_code, 302)
        self.assertTrue(resp_1.headers['Location'].endswith('/portal/track'))
        with client_name_dup.session_transaction() as sess:
            self.assertIsNone(sess.get('portal_verified_patient'))
        followed_1 = client_name_dup.get(resp_1.headers['Location'])
        self.assertIn('An active registration matching these details already exists', followed_1.data.decode('utf-8'))

        # Duplicate match by Passport Number (even with different name/DOB) while encounter is active
        client_pass_dup = self.app.test_client()
        get_2 = client_pass_dup.get('/portal/register')
        csrf_2 = _extract_csrf(get_2.data)
        dup_by_pass = dict(payload)
        dup_by_pass['csrf_token'] = csrf_2
        dup_by_pass['first_name'] = 'Clara'
        dup_by_pass['last_name'] = 'Santos'
        dup_by_pass['dob'] = '1991-01-05'
        dup_by_pass['passport_number'] = ' p7712345c '

        resp_2 = client_pass_dup.post('/portal/register', data=dup_by_pass, follow_redirects=False)
        self.assertEqual(resp_2.status_code, 302)
        self.assertTrue(resp_2.headers['Location'].endswith('/portal/track'))
        with client_pass_dup.session_transaction() as sess:
            self.assertIsNone(sess.get('portal_verified_patient'))

        patient_cnt = self._query_one("SELECT COUNT(*) as cnt FROM patients")['cnt']
        encounter_cnt = self._query_one("SELECT COUNT(*) as cnt FROM peme_encounters")['cnt']
        self.assertEqual(patient_cnt, 1)
        self.assertEqual(encounter_cnt, 1)

        # Once the active encounter is Completed or Released, re-registration is allowed
        enc = self._get_encounter_for_patient(pnum)
        self._execute("UPDATE peme_encounters SET workflow_status = 'Released' WHERE id = ?", (enc['id'],))
        client_re_reg = self.app.test_client()
        new_pnum, _, _ = self._register_patient(
            client=client_re_reg,
            first_name='Maria',
            last_name='Reyes',
            gender='Female',
            dob='1995-08-20',
            passport_number='P7712345C',
        )
        self.assertNotEqual(new_pnum, pnum)
        self.assertEqual(self._query_one("SELECT COUNT(*) as cnt FROM patients")['cnt'], 2)

    # ------------------------------------------------------------------
    # 3. Dual-Mode Identity Verification, Session Persistence & Logout
    # ------------------------------------------------------------------

    def test_track_get_unverified_shows_dual_lookup_tabs_and_csrf(self):
        resp = self.client.get('/portal/track')
        self.assertEqual(resp.status_code, 200)
        parsed = _parse_html(resp.data)

        self.assertIn('lookupTabId', parsed.elements_by_id)
        self.assertIn('lookupTabName', parsed.elements_by_id)
        self.assertIn('lookupPanelId', parsed.elements_by_id)
        self.assertIn('lookupPanelName', parsed.elements_by_id)
        self.assertEqual(parsed.elements_by_id['lookupTabId']['attrs'].get('aria-selected'), 'true')
        self.assertEqual(parsed.elements_by_id['lookupTabName']['attrs'].get('aria-selected'), 'false')
        self.assertFalse(parsed.elements_by_id['lookupPanelId']['has_hidden'])
        self.assertTrue(parsed.elements_by_id['lookupPanelName']['has_hidden'])
        self.assertTrue(parsed.csrf_tokens)

        html = resp.data.decode('utf-8')
        self.assertIn('name="lookup_mode" value="id"', html)
        self.assertIn('name="lookup_mode" value="name"', html)

    def test_track_id_mode_verification_and_wrong_dob_or_passport_rejection(self):
        pnum, _, _ = self._register_patient(
            first_name='Carlo',
            last_name='Mendoza',
            dob='1990-11-03',
            passport_number='P4400112A',
        )

        # Fresh unverified client
        verify_client = self.app.test_client()
        gate_resp = verify_client.get('/portal/track')
        csrf_token = _extract_csrf(gate_resp.data)

        # Wrong DOB rejects without setting session
        bad_dob_resp = verify_client.post('/portal/track', data={
            'csrf_token': csrf_token,
            'lookup_mode': 'id',
            'patient_number': pnum,
            'dob': '1990-11-04',
            'passport': '',
        })
        self.assertEqual(bad_dob_resp.status_code, 200)
        self.assertIn('Verify Patient Identity', bad_dob_resp.data.decode('utf-8'))
        with verify_client.session_transaction() as sess:
            self.assertIsNone(sess.get('portal_verified_patient'))

        # Wrong optional passport rejects without setting session
        bad_pass_resp = verify_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(bad_dob_resp.data),
            'lookup_mode': 'id',
            'patient_number': pnum,
            'dob': '1990-11-03',
            'passport': 'WRONG999',
        })
        self.assertEqual(bad_pass_resp.status_code, 200)
        self.assertIn('Verify Patient Identity', bad_pass_resp.data.decode('utf-8'))
        with verify_client.session_transaction() as sess:
            self.assertIsNone(sess.get('portal_verified_patient'))

        # Omitting both passport and last_name when passport_number is on file is rejected
        missing_secondary = verify_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(bad_pass_resp.data),
            'lookup_mode': 'id',
            'patient_number': pnum,
            'dob': '1990-11-03',
            'passport': '',
            'last_name': '',
        })
        self.assertEqual(missing_secondary.status_code, 200)
        self.assertIn('Verify Patient Identity', missing_secondary.data.decode('utf-8'))
        with verify_client.session_transaction() as sess:
            self.assertIsNone(sess.get('portal_verified_patient'))

        # Valid ID + DOB + matching last_name (case-insensitive) verifies and opens tracker
        ok_with_lastname = verify_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(missing_secondary.data),
            'lookup_mode': 'id',
            'patient_number': pnum,
            'dob': '1990-11-03',
            'passport': '',
            'last_name': '  mendoza ',
        })
        self.assertEqual(ok_with_lastname.status_code, 200)
        ok_html = ok_with_lastname.data.decode('utf-8')
        self.assertIn('id="sessionPatientNumber"', ok_html)
        self.assertIn(pnum, ok_html)
        with verify_client.session_transaction() as sess:
            self.assertEqual(sess.get('portal_verified_patient'), pnum)

        # Fresh client: valid ID + DOB + matching passport (case-insensitive) verifies too
        pass_client = self.app.test_client()
        gate_2 = pass_client.get('/portal/track')
        ok_with_pass = pass_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(gate_2.data),
            'lookup_mode': 'id',
            'patient_number': pnum,
            'dob': '1990-11-03',
            'passport': 'p4400112a',
        })
        self.assertEqual(ok_with_pass.status_code, 200)
        self.assertIn('id="roadmapStepsList"', ok_with_pass.data.decode('utf-8'))
        with pass_client.session_transaction() as sess:
            self.assertEqual(sess.get('portal_verified_patient'), pnum)

    def test_track_name_and_passport_lookup_and_invalid_keeps_name_tab(self):
        pnum, _, _ = self._register_patient(
            first_name='Elena',
            last_name='Navarro',
            gender='Female',
            dob='1994-03-22',
            passport_number='P5511998D',
        )

        # Invalid lookup in name mode keeps lookup_mode='name' active
        name_client = self.app.test_client()
        gate = name_client.get('/portal/track')
        invalid_resp = name_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(gate.data),
            'lookup_mode': 'name',
            'first_name': 'Elena',
            'last_name': 'Navarro',
            'dob': '1994-03-23',
            'passport': '',
        })
        self.assertEqual(invalid_resp.status_code, 200)
        parsed = _parse_html(invalid_resp.data)
        self.assertEqual(parsed.elements_by_id['lookupTabName']['attrs'].get('aria-selected'), 'true')
        self.assertEqual(parsed.elements_by_id['lookupTabId']['attrs'].get('aria-selected'), 'false')
        self.assertTrue(parsed.elements_by_id['lookupPanelId']['has_hidden'])
        self.assertFalse(parsed.elements_by_id['lookupPanelName']['has_hidden'])
        with name_client.session_transaction() as sess:
            self.assertIsNone(sess.get('portal_verified_patient'))

        # Valid First + Last + DOB lookup opens tracker
        ok_name = name_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(invalid_resp.data),
            'lookup_mode': 'name',
            'first_name': '  elena ',
            'last_name': 'NAVARRO ',
            'dob': '1994-03-22',
            'passport': '',
        })
        self.assertEqual(ok_name.status_code, 200)
        self.assertIn(pnum, ok_name.data.decode('utf-8'))
        self.assertIn('id="sessionPatientNumber"', ok_name.data.decode('utf-8'))
        with name_client.session_transaction() as sess:
            self.assertEqual(sess.get('portal_verified_patient'), pnum)

        # Fresh client: valid Passport + DOB lookup (without name) opens tracker
        passport_client = self.app.test_client()
        gate_pass = passport_client.get('/portal/track')
        ok_passport = passport_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(gate_pass.data),
            'lookup_mode': 'name',
            'first_name': '',
            'last_name': '',
            'dob': '1994-03-22',
            'passport': 'p5511998d',
        })
        self.assertEqual(ok_passport.status_code, 200)
        self.assertIn(pnum, ok_passport.data.decode('utf-8'))
        with passport_client.session_transaction() as sess:
            self.assertEqual(sess.get('portal_verified_patient'), pnum)

    def test_verified_session_persistence_and_logout(self):
        pnum, _, _ = self._register_patient(first_name='Paolo', last_name='Bautista', dob='1989-07-12')

        # Sign in cleanly via track verification
        session_client = self.app.test_client()
        gate = session_client.get('/portal/track')
        verify_resp = session_client.post('/portal/track', data={
            'csrf_token': _extract_csrf(gate.data),
            'lookup_mode': 'id',
            'patient_number': pnum,
            'dob': '1989-07-12',
            'last_name': 'Bautista',
        })
        self.assertEqual(verify_resp.status_code, 200)

        # Subsequent GET /portal/track and GET /portal/track/<pnum> stay verified
        reload_generic = session_client.get('/portal/track')
        self.assertEqual(reload_generic.status_code, 200)
        generic_html = reload_generic.data.decode('utf-8')
        self.assertIn('id="sessionPatientNumber"', generic_html)
        self.assertIn(pnum, generic_html)
        self.assertNotIn('id="verifyGateTitle"', generic_html)

        reload_direct = session_client.get(f'/portal/track/{pnum}')
        self.assertEqual(reload_direct.status_code, 200)
        direct_html = reload_direct.data.decode('utf-8')
        self.assertIn('id="sessionPatientNumber"', direct_html)
        self.assertIn(pnum, direct_html)

        # POST /portal/logout without CSRF is blocked
        bad_logout = session_client.post('/portal/logout', follow_redirects=False)
        self.assertEqual(bad_logout.status_code, 400)

        # POST /portal/logout with CSRF clears session and returns to verification gate
        logout_resp = session_client.post(
            '/portal/logout',
            data={'csrf_token': _extract_csrf(reload_direct.data)},
            follow_redirects=False,
        )
        self.assertEqual(logout_resp.status_code, 302)
        self.assertTrue(logout_resp.headers['Location'].endswith('/portal/track'))

        with session_client.session_transaction() as sess:
            self.assertNotIn('portal_verified_patient', sess)

        after_logout = session_client.get('/portal/track')
        self.assertEqual(after_logout.status_code, 200)
        self.assertIn('id="verifyGateTitle"', after_logout.data.decode('utf-8'))

        direct_after_logout = session_client.get(f'/portal/track/{pnum}')
        self.assertEqual(direct_after_logout.status_code, 200)
        direct_after_html = direct_after_logout.data.decode('utf-8')
        self.assertIn('id="verifyGateTitle"', direct_after_html)
        self.assertIn(pnum, direct_after_html)

    # ------------------------------------------------------------------
    # 4. Pre-Intake Profile Editing & Lock Enforcement
    # ------------------------------------------------------------------

    def test_pre_intake_profile_edit_updates_all_20_fields_and_package(self):
        from routes.portal import PATIENT_FORM_FIELDS

        agencies, packages = self._get_seeded_ids()
        pnum, _, _ = self._register_patient(
            agency_id=agencies[0]['id'],
            package_id=packages[0]['id'],
        )

        tracker_get = self.client.get(f'/portal/track/{pnum}')
        self.assertEqual(tracker_get.status_code, 200)
        parsed = _parse_html(tracker_get.data)
        self.assertIn('portalProfileForm', parsed.elements_by_id)
        self.assertIn('is-hidden', parsed.elements_by_id['profilePollLockNotice']['attrs'].get('class', ''))

        updated_payload = self._build_full_patient_payload(
            agency_id=agencies[1]['id'],
            package_id=packages[1]['id'],
            first_name='Juanito',
            middle_name='Mercado',
            last_name='Dela Cruz Jr',
            gender='Female',
            dob='1996-12-01',
            passport_number='P9998887Z',
            destination_country='Singapore',
            employer='Pacific Offshore Holdings',
            occupation='Chief Steward',
            seafarer_rank='Chief Cook',
            flag_state='Liberia',
            civil_status='Single',
            religion='Christian',
            nationality='Filipino-Canadian',
            place_of_birth='Davao City',
            seamans_book_no='SIRB-2026-4455',
            contact_number='+63 918 777 8899',
            email_address='juanito.updated@example.com',
            permanent_address='456 Bonifacio Ave., Davao City',
        )
        post_data = dict(updated_payload)
        post_data['csrf_token'] = _extract_csrf(tracker_get.data)
        post_data['patient_number'] = pnum

        update_resp = self.client.post('/portal/update-profile', data=post_data, follow_redirects=False)
        self.assertEqual(update_resp.status_code, 302)
        self.assertTrue(update_resp.headers['Location'].endswith(f'/portal/track/{pnum}'))

        patient_row = self._query_one("SELECT * FROM patients WHERE patient_number = ?", (pnum,))
        for field in PATIENT_FORM_FIELDS:
            actual = patient_row[field]
            if field == 'agency_id':
                self.assertEqual(int(actual), int(updated_payload['agency_id']), f"Updated mismatch for {field}")
            elif field == 'dob':
                self.assertEqual(str(actual)[:10], updated_payload['dob'], f"Updated mismatch for {field}")
            else:
                self.assertEqual(actual, updated_payload[field], f"Updated mismatch for {field}")

        encounter_row = self._get_encounter_for_patient(pnum)
        self.assertEqual(int(encounter_row['package_id']), int(updated_payload['package_id']))

        reloaded = self.client.get(f'/portal/track/{pnum}')
        self.assertEqual(reloaded.status_code, 200)
        reloaded_html = reloaded.data.decode('utf-8')
        self.assertIn(packages[1]['package_name'], reloaded_html)
        self.assertIn('DELA CRUZ JR, JUANITO MERCADO', reloaded_html)

    def test_profile_edit_locked_once_workflow_started_completed_or_released(self):
        agencies, packages = self._get_seeded_ids()
        pnum, original_payload, _ = self._register_patient(
            agency_id=agencies[0]['id'],
            package_id=packages[0]['id'],
            first_name='Marco',
            last_name='Villanueva',
            employer='Original Employer Corp',
        )
        enc = self._get_encounter_for_patient(pnum)

        for locked_status in ('In Progress', 'Completed', 'Released'):
            self._execute(
                "UPDATE peme_encounters SET workflow_status = ? WHERE id = ?",
                (locked_status, enc['id']),
            )

            tracker_resp = self.client.get(f'/portal/track/{pnum}')
            self.assertEqual(tracker_resp.status_code, 200)
            parsed = _parse_html(tracker_resp.data)
            self.assertNotIn('portalProfileForm', parsed.elements_by_id)
            lock_banner = parsed.elements_by_id.get('profilePollLockNotice')
            self.assertIsNotNone(lock_banner)
            self.assertNotIn('is-hidden', lock_banner['attrs'].get('class', ''))

            html = tracker_resp.data.decode('utf-8')
            self.assertIn('Profile Editing Locked', html)
            self.assertIn(locked_status, html)

            status_resp = self.client.get(f'/portal/api/status/{pnum}')
            self.assertEqual(status_resp.status_code, 200)
            self.assertFalse(status_resp.get_json()['is_editable'])

            tamper_data = dict(original_payload)
            tamper_data['csrf_token'] = _extract_csrf(tracker_resp.data)
            tamper_data['patient_number'] = pnum
            tamper_data['first_name'] = 'TamperedName'
            tamper_data['employer'] = 'Tampered Employer'
            tamper_data['package_id'] = str(packages[1]['id'])

            reject_resp = self.client.post('/portal/update-profile', data=tamper_data, follow_redirects=True)
            self.assertEqual(reject_resp.status_code, 200)
            self.assertIn('Profile editing is locked because clinic intake has already started', reject_resp.data.decode('utf-8'))

            patient_row = self._query_one("SELECT first_name, employer FROM patients WHERE patient_number = ?", (pnum,))
            enc_row = self._get_encounter_for_patient(pnum)
            self.assertEqual(patient_row['first_name'], 'Marco')
            self.assertEqual(patient_row['employer'], 'Original Employer Corp')
            self.assertEqual(int(enc_row['package_id']), int(packages[0]['id']))

    # ------------------------------------------------------------------
    # 5. Live Polling API, Payment Locks & Roadmap Station States
    # ------------------------------------------------------------------

    def test_api_status_access_control(self):
        pnum_a, _, _ = self._register_patient(
            client=self.app.test_client(),
            first_name='Alice',
            last_name='Gomez',
            gender='Female',
            passport_number='PA1111111',
        )
        client_b = self.app.test_client()
        pnum_b, _, _ = self._register_patient(
            client=client_b,
            first_name='Bruno',
            last_name='Castillo',
            gender='Male',
            passport_number='PB2222222',
        )

        # Unverified client gets 403
        unverified_client = self.app.test_client()
        unauth_resp = unverified_client.get(f'/portal/api/status/{pnum_a}')
        self.assertEqual(unauth_resp.status_code, 403)
        self.assertIn('error', unauth_resp.get_json())

        # Client verified as Patient B gets 403 for Patient A, 200 for Patient B
        cross_resp = client_b.get(f'/portal/api/status/{pnum_a}')
        self.assertEqual(cross_resp.status_code, 403)

        # Insert sensitive lab result and verify portal API never exposes result_data or raw clinical values
        enc_b = self._get_encounter_for_patient(pnum_b)
        self._set_station_result(
            enc_b['id'],
            'LAB',
            {'hemoglobin': '150', 'serology_hiv': 'NON-REACTIVE', 'drug_thc': 'NEGATIVE'},
        )
        own_resp = client_b.get(f'/portal/api/status/{pnum_b}')
        self.assertEqual(own_resp.status_code, 200)
        own_json = own_resp.get_json()
        self.assertEqual(own_json['patient_number'], pnum_b)
        self.assertIn('roadmap', own_json)
        allowed_station_keys = {
            'station_code', 'station_name', 'category', 'icon',
            'status', 'badge_label', 'recorded', 'recorded_at',
        }
        stations = own_json['roadmap']['medical_data_summary']['stations']
        self.assertTrue(len(stations) > 0)
        for st in stations:
            self.assertEqual(set(st.keys()), allowed_station_keys)
            self.assertNotIn('result_data', st)
        raw_payload_text = json.dumps(own_json)
        self.assertNotIn('serology_hiv', raw_payload_text)
        self.assertNotIn('NON-REACTIVE', raw_payload_text)
        self.assertNotIn('hemoglobin', raw_payload_text)

    def test_roadmap_initial_unpaid_and_payment_pending_locks(self):
        pnum, _, _ = self._register_patient(
            first_name='Rafael',
            last_name='Soriano',
            gender='Male',
            passport_number='P1122334M',
        )
        enc = self._get_encounter_for_patient(pnum)
        self._execute(
            "UPDATE peme_encounters SET payer_type = 'Applicant', payment_status = 'Pending' WHERE id = ?",
            (enc['id'],),
        )

        # Initial 'Not Started' state
        resp_1 = self.client.get(f'/portal/api/status/{pnum}')
        self.assertEqual(resp_1.status_code, 200)
        data_1 = resp_1.get_json()
        self.assertTrue(data_1['is_editable'])
        self.assertEqual(data_1['workflow_status'], 'Not Started')
        self.assertEqual(data_1['payment_status'], 'Pending')
        self.assertEqual(data_1['payer_type'], 'Applicant')

        roadmap_1 = data_1['roadmap']
        steps_1 = {s['station_code']: s for s in roadmap_1['steps']}
        self.assertEqual(steps_1['RECEPTION']['status'], 'ready')
        self.assertEqual(steps_1['RECEPTION']['badge_label'], 'Ready')
        self.assertEqual(steps_1['CASHIER']['status'], 'ready')
        for clinical_code in ('LAB', 'XRAY', 'OPTICAL', 'VITALS', 'ECG', 'AUDIO', 'DENTAL', 'PHYSICIAN', 'PSYCH'):
            self.assertEqual(steps_1[clinical_code]['status'], 'locked', f"Expected {clinical_code} locked")
            self.assertIn('Payment Pending', steps_1[clinical_code]['lock_reason'])
        self.assertEqual(steps_1['RELEASE']['status'], 'locked')

        self.assertEqual(roadmap_1['current_station']['station_code'], 'RECEPTION')
        self.assertEqual(roadmap_1['progress']['completed_count'], 0)
        self.assertEqual(roadmap_1['progress']['total_count'], len(roadmap_1['steps']))
        self.assertEqual(roadmap_1['progress']['percent'], 0)

        # Once Reception intake clears while still unpaid, Cashier becomes Payment Pending (on_hold)
        self._set_clearance(enc['id'], 'RECEPTION', 'Passed', 'Identity verified at Reception.')
        self._execute("UPDATE peme_encounters SET workflow_status = 'In Progress' WHERE id = ?", (enc['id'],))

        resp_2 = self.client.get(f'/portal/api/status/{pnum}')
        self.assertEqual(resp_2.status_code, 200)
        data_2 = resp_2.get_json()
        self.assertFalse(data_2['is_editable'])
        roadmap_2 = data_2['roadmap']
        steps_2 = {s['station_code']: s for s in roadmap_2['steps']}
        self.assertEqual(steps_2['RECEPTION']['status'], 'completed')
        self.assertEqual(steps_2['CASHIER']['status'], 'on_hold')
        self.assertEqual(steps_2['CASHIER']['badge_label'], 'Payment Pending')
        self.assertEqual(steps_2['LAB']['status'], 'locked')
        self.assertIn('Payment Pending', steps_2['LAB']['lock_reason'])
        self.assertEqual(roadmap_2['current_station']['station_code'], 'CASHIER')
        self.assertEqual(roadmap_2['current_station']['banner_tone'], 'warning')

    def test_roadmap_payment_unlock_clinical_sequence_holds_and_release(self):
        # Male applicant full journey through payment, sample_submitted, sequence, on_hold, physician -> psych -> release
        pnum, _, _ = self._register_patient(
            first_name='Gabriel',
            last_name='Torres',
            gender='Male',
            passport_number='P6655443G',
        )
        enc = self._get_encounter_for_patient(pnum)
        self._set_clearance(enc['id'], 'RECEPTION', 'Passed', 'Checked in.')
        self._execute(
            """UPDATE peme_encounters
               SET workflow_status = 'In Progress', payment_status = 'Paid', payer_type = 'Patient'
               WHERE id = ?""",
            (enc['id'],),
        )
        self._execute(
            """INSERT INTO billing_payments
               (encounter_id, invoice_number, amount, discount, amount_paid, payment_method, official_receipt_number, cashier_id, payment_status)
               VALUES (?, 'INV-2026-0001', 3500.0, 0.0, 3500.0, 'Cash', 'OR-2026-0001', 1, 'Paid')""",
            (enc['id'],),
        )

        # 1) Paid + Reception Passed -> CASHIER completed, LAB ready, downstream clinical stations locked
        r_paid = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_paid = {s['station_code']: s for s in r_paid['steps']}
        self.assertEqual(s_paid['RECEPTION']['status'], 'completed')
        self.assertEqual(s_paid['CASHIER']['status'], 'completed')
        self.assertEqual(s_paid['LAB']['status'], 'ready')
        self.assertEqual(s_paid['XRAY']['status'], 'locked')
        self.assertEqual(r_paid['current_station']['station_code'], 'LAB')

        # 2) LAB specimen submitted (Pending clearance, no station_results yet) -> sample_submitted unlocks XRAY for Male
        self._set_clearance(enc['id'], 'LAB', 'Pending', 'Specimen received.')
        self._execute("UPDATE peme_encounters SET workflow_status = 'Sample Submitted' WHERE id = ?", (enc['id'],))

        r_sample = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_sample = {s['station_code']: s for s in r_sample['steps']}
        self.assertEqual(s_sample['LAB']['status'], 'sample_submitted')
        self.assertEqual(s_sample['LAB']['badge_label'], 'Sample Submitted')
        self.assertEqual(s_sample['XRAY']['status'], 'ready')
        self.assertEqual(s_sample['OPTICAL']['status'], 'locked')
        self.assertEqual(r_sample['current_station']['station_code'], 'XRAY')
        self.assertEqual(r_sample['progress']['completed_count'], 3)  # RECEPTION + CASHIER + LAB(sample_submitted)

        # 3) Complete LAB + sequential clinical stations up to DENTAL, checking sequential unlocking
        self._set_station_result(enc['id'], 'LAB', {'hemoglobin': '150', 'blood_type': 'O+'})
        self._set_clearance(enc['id'], 'LAB', 'Passed', 'All lab values within range.')

        self._set_station_result(enc['id'], 'XRAY', {'impression': 'Normal chest findings'})
        self._set_clearance(enc['id'], 'XRAY', 'Passed', 'Chest X-Ray normal.')
        r_after_xray = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_after_xray = {s['station_code']: s for s in r_after_xray['steps']}
        self.assertEqual(s_after_xray['LAB']['status'], 'completed')
        self.assertEqual(s_after_xray['XRAY']['status'], 'completed')
        self.assertEqual(s_after_xray['OPTICAL']['status'], 'ready')
        self.assertEqual(s_after_xray['VITALS']['status'], 'locked')

        self._set_station_result(enc['id'], 'OPTICAL', {'od': '20/20', 'os': '20/20'})
        self._set_clearance(enc['id'], 'OPTICAL', 'Passed')
        r_after_opt = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        self.assertEqual({s['station_code']: s['status'] for s in r_after_opt['steps']}['VITALS'], 'ready')

        # Record VITALS, ECG, AUDIO, DENTAL sequentially
        self._set_station_result(enc['id'], 'VITALS', {'bp': '120/80', 'hr': '72', 'bmi': '22.4'})
        self._set_clearance(enc['id'], 'VITALS', 'Passed')
        self._set_station_result(enc['id'], 'ECG', {'rhythm': 'Normal sinus rhythm'})
        self._set_clearance(enc['id'], 'ECG', 'Passed')
        self._set_station_result(enc['id'], 'AUDIO', {'hearing': 'Normal bilaterally'})
        self._set_clearance(enc['id'], 'AUDIO', 'Passed')
        self._set_station_result(enc['id'], 'DENTAL', {'oral_status': 'Good'})
        self._set_clearance(enc['id'], 'DENTAL', 'Passed')

        # 4) Verify Needs Correction / Hold puts clinical station on_hold and spotlights it
        self._set_station_result(
            enc['id'],
            'VITALS',
            {'bp': '145/95', 'hr': '88'},
            overall_status='Needs Correction',
        )
        self._set_clearance(enc['id'], 'VITALS', 'Hold', 'Returned by Physician: Re-check blood pressure.')
        r_corr = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_corr = {s['station_code']: s for s in r_corr['steps']}
        self.assertEqual(s_corr['VITALS']['status'], 'on_hold')
        self.assertEqual(s_corr['VITALS']['badge_label'], 'Needs Correction')
        self.assertEqual(r_corr['current_station']['station_code'], 'VITALS')
        self.assertEqual(r_corr['current_station']['banner_tone'], 'danger')

        # Resolve VITALS and test clinical Hold clearance (overall_status != 'Needs Correction') -> On Hold
        self._set_station_result(enc['id'], 'VITALS', {'bp': '120/80', 'hr': '74'}, overall_status='Within Range')
        self._set_clearance(enc['id'], 'VITALS', 'Passed', 'Repeat BP normal.')
        self._set_clearance(enc['id'], 'XRAY', 'Hold', 'Repeat chest view pending radiologist check.')
        r_xray_hold = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_xray_hold = {s['station_code']: s for s in r_xray_hold['steps']}
        self.assertEqual(s_xray_hold['XRAY']['status'], 'on_hold')
        self.assertEqual(s_xray_hold['XRAY']['badge_label'], 'On Hold')
        self.assertEqual(r_xray_hold['current_station']['station_code'], 'XRAY')
        self._set_clearance(enc['id'], 'XRAY', 'Passed', 'Chest X-Ray cleared.')

        # Verify PHYSICIAN -> PSYCH sequence
        r_pre_pe = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_pre_pe = {s['station_code']: s for s in r_pre_pe['steps']}
        self.assertEqual(s_pre_pe['PHYSICIAN']['status'], 'ready')
        self.assertEqual(s_pre_pe['PSYCH']['status'], 'locked')
        self.assertEqual(r_pre_pe['current_station']['station_code'], 'PHYSICIAN')

        self._set_station_result(enc['id'], 'PHYSICIAN', {'physical_exam': 'Unremarkable'})
        self._set_clearance(enc['id'], 'PHYSICIAN', 'Passed', 'PE completed.')

        r_pre_psych = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_pre_psych = {s['station_code']: s for s in r_pre_psych['steps']}
        self.assertEqual(s_pre_psych['PHYSICIAN']['status'], 'completed')
        self.assertEqual(s_pre_psych['PSYCH']['status'], 'ready')
        self.assertEqual(r_pre_psych['current_station']['station_code'], 'PSYCH')

        self._set_station_result(enc['id'], 'PSYCH', {'psych_eval': 'Recommended'})
        self._set_clearance(enc['id'], 'PSYCH', 'Passed', 'Psych screening passed.')

        # 5) Medical Hold state at Physician Review -> RELEASE is on_hold
        self._execute(
            """INSERT INTO physician_reviews
               (encounter_id, physician_id, fit_status, medical_remarks, review_decision, validated_at)
               VALUES (?, 1, 'Pending Clearance', 'Awaiting specialist clearance.', 'Approved', CURRENT_TIMESTAMP)""",
            (enc['id'],),
        )
        self._execute("UPDATE peme_encounters SET workflow_status = 'Medical Hold' WHERE id = ?", (enc['id'],))

        r_hold = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_hold = {s['station_code']: s for s in r_hold['steps']}
        self.assertEqual(s_hold['RELEASE']['status'], 'on_hold')
        self.assertEqual(s_hold['RELEASE']['badge_label'], 'Medical Hold')
        self.assertEqual(r_hold['current_station']['station_code'], 'RELEASE')
        self.assertEqual(r_hold['current_station']['banner_tone'], 'warning')
        self.assertEqual(r_hold['medical_data_summary']['fit_status'], 'Pending Clearance')

        # 6) Ready for Release after Fit for Employment approval
        self._execute(
            """UPDATE physician_reviews
               SET fit_status = 'Fit for Employment',
                   medical_remarks = 'Cleared for overseas maritime deployment.',
                   review_decision = 'Approved',
                   validated_at = CURRENT_TIMESTAMP
               WHERE encounter_id = ?""",
            (enc['id'],),
        )
        self._execute("UPDATE peme_encounters SET workflow_status = 'Ready for Release' WHERE id = ?", (enc['id'],))

        r_ready_rel = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_ready_rel = {s['station_code']: s for s in r_ready_rel['steps']}
        self.assertEqual(s_ready_rel['RELEASE']['status'], 'ready')
        self.assertEqual(r_ready_rel['current_station']['station_code'], 'RELEASE')
        self.assertEqual(r_ready_rel['current_station']['banner_tone'], 'success')

        med_ready = r_ready_rel['medical_data_summary']
        self.assertEqual(med_ready['recorded_stations_count'], med_ready['total_clinical_stations'])
        self.assertEqual(med_ready['fit_status'], 'Fit for Employment')
        self.assertEqual(med_ready['review_decision'], 'Approved')
        self.assertEqual(med_ready['medical_remarks'], 'Cleared for overseas maritime deployment.')
        self.assertFalse(med_ready['is_released'])

        # 7) Released state -> RELEASE completed, COMPLETED spotlight, 100% progress, release fields populated
        self._execute(
            """INSERT INTO release_records
               (encounter_id, released_by, release_to, dispatch_channel, acknowledgement_notes)
               VALUES (?, 1, 'Gabriel Torres', 'Personal Release', 'Original PEME certificate claimed.')""",
            (enc['id'],),
        )
        self._execute("UPDATE peme_encounters SET workflow_status = 'Released', completed_at = CURRENT_TIMESTAMP WHERE id = ?", (enc['id'],))

        r_released = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_released = {s['station_code']: s for s in r_released['steps']}
        self.assertEqual(s_released['RELEASE']['status'], 'completed')
        self.assertEqual(r_released['progress']['completed_count'], r_released['progress']['total_count'])
        self.assertEqual(r_released['progress']['percent'], 100)
        self.assertEqual(r_released['current_station']['station_code'], 'COMPLETED')
        self.assertEqual(r_released['current_station']['banner_tone'], 'success')

        med_released = r_released['medical_data_summary']
        self.assertTrue(med_released['is_released'])
        self.assertEqual(med_released['release_to'], 'Gabriel Torres')
        self.assertEqual(med_released['dispatch_channel'], 'Personal Release')
        self.assertIsNotNone(med_released['release_date'])

    def test_roadmap_company_billed_and_female_xray_pregnancy_gate(self):
        # Verify 'Billed to Company' unlocks CASHIER + LAB, and Female X-Ray requires Lab pregnancy_result
        pnum, _, _ = self._register_patient(
            first_name='Clarisse',
            last_name='Dizon',
            gender='Female',
            dob='1997-04-18',
            passport_number='P3344556F',
        )
        enc = self._get_encounter_for_patient(pnum)
        self._set_clearance(enc['id'], 'RECEPTION', 'Passed', 'Intake completed.')
        self._execute(
            """UPDATE peme_encounters
               SET workflow_status = 'Sample Submitted', payment_status = 'Billed to Company', payer_type = 'Company'
               WHERE id = ?""",
            (enc['id'],),
        )
        self._set_clearance(enc['id'], 'LAB', 'Pending', 'Specimen received.')

        r_before_preg = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_before_preg = {s['station_code']: s for s in r_before_preg['steps']}
        self.assertEqual(s_before_preg['CASHIER']['status'], 'completed')
        self.assertEqual(s_before_preg['LAB']['status'], 'sample_submitted')
        self.assertEqual(s_before_preg['XRAY']['status'], 'locked')
        self.assertIn('Pregnancy Test', s_before_preg['XRAY']['lock_reason'])

        # Recording LAB results with pregnancy_result unlocks XRAY for Female applicant
        self._set_station_result(
            enc['id'],
            'LAB',
            {'hemoglobin': '132', 'pregnancy_result': 'Negative'},
        )
        self._set_clearance(enc['id'], 'LAB', 'Passed', 'Pregnancy test negative.')

        r_after_preg = self.client.get(f'/portal/api/status/{pnum}').get_json()['roadmap']
        s_after_preg = {s['station_code']: s for s in r_after_preg['steps']}
        self.assertEqual(s_after_preg['LAB']['status'], 'completed')
        self.assertEqual(s_after_preg['XRAY']['status'], 'ready')
        self.assertEqual(r_after_preg['current_station']['station_code'], 'XRAY')


if __name__ == '__main__':
    unittest.main()
