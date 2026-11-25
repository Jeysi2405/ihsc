import gc
import json
import os
import re
import shutil
import tempfile
import unittest
from html.parser import HTMLParser


class _CsrfParser(HTMLParser):
    """Extract CSRF token from hidden form input or meta tag."""

    def __init__(self):
        super().__init__()
        self.csrf_token = None
        self.meta_csrf = None

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == 'meta' and attr_map.get('name') == 'csrf-token':
            self.meta_csrf = attr_map.get('content')
        elif tag == 'input' and attr_map.get('name') == 'csrf_token' and attr_map.get('value'):
            if not self.csrf_token:
                self.csrf_token = attr_map['value']


def _extract_csrf(response_data) -> str:
    html_text = response_data.decode('utf-8') if isinstance(response_data, bytes) else response_data
    parser = _CsrfParser()
    parser.feed(html_text)
    parser.close()
    token = parser.csrf_token or parser.meta_csrf
    if not token:
        raise AssertionError("Expected CSRF token in response HTML, but none was found.")
    return token


class ClinicWorkflowTestCase(unittest.TestCase):
    """End-to-end clinical workflow, lab threshold, crypto, RBAC, and offline LAN tests."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix='ihsc_workflow_test_')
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

        self.app = None
        gc.collect()
        shutil.rmtree(self.temp_dir, ignore_errors=False)

    # ------------------------------------------------------------------
    # Helpers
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

    def _login_staff(self, username: str, password: str):
        # Clear forced password change for seeded test accounts while exercising real /auth/login
        self._execute("UPDATE users SET must_change_password = 0 WHERE username = ?", (username,))
        client = self.app.test_client()
        get_resp = client.get('/auth/login')
        self.assertEqual(get_resp.status_code, 200)
        csrf = _extract_csrf(get_resp.data)
        post_resp = client.post(
            '/auth/login',
            data={'csrf_token': csrf, 'username': username, 'password': password},
            follow_redirects=False,
        )
        self.assertEqual(post_resp.status_code, 302, f"Login failed for {username}")
        return client

    def _register_patient_via_portal(self, **overrides):
        client = self.app.test_client()
        agencies = self._query_all("SELECT id FROM agencies WHERE is_active = 1 ORDER BY id ASC")
        packages = self._query_all("SELECT id FROM medical_packages WHERE is_active = 1 ORDER BY id ASC")
        get_resp = client.get('/portal/register')
        self.assertEqual(get_resp.status_code, 200)
        csrf = _extract_csrf(get_resp.data)

        payload = {
            'csrf_token': csrf,
            'first_name': 'Rafael',
            'middle_name': 'Cruz',
            'last_name': 'Santos',
            'gender': 'Male',
            'dob': '1992-06-15',
            'passport_number': 'P7788990X',
            'agency_id': str(agencies[0]['id']),
            'destination_country': 'Singapore',
            'employer': 'Oceanic Crewing Corp',
            'occupation': 'Able Seaman',
            'seafarer_rank': 'AB',
            'flag_state': 'Panama',
            'civil_status': 'Single',
            'religion': 'Catholic',
            'nationality': 'Filipino-Japanese',
            'place_of_birth': 'Manila',
            'seamans_book_no': 'SIRB-2026-1122',
            'contact_number': '+63 917 000 1234',
            'email_address': 'rafael.santos@example.com',
            'permanent_address': '789 Rizal Ave., Ermita, Manila',
            'package_id': str(packages[0]['id']),
        }
        payload.update(overrides)
        resp = client.post('/portal/register', data=payload, follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        m = re.search(r'/portal/track/(IHSC-\d{4}-\d+)$', resp.headers['Location'])
        self.assertIsNotNone(m)
        pnum = m.group(1)
        enc = self._query_one(
            """SELECT e.* FROM peme_encounters e
               JOIN patients p ON e.patient_id = p.id
               WHERE p.patient_number = ? ORDER BY e.id DESC LIMIT 1""",
            (pnum,),
        )
        return client, pnum, enc['id']

    def _intake_and_pay(self, encounter_id: int):
        cashier = self._login_staff('cashier', 'cashier123')
        intake_page = cashier.get('/billing/intake')
        self.assertEqual(intake_page.status_code, 200)
        verify_resp = cashier.post(
            f'/billing/verify/{encounter_id}',
            data={'csrf_token': _extract_csrf(intake_page.data)},
            follow_redirects=False,
        )
        self.assertEqual(verify_resp.status_code, 302)

        inv_page = cashier.get(f'/billing/invoice/{encounter_id}')
        self.assertEqual(inv_page.status_code, 200)
        pay_resp = cashier.post(
            f'/billing/invoice/{encounter_id}',
            data={
                'csrf_token': _extract_csrf(inv_page.data),
                'payer_type': 'Patient',
                'payment_method': 'Cash',
                'discount': '0',
                'remarks': 'Paid in full',
            },
            follow_redirects=False,
        )
        self.assertEqual(pay_resp.status_code, 302)

    # ------------------------------------------------------------------
    # 1. End-to-End Happy Path
    # ------------------------------------------------------------------

    def test_end_to_end_happy_path_registration_to_release(self):
        _, pnum, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        # Lab Tech: receive specimen + enter normal Lab results
        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        self.assertEqual(lab_q.status_code, 200)
        recv_resp = lab.post(
            f'/station/lab/receive_specimen/{enc_id}',
            data={'csrf_token': _extract_csrf(lab_q.data)},
            follow_redirects=False,
        )
        self.assertEqual(recv_resp.status_code, 302)

        lab_entry_get = lab.get(f'/station/lab/entry/{enc_id}')
        self.assertEqual(lab_entry_get.status_code, 200)
        lab_post = lab.post(
            f'/station/lab/entry/{enc_id}',
            data={
                'csrf_token': _extract_csrf(lab_entry_get.data),
                'Hemoglobin': '155',
                'Hematocrit': '45',
                'serology_hiv': 'NON-REACTIVE',
                'serology_hbsag': 'NON-REACTIVE',
                'drug_thc': 'NEGATIVE',
                'drug_met': 'NEGATIVE',
                'alcohol_bac': '0.00 % BAC',
                'hep_ahbs_result': 'REACTIVE',
            },
            follow_redirects=False,
        )
        self.assertEqual(lab_post.status_code, 302)

        # Remaining prerequisite stations in sequence: XRAY, OPTICAL, VITALS, ECG, AUDIO, DENTAL
        station_submissions = [
            ('xray', 'xray123', f'/station/xray/{enc_id}', {'xray_impression': 'Normal chest findings', 'overall_status': 'Within Range'}),
            ('optical', 'optical123', f'/station/optical/{enc_id}', {'od_uncorrected': '20/20', 'os_uncorrected': '20/20', 'ishihara_result': 'Normal', 'overall_status': 'Within Range'}),
            ('vitals', 'vitals123', f'/station/vitals/{enc_id}', {'bp_systolic': '120', 'bp_diastolic': '80', 'pulse_rate': '72', 'bmi': '22.5', 'overall_status': 'Within Range'}),
            ('ecg', 'ecg123', f'/station/ecg/{enc_id}', {'ventricular_rate': '72', 'ecg_interpretation': 'Normal sinus rhythm', 'overall_status': 'Within Range'}),
            ('audiometry', 'audiometry123', f'/station/audio/{enc_id}', {'air_r_500': '15', 'air_l_500': '15', 'audio_impression': 'Normal hearing', 'overall_status': 'Within Range'}),
            ('dental', 'dental123', f'/station/dental/{enc_id}', {'oral_hygiene': 'Good', 'dental_remarks': 'Cleared', 'overall_status': 'Within Range'}),
        ]
        for uname, pwd, url, form_fields in station_submissions:
            staff_client = self._login_staff(uname, pwd)
            get_form = staff_client.get(url)
            self.assertEqual(get_form.status_code, 200, f"GET failed for {url}")
            post_data = dict(form_fields)
            post_data['csrf_token'] = _extract_csrf(get_form.data)
            post_res = staff_client.post(url, data=post_data, follow_redirects=False)
            self.assertEqual(post_res.status_code, 302, f"POST failed for {url}")

        # Physician Sign-Off
        physician = self._login_staff('physician', 'physician123')
        rev_get = physician.get(f'/physician/review/{enc_id}')
        self.assertEqual(rev_get.status_code, 200)
        rev_post = physician.post(
            f'/physician/review/{enc_id}',
            data={
                'csrf_token': _extract_csrf(rev_get.data),
                'fit_status': 'Fit for Employment',
                'medical_remarks': 'All clinical parameters normal and cleared.',
                'signature_data': 'AUTHENTICATED_SIGN_OFF:Attending Physician',
            },
            follow_redirects=False,
        )
        self.assertEqual(rev_post.status_code, 302)

        enc_ready = self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))
        self.assertEqual(enc_ready['workflow_status'], 'Ready for Release')

        # Medical Records Release -> Final Certificate Print
        records = self._login_staff('records', 'records123')
        rec_q = records.get('/records/queue')
        self.assertEqual(rec_q.status_code, 200)
        rel_post = records.post(
            f'/records/release/{enc_id}',
            data={
                'csrf_token': _extract_csrf(rec_q.data),
                'dispatch_channel': 'Personal Release',
                'received_by': 'Rafael Santos',
                'acknowledgement_notes': 'Original certificate claimed.',
            },
            follow_redirects=False,
        )
        self.assertEqual(rel_post.status_code, 302)

        enc_released = self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))
        self.assertEqual(enc_released['workflow_status'], 'Released')

        cert_resp = records.get(f'/records/print_certificate/{enc_id}')
        self.assertEqual(cert_resp.status_code, 200)
        cert_html = cert_resp.data.decode('utf-8')
        self.assertNotIn('<img src="AUTHENTICATED_SIGN_OFF', cert_html)
        self.assertIn('Authenticated Account Sign-Off', cert_html)
        self.assertIn('FILIPINO-JAPANESE', cert_html)
        self.assertIn('Rafael Santos', cert_html)
        self.assertIn('Personal Release', cert_html)
        self.assertIn(pnum, cert_html)

    # ------------------------------------------------------------------
    # 2. Deterministic Server-Side Lab Threshold Flagging
    # ------------------------------------------------------------------

    def test_deterministic_lab_threshold_flagging(self):
        _, _, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        lab.post(f'/station/lab/receive_specimen/{enc_id}', data={'csrf_token': _extract_csrf(lab_q.data)})

        def submit_lab(fields: dict):
            page = lab.get(f'/station/lab/entry/{enc_id}')
            self.assertEqual(page.status_code, 200)
            payload = dict(fields)
            payload['csrf_token'] = _extract_csrf(page.data)
            resp = lab.post(f'/station/lab/entry/{enc_id}', data=payload, follow_redirects=False)
            self.assertEqual(resp.status_code, 302)
            sr = self._query_one(
                "SELECT overall_status FROM station_results WHERE encounter_id = ? AND station_code = 'LAB'",
                (enc_id,),
            )
            cl = self._query_one(
                """SELECT cl.status FROM clearance_logs cl
                   JOIN stations s ON cl.station_id = s.id
                   WHERE cl.encounter_id = ? AND s.station_code = 'LAB'
                   ORDER BY cl.id DESC LIMIT 1""",
                (enc_id,),
            )
            return sr['overall_status'], cl['status']

        # A. Numeric DB out-of-range (Hemoglobin < 140 for Male)
        self.assertEqual(submit_lab({'Hemoglobin': '100'}), ('For Medical Review', 'Hold'))

        # B. Fallback numeric out-of-range (alcohol_bac='0.08 % BAC' > 0.02)
        self.assertEqual(submit_lab({'alcohol_bac': '0.08 % BAC'}), ('For Medical Review', 'Hold'))

        # C. Qualitative abnormal: serology_hiv='REACTIVE'
        self.assertEqual(submit_lab({'serology_hiv': 'REACTIVE'}), ('For Medical Review', 'Hold'))

        # D. Qualitative abnormal: drug_thc='POSITIVE'
        self.assertEqual(submit_lab({'drug_thc': 'POSITIVE'}), ('For Medical Review', 'Hold'))

        # E. Anti-HBs immunity (hep_ahbs_result='REACTIVE') must NOT trigger abnormal hold
        self.assertEqual(
            submit_lab({'Hemoglobin': '155', 'hep_ahbs_result': 'REACTIVE', 'serology_hiv': 'NON-REACTIVE'}),
            ('Within Range', 'Passed'),
        )

    # ------------------------------------------------------------------
    # 3. Field-Level Encryption Verification
    # ------------------------------------------------------------------

    def test_field_level_encryption_round_trip(self):
        _, _, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        lab.post(f'/station/lab/receive_specimen/{enc_id}', data={'csrf_token': _extract_csrf(lab_q.data)})

        lab_get = lab.get(f'/station/lab/entry/{enc_id}')
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={
                'csrf_token': _extract_csrf(lab_get.data),
                'Hemoglobin': '150',
                'serology_hiv': 'NON-REACTIVE',
                'serology_hbsag': 'NON-REACTIVE',
            },
            follow_redirects=False,
        )

        raw_row = self._query_one(
            "SELECT result_data FROM station_results WHERE encounter_id = ? AND station_code = 'LAB'",
            (enc_id,),
        )
        raw_dict = json.loads(raw_row['result_data'])
        self.assertTrue(raw_dict['serology_hiv'].startswith('enc::'))
        self.assertTrue(raw_dict['serology_hbsag'].startswith('enc::'))
        self.assertNotIn('NON-REACTIVE', raw_dict['serology_hiv'])
        self.assertNotIn('NON-REACTIVE', raw_dict['serology_hbsag'])

        # Lab entry GET decrypts cleanly
        lab_reget = lab.get(f'/station/lab/entry/{enc_id}')
        self.assertEqual(lab_reget.status_code, 200)
        lab_reget_html = lab_reget.data.decode('utf-8')
        self.assertIn('NON-REACTIVE', lab_reget_html)
        self.assertNotIn('enc::', lab_reget_html)

        # Form 008 HIV print decrypts cleanly
        form008_resp = lab.get(f'/station/print/form/form008/{enc_id}')
        self.assertEqual(form008_resp.status_code, 200)
        form008_html = form008_resp.data.decode('utf-8')
        self.assertIn('NON-REACTIVE', form008_html)
        self.assertNotIn('enc::', form008_html)

        # Physician Review decrypts cleanly
        physician = self._login_staff('physician', 'physician123')
        rev_resp = physician.get(f'/physician/review/{enc_id}')
        self.assertEqual(rev_resp.status_code, 200)
        rev_html = rev_resp.data.decode('utf-8')
        self.assertIn('NON-REACTIVE', rev_html)
        self.assertNotIn('enc::', rev_html)

    # ------------------------------------------------------------------
    # 4. RBAC & Security Checks
    # ------------------------------------------------------------------

    def test_rbac_and_security_controls(self):
        _, pnum, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        # /auth/logout rejects GET (405)
        admin = self._login_staff('admin', 'admin123')
        logout_get = admin.get('/auth/logout', follow_redirects=False)
        self.assertEqual(logout_get.status_code, 405)

        # Non-admin '/' redirects to role landing
        lab = self._login_staff('labtech', 'labtech123')
        root_lab = lab.get('/', follow_redirects=False)
        self.assertEqual(root_lab.status_code, 302)
        self.assertTrue(root_lab.headers['Location'].endswith('/station/lab'))

        # Receptionist lands on /billing/intake and can access /billing/intake & /billing/verified
        receptionist = self._login_staff('receptionist', 'receptionist123')
        root_rec = receptionist.get('/', follow_redirects=False)
        self.assertEqual(root_rec.status_code, 302)
        self.assertTrue(root_rec.headers['Location'].endswith('/billing/intake'))
        self.assertEqual(receptionist.get('/billing/intake').status_code, 200)
        self.assertEqual(receptionist.get('/billing/verified').status_code, 200)

        # General Manager & Medical Records blocked from form008 HIV print
        gm = self._login_staff('generalmanager', 'generalmanager123')
        gm_008 = gm.get(f'/station/print/form/form008/{enc_id}', follow_redirects=False)
        self.assertEqual(gm_008.status_code, 302)
        self.assertFalse(gm_008.headers['Location'].endswith(f'/form008/{enc_id}'))

        records = self._login_staff('records', 'records123')
        rec_008 = records.get(f'/station/print/form/form008/{enc_id}', follow_redirects=False)
        self.assertEqual(rec_008.status_code, 302)
        self.assertFalse(rec_008.headers['Location'].endswith(f'/form008/{enc_id}'))

        # Rate limiter triggers HTTP 429 after 5 failed logins
        anon = self.app.test_client()
        for _ in range(5):
            login_page = anon.get('/auth/login')
            resp = anon.post(
                '/auth/login',
                data={'csrf_token': _extract_csrf(login_page.data), 'username': 'admin', 'password': 'wrong-password'},
            )
            self.assertEqual(resp.status_code, 401)

        login_page_6 = anon.get('/auth/login')
        locked_resp = anon.post(
            '/auth/login',
            data={'csrf_token': _extract_csrf(login_page_6.data), 'username': 'admin', 'password': 'wrong-password'},
        )
        self.assertEqual(locked_resp.status_code, 429)

        # Portal API never exposes result_data
        portal_client = self.app.test_client()
        gate = portal_client.get('/portal/track')
        portal_client.post(
            '/portal/track',
            data={
                'csrf_token': _extract_csrf(gate.data),
                'lookup_mode': 'id',
                'patient_number': pnum,
                'dob': '1992-06-15',
                'passport': 'P7788990X',
            },
        )
        api_resp = portal_client.get(f'/portal/api/status/{pnum}')
        self.assertEqual(api_resp.status_code, 200)
        api_json = api_resp.get_json()
        for st in api_json['roadmap']['medical_data_summary']['stations']:
            self.assertNotIn('result_data', st)

    # ------------------------------------------------------------------
    # 5. Offline LAN Compliance Test
    # ------------------------------------------------------------------

    def test_offline_lan_zero_external_cdn_references(self):
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        files_to_scan = []

        css_dir = os.path.join(project_root, 'static', 'css')
        for fname in os.listdir(css_dir):
            if fname.endswith('.css'):
                files_to_scan.append(os.path.join(css_dir, fname))

        templates_dir = os.path.join(project_root, 'templates')
        for root, _, fnames in os.walk(templates_dir):
            for fname in fnames:
                if fname.endswith('.html'):
                    files_to_scan.append(os.path.join(root, fname))

        self.assertGreater(len(files_to_scan), 0)
        external_script_re = re.compile(r'<script[^>]+src=["\']https?://', re.IGNORECASE)
        external_link_re = re.compile(r'<link[^>]+href=["\']https?://', re.IGNORECASE)
        external_import_re = re.compile(r'@import\s+url\(["\']?https?://', re.IGNORECASE)

        for fpath in files_to_scan:
            with open(fpath, 'r', encoding='utf-8') as f:
                content = f.read()
            self.assertNotIn('https://fonts.googleapis.com', content, f"External Google Fonts found in {fpath}")
            self.assertIsNone(external_script_re.search(content), f"External <script> CDN found in {fpath}")
            self.assertIsNone(external_link_re.search(content), f"External <link> CDN found in {fpath}")
            self.assertIsNone(external_import_re.search(content), f"External @import CDN found in {fpath}")


if __name__ == '__main__':
    unittest.main()
