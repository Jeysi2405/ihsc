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

    # ------------------------------------------------------------------
    # 6. Regression Tests: Live Stream, Lab Gate, Pregnancy Gate, GM Access,
    #    Portal Name-Lookup Rate Limit & Live Account Revocation
    # ------------------------------------------------------------------

    def test_live_queue_poll_reflects_payment_and_station_unlocks(self):
        from routes.stream import get_station_queue_marker

        _, _, enc_id = self._register_patient_via_portal()
        cashier = self._login_staff('cashier', 'cashier123')
        intake_page = cashier.get('/billing/intake')
        cashier.post(
            f'/billing/verify/{enc_id}',
            data={'csrf_token': _extract_csrf(intake_page.data)},
            follow_redirects=False,
        )

        lab = self._login_staff('labtech', 'labtech123')
        unpaid_poll = lab.get('/stream/queue/LAB/poll')
        self.assertEqual(unpaid_poll.status_code, 200)
        unpaid_rows = {r['encounter_id']: r for r in unpaid_poll.get_json()['encounters']}
        self.assertIn(enc_id, unpaid_rows)
        self.assertTrue(unpaid_rows[enc_id]['is_locked'])
        self.assertIn('Payment Pending', unpaid_rows[enc_id]['lock_reason'])

        with self.app.app_context():
            from database.db import get_db
            marker_before_pay = get_station_queue_marker(get_db(), 'LAB')

        # Settle payment at Cashier
        inv_page = cashier.get(f'/billing/invoice/{enc_id}')
        cashier.post(
            f'/billing/invoice/{enc_id}',
            data={
                'csrf_token': _extract_csrf(inv_page.data),
                'payer_type': 'Patient',
                'payment_method': 'Cash',
                'discount': '0',
                'remarks': 'Paid',
            },
            follow_redirects=False,
        )

        with self.app.app_context():
            from database.db import get_db
            marker_after_pay = get_station_queue_marker(get_db(), 'LAB')
        self.assertNotEqual(marker_before_pay, marker_after_pay)

        paid_poll = lab.get('/stream/queue/LAB/poll')
        self.assertEqual(paid_poll.status_code, 200)
        paid_rows = {r['encounter_id']: r for r in paid_poll.get_json()['encounters']}
        self.assertTrue(paid_rows[enc_id]['is_unlocked'])
        self.assertFalse(paid_rows[enc_id]['is_locked'])

        # Receive specimen -> XRAY live poll unlocks for Male patient
        lab_q = lab.get('/station/lab')
        lab.post(
            f'/station/lab/receive_specimen/{enc_id}',
            data={'csrf_token': _extract_csrf(lab_q.data)},
            follow_redirects=False,
        )
        xray = self._login_staff('xray', 'xray123')
        xray_poll = xray.get('/stream/queue/XRAY/poll')
        self.assertEqual(xray_poll.status_code, 200)
        xray_rows = {r['encounter_id']: r for r in xray_poll.get_json()['encounters']}
        self.assertTrue(xray_rows[enc_id]['is_unlocked'])
        self.assertFalse(xray_rows[enc_id]['is_locked'])

    def test_lab_routes_enforce_unlock_gate_and_block_general_manager(self):
        _, _, enc_id = self._register_patient_via_portal()
        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        csrf = _extract_csrf(lab_q.data)

        # Unpaid + Not Started encounter cannot receive specimen or open/submit lab_entry
        recv_blocked = lab.post(
            f'/station/lab/receive_specimen/{enc_id}',
            data={'csrf_token': csrf},
            follow_redirects=False,
        )
        self.assertEqual(recv_blocked.status_code, 302)
        self.assertIsNone(
            self._query_one("SELECT id FROM clearance_logs WHERE encounter_id = ?", (enc_id,))
        )

        entry_get_blocked = lab.get(f'/station/lab/entry/{enc_id}', follow_redirects=False)
        self.assertEqual(entry_get_blocked.status_code, 302)
        self.assertTrue(entry_get_blocked.headers['Location'].endswith('/station/lab'))

        entry_post_blocked = lab.post(
            f'/station/lab/entry/{enc_id}',
            data={'csrf_token': csrf, 'Hemoglobin': '150'},
            follow_redirects=False,
        )
        self.assertEqual(entry_post_blocked.status_code, 302)
        self.assertIsNone(
            self._query_one("SELECT id FROM station_results WHERE encounter_id = ? AND station_code = 'LAB'", (enc_id,))
        )

        # Complete intake + payment and save sensitive lab results
        self._intake_and_pay(enc_id)
        entry_get_ok = lab.get(f'/station/lab/entry/{enc_id}')
        self.assertEqual(entry_get_ok.status_code, 200)
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={
                'csrf_token': _extract_csrf(entry_get_ok.data),
                'Hemoglobin': '152',
                'serology_hiv': 'REACTIVE',
            },
            follow_redirects=False,
        )

        # General Manager must be blocked from lab_entry GET & POST
        gm = self._login_staff('generalmanager', 'generalmanager123')
        gm_get = gm.get(f'/station/lab/entry/{enc_id}', follow_redirects=False)
        self.assertEqual(gm_get.status_code, 302)
        self.assertNotIn('REACTIVE', gm_get.data.decode('utf-8'))

        # Finalized encounter cannot be downgraded via lab_entry POST
        self._execute("UPDATE peme_encounters SET workflow_status = 'Released' WHERE id = ?", (enc_id,))
        reopen = lab.get(f'/station/lab/entry/{enc_id}')
        self.assertEqual(reopen.status_code, 200)
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={'csrf_token': _extract_csrf(reopen.data), 'Hemoglobin': '160'},
            follow_redirects=False,
        )
        enc_after = self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))
        self.assertEqual(enc_after['workflow_status'], 'Released')

    def test_positive_pregnancy_test_blocks_female_xray(self):
        portal_client, pnum, enc_id = self._register_patient_via_portal(
            first_name='Clara',
            last_name='Reyes',
            gender='Female',
            passport_number='P9011223F',
        )
        self._intake_and_pay(enc_id)

        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        lab.post(f'/station/lab/receive_specimen/{enc_id}', data={'csrf_token': _extract_csrf(lab_q.data)})

        # Record POSITIVE pregnancy test
        lab_form = lab.get(f'/station/lab/entry/{enc_id}')
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={
                'csrf_token': _extract_csrf(lab_form.data),
                'Hemoglobin': '130',
                'pregnancy_result': 'POSITIVE',
            },
            follow_redirects=False,
        )

        # XRAY must stay locked via direct route, live poll, and patient portal
        xray = self._login_staff('xray', 'xray123')
        xray_get = xray.get(f'/station/xray/{enc_id}', follow_redirects=False)
        self.assertEqual(xray_get.status_code, 302)
        self.assertIn('/station/queue/XRAY', xray_get.headers['Location'])

        xray_poll = xray.get('/stream/queue/XRAY/poll').get_json()
        xray_row = {r['encounter_id']: r for r in xray_poll['encounters']}[enc_id]
        self.assertTrue(xray_row['is_locked'])
        self.assertIn('contraindicated', xray_row['lock_reason'])

        portal_status = portal_client.get(f'/portal/api/status/{pnum}').get_json()
        steps = {s['station_code']: s for s in portal_status['roadmap']['steps']}
        self.assertEqual(steps['XRAY']['status'], 'locked')
        self.assertIn('contraindicated', steps['XRAY']['lock_reason'])

        # Correct to NEGATIVE -> XRAY unlocks
        lab_form2 = lab.get(f'/station/lab/entry/{enc_id}')
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={
                'csrf_token': _extract_csrf(lab_form2.data),
                'Hemoglobin': '130',
                'pregnancy_result': 'NEGATIVE',
            },
            follow_redirects=False,
        )
        self.assertEqual(xray.get(f'/station/xray/{enc_id}').status_code, 200)

    def test_portal_name_lookup_rate_limits_varying_dob_guesses(self):
        self._register_patient_via_portal(
            first_name='Elena',
            last_name='Navarro',
            gender='Female',
            dob='1994-03-22',
            passport_number='P5511998D',
        )

        anon = self.app.test_client()
        gate = anon.get('/portal/track')
        csrf = _extract_csrf(gate.data)
        for day in range(1, 6):
            resp = anon.post(
                '/portal/track',
                data={
                    'csrf_token': csrf,
                    'lookup_mode': 'name',
                    'first_name': 'Elena',
                    'last_name': 'Navarro',
                    'dob': f'1994-03-{day:02d}',
                    'passport': '',
                },
            )
            self.assertEqual(resp.status_code, 200)
            csrf = _extract_csrf(resp.data)

        # 6th attempt with yet another DOB must return 429
        locked = anon.post(
            '/portal/track',
            data={
                'csrf_token': csrf,
                'lookup_mode': 'name',
                'first_name': 'Elena',
                'last_name': 'Navarro',
                'dob': '1994-03-22',
                'passport': '',
            },
        )
        self.assertEqual(locked.status_code, 429)

    def test_live_session_enforcement_on_deactivation_and_password_reset(self):
        lab = self._login_staff('labtech', 'labtech123')
        self.assertEqual(lab.get('/station/lab').status_code, 200)

        # Admin forces password reset -> active session immediately redirected to change-password
        self._execute("UPDATE users SET must_change_password = 1 WHERE username = 'labtech'")
        forced_resp = lab.get('/station/lab', follow_redirects=False)
        self.assertEqual(forced_resp.status_code, 302)
        self.assertTrue(forced_resp.headers['Location'].endswith('/auth/change-password'))

        # Admin deactivates user -> active session immediately cleared and redirected to login (401 on stream)
        self._execute("UPDATE users SET is_active = 0 WHERE username = 'labtech'")
        stream_deactivated = lab.get('/stream/queue/LAB/poll')
        self.assertEqual(stream_deactivated.status_code, 401)

        lab2 = self._login_staff('xray', 'xray123')
        self._execute("UPDATE users SET is_active = 0 WHERE username = 'xray'")
        page_deactivated = lab2.get('/station/queue/XRAY', follow_redirects=False)
        self.assertEqual(page_deactivated.status_code, 302)
        self.assertTrue(page_deactivated.headers['Location'].endswith('/auth/login'))

    # ------------------------------------------------------------------
    # 7. Workflow & Data Fixes (Items 7-12)
    # ------------------------------------------------------------------

    def test_receptionist_can_print_verified_slips_and_receipt(self):
        _, _, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        receptionist = self._login_staff('receptionist', 'receptionist123')
        for url in (
            f'/billing/print/clearance/{enc_id}',
            f'/billing/print/lab_request/{enc_id}',
            f'/billing/print/psych_entry/{enc_id}',
            f'/billing/receipt/{enc_id}',
        ):
            resp = receptionist.get(url, follow_redirects=False)
            self.assertEqual(resp.status_code, 200, f"Receptionist blocked from {url}")

    def test_physician_medical_hold_queue_retest_loop_and_release_guard(self):
        _, pnum, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        # Complete all prerequisite stations
        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        lab.post(f'/station/lab/receive_specimen/{enc_id}', data={'csrf_token': _extract_csrf(lab_q.data)})
        lab_form = lab.get(f'/station/lab/entry/{enc_id}')
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={'csrf_token': _extract_csrf(lab_form.data), 'Hemoglobin': '155'},
        )
        for uname, pwd, url in (
            ('xray', 'xray123', f'/station/xray/{enc_id}'),
            ('optical', 'optical123', f'/station/optical/{enc_id}'),
            ('vitals', 'vitals123', f'/station/vitals/{enc_id}'),
            ('ecg', 'ecg123', f'/station/ecg/{enc_id}'),
            ('audiometry', 'audiometry123', f'/station/audio/{enc_id}'),
            ('dental', 'dental123', f'/station/dental/{enc_id}'),
        ):
            c = self._login_staff(uname, pwd)
            page = c.get(url)
            c.post(url, data={'csrf_token': _extract_csrf(page.data), 'overall_status': 'Within Range'})

        # Unreviewed certificate must never claim FIT FOR EMPLOYMENT
        records = self._login_staff('records', 'records123')
        unreviewed_cert = records.get(f'/records/print_certificate/{enc_id}')
        self.assertEqual(unreviewed_cert.status_code, 200)
        unreviewed_html = unreviewed_cert.data.decode('utf-8')
        self.assertIn('PENDING PHYSICIAN EVALUATION', unreviewed_html)
        self.assertNotIn('FIT FOR EMPLOYMENT', unreviewed_html)

        # Physician orders re-test for VITALS -> status becomes In Progress
        physician = self._login_staff('physician', 'physician123')
        rev_page = physician.get(f'/physician/review/{enc_id}')
        physician.post(
            f'/physician/return/{enc_id}',
            data={
                'csrf_token': _extract_csrf(rev_page.data),
                'station_code': 'VITALS',
                'doctor_remarks': 'Repeat blood pressure reading.',
            },
        )
        enc_returned = self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))
        self.assertEqual(enc_returned['workflow_status'], 'In Progress')

        # VITALS re-submits -> encounter returns automatically to Awaiting Result Review & physician queue
        vitals = self._login_staff('vitals', 'vitals123')
        vitals_page = vitals.get(f'/station/vitals/{enc_id}')
        vitals.post(
            f'/station/vitals/{enc_id}',
            data={'csrf_token': _extract_csrf(vitals_page.data), 'bp_systolic': '118', 'bp_diastolic': '78', 'overall_status': 'Within Range'},
        )
        enc_back = self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))
        self.assertEqual(enc_back['workflow_status'], 'Awaiting Result Review')
        self.assertIn(pnum, physician.get('/physician/queue').data.decode('utf-8'))

        # Physician marks Unfit -> Medical Hold must stay visible in /physician/queue
        rev_page2 = physician.get(f'/physician/review/{enc_id}')
        physician.post(
            f'/physician/review/{enc_id}',
            data={
                'csrf_token': _extract_csrf(rev_page2.data),
                'fit_status': 'Unfit',
                'medical_remarks': 'Cardiovascular contraindication.',
                'signature_data': 'AUTHENTICATED_SIGN_OFF:Attending Physician',
            },
        )
        enc_hold = self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))
        self.assertEqual(enc_hold['workflow_status'], 'Medical Hold')
        self.assertIn(pnum, physician.get('/physician/queue').data.decode('utf-8'))

        # Medical Records must be blocked from releasing an Unfit / Medical Hold encounter
        rec_q = records.get('/records/queue')
        records.post(
            f'/records/release/{enc_id}',
            data={
                'csrf_token': _extract_csrf(rec_q.data),
                'dispatch_channel': 'Personal Release',
                'received_by': 'Rafael Santos',
            },
        )
        self.assertEqual(
            self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))['workflow_status'],
            'Medical Hold',
        )
        self.assertIsNone(self._query_one("SELECT id FROM release_records WHERE encounter_id = ?", (enc_id,)))

    def test_admin_user_delete_with_billing_and_new_package_stations(self):
        _, _, enc_id = self._register_patient_via_portal()
        admin = self._login_staff('admin', 'admin123')

        # Create a dedicated cashier user with ONLY a billing_payments row (no audit/clinical rows)
        cashier_role = self._query_one("SELECT id FROM roles WHERE role_name = 'Cashier'")
        from werkzeug.security import generate_password_hash
        self._execute(
            """INSERT INTO users (username, password_hash, full_name, role_id, is_active, must_change_password)
               VALUES ('tempcashier', ?, 'Temp Cashier', ?, 1, 0)""",
            (generate_password_hash('ValidPass123!'), cashier_role['id']),
        )
        temp_uid = self._query_one("SELECT id FROM users WHERE username = 'tempcashier'")['id']
        self._execute(
            """INSERT INTO billing_payments
               (encounter_id, invoice_number, amount, discount, amount_paid, payment_method, official_receipt_number, cashier_id, processed_by, payment_status)
               VALUES (?, 'INV-TEST-0001', 3500.0, 0.0, 3500.0, 'Cash', 'OR-TEST-00001', ?, ?, 'Paid')""",
            (enc_id, temp_uid, temp_uid),
        )

        admin_page = admin.get('/admin/')
        del_resp = admin.post(
            f'/admin/users/{temp_uid}/delete',
            data={'csrf_token': _extract_csrf(admin_page.data)},
            follow_redirects=False,
        )
        self.assertEqual(del_resp.status_code, 302)
        user_row = self._query_one("SELECT is_active FROM users WHERE id = ?", (temp_uid,))
        self.assertIsNotNone(user_row)
        self.assertEqual(user_row['is_active'], 0)

        # Creating a new package must automatically seed package_stations
        pkg_resp = admin.post(
            '/admin/packages',
            data={
                'csrf_token': _extract_csrf(admin_page.data),
                'package_name': 'Executive Offshore Package',
                'description': 'Full maritime battery',
                'price': '5000',
            },
            follow_redirects=False,
        )
        self.assertEqual(pkg_resp.status_code, 302)
        new_pkg = self._query_one("SELECT id FROM medical_packages WHERE package_name = 'Executive Offshore Package'")
        self.assertIsNotNone(new_pkg)
        mapped_cnt = self._query_one(
            "SELECT COUNT(*) as cnt FROM package_stations WHERE package_id = ?",
            (new_pkg['id'],),
        )['cnt']
        expected_cnt = self._query_one("SELECT COUNT(*) as cnt FROM stations WHERE station_code != 'RECEPTION'")['cnt']
        self.assertEqual(mapped_cnt, expected_cnt)

    def test_reports_paid_revenue_dashboard_today_scope_and_queue_js_escaping(self):
        from services.dashboard import get_dashboard_metrics

        # Register 2 encounters: 1 unpaid, 1 paid with a 500 discount
        _, _, enc_unpaid = self._register_patient_via_portal(
            first_name='Ana', last_name='Cruz', passport_number='P1010101A'
        )
        _, _, enc_paid = self._register_patient_via_portal(
            first_name='Ben', last_name='Diaz', passport_number='P2020202B'
        )

        cashier = self._login_staff('cashier', 'cashier123')
        inv_page = cashier.get(f'/billing/invoice/{enc_paid}')
        cashier.post(
            f'/billing/invoice/{enc_paid}',
            data={
                'csrf_token': _extract_csrf(inv_page.data),
                'payer_type': 'Patient',
                'payment_method': 'Cash',
                'discount': '500',
                'remarks': 'Agency discount',
            },
        )
        paid_row = self._query_one("SELECT amount_paid FROM billing_payments WHERE encounter_id = ?", (enc_paid,))
        expected_paid = float(paid_row['amount_paid'])
        self.assertEqual(expected_paid, 3000.0)

        gm = self._login_staff('generalmanager', 'generalmanager123')
        rep_html = gm.get('/reports/').data.decode('utf-8')
        self.assertIn('3000.00', rep_html)
        self.assertNotIn('7000.00', rep_html)

        # Move both encounters + patients to 10 days ago and mark one Released 10 days ago
        self._execute(
            "UPDATE peme_encounters SET registered_at = datetime('now', '-10 days'), completed_at = datetime('now', '-10 days') WHERE id IN (?, ?)",
            (enc_unpaid, enc_paid),
        )
        self._execute(
            "UPDATE peme_encounters SET workflow_status = 'Released' WHERE id = ?",
            (enc_paid,),
        )
        self._execute("UPDATE patients SET created_at = datetime('now', '-10 days')")

        with self.app.app_context():
            from database.db import get_db
            stats, kpi = get_dashboard_metrics(get_db())
            self.assertEqual(stats['total_patients'], 0)
            self.assertEqual(len(kpi['patient_today']), 0)
            self.assertEqual(stats['released'], 0)
            self.assertEqual(len(kpi['released_today']), 0)

        # Queue templates escape quotes/backslashes via tojson
        lab = self._login_staff('labtech', 'labtech123')
        q_resp = lab.get("/station/lab?q=test'\\")
        self.assertEqual(q_resp.status_code, 200)
        q_html = q_resp.data.decode('utf-8')
        m = re.search(r'searchQuery:\s*(".*?"),', q_html)
        self.assertIsNotNone(m)
        self.assertEqual(json.loads(m.group(1)), "test'\\")

    # ------------------------------------------------------------------
    # 8. Cleanup Coverage: Stream Auth/SSE, Admin CRUD, Reports Filters,
    #    Audit Transaction Safety & LAB Re-Test Loop
    # ------------------------------------------------------------------

    def test_stream_auth_and_initial_sse_event(self):
        # Unauthenticated poll & stream return 401
        anon = self.app.test_client()
        self.assertEqual(anon.get('/stream/queue/LAB/poll').status_code, 401)
        self.assertEqual(anon.get('/stream/queue/LAB').status_code, 401)

        # Wrong station role gets 403
        xray = self._login_staff('xray', 'xray123')
        self.assertEqual(xray.get('/stream/queue/LAB/poll').status_code, 403)
        self.assertEqual(xray.get('/stream/queue/LAB').status_code, 403)

        # Authorized role receives initial SSE queue_update event
        _, _, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)
        lab = self._login_staff('labtech', 'labtech123')
        sse_resp = lab.get('/stream/queue/LAB', buffered=False)
        self.assertEqual(sse_resp.status_code, 200)
        self.assertIn('text/event-stream', sse_resp.mimetype)
        first_chunk = next(sse_resp.response).decode('utf-8')
        sse_resp.close()
        self.assertIn('event: queue_update', first_chunk)
        payload = json.loads(first_chunk.split('data: ', 1)[1].strip())
        self.assertEqual(payload['station_code'], 'LAB')
        self.assertTrue(any(r['encounter_id'] == enc_id and r['is_unlocked'] for r in payload['encounters']))

    def test_admin_crud_reference_ranges_and_reports_print(self):
        admin = self._login_staff('admin', 'admin123')
        admin_page = admin.get('/admin/')
        self.assertEqual(admin_page.status_code, 200)
        csrf = _extract_csrf(admin_page.data)

        # Create user -> reset password -> toggle inactive
        lab_role = self._query_one("SELECT id FROM roles WHERE role_name = 'Lab Tech'")
        create_u = admin.post(
            '/admin/users',
            data={
                'csrf_token': csrf,
                'username': 'newlabstaff',
                'password': 'StrongPassword99!',
                'full_name': 'New Lab Staff',
                'role_id': str(lab_role['id']),
            },
            follow_redirects=False,
        )
        self.assertEqual(create_u.status_code, 302)
        new_u = self._query_one("SELECT id, is_active, must_change_password FROM users WHERE username = 'newlabstaff'")
        self.assertIsNotNone(new_u)
        self.assertEqual(new_u['must_change_password'], 1)

        self._execute("UPDATE users SET must_change_password = 0 WHERE id = ?", (new_u['id'],))
        admin.post(
            f"/admin/users/{new_u['id']}/reset-password",
            data={'csrf_token': csrf, 'new_password': 'AnotherPassword99!'},
        )
        self.assertEqual(
            self._query_one("SELECT must_change_password FROM users WHERE id = ?", (new_u['id'],))['must_change_password'],
            1,
        )
        admin.post(f"/admin/users/{new_u['id']}/toggle", data={'csrf_token': csrf})
        self.assertEqual(
            self._query_one("SELECT is_active FROM users WHERE id = ?", (new_u['id'],))['is_active'],
            0,
        )

        # Agency create + soft-delete when linked to a patient
        admin.post(
            '/admin/agencies',
            data={
                'csrf_token': csrf,
                'agency_name': 'NORTHERN SHIPPING INC.',
                'contact_person': 'Capt. Cruz',
                'email': 'hr@northern.example',
                'phone': '+63 2 8111 2222',
            },
        )
        agency = self._query_one("SELECT id FROM agencies WHERE agency_name = 'NORTHERN SHIPPING INC.'")
        self.assertIsNotNone(agency)
        self._register_patient_via_portal(agency_id=str(agency['id']), passport_number='P8888777N')
        admin.post(f"/admin/agencies/{agency['id']}/delete", data={'csrf_token': csrf})
        self.assertEqual(
            self._query_one("SELECT is_active FROM agencies WHERE id = ?", (agency['id'],))['is_active'],
            0,
        )

        # Reference ranges: Lab Tech can add LAB range, cannot delete VITALS range
        vitals_range_id = self._query_one("SELECT id FROM reference_ranges WHERE station_code = 'VITALS'")
        if not vitals_range_id:
            self._execute(
                "INSERT INTO reference_ranges (station_code, parameter_name, gender, min_value, max_value, unit) VALUES ('VITALS', 'bmi', 'All', 18.5, 29.9, 'kg/m2')"
            )
            vitals_range_id = self._query_one("SELECT id FROM reference_ranges WHERE station_code = 'VITALS'")

        lab = self._login_staff('labtech', 'labtech123')
        rr_page = lab.get('/admin/reference-ranges')
        self.assertEqual(rr_page.status_code, 200)
        rr_csrf = _extract_csrf(rr_page.data)
        lab.post(
            '/admin/reference-ranges',
            data={
                'csrf_token': rr_csrf,
                'station_code': 'VITALS',  # Ignored for Lab Tech; forced to LAB
                'parameter_name': 'Test Assay',
                'gender': 'All',
                'min_value': '1.0',
                'max_value': '5.0',
                'unit': 'U/L',
            },
        )
        added = self._query_one("SELECT id, station_code FROM reference_ranges WHERE parameter_name = 'Test Assay'")
        self.assertIsNotNone(added)
        self.assertEqual(added['station_code'], 'LAB')

        # Cross-station delete blocked; own-station delete succeeds
        lab.post(f"/admin/reference-ranges/{vitals_range_id['id']}/delete", data={'csrf_token': rr_csrf})
        self.assertIsNotNone(self._query_one("SELECT id FROM reference_ranges WHERE id = ?", (vitals_range_id['id'],)))
        lab.post(f"/admin/reference-ranges/{added['id']}/delete", data={'csrf_token': rr_csrf})
        self.assertIsNone(self._query_one("SELECT id FROM reference_ranges WHERE id = ?", (added['id'],)))

        # Reports date filters + executive print endpoint
        gm = self._login_staff('generalmanager', 'generalmanager123')
        for df in ('all', 'today', 'this_week', 'this_month', 'invalid_filter'):
            self.assertEqual(gm.get(f'/reports/?date_filter={df}').status_code, 200)
        exec_print = gm.get('/reports/print/executive?date_filter=today')
        self.assertEqual(exec_print.status_code, 200)
        self.assertIn('Total Paid Revenue', exec_print.data.decode('utf-8'))

    def test_audit_log_does_not_prematurely_commit_rolled_back_transaction_and_lab_retest(self):
        from database.db import get_db
        from services.audit import log_action

        # Audit log called inside an uncommitted transaction must roll back with that transaction
        with self.app.test_request_context('/'):
            db = get_db()
            try:
                with db:
                    db.execute(
                        "INSERT INTO agencies (agency_name) VALUES ('ROLLBACK TEST AGENCY')"
                    )
                    log_action('TEST_TX', 'AuditTest', 'Should roll back with outer tx')
                    raise RuntimeError('Simulated failure')
            except RuntimeError:
                pass

        self.assertIsNone(
            self._query_one("SELECT id FROM agencies WHERE agency_name = 'ROLLBACK TEST AGENCY'")
        )
        self.assertIsNone(
            self._query_one("SELECT id FROM audit_logs WHERE action_type = 'TEST_TX'")
        )

        # LAB re-test loop returns encounter to Awaiting Result Review & station slip routes work
        _, _, enc_id = self._register_patient_via_portal()
        self._intake_and_pay(enc_id)

        lab = self._login_staff('labtech', 'labtech123')
        lab_q = lab.get('/station/lab')
        lab.post(f'/station/lab/receive_specimen/{enc_id}', data={'csrf_token': _extract_csrf(lab_q.data)})
        lab_form = lab.get(f'/station/lab/entry/{enc_id}')
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={'csrf_token': _extract_csrf(lab_form.data), 'Hemoglobin': '105'},
        )
        for uname, pwd, url in (
            ('xray', 'xray123', f'/station/xray/{enc_id}'),
            ('optical', 'optical123', f'/station/optical/{enc_id}'),
            ('vitals', 'vitals123', f'/station/vitals/{enc_id}'),
            ('ecg', 'ecg123', f'/station/ecg/{enc_id}'),
            ('audiometry', 'audiometry123', f'/station/audio/{enc_id}'),
            ('dental', 'dental123', f'/station/dental/{enc_id}'),
        ):
            c = self._login_staff(uname, pwd)
            page = c.get(url)
            c.post(url, data={'csrf_token': _extract_csrf(page.data), 'overall_status': 'Within Range'})

        physician = self._login_staff('physician', 'physician123')
        rev = physician.get(f'/physician/review/{enc_id}')
        physician.post(
            f'/physician/return/{enc_id}',
            data={'csrf_token': _extract_csrf(rev.data), 'station_code': 'LAB', 'doctor_remarks': 'Repeat CBC'},
        )
        self.assertEqual(
            self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))['workflow_status'],
            'In Progress',
        )

        lab_re = lab.get(f'/station/lab/entry/{enc_id}')
        lab.post(
            f'/station/lab/entry/{enc_id}',
            data={'csrf_token': _extract_csrf(lab_re.data), 'Hemoglobin': '152'},
        )
        self.assertEqual(
            self._query_one("SELECT workflow_status FROM peme_encounters WHERE id = ?", (enc_id,))['workflow_status'],
            'Awaiting Result Review',
        )

        # Deduplicated /station/print/* slip routes work for authorized roles
        receptionist = self._login_staff('receptionist', 'receptionist123')
        for url in (
            f'/station/print/clearance/{enc_id}',
            f'/station/print/lab_request/{enc_id}',
            f'/station/print/psych_entry/{enc_id}',
        ):
            self.assertEqual(receptionist.get(url).status_code, 200)


if __name__ == '__main__':
    unittest.main()
