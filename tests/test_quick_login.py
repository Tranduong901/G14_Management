from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Branch, DataScope, Role, User
from auditlog.models import AuditLog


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
    def test_01_02_09_10_staging_enabled_shows_menu_logs_in_audits_and_enforces_rbac(self):
        # 1. Menu displays with all 7 role cards and zero passwords in HTML
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Truy cập hệ thống')
        self.assertContains(resp, 'Quản lý chi nhánh')
        self.assertNotContains(resp, 'Chế độ đăng nhập nhanh hiện đang tắt')
        self.assertNotContains(resp, 'Password@1')

        # 2 & 9. POST logs in each role and creates AuditLog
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
            r = self.client.post(reverse('accounts:quick_login'), {'profile': key})
            self.assertEqual(r.status_code, 302)
            self.assertEqual(r.url, expected_redirect)
            self.assertEqual(
                int(self.client.session['_auth_user_id']),
                User.objects.get(username=username).pk,
            )
            self.assertTrue(
                AuditLog.objects.filter(
                    action='LOGIN', user__username=username, changes_json__mode='quick_login'
                ).exists()
            )

        # 10. Post-login RBAC: quick-logged-in users cannot exceed their role permissions
        self.client.post(reverse('accounts:quick_login'), {'profile': 'admin'})
        self.assertEqual(self.client.get('/accounts/users/').status_code, 200)
        self.assertEqual(self.client.get('/hr/payroll/').status_code, 302)  # can_view_payroll=False

        self.client.post(reverse('accounts:quick_login'), {'profile': 'sales'})
        self.assertEqual(self.client.get('/sales/').status_code, 200)
        self.assertEqual(self.client.get('/finance/ledger/').status_code, 302)
        self.assertEqual(self.client.get('/hr/payroll/').status_code, 302)

        self.client.post(reverse('accounts:quick_login'), {'profile': 'warehouse'})
        self.assertEqual(self.client.get('/inventory/').status_code, 200)
        self.assertEqual(self.client.get('/sales/').status_code, 302)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=False)
    def test_03_staging_disabled_hides_buttons_and_forbids_post(self):
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Chế độ đăng nhập nhanh hiện đang tắt')
        self.assertNotContains(resp, 'Đăng nhập nhanh')

        r = self.client.post(reverse('accounts:quick_login'), {'profile': 'ql'})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=True, APP_ENV='production', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_04_production_always_hidden_and_forbidden(self):
        resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Truy cập hệ thống')
        self.assertNotContains(resp, 'quick-login')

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
    def test_06_wrong_role_or_data_scope_rejected(self):
        # Tamper role mismatch
        sales_u = User.objects.get(username='bh_hn')
        sales_u.role = Role.ADMIN
        sales_u.save(update_fields=['role'])

        r = self.client.post(reverse('accounts:quick_login'), {'profile': 'sales'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.url, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)

        # Tamper data_scope mismatch
        bm_u = User.objects.get(username='ql_hcm')
        bm_u.data_scope = DataScope.ALL
        bm_u.save(update_fields=['data_scope'])

        r2 = self.client.post(reverse('accounts:quick_login'), {'profile': 'branch_manager'})
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(r2.url, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_07_get_request_rejected_405(self):
        r = self.client.get(reverse('accounts:quick_login'))
        self.assertEqual(r.status_code, 405)

    @override_settings(IS_PRODUCTION=False, APP_ENV='staging', DEMO_QUICK_LOGIN_ENABLED=True)
    def test_08_missing_or_invalid_csrf_rejected_403(self):
        csrf_client = Client(enforce_csrf_checks=True)
        r = csrf_client.post(reverse('accounts:quick_login'), {'profile': 'ql'})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn('_auth_user_id', csrf_client.session)
