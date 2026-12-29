from datetime import date, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Branch, DataScope, Role, User
from crm.models import Lead, Opportunity, OpportunityStage
from crm.services import generate_lead_code, generate_opportunity_code
from catalog.models import Customer, Product, Supplier
from hr.models import (
    AttendanceRecord,
    AttendanceStatus,
    Employee,
    LeaveEntitlement,
    LeaveType,
    PayrollPeriodStatus,
    WorkShift,
)
from hr.payroll_services import generate_payroll_period, lock_payroll_period
from hr.services import (
    calculate_monthly_attendance_summary,
    resign_employee,
)
from inventory.models import (
    AdjustmentStatus,
    Warehouse,
    InventoryTransaction,
    TransactionType,
)
from inventory.services import (
    approve_stock_adjustment,
    create_stock_adjustment,
    transfer_stock,
)
from devices.models import (
    ItemStatus,
    ProductItem,
    WarrantyAction,
    WarrantyStatus,
)
from devices.services import create_warranty_claim, resolve_warranty_claim
from purchasing.models import PurchaseDetail, PurchaseReceipt
from purchasing.services import complete_purchase_receipt, generate_receipt_code
from sales.models import OrderStatus, SalesOrder, SalesOrderDetail
from sales.services import complete_sales_order, generate_order_code


