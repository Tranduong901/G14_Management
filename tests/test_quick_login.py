from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Branch, DataScope, Role, User
from auditlog.models import AuditLog
from hr.models import Employee


class QuickLoginSecurityTests(TestCase):
    def setUp(self):
        self.branch_hn = Branch.objects.create(code='CN-HN', name='Chi nhánh Hà Nội')
        self.branch_hcm = Branch.objects.create(code='CN-HCM', name='Chi nhánh TP.HCM')

        User.objects.create_user(
            username='quantri_ht', password='Password@1', role=Role.ADMIN,
            data_scope=DataScope.ALL, can_view_payroll=False, is_staff=True
        )
        User.objects.create_user(
            username='giamdoc', password='Password@1', role=Role.QL,
            branch=self.branch_hn, data_scope=DataScope.ALL, can_view_payroll=True
        )
        User.objects.create_user(
            username='ql_hcm', password='Password@1', role=Role.QL,
            branch=self.branch_hcm, data_scope=DataScope.BRANCH, can_view_payroll=True
        )
        User.objects.create_user(
            username='bh_hn', password='Password@1', role=Role.BH,
            branch=self.branch_hn, data_scope=DataScope.PERSONAL
        )
        User.objects.create_user(
            username='kho_hn', password='Password@1', role=Role.KHO,
            branch=self.branch_hn, data_scope=DataScope.BRANCH
        )
        User.objects.create_user(
            username='ketoan_th', password='Password@1', role=Role.KT,
            branch=self.branch_hn, data_scope=DataScope.ALL, can_view_payroll=True
        )
        User.objects.create_user(
            username='nhansu', password='Password@1', role=Role.HR,
            branch=self.branch_hn, data_scope=DataScope.ALL, can_view_payroll=True
        )

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_01_enterprise_login_ui_and_standard_login(self):
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'G14 MANAGEMENT')
        self.assertContains(resp, 'Đăng nhập hệ thống')
        self.assertContains(resp, 'Trải nghiệm hệ thống')
        self.assertContains(resp, 'id="quickLoginPanel"')
        self.assertContains(resp, 'class="quick-role-grid"')
        self.assertContains(resp, 'id="quickPanelToggle"')
        self.assertEqual(len(resp.context['quick_login_options']), 7)
        for role_title in [
            'Quản trị hệ thống',
            'Quản lý doanh nghiệp',
            'Quản lý chi nhánh',
            'Nhân viên bán hàng',
            'Nhân viên kho',
            'Kế toán',
            'Nhân sự',
        ]:
            self.assertContains(resp, role_title)
        self.assertContains(resp, 'class="quick-role-btn"', count=7)
        self.assertNotContains(resp, 'quickProfileSelect')
        self.assertNotContains(resp, 'Truy cập thử nghiệm')
        self.assertNotContains(resp, 'Truy cập nhanh')
        self.assertNotContains(resp, 'Xác nhận đăng nhập')
        # No usernames, passwords, or demo/staging badges leaked in HTML
        for secret in ['quantri_ht', 'giamdoc', 'ql_hcm', 'bh_hn', 'kho_hn', 'ketoan_th', 'nhansu', 'Password@1', 'Môi trường Staging']:
            self.assertNotContains(resp, secret)

        # Standard password login works
        r_std = self.client.post(reverse('accounts:login'), {'username': 'bh_hn', 'password': 'Password@1'})
        self.assertEqual(r_std.status_code, 302)
        self.assertEqual(r_std.url, '/reports/')

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_02_09_10_staging_quick_login_audits_and_enforces_rbac(self):
        profiles = [
            ('admin', 'quantri_ht', '/reports/'),
            ('ql', 'giamdoc', '/reports/'),
            ('branch_manager', 'ql_hcm', '/reports/'),
            ('sales', 'bh_hn', '/sales/'),
            ('warehouse', 'kho_hn', '/inventory/'),
            ('accountant', 'ketoan_th', '/finance/ledger/'),
            ('hr', 'nhansu', '/hr/'),
        ]
        for key, username, expected_redirect in profiles:
            self.client.logout()
            r = self.client.post(
                reverse('accounts:quick_login'),
                {'profile': key},
                HTTP_ACCEPT='application/json',
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json(), {'redirect_url': expected_redirect})
            self.assertEqual(
                int(self.client.session['_auth_user_id']),
                User.objects.get(username=username).pk,
            )
            self.assertTrue(
                AuditLog.objects.filter(
                    action='LOGIN', user__username=username, changes_json__mode='quick_login'
                ).exists()
            )

        # Post-login RBAC
        self.client.post(reverse('accounts:quick_login'), {'profile': 'admin'})
        self.assertEqual(self.client.get('/accounts/users/').status_code, 200)
        self.assertEqual(self.client.get('/hr/payroll/').status_code, 302)

        self.client.post(reverse('accounts:quick_login'), {'profile': 'sales'})
        self.assertEqual(self.client.get('/sales/').status_code, 200)
        self.assertEqual(self.client.get('/finance/ledger/').status_code, 302)

        self.client.post(reverse('accounts:quick_login'), {'profile': 'warehouse'})
        self.assertEqual(self.client.get('/inventory/').status_code, 200)
        self.assertEqual(self.client.get('/sales/').status_code, 302)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=False)
    def test_03_staging_disabled_hides_trial_link_and_forbids_post(self):
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Trải nghiệm hệ thống')
        self.assertNotContains(resp, 'quickLoginPanel')

        r = self.client.post(reverse('accounts:quick_login'), {'profile': 'ql'})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=False, APP_ENV='dev', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_quick_login_is_unavailable_outside_staging(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertNotContains(response, 'Trải nghiệm hệ thống')
        denied = self.client.post(reverse('accounts:quick_login'), {'profile': 'admin'})
        self.assertEqual(denied.status_code, 403)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=True, APP_ENV='production', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_04_production_always_hidden_and_forbidden(self):
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Trải nghiệm hệ thống')
        self.assertNotContains(resp, 'quick-login')
        self.assertNotContains(resp, 'quickLoginPanel')

        r = self.client.post(reverse('accounts:quick_login'), {'profile': 'admin'})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_05_inactive_account_rejected(self):
        u = User.objects.get(username='quantri_ht')
        u.is_active = False
        u.save(update_fields=['is_active'])

        r = self.client.post(reverse('accounts:quick_login'), {'profile': 'admin'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.url, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_json_quick_login_error_does_not_authenticate(self):
        response = self.client.post(
            reverse('accounts:quick_login'),
            {'profile': 'not-a-role'},
            HTTP_ACCEPT='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.json())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_display_name_prefers_linked_employee_and_falls_back_safely(self):
        user = User.objects.get(username='bh_hn')
        Employee.objects.create(
            code='NV-DISPLAY-TEST',
            full_name='Nguyễn Văn Bán Hàng',
            department='KD',
            position='Nhân viên bán hàng',
            phone='0900000001',
            user=user,
        )
        self.assertEqual(user.display_name, 'Nguyễn Văn Bán Hàng')

        user_without_employee = User.objects.create_user(
            username='no_employee',
            password='Password@1',
            first_name='An',
            last_name='Nguyễn',
            role=Role.BH,
        )
        self.assertEqual(user_without_employee.display_name, 'An Nguyễn')

        user_without_name = User.objects.create_user(
            username='unknown_user',
            password='Password@1',
            role=Role.BH,
        )
        self.assertEqual(user_without_name.display_name, 'Chưa xác định')

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_06_wrong_role_scope_or_branch_rejected(self):
        sales_u = User.objects.get(username='bh_hn')
        sales_u.role = Role.ADMIN
        sales_u.save(update_fields=['role'])
        r = self.client.post(reverse('accounts:quick_login'), {'profile': 'sales'})
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)

        bm_u = User.objects.get(username='ql_hcm')
        bm_u.data_scope = DataScope.ALL
        bm_u.save(update_fields=['data_scope'])
        r2 = self.client.post(reverse('accounts:quick_login'), {'profile': 'branch_manager'})
        self.assertEqual(r2.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)

        wh_u = User.objects.get(username='kho_hn')
        wh_u.branch = self.branch_hcm
        wh_u.save(update_fields=['branch'])
        r3 = self.client.post(reverse('accounts:quick_login'), {'profile': 'warehouse'})
        self.assertEqual(r3.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_07_get_request_rejected_405(self):
        r = self.client.get(reverse('accounts:quick_login'))
        self.assertEqual(r.status_code, 405)

    @override_settings(
        IS_PRODUCTION=False,
        APP_ENV='staging',
        DEMO_QUICK_LOGIN_ENABLED=True,
        ALLOWED_HOSTS=['g14-staging.onrender.com', 'testserver'],
        CSRF_TRUSTED_ORIGINS=['https://g14-staging.onrender.com'],
    )
    def test_08_csrf_enforcement_and_render_https_origin(self):
        csrf_client = Client(enforce_csrf_checks=True)
        # Missing CSRF token -> 403
        r_bad = csrf_client.post(reverse('accounts:quick_login'), {'profile': 'ql'})
        self.assertEqual(r_bad.status_code, 403)
        self.assertNotIn('_auth_user_id', csrf_client.session)

        # Valid CSRF cookie + form token over Render HTTPS proxy headers -> JSON success
        r_get = csrf_client.get(
            reverse('accounts:login'),
            HTTP_HOST='g14-staging.onrender.com',
            HTTP_X_FORWARDED_PROTO='https',
        )
        self.assertEqual(r_get.status_code, 200)
        csrf_token = csrf_client.cookies['csrftoken'].value
        r_ok = csrf_client.post(
            reverse('accounts:quick_login'),
            {'profile': 'ql', 'csrfmiddlewaretoken': csrf_token},
            HTTP_HOST='g14-staging.onrender.com',
            HTTP_ORIGIN='https://g14-staging.onrender.com',
            HTTP_REFERER='https://g14-staging.onrender.com/accounts/login/',
            HTTP_X_FORWARDED_PROTO='https',
            HTTP_ACCEPT='application/json',
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json(), {'redirect_url': '/reports/'})