class Phase5RegressionTestCase(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(code='CN-REG', name='Chi nhánh Regression')
        self.admin = User.objects.create_superuser(
            username='reg_admin',
            password='password123',
            role=Role.ADMIN,
            data_scope='ALL',
            can_view_payroll=True,
        )
        self.employee_user = User.objects.create_user(
            username='reg_employee',
            password='password123',
            role=Role.BH,
            branch=self.branch,
            data_scope=DataScope.BRANCH,
        )
        self.hr_user = User.objects.create_user(
            username='reg_hr',
            password='password123',
            role=Role.HR,
            branch=self.branch,
            data_scope=DataScope.BRANCH,
        )
        self.accountant = User.objects.create_user(
            username='reg_accountant',
            password='password123',
            role=Role.KT,
            branch=self.branch,
            data_scope=DataScope.BRANCH,
        )
        self.manager = User.objects.create_user(
            username='reg_manager',
            password='password123',
            role=Role.QL,
            branch=self.branch,
            data_scope=DataScope.BRANCH,
        )
        self.employee = Employee.objects.create(
            code='NV-REG',
            full_name='Nhân viên Regression',
            position='Tư vấn',
            phone='0900000000',
            user=self.employee_user,
            branch=self.branch,
        )
        self.shift = WorkShift.objects.create(
            code='CA-REG',
            name='Ca Regression',
            start_time=time(8, 0),
            end_time=time(17, 0),
        )

    def _create_warranty_fixture(self, suffix, warranty_start=None, warranty_end=None):
        today = timezone.localdate()
        warehouse = Warehouse.objects.create(
            code=f'KHO-WAR-{suffix}',
            name=f'Kho bảo hành {suffix}',
            branch=self.branch,
        )
        customer = Customer.objects.create(
            code=f'KH-WAR-{suffix}',
            name=f'Khách bảo hành {suffix}',
        )
        product = Product.objects.create(
            code=f'SP-WAR-{suffix}',
            name=f'Sản phẩm bảo hành {suffix}',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=True,
        )
        order = SalesOrder.objects.create(
            code=generate_order_code(),
            customer=customer,
            staff=self.employee_user,
            branch=self.branch,
            warehouse=warehouse,
            status=OrderStatus.COMPLETED,
            created_by=self.employee_user,
        )
        item = ProductItem.objects.create(
            serial_number=f'WAR-OLD-{suffix}',
            product=product,
            status=ItemStatus.SOLD,
            sales_order=order,
            warehouse=warehouse,
            warranty_start_date=warranty_start or today - timedelta(days=1),
            warranty_end_date=warranty_end or today + timedelta(days=30),
            created_by=self.employee_user,
        )
        return customer, warehouse, product, order, item

    def test_warranty_claim_rejects_expired_or_not_started_coverage(self):
        today = timezone.localdate()
        expired_customer, _, _, _, expired_item = self._create_warranty_fixture(
            'EXPIRED',
            warranty_end=today - timedelta(days=1),
        )
        future_customer, _, _, _, future_item = self._create_warranty_fixture(
            'FUTURE',
            warranty_start=today + timedelta(days=1),
            warranty_end=today + timedelta(days=30),
        )

        for item, customer in [
            (expired_item, expired_customer),
            (future_item, future_customer),
        ]:
            with self.subTest(serial=item.serial_number):
                with self.assertRaises(ValidationError):
                    create_warranty_claim(
                        item,
                        customer,
                        'Không lên nguồn',
                        user=self.employee_user,
                    )
                item.refresh_from_db()
                self.assertEqual(item.status, ItemStatus.SOLD)

    def test_warranty_claim_requires_original_order_customer(self):
        _, _, _, _, item = self._create_warranty_fixture('CUSTOMER')
        other_customer = Customer.objects.create(
            code='KH-WAR-OTHER',
            name='Khách khác',
        )

        with self.assertRaises(ValidationError):
            create_warranty_claim(
                item,
                other_customer,
                'Không lên nguồn',
                user=self.employee_user,
            )

        item.refresh_from_db()
        self.assertEqual(item.status, ItemStatus.SOLD)
        self.assertFalse(item.warranty_claims.exists())

    def test_warranty_replacement_requires_same_product_and_warehouse(self):
        customer, warehouse, product, _, item = self._create_warranty_fixture('MISMATCH')
        claim = create_warranty_claim(
            item,
            customer,
            'Không lên nguồn',
            action_type=WarrantyAction.REPLACE,
            user=self.employee_user,
        )
        other_product = Product.objects.create(
            code='SP-WAR-OTHER',
            name='Sản phẩm khác',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=True,
        )
        other_warehouse = Warehouse.objects.create(
            code='KHO-WAR-OTHER',
            name='Kho khác',
            branch=self.branch,
        )
        wrong_product = ProductItem.objects.create(
            serial_number='WAR-WRONG-PRODUCT',
            product=other_product,
            warehouse=warehouse,
            created_by=self.employee_user,
        )
        wrong_warehouse = ProductItem.objects.create(
            serial_number='WAR-WRONG-WAREHOUSE',
            product=product,
            warehouse=other_warehouse,
            created_by=self.employee_user,
        )

        for replacement in [wrong_product, wrong_warehouse]:
            with self.subTest(serial=replacement.serial_number):
                with self.assertRaises(ValidationError):
                    resolve_warranty_claim(
                        claim,
                        WarrantyStatus.COMPLETED,
                        replacement_item=replacement,
                        user=self.employee_user,
                    )
                replacement.refresh_from_db()
                self.assertEqual(replacement.status, ItemStatus.IN_STOCK)

        claim.refresh_from_db()
        self.assertEqual(claim.status, WarrantyStatus.PENDING)

    def test_warranty_replacement_completes_in_original_product_and_warehouse(self):
        customer, warehouse, product, order, item = self._create_warranty_fixture('VALID')
        claim = create_warranty_claim(
            item,
            customer,
            'Không lên nguồn',
            action_type=WarrantyAction.REPLACE,
            user=self.employee_user,
        )
        replacement = ProductItem.objects.create(
            serial_number='WAR-NEW-VALID',
            product=product,
            warehouse=warehouse,
            created_by=self.employee_user,
        )

        resolve_warranty_claim(
            claim,
            WarrantyStatus.COMPLETED,
            replacement_item=replacement,
            user=self.employee_user,
        )

        claim.refresh_from_db()
        item.refresh_from_db()
        replacement.refresh_from_db()
        transaction = InventoryTransaction.objects.get(reference_code=claim.code)
        self.assertEqual(claim.status, WarrantyStatus.COMPLETED)
        self.assertEqual(item.status, ItemStatus.DEFECTIVE)
        self.assertEqual(replacement.status, ItemStatus.SOLD)
        self.assertEqual(replacement.sales_order_id, order.pk)
        self.assertEqual(replacement.warranty_start_date, timezone.localdate())
        self.assertEqual(transaction.warehouse_id, warehouse.pk)
        self.assertEqual(transaction.transaction_type, TransactionType.WARRANTY_OUT)

    def test_payroll_lock_freezes_period_and_rejects_recalculation(self):
        period = generate_payroll_period(2026, 11, user=self.admin)
        period.status = PayrollPeriodStatus.APPROVED
        period.save(update_fields=['status'])

        lock_payroll_period(period, user=self.admin)
        period.refresh_from_db()

        self.assertEqual(period.status, PayrollPeriodStatus.LOCKED)
        self.assertIsNotNone(period.locked_at)
        with self.assertRaises(ValidationError):
            generate_payroll_period(2026, 11, user=self.admin)

    def test_resignation_preserves_employee_history_and_deactivates_account(self):
        resign_employee(
            self.employee,
            reason='Kết thúc hợp đồng',
            decision_number='QD-REG-01',
            user=self.admin,
        )
        self.employee.refresh_from_db()
        self.employee_user.refresh_from_db()

        self.assertEqual(self.employee.status, 'RESIGNED')
        self.assertFalse(self.employee_user.is_active)
        self.assertTrue(
            self.employee.history_records.filter(
                event_type='RESIGNATION',
                decision_number='QD-REG-01',
            ).exists()
        )

    def test_summary_includes_ot_and_approved_unpaid_leave_without_double_counting(self):
        LeaveEntitlement.objects.create(
            employee=self.employee,
            year=2026,
            total_days=Decimal('12.00'),
            remaining_days=Decimal('12.00'),
        )
        AttendanceRecord.objects.create(
            employee=self.employee,
            date=date(2026, 11, 3),
            shift=self.shift,
            work_units=Decimal('1.00'),
            ot_hours=Decimal('2.00'),
            status=AttendanceStatus.PRESENT,
        )
        AttendanceRecord.objects.create(
            employee=self.employee,
            date=date(2026, 11, 4),
            shift=self.shift,
            work_units=Decimal('1.00'),
            ot_hours=Decimal('1.00'),
            status=AttendanceStatus.LEAVE_UNPAID,
        )
        from hr.models import LeaveRequest, LeaveStatus

        LeaveRequest.objects.create(
            code='NP-REG-01',
            employee=self.employee,
            leave_type=LeaveType.UNPAID,
            start_date=date(2026, 11, 4),
            end_date=date(2026, 11, 5),
            days_count=Decimal('2.0'),
            reason='Việc riêng',
            status=LeaveStatus.APPROVED,
        )

        summary = calculate_monthly_attendance_summary(self.employee, 2026, 11)

        self.assertEqual(summary.actual_work_days, Decimal('1.00'))
        self.assertEqual(summary.unpaid_leave_days, Decimal('2.00'))
        self.assertEqual(summary.ot_hours, Decimal('3.00'))

    def test_warehouse_is_bound_to_branch(self):
        warehouse = Warehouse.objects.create(
            code='KHO-REG',
            name='Kho Regression',
            branch=self.branch,
        )
        self.assertEqual(warehouse.branch, self.branch)
        self.assertEqual(self.branch.warehouses.get(pk=warehouse.pk), warehouse)

    def test_branch_user_cannot_view_other_branch_inventory_transactions(self):
        other_branch = Branch.objects.create(code='CN-OTHER', name='Chi nhánh khác')
        own_warehouse = Warehouse.objects.create(
            code='KHO-OWN',
            name='Kho cùng chi nhánh',
            branch=self.branch,
        )
        other_warehouse = Warehouse.objects.create(
            code='KHO-OTHER',
            name='Kho khác chi nhánh',
            branch=other_branch,
        )
        from catalog.models import Product

        product = Product.objects.create(
            code='SP-REG',
            name='Sản phẩm Regression',
            price=Decimal('100'),
            cost_price=Decimal('50'),
        )
        InventoryTransaction.objects.create(
            warehouse=own_warehouse,
            transaction_type=TransactionType.IN,
            product=product,
            quantity=1,
            reference_code='REG-OWN',
            created_by=self.employee_user,
        )
        InventoryTransaction.objects.create(
            warehouse=other_warehouse,
            transaction_type=TransactionType.IN,
            product=product,
            quantity=1,
            reference_code='REG-OTHER',
            created_by=self.admin,
        )
        from accounts.scoping import get_scoped_queryset

        visible = get_scoped_queryset(
            InventoryTransaction.objects.all(),
            self.employee_user,
            branch_field='warehouse__branch',
            user_field='created_by',
        )
        self.assertEqual(list(visible.values_list('reference_code', flat=True)), ['REG-OWN'])

    def test_stock_isolated_by_warehouse_and_transfer_preserves_total(self):
        source = Warehouse.objects.create(
            code='KHO-SOURCE',
            name='Kho nguồn',
            branch=self.branch,
        )
        target = Warehouse.objects.create(
            code='KHO-TARGET',
            name='Kho đích',
            branch=self.branch,
        )
        from catalog.models import Product

        bulk_product = Product.objects.create(
            code='SP-BULK-REG',
            name='Sản phẩm rời',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=False,
        )
        InventoryTransaction.objects.create(
            warehouse=source,
            transaction_type=TransactionType.IN,
            product=bulk_product,
            quantity=10,
            reference_code='REG-IN',
            created_by=self.employee_user,
        )
        self.assertEqual(bulk_product.get_current_stock(), 10)
        self.assertEqual(bulk_product.get_current_stock(warehouse=source), 10)
        self.assertEqual(bulk_product.get_current_stock(warehouse=target), 0)

        reference = transfer_stock(
            bulk_product,
            4,
            source,
            target,
            user=self.admin,
        )
        self.assertTrue(reference.startswith('CK-'))
        self.assertEqual(bulk_product.get_current_stock(), 10)
        self.assertEqual(bulk_product.get_current_stock(warehouse=source), 6)
        self.assertEqual(bulk_product.get_current_stock(warehouse=target), 4)

        serial_product = Product.objects.create(
            code='SP-SERIAL-REG',
            name='Sản phẩm serial',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=True,
        )
        serial = ProductItem.objects.create(
            serial_number='REG-SERIAL-01',
            product=serial_product,
            status=ItemStatus.IN_STOCK,
            warehouse=source,
            created_by=self.admin,
        )
        transfer_stock(
            serial_product,
            1,
            source,
            target,
            user=self.admin,
            serial_numbers=[serial.serial_number],
        )
        self.assertEqual(serial_product.get_current_stock(warehouse=source), 0)
        self.assertEqual(serial_product.get_current_stock(warehouse=target), 1)
        self.assertEqual(serial_product.get_current_stock(), 1)

    def test_pending_adjustment_rejects_approval_after_stock_changes(self):
        warehouse = Warehouse.objects.create(
            code='KHO-ADJ-STALE',
            name='Kho kiểm kê bị thay đổi',
            branch=self.branch,
        )
        product = Product.objects.create(
            code='SP-ADJ-STALE',
            name='Sản phẩm kiểm kê bị thay đổi',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=False,
        )
        adjustment = create_stock_adjustment(
            product=product,
            actual_quantity=200000,
            reason='Kiểm kê chênh lệch lớn',
            user=self.employee_user,
            warehouse=warehouse,
        )
        self.assertEqual(adjustment.status, AdjustmentStatus.PENDING_APPROVAL)

        InventoryTransaction.objects.create(
            warehouse=warehouse,
            transaction_type=TransactionType.IN,
            product=product,
            quantity=1,
            reference_code='ADJ-STALE-IN',
            created_by=self.admin,
        )

        with self.assertRaises(ValidationError):
            approve_stock_adjustment(adjustment, user=self.manager)

        adjustment.refresh_from_db()
        self.assertEqual(adjustment.status, AdjustmentStatus.PENDING_APPROVAL)
        self.assertEqual(product.get_current_stock(warehouse=warehouse), 1)
        self.assertFalse(
            InventoryTransaction.objects.filter(reference_code=adjustment.code).exists()
        )

    def test_stock_adjustment_applies_actual_quantity(self):
        warehouse = Warehouse.objects.create(
            code='KHO-ADJ-OK',
            name='Kho kiểm kê hợp lệ',
            branch=self.branch,
        )
        product = Product.objects.create(
            code='SP-ADJ-OK',
            name='Sản phẩm kiểm kê hợp lệ',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=False,
        )

        adjustment = create_stock_adjustment(
            product=product,
            actual_quantity=3,
            reason='Điều chỉnh sau kiểm kê',
            user=self.admin,
            warehouse=warehouse,
        )

        self.assertEqual(adjustment.status, AdjustmentStatus.APPROVED)
        self.assertEqual(product.get_current_stock(warehouse=warehouse), 3)

    def test_branch_user_inventory_summary_defaults_to_own_branch(self):
        other_branch = Branch.objects.create(code='CN-SUM-OTHER', name='Chi nhánh khác')
        own_warehouse = Warehouse.objects.create(
            code='KHO-SUM-OWN',
            name='Kho báo cáo cùng chi nhánh',
            branch=self.branch,
        )
        other_warehouse = Warehouse.objects.create(
            code='KHO-SUM-OTHER',
            name='Kho báo cáo khác chi nhánh',
            branch=other_branch,
        )
        from catalog.models import Product

        product = Product.objects.create(
            code='SP-SUM-REG',
            name='Sản phẩm báo cáo',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=False,
        )
        for warehouse, reference in [
            (own_warehouse, 'SUM-OWN'),
            (other_warehouse, 'SUM-OTHER'),
        ]:
            InventoryTransaction.objects.create(
                warehouse=warehouse,
                transaction_type=TransactionType.IN,
                product=product,
                quantity=3,
                reference_code=reference,
                created_by=self.admin,
            )

        self.client.force_login(self.manager)
        response = self.client.get('/inventory/')
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.context['page_obj'] if item.pk == product.pk)
        self.assertEqual(row.stock_qty, 3)

    def test_purchase_and_sale_update_the_selected_warehouse(self):
        warehouse = Warehouse.objects.create(
            code='KHO-FLOW',
            name='Kho luồng nhập xuất',
            branch=self.branch,
        )
        supplier = Supplier.objects.create(
            code='NCC-FLOW',
            name='Nhà cung cấp luồng kho',
            phone='0933333333',
        )
        customer = Customer.objects.create(
            code='KH-FLOW',
            name='Khách hàng luồng kho',
            phone='0944444444',
        )
        product = Product.objects.create(
            code='SP-FLOW',
            name='Sản phẩm luồng kho',
            price=Decimal('100'),
            cost_price=Decimal('50'),
            has_serial=False,
        )
        receipt = PurchaseReceipt.objects.create(
            code=generate_receipt_code(),
            supplier=supplier,
            warehouse=warehouse,
            emergency_reason='Kiểm thử staging',
            created_by=self.admin,
        )
        PurchaseDetail.objects.create(
            receipt=receipt,
            product=product,
            quantity=5,
            unit_price=Decimal('50'),
        )
        complete_purchase_receipt(receipt, user=self.admin)
        self.assertEqual(product.get_current_stock(warehouse=warehouse), 5)

        order = SalesOrder.objects.create(
            code=generate_order_code(),
            customer=customer,
            staff=self.admin,
            branch=self.branch,
            warehouse=warehouse,
            created_by=self.admin,
        )
        SalesOrderDetail.objects.create(
            order=order,
            product=product,
            quantity=2,
            unit_price=Decimal('100'),
        )
        complete_sales_order(order, user=self.admin)
        self.assertEqual(product.get_current_stock(warehouse=warehouse), 3)
        self.assertEqual(product.get_current_stock(), 3)

    def test_crm_delete_requires_role_post_and_preserves_converted_records(self):
        lead = Lead.objects.create(
            code=generate_lead_code(),
            name='Lead xóa',
            phone='0911111111',
            assigned_to=self.admin,
            branch=self.branch,
        )
        client = self.client
        client.force_login(self.employee_user)
        response = client.post(reverse('crm:lead_delete', args=[lead.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Lead.objects.filter(pk=lead.pk).exists())

        client.force_login(self.admin)
        response = client.get(reverse('crm:lead_delete', args=[lead.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Lead.objects.filter(pk=lead.pk).exists())

        response = client.post(reverse('crm:lead_delete', args=[lead.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Lead.objects.filter(pk=lead.pk).exists())

        converted_lead = Lead.objects.create(
            code=generate_lead_code(),
            name='Lead đã dùng',
            phone='0922222222',
            assigned_to=self.admin,
            branch=self.branch,
            status='CONVERTED',
        )
        response = client.post(reverse('crm:lead_delete', args=[converted_lead.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Lead.objects.filter(pk=converted_lead.pk).exists())

        opportunity = Opportunity.objects.create(
            code=generate_opportunity_code(),
            name='Cơ hội xóa',
            assigned_to=self.admin,
            branch=self.branch,
            stage=OpportunityStage.PROSPECTING,
        )
        response = client.post(reverse('crm:opportunity_delete', args=[opportunity.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Opportunity.objects.filter(pk=opportunity.pk).exists())

    def test_ui_role_matrix_and_invalid_form_validation(self):
        admin_client = self.client
        admin_client.force_login(self.admin)
        admin_urls = [
            '/hr/create/',
            '/hr/attendance/create/',
            '/hr/leave/create/',
            '/hr/payroll/create/',
            '/crm/leads/create/',
            '/crm/opportunities/create/',
        ]
        for url in admin_urls:
            self.assertEqual(admin_client.get(url).status_code, 200, url)

        invalid_employee = admin_client.post(
            '/hr/create/',
            {
                'code': '',
                'full_name': '',
                'department': 'INVALID',
                'position': '',
                'phone': '',
            },
        )
        self.assertEqual(invalid_employee.status_code, 200)
        self.assertTrue(invalid_employee.context['form'].errors)

        self.client.force_login(self.employee_user)
        self.assertNotEqual(self.client.get('/hr/create/').status_code, 200)
        self.assertNotEqual(self.client.get('/hr/payroll/').status_code, 200)
        self.assertEqual(self.client.get('/hr/leave/create/').status_code, 200)
        self.assertEqual(self.client.get('/crm/leads/create/').status_code, 200)
        self.assertNotEqual(self.client.get('/finance/ledger/').status_code, 200)

        for user in [self.hr_user, self.accountant, self.manager]:
            self.client.force_login(user)
            self.assertEqual(self.client.get('/hr/payroll/').status_code, 200)
