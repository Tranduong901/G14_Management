import os
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from accounts.models import Branch, DataScope, Role, User
from approvals.models import (
    ApprovalRequest,
    ApprovalStatus,
    WorkflowType,
)
from approvals.services import (
    approve_request,
    ensure_default_workflow_configs,
    reject_request,
    submit_for_approval,
)
from auditlog.models import AuditLog
from auditlog.services import log_activity
from catalog.models import Customer, Product, ProductCategory, ProductStatus, Supplier
from crm.models import (
    ActivityStatus,
    ActivityType,
    CrmActivity,
    Lead,
    LeadSource,
    LeadStatus,
    Opportunity,
    OpportunityStage,
)
from crm.services import convert_opportunity_to_customer_and_order
from devices.models import (
    ItemStatus,
    ProductItem,
    WarrantyAction,
    WarrantyReturn,
    WarrantyStatus,
)
from devices.services import create_warranty_claim, resolve_warranty_claim
from dss.models import ForecastResult
from dss.services import update_forecast_accuracy
from finance.models import (
    CashLedger,
    LedgerType,
    Payable,
    PayableStatus,
    PaymentMethod as FinancePaymentMethod,
    ReferenceType,
)
from finance.services import (
    create_other_ledger_entry,
    pay_payable,
    reverse_ledger_entry,
)
from hr.models import (
    AttendanceRecord,
    AttendanceStatus,
    ContractType,
    Employee,
    EmployeeHistory,
    HistoryEventType,
    LaborContract,
    LeaveEntitlement,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    PayrollPeriod,
    PayrollPeriodStatus,
    WorkSchedule,
    WorkShift,
)
from hr.payroll_services import (
    disburse_payroll,
    generate_payroll_period,
    lock_payroll_period,
    submit_payroll_for_approval,
)
from hr.services import (
    calculate_monthly_attendance_summary,
    create_labor_contract,
    record_attendance_manual,
    resign_employee,
    submit_leave_request,
    transfer_employee,
    update_attendance_manual,
)
from inventory.models import (
    AdjustmentStatus,
    InventoryTransaction,
    StockAdjustment,
    TransactionType,
    Warehouse,
)
from inventory.services import (
    approve_stock_adjustment,
    create_stock_adjustment,
    reject_stock_adjustment,
    transfer_stock,
)
from purchasing.models import PurchaseDetail, PurchaseReceipt, ReceiptStatus
from purchasing.services import cancel_purchase_receipt, complete_purchase_receipt
from sales.models import (
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    SalesOrder,
    SalesOrderDetail,
)
from sales.services import cancel_sales_order, complete_sales_order
from scm.models import (
    PurchaseRequest,
    PurchaseRequestDetail,
    PurchaseRequestSource,
    PurchaseRequestStatus,
    SupplierProduct,
)
from scm.services import (
    approve_purchase_request,
    reject_purchase_request,
    submit_purchase_request,
)


def make_aware_dt(d, hour=10, minute=0):
    return timezone.make_aware(datetime(d.year, d.month, d.day, hour, minute, 0))


class Command(BaseCommand):
    help = (
        "Seeds comprehensive, interconnected, idempotent DEMO-* dataset "
        "for G14 Management System without modifying or deleting existing data."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--allow-non-staging',
            action='store_true',
            help='Allow running against a database whose name does not contain "staging".',
        )

    def handle(self, *args, **options):
        db_name = connection.settings_dict.get('NAME', '')
        if not options['allow_non_staging'] and 'staging' not in str(db_name).lower():
            raise CommandError(
                f"Refusing to seed database '{db_name}' because it does not look like staging. "
                "Use --allow-non-staging only if you are sure."
            )

        demo_password = os.getenv('DEMO_SEED_PASSWORD', 'Demo@2026')
        today = timezone.localdate()

        self.stdout.write(self.style.SUCCESS(f"Connected to DB '{db_name}'. Starting idempotent DEMO seeding..."))

        # Execute section by section atomically so each logical unit is consistent
        # and remote PostgreSQL latency stays manageable and resumable.
        with transaction.atomic():
            workflows = ensure_default_workflow_configs()
            branches, warehouses = self._seed_branches_and_warehouses()
            users = self._seed_users(branches, demo_password)
        with transaction.atomic():
            products, customers, suppliers = self._seed_catalog(users)
            self._seed_supplier_products(suppliers, products)
        with transaction.atomic():
            prs = self._seed_purchase_requests(users, products, suppliers, workflows)
        with transaction.atomic():
            receipts = self._seed_purchases(users, products, suppliers, warehouses, prs)
        with transaction.atomic():
            self._seed_stock_transfers(users, products, warehouses)
            self._seed_stock_adjustments(users, products, warehouses)
        with transaction.atomic():
            orders = self._seed_sales_orders(users, products, customers, branches, warehouses)
        with transaction.atomic():
            self._seed_warranties(users, customers, products, orders)
        with transaction.atomic():
            self._seed_finance(users, receipts)
        with transaction.atomic():
            self._seed_crm(users, branches, customers, products, warehouses)
        with transaction.atomic():
            self._seed_hr_and_payroll(users, branches, today)
        with transaction.atomic():
            self._seed_dss_forecasts(products, today)
            self._seed_demo_audit_logs(users)

        self.stdout.write(self.style.SUCCESS("DEMO seeding completed successfully!"))

    # ------------------------------------------------------------------
    # A. Branches & Warehouses
    # ------------------------------------------------------------------
    def _seed_branches_and_warehouses(self):
        hn, _ = Branch.objects.update_or_create(
            code='CN-HN',
            defaults={
                'name': 'Chi nhánh Hà Nội (Hội sở)',
                'phone': '02438881111',
                'address': 'Số 85 Cầu Giấy, Q. Cầu Giấy, Hà Nội',
                'is_active': True,
            },
        )
        hcm, _ = Branch.objects.update_or_create(
            code='CN-HCM',
            defaults={
                'name': 'Chi nhánh TP. Hồ Chí Minh',
                'phone': '02839992222',
                'address': 'Số 120 Nguyễn Thị Minh Khai, Q.3, TP.HCM',
                'is_active': True,
            },
        )
        wh_hn_main, _ = Warehouse.objects.update_or_create(
            code='KHO-HN-01',
            defaults={
                'name': 'Kho Tổng Hà Nội',
                'branch': hn,
                'address': 'KCN Từ Liêm, Bắc Từ Liêm, Hà Nội',
                'is_active': True,
            },
        )
        wh_hn_sr, _ = Warehouse.objects.update_or_create(
            code='KHO-HN-02',
            defaults={
                'name': 'Kho Showroom Cầu Giấy (HN)',
                'branch': hn,
                'address': 'Số 85 Cầu Giấy, Q. Cầu Giấy, Hà Nội',
                'is_active': True,
            },
        )
        wh_hcm_main, _ = Warehouse.objects.update_or_create(
            code='KHO-HCM-01',
            defaults={
                'name': 'Kho Tổng TP.HCM',
                'branch': hcm,
                'address': 'Số 120 Nguyễn Thị Minh Khai, Q.3, TP.HCM',
                'is_active': True,
            },
        )
        self.stdout.write("  [A] Branches (2) & Warehouses (3) ready.")
        return {'HN': hn, 'HCM': hcm}, {
            'HN_MAIN': wh_hn_main,
            'HN_SR': wh_hn_sr,
            'HCM_MAIN': wh_hcm_main,
        }

    # ------------------------------------------------------------------
    # B. Users & Roles
    # ------------------------------------------------------------------
    def _seed_users(self, branches, password):
        specs = [
            ('quantri_ht', 'Nguyễn', 'Quản Trị', 'quantri@g14tech.vn', '0989000001', Role.ADMIN, None, DataScope.ALL, False, True),
            ('giamdoc', 'Trần', 'Minh Quang', 'giamdoc@g14tech.vn', '0989000002', Role.QL, branches['HN'], DataScope.ALL, True, False),
            ('ql_hcm', 'Lê', 'Quốc Khánh', 'quanly.hcm@g14tech.vn', '0989000003', Role.QL, branches['HCM'], DataScope.BRANCH, True, False),
            ('bh_hn', 'Phạm', 'Minh Anh', 'minhanh.hn@g14tech.vn', '0989000004', Role.BH, branches['HN'], DataScope.PERSONAL, False, False),
            ('bh_hcm', 'Hoàng', 'Gia Bảo', 'giabao.hcm@g14tech.vn', '0989000005', Role.BH, branches['HCM'], DataScope.PERSONAL, False, False),
            ('kho_hn', 'Đặng', 'Quốc Huy', 'quochuy.hn@g14tech.vn', '0989000006', Role.KHO, branches['HN'], DataScope.BRANCH, False, False),
            ('kho_hcm', 'Bùi', 'Thanh Tùng', 'thanhtung.hcm@g14tech.vn', '0989000007', Role.KHO, branches['HCM'], DataScope.BRANCH, False, False),
            ('ketoan_th', 'Vũ', 'Thu Hà', 'thuha.kt@g14tech.vn', '0989000008', Role.KT, branches['HN'], DataScope.ALL, True, False),
            ('nhansu', 'Đỗ', 'Ngọc Lan', 'ngoclan.hr@g14tech.vn', '0989000009', Role.HR, branches['HN'], DataScope.ALL, True, False),
        ]
        users = {}
        for username, fname, lname, email, phone, role, branch, scope, can_payroll, is_staff in specs:
            u, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'first_name': fname,
                    'last_name': lname,
                    'email': email,
                    'phone': phone,
                    'role': role,
                    'branch': branch,
                    'data_scope': scope,
                    'can_view_payroll': can_payroll,
                    'is_staff': is_staff,
                    'is_superuser': False,
                    'is_active': True,
                },
            )
            if not created:
                u.first_name = fname
                u.last_name = lname
                u.email = email
                u.phone = phone
                u.role = role
                u.branch = branch
                u.data_scope = scope
                u.can_view_payroll = can_payroll
                u.is_staff = is_staff
                u.is_active = True
            u.set_password(password)
            u.save()
            users[username] = u
        self.stdout.write(f"  [B] Demo users ({len(users)}) ready.")
        return users

    # ------------------------------------------------------------------
    # C. Catalog: Products, Customers, Suppliers
    # ------------------------------------------------------------------
    def _seed_catalog(self, users):
        creator = users['giamdoc']
        products_spec = [
            ('SP0001', 'iPhone 16 Pro Max 256GB Titan Tự nhiên', ProductCategory.PHONE, 'Chiếc', Decimal('33990000'), Decimal('28500000'), 5, True, ProductStatus.ACTIVE),
            ('SP0002', 'iPhone 16 128GB Chính hãng VN/A', ProductCategory.PHONE, 'Chiếc', Decimal('21990000'), Decimal('18500000'), 6, True, ProductStatus.ACTIVE),
            ('SP0003', 'Samsung Galaxy S24 Ultra 512GB', ProductCategory.PHONE, 'Chiếc', Decimal('31990000'), Decimal('26000000'), 5, True, ProductStatus.ACTIVE),
            ('SP0004', 'Xiaomi 14T Pro 512GB 5G', ProductCategory.PHONE, 'Chiếc', Decimal('16990000'), Decimal('13800000'), 4, True, ProductStatus.ACTIVE),
            ('SP0005', 'MacBook Pro 14 M4 16GB/512GB', ProductCategory.LAPTOP, 'Chiếc', Decimal('42990000'), Decimal('36500000'), 3, True, ProductStatus.ACTIVE),
            ('SP0006', 'Laptop Dell XPS 13 9340 Ultra 7', ProductCategory.LAPTOP, 'Chiếc', Decimal('38990000'), Decimal('32500000'), 3, True, ProductStatus.ACTIVE),
            ('SP0007', 'Laptop Asus Zenbook 14 OLED UX3405', ProductCategory.LAPTOP, 'Chiếc', Decimal('26990000'), Decimal('22000000'), 4, True, ProductStatus.ACTIVE),
            ('SP0008', 'iPad Air M2 11 inch 256GB Wi-Fi', ProductCategory.TABLET, 'Chiếc', Decimal('18990000'), Decimal('15500000'), 4, True, ProductStatus.ACTIVE),
            ('SP0009', 'Apple Watch Series 10 GPS 46mm', ProductCategory.WEARABLE, 'Chiếc', Decimal('11990000'), Decimal('9500000'), 4, True, ProductStatus.ACTIVE),
            ('SP0010', 'Pin dự phòng Anker MagGo 10000mAh', ProductCategory.ACCESSORY, 'Cái', Decimal('1490000'), Decimal('950000'), 15, False, ProductStatus.ACTIVE),
            ('SP0011', 'Tai nghe Sony WH-1000XM5 Chống ồn', ProductCategory.ACCESSORY, 'Chiếc', Decimal('7990000'), Decimal('5800000'), 8, False, ProductStatus.ACTIVE),
            ('SP0012', 'Chuột không dây Logitech MX Master 3S', ProductCategory.ACCESSORY, 'Cái', Decimal('2390000'), Decimal('1650000'), 12, False, ProductStatus.ACTIVE),
            ('SP0013', 'iPhone 13 Mini 128GB (Ngừng KD)', ProductCategory.PHONE, 'Chiếc', Decimal('13990000'), Decimal('11000000'), 2, True, ProductStatus.DISCONTINUED),
        ]
        products = {}
        for code, name, cat, unit, price, cost, min_s, has_sn, status in products_spec:
            p, _ = Product.objects.update_or_create(
                code=code,
                defaults={
                    'name': name,
                    'category': cat,
                    'unit': unit,
                    'price': price,
                    'cost_price': cost,
                    'min_stock': min_s,
                    'has_serial': has_sn,
                    'status': status,
                    'description': f'Sản phẩm phân phối chính hãng ({code}).',
                    'created_by': creator,
                },
            )
            products[code] = p

        customers_spec = [
            ('KH0001', 'Công ty TNHH Công nghệ Sao Việt', '0989100001', 'muahang@saoviet.vn', 'Tòa nhà Charmvit, Trần Duy Hưng, Hà Nội', 'WHOLESALE'),
            ('KH0002', 'Công ty CP Giải pháp Số Mekong', '0989100002', 'procurement@mekongdigital.vn', 'Số 35 Lê Lợi, Q.1, TP.HCM', 'WHOLESALE'),
            ('KH0003', 'Tập đoàn Giáo dục Trí Việt', '0989100003', 'it@trivietedu.vn', 'Tòa nhà Vincom, Bà Triệu, Hà Nội', 'WHOLESALE'),
            ('KH0004', 'Công ty TNHH Kiến trúc & Nội thất Á Đông', '0989100004', 'admin@adongdesign.vn', 'Số 72 Điện Biên Phủ, Bình Thạnh, TP.HCM', 'WHOLESALE'),
            ('KH0005', 'Đại lý Điện máy Hoàng Hà Tech', '0989100005', 'daily@hoanghatech.vn', 'Số 210 Quang Trung, Hà Đông, Hà Nội', 'WHOLESALE'),
            ('KH0006', 'Nguyễn Minh Khôi', '0989100006', 'khoi.nm@gmail.com', '18 Hoàng Quốc Việt, Cầu Giấy, Hà Nội', 'RETAIL'),
            ('KH0007', 'Trần Thị Thu Trang', '0989100007', 'trang.tt@gmail.com', '44 Nguyễn Huệ, Q.1, TP.HCM', 'RETAIL'),
            ('KH0008', 'Lê Hoàng Nam', '0989100008', 'nam.lh@gmail.com', '95 Láng Hạ, Đống Đa, Hà Nội', 'RETAIL'),
            ('KH0009', 'Phạm Ngọc Mai', '0989100009', 'mai.pn@gmail.com', '22 Phan Xích Long, Phú Nhuận, TP.HCM', 'RETAIL'),
            ('KH0010', 'Vũ Đức Thịnh', '0989100010', 'thinh.vd@gmail.com', '12 Trần Hưng Đạo, Hoàn Kiếm, Hà Nội', 'RETAIL'),
        ]
        customers = {}
        for code, name, phone, email, addr, ctype in customers_spec:
            c, _ = Customer.objects.update_or_create(
                code=code,
                defaults={
                    'name': name,
                    'phone': phone,
                    'email': email,
                    'address': addr,
                    'customer_type': ctype,
                    'notes': 'Khách hàng doanh nghiệp / cá nhân đang giao dịch.',
                    'created_by': users['bh_hn'],
                },
            )
            customers[code] = c

        suppliers_spec = [
            ('NCC0001', 'Công ty TNHH Phân phối Apple FPT Synnex', '02839100001', 'apple@synnexfpt.vn', 'Tòa nhà FPT, Quận 7, TP.HCM', 30),
            ('NCC0002', 'Công ty TNHH Samsung Electronics VN', '02839100002', 'b2b@samsung-vn.vn', 'Số 2 Hải Triều, Q.1, TP.HCM', 20),
            ('NCC0003', 'Công ty CP Công nghệ Digiworld (DGW)', '02839100003', 'sales@dgw-vn.vn', 'Tầng 15, Etown Central, Q.4, TP.HCM', 15),
            ('NCC0004', 'Nhà phân phối Xiaomi & Dell Miền Bắc', '02439100004', 'orders@northdist.vn', 'Tòa nhà Peakview, Đống Đa, Hà Nội', 10),
            ('NCC0005', 'Công ty CP Phụ kiện Chính hãng Petrosetco', '02839100005', 'phu_kien@petrosetco-vn.vn', 'Số 10 Lê Duẩn, Q.1, TP.HCM', 0),
        ]
        suppliers = {}
        for code, name, phone, email, addr, terms in suppliers_spec:
            s, _ = Supplier.objects.update_or_create(
                code=code,
                defaults={
                    'name': name,
                    'phone': phone,
                    'email': email,
                    'address': addr,
                    'payment_terms_days': terms,
                    'notes': 'Nhà cung cấp thiết bị công nghệ chính hãng.',
                    'created_by': creator,
                },
            )
            suppliers[code] = s

        self.stdout.write(
            f"  [C] Catalog ready: {len(products)} products, {len(customers)} customers, {len(suppliers)} suppliers."
        )
        return products, customers, suppliers

    def _seed_supplier_products(self, suppliers, products):
        mappings = [
            ('NCC0001', 'SP0001', '28500000', 2),
            ('NCC0001', 'SP0002', '18500000', 2),
            ('NCC0001', 'SP0005', '36500000', 3),
            ('NCC0001', 'SP0008', '15500000', 2),
            ('NCC0001', 'SP0009', '9500000', 2),
            ('NCC0002', 'SP0003', '26000000', 3),
            ('NCC0003', 'SP0007', '22000000', 4),
            ('NCC0003', 'SP0003', '26300000', 3),
            ('NCC0003', 'SP0001', '28700000', 3),
            ('NCC0004', 'SP0004', '13800000', 3),
            ('NCC0004', 'SP0006', '32500000', 4),
            ('NCC0005', 'SP0010', '950000', 1),
            ('NCC0005', 'SP0011', '5800000', 2),
            ('NCC0005', 'SP0012', '1650000', 1),
        ]
        for s_code, p_code, price, lead in mappings:
            SupplierProduct.objects.update_or_create(
                supplier=suppliers[s_code],
                product=products[p_code],
                defaults={
                    'last_purchase_price': Decimal(price),
                    'standard_lead_days': lead,
                },
            )

    # ------------------------------------------------------------------
    # D. SCM Purchase Requests across all statuses
    # ------------------------------------------------------------------
    def _seed_purchase_requests(self, users, products, suppliers, workflows):
        kho_hn = users['kho_hn']
        kho_hcm = users['kho_hcm']
        ql = users['giamdoc']
        prs = {}

        specs = [
            ('DN2026001', PurchaseRequestSource.SYSTEM_SUGGESTION, kho_hn, 'APPROVED_FOR_RECEIPT', [
                ('SP0001', 'NCC0001', 12, '28500000'),
                ('SP0002', 'NCC0001', 10, '18500000'),
                ('SP0005', 'NCC0001', 6, '36500000'),
                ('SP0008', 'NCC0001', 8, '15500000'),
                ('SP0009', 'NCC0001', 8, '9500000'),
            ], date(2026, 7, 2), 'Kế hoạch nhập lô Apple quý 3/2026 theo gợi ý tồn an toàn.'),
            ('DN2026002', PurchaseRequestSource.MANUAL, kho_hn, 'APPROVED_FOR_RECEIPT', [
                ('SP0003', 'NCC0002', 10, '26000000'),
            ], date(2026, 7, 9), 'Bổ sung Galaxy S24 Ultra cho kênh bán doanh nghiệp.'),
            ('DN2026003', PurchaseRequestSource.SYSTEM_SUGGESTION, kho_hn, 'APPROVED', [
                ('SP0004', 'NCC0004', 6, '13800000'),
                ('SP0006', 'NCC0004', 4, '32500000'),
            ], date(2026, 12, 22), 'Đề nghị đã duyệt chờ lập phiếu nhập bổ sung hàng tồn thấp.'),
            ('DN2026004', PurchaseRequestSource.MANUAL, kho_hn, 'PENDING', [
                ('SP0011', 'NCC0005', 10, '5800000'),
            ], date(2026, 12, 24), 'Đề nghị nhập bổ sung tai nghe Sony WH-1000XM5 (đã quá hạn SLA 48h).'),
            ('DN2026005', PurchaseRequestSource.MANUAL, kho_hcm, 'REJECTED', [
                ('SP0007', 'NCC0003', 8, '22000000'),
            ], date(2026, 12, 18), 'Đề nghị nhập thêm Zenbook 14 OLED cho kho HCM.'),
            ('DN2026006', PurchaseRequestSource.MANUAL, kho_hcm, 'DRAFT', [
                ('SP0010', 'NCC0005', 20, '950000'),
                ('SP0012', 'NCC0005', 15, '1650000'),
            ], date(2026, 12, 28), 'Bản nháp đề nghị bổ sung phụ kiện quý 1/2027.'),
        ]

        ct_pr = ContentType.objects.get_for_model(PurchaseRequest)
        for code, source, requester, target_state, lines, req_date, notes in specs:
            pr, created = PurchaseRequest.objects.get_or_create(
                code=code,
                defaults={
                    'status': PurchaseRequestStatus.DRAFT,
                    'source': source,
                    'requester': requester,
                    'notes': notes,
                    'created_by': requester,
                },
            )
            if created:
                for p_code, s_code, qty, price in lines:
                    PurchaseRequestDetail.objects.create(
                        request=pr,
                        product=products[p_code],
                        suggested_supplier=suppliers[s_code],
                        requested_quantity=qty,
                        estimated_price=Decimal(price),
                        created_by=requester,
                    )
                if target_state != 'DRAFT':
                    submit_purchase_request(pr, user=requester)
                    submitted_dt = make_aware_dt(req_date, 9, 0)
                    PurchaseRequest.objects.filter(pk=pr.pk).update(submitted_at=submitted_dt)
                    pr.refresh_from_db()

                    app_req = submit_for_approval(
                        pr,
                        requester=requester,
                        title=f"Phê duyệt đề nghị nhập hàng {pr.code}",
                        notes=notes,
                        workflow_type=WorkflowType.PURCHASE_REQUEST,
                    )
                    if target_state in ('APPROVED_FOR_RECEIPT', 'APPROVED'):
                        approve_request(app_req, user=ql, comment='Đồng ý kế hoạch nhập hàng.')
                        approved_dt = make_aware_dt(req_date + timedelta(days=1), 14, 0)
                        PurchaseRequest.objects.filter(pk=pr.pk).update(approved_at=approved_dt)
                        pr.refresh_from_db()
                    elif target_state == 'REJECTED':
                        reject_request(
                            app_req,
                            user=ql,
                            comment='Ngân sách quý hiện tại ưu tiên dòng flagship; hoãn nhập bổ sung sang tháng sau.',
                        )
            else:
                # Ensure ApprovalRequest exists for non-draft
                if pr.status != PurchaseRequestStatus.DRAFT and not ApprovalRequest.objects.filter(
                    content_type=ct_pr, object_id=str(pr.pk)
                ).exists():
                    app_req = submit_for_approval(
                        pr,
                        requester=requester,
                        title=f"Phê duyệt đề nghị nhập hàng {pr.code}",
                        notes=notes,
                        workflow_type=WorkflowType.PURCHASE_REQUEST,
                    )
                    if pr.status in (PurchaseRequestStatus.APPROVED, PurchaseRequestStatus.COMPLETED):
                        approve_request(app_req, user=ql, comment='Đồng ý kế hoạch nhập hàng.')
                    elif pr.status == PurchaseRequestStatus.REJECTED:
                        reject_request(app_req, user=ql, comment=pr.rejection_reason or 'Từ chối theo kế hoạch ngân sách.')
            prs[code] = pr

        self.stdout.write(f"  [D] PurchaseRequests ({len(prs)}) ready.")
        return prs

    # ------------------------------------------------------------------
    # E. Purchasing Receipts (real service completion)
    # ------------------------------------------------------------------
    def _seed_purchases(self, users, products, suppliers, warehouses, prs):
        kho_hn = users['kho_hn']
        kho_hcm = users['kho_hcm']

        def serials(prefix, start, count):
            return [f"{prefix}-{i:03d}" for i in range(start, start + count)]

        specs = [
            ('PN202607001', 'NCC0001', warehouses['HN_MAIN'], prs['DN2026001'], date(2026, 7, 5), kho_hn, 'COMPLETE', [
                ('SP0001', 12, '28500000', serials('SN-IP16PM', 1, 12)),
                ('SP0002', 10, '18500000', serials('SN-IP16', 1, 10)),
                ('SP0005', 6, '36500000', serials('SN-MBP14', 1, 6)),
                ('SP0008', 8, '15500000', serials('SN-IPADAIR', 1, 8)),
                ('SP0009', 8, '9500000', serials('SN-AW10', 1, 8)),
            ], 'Nhập lô Apple chính hãng quý 3/2026 tại Kho Tổng HN.'),
            ('PN202607002', 'NCC0002', warehouses['HN_MAIN'], prs['DN2026002'], date(2026, 7, 12), kho_hn, 'COMPLETE', [
                ('SP0003', 10, '26000000', serials('SN-S24U', 1, 10)),
            ], 'Nhập Galaxy S24 Ultra theo đề nghị DN2026002.'),
            ('PN202608001', 'NCC0003', warehouses['HCM_MAIN'], None, date(2026, 8, 10), kho_hcm, 'COMPLETE', [
                ('SP0007', 8, '22000000', serials('SN-ZEN14', 1, 8)),
                ('SP0003', 6, '26000000', serials('SN-S24U', 11, 6)),
                ('SP0001', 6, '28500000', serials('SN-IP16PM', 13, 6)),
            ], 'Nhập bổ sung tồn đầu kỳ chi nhánh TP.HCM.'),
            ('PN202609001', 'NCC0004', warehouses['HN_MAIN'], None, date(2026, 9, 5), kho_hn, 'COMPLETE', [
                ('SP0004', 5, '13800000', serials('SN-XM14T', 1, 5)),
                ('SP0006', 4, '32500000', serials('SN-XPS13', 1, 4)),
            ], 'Nhập Xiaomi 14T Pro & Dell XPS 13 phân phối miền Bắc.'),
            ('PN202610001', 'NCC0005', warehouses['HCM_MAIN'], None, date(2026, 10, 8), kho_hcm, 'COMPLETE', [
                ('SP0010', 40, '950000', []),
                ('SP0011', 12, '5800000', []),
                ('SP0012', 30, '1650000', []),
            ], 'Nhập phụ kiện chính hãng lô 1 tại Kho HCM.'),
            ('PN202611001', 'NCC0005', warehouses['HN_MAIN'], None, date(2026, 11, 15), kho_hn, 'COMPLETE', [
                ('SP0010', 25, '950000', []),
                ('SP0012', 20, '1650000', []),
            ], 'Nhập phụ kiện Anker & Logitech bổ sung mùa cao điểm.'),
            ('PN202612001', 'NCC0001', warehouses['HN_SR'], None, date(2026, 12, 10), kho_hn, 'COMPLETE', [
                ('SP0002', 6, '18500000', serials('SN-IP16', 11, 6)),
                ('SP0008', 5, '15500000', serials('SN-IPADAIR', 9, 5)),
            ], 'Nhập bổ sung trưng bày Showroom Cầu Giấy.'),
            ('PN202612002', 'NCC0002', warehouses['HN_MAIN'], None, date(2026, 12, 28), kho_hn, 'DRAFT', [
                ('SP0003', 4, '26000000', serials('SN-S24U', 17, 4)),
            ], 'Phiếu nhập nháp chờ kiểm đếm thực tế tại kho HN.'),
            ('PN202612003', 'NCC0003', warehouses['HCM_MAIN'], None, date(2026, 12, 20), kho_hcm, 'CANCEL', [
                ('SP0007', 2, '22000000', serials('SN-ZEN14', 9, 2)),
            ], 'Phiếu nhập nháp hủy do nhà cung cấp giao trễ.'),
        ]

        receipts = {}
        for code, s_code, wh, pr_obj, r_date, user, action, lines, notes in specs:
            rc, created = PurchaseReceipt.objects.get_or_create(
                code=code,
                defaults={
                    'supplier': suppliers[s_code],
                    'warehouse': wh,
                    'request': pr_obj,
                    'receipt_date': r_date,
                    'status': ReceiptStatus.DRAFT,
                    'emergency_reason': '' if pr_obj else 'Bổ sung tồn kho theo kế hoạch kinh doanh định kỳ',
                    'notes': notes,
                    'created_by': user,
                },
            )
            if created:
                for p_code, qty, price, sn_list in lines:
                    PurchaseDetail.objects.create(
                        receipt=rc,
                        product=products[p_code],
                        quantity=qty,
                        unit_price=Decimal(price),
                        serials_text='\n'.join(sn_list),
                        created_by=user,
                    )
                rc.recalculate_total()
                if action == 'COMPLETE':
                    complete_purchase_receipt(rc, user=user)
                    # Backdate completed_at & inventory tx timestamps for realistic reports
                    comp_dt = make_aware_dt(r_date, 15, 30)
                    PurchaseReceipt.objects.filter(pk=rc.pk).update(completed_at=comp_dt)
                    InventoryTransaction.objects.filter(reference_code=rc.code).update(transaction_date=comp_dt)
                    # Ensure Payable due_date reflects receipt_date + payment_terms_days
                    due = r_date + timedelta(days=suppliers[s_code].payment_terms_days)
                    Payable.objects.filter(purchase_receipt=rc).update(due_date=due)
                elif action == 'CANCEL':
                    cancel_purchase_receipt(rc, user=user, reason='Nhà cung cấp báo hết hàng lô sản xuất hiện tại.')
            receipts[code] = rc

        self.stdout.write(f"  [E] PurchaseReceipts ({len(receipts)}) ready.")
        return receipts

    # ------------------------------------------------------------------
    # E2. Inter-warehouse stock transfers (real service)
    # ------------------------------------------------------------------
    def _seed_stock_transfers(self, users, products, warehouses):
        ql = users['giamdoc']
        # Guard idempotency with a marker note check
        transfers = [
            ('CK202601', 'SP0001', 2, warehouses['HN_MAIN'], warehouses['HN_SR'], ['SN-IP16PM-011', 'SN-IP16PM-012']),
            ('CK202602', 'SP0005', 1, warehouses['HN_MAIN'], warehouses['HCM_MAIN'], ['SN-MBP14-006']),
            ('CK202603', 'SP0010', 10, warehouses['HCM_MAIN'], warehouses['HN_MAIN'], None),
            ('CK202604', 'SP0012', 8, warehouses['HCM_MAIN'], warehouses['HN_SR'], None),
        ]
        created_cnt = 0
        for marker, p_code, qty, src, dst, sns in transfers:
            if InventoryTransaction.objects.filter(notes__contains=marker).exists():
                continue
            ref = transfer_stock(products[p_code], qty, src, dst, user=ql, serial_numbers=sns)
            InventoryTransaction.objects.filter(reference_code=ref).update(
                notes=f"[{marker}] Chuyển kho {src.code} → {dst.code}",
                transaction_date=make_aware_dt(date(2026, 11, 20), 11, 0),
            )
            created_cnt += 1
        self.stdout.write(f"  [E2] Inter-warehouse transfers executed: {created_cnt} new.")

    # ------------------------------------------------------------------
    # E3. Stock adjustments (non-serial products only)
    # ------------------------------------------------------------------
    def _seed_stock_adjustments(self, users, products, warehouses):
        ql = users['giamdoc']
        kho_hn = users['kho_hn']
        kho_hcm = users['kho_hcm']

        # 1. Small approved adjustment (within 5M limit)
        if not StockAdjustment.objects.filter(code='KK2026001').exists():
            cur = products['SP0010'].get_current_stock(warehouse=warehouses['HN_MAIN'])
            if cur >= 2:
                adj = create_stock_adjustment(
                    product=products['SP0010'],
                    actual_quantity=cur - 1,
                    reason='Hao hụt 01 hộp trưng bày bị móp góc tại Kho Tổng HN.',
                    user=kho_hn,
                    warehouse=warehouses['HN_MAIN'],
                )
                StockAdjustment.objects.filter(pk=adj.pk).update(code='KK2026001')
                InventoryTransaction.objects.filter(reference_code=adj.code).update(reference_code='KK2026001')

        # 2. Manager-approved adjustment (+2)
        if not StockAdjustment.objects.filter(code='KK2026002').exists():
            cur = products['SP0012'].get_current_stock(warehouse=warehouses['HCM_MAIN'])
            adj = create_stock_adjustment(
                product=products['SP0012'],
                actual_quantity=cur + 2,
                reason='Phát hiện thừa 02 chuột Logitech MX Master 3S sau kiểm kê định kỳ HCM.',
                user=ql,
                warehouse=warehouses['HCM_MAIN'],
            )
            StockAdjustment.objects.filter(pk=adj.pk).update(code='KK2026002')
            InventoryTransaction.objects.filter(reference_code=adj.code).update(reference_code='KK2026002')

        # 3. Large diff (> 5M) PENDING_APPROVAL created by kho_hcm
        if not StockAdjustment.objects.filter(code='KK2026003').exists():
            cur = products['SP0011'].get_current_stock(warehouse=warehouses['HCM_MAIN'])
            if cur >= 2:
                adj = create_stock_adjustment(
                    product=products['SP0011'],
                    actual_quantity=cur - 2,
                    reason='Kiểm kê phát hiện thiếu 02 tai nghe Sony WH-1000XM5 (chênh lệch > 5 triệu, chờ QL duyệt).',
                    user=kho_hcm,
                    warehouse=warehouses['HCM_MAIN'],
                )
                StockAdjustment.objects.filter(pk=adj.pk).update(code='KK2026003')

        # 4. Rejected adjustment
        if not StockAdjustment.objects.filter(code='KK2026004').exists():
            cur = products['SP0010'].get_current_stock(warehouse=warehouses['HCM_MAIN'])
            adj = create_stock_adjustment(
                product=products['SP0010'],
                actual_quantity=max(0, cur - 6),
                reason='Báo thiếu tạm thời 06 bộ Anker MagGo (nghi sót phiếu xuất).',
                user=kho_hcm,
                warehouse=warehouses['HCM_MAIN'],
            )
            reject_stock_adjustment(adj, user=ql, rejection_reason='Cần đối chiếu lại camera & biên bản giao nhận trước khi giảm tồn.')
            StockAdjustment.objects.filter(pk=adj.pk).update(code='KK2026004')

        self.stdout.write("  [E3] StockAdjustments (4) ready.")

    # ------------------------------------------------------------------
    # F. Sales Orders across 6 months (2026-07..2026-12)
    # ------------------------------------------------------------------
    def _seed_sales_orders(self, users, products, customers, branches, warehouses):
        bh_hn = users['bh_hn']
        bh_hcm = users['bh_hcm']

        # Carefully budgeted so:
        # - SP0004 (total 5) sells 2 -> stock 3 <= min 4 (LOW STOCK)
        # - SP0006 (total 4) sells 2 -> stock 2 <= min 3 (LOW STOCK)
        # - SP0011 (total 12) sells 6 -> stock 6 <= min 8 (LOW STOCK)
        # - SP0001, 002, 003, 010, 012 sell across >= 3 months for live SMA-3M forecast!
        specs = [
            # July 2026
            ('DH202607001', 'KH0001', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 7, 15), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 2, None),
                ('SP0005', 1, None),
            ], 'Hợp đồng cấp thiết bị đợt 1 cho Sao Việt.'),
            ('DH202607002', 'KH0006', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 7, 25), PaymentMethod.CASH, 'COMPLETE', [
                ('SP0002', 1, None),
                ('SP0009', 1, None),
            ], 'Khách lẻ mua trọn bộ Apple tại showroom.'),

            # August 2026
            ('DH202608001', 'KH0002', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 8, 16), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0003', 2, None),
                ('SP0007', 2, None),
            ], 'Đơn doanh nghiệp Mekong Digital TP.HCM.'),
            ('DH202608002', 'KH0008', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 8, 22), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 1, None),
                ('SP0008', 1, None),
            ], 'Đơn mua combo làm việc iPhone + iPad.'),

            # September 2026
            ('DH202609001', 'KH0003', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 9, 10), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0005', 2, None),
                ('SP0006', 1, None),
            ], 'Trang bị laptop cho phòng đào tạo Trí Việt.'),
            ('DH202609002', 'KH0004', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 9, 18), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 1, None),
                ('SP0003', 1, None),
            ], 'Đơn hàng kiến trúc Á Đông TP.HCM.'),
            ('DH202609003', 'KH0007', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 9, 26), PaymentMethod.CASH, 'COMPLETE', [
                ('SP0007', 1, None),
            ], 'Khách lẻ mua Asus Zenbook 14 OLED.'),

            # October 2026
            ('DH202610001', 'KH0005', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 10, 12), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0002', 2, None),
                ('SP0004', 1, None),
                ('SP0009', 1, None),
            ], 'Đại lý Hoàng Hà nhập bán lẻ tháng 10.'),
            ('DH202610002', 'KH0009', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 10, 20), PaymentMethod.CASH, 'COMPLETE', [
                ('SP0010', 4, None),
                ('SP0011', 2, None),
                ('SP0012', 3, None),
            ], 'Đơn phụ kiện văn phòng HCM.'),
            ('DH202610003', 'KH0010', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 10, 28), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 2, None),
                ('SP0003', 1, None),
            ], 'Khách VIP nâng cấp 2 máy flagship.'),

            # November 2026
            ('DH202611001', 'KH0001', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 11, 8), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0006', 1, None),
                ('SP0008', 2, None),
                ('SP0010', 5, None),
            ], 'Bổ sung thiết bị cho dự án mới của Sao Việt.'),
            ('DH202611002', 'KH0002', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 11, 18), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 1, None),
                ('SP0011', 2, None),
                ('SP0012', 4, None),
            ], 'Đơn tháng 11 Mekong Digital.'),
            ('DH202611003', 'KH0008', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 11, 27), PaymentMethod.CASH, 'COMPLETE', [
                ('SP0002', 2, None),
                ('SP0012', 3, None),
                ('SP0010', 3, None),
            ], 'Đơn khuyến mãi cuối tháng 11.'),

            # December 2026 (including last 30d & last 7d for dashboard!)
            ('DH202612001', 'KH0003', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 12, 3), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 2, None),
                ('SP0003', 2, None),
                ('SP0010', 6, None),
            ], 'Đơn đợt cuối năm Tập đoàn Trí Việt.'),
            ('DH202612002', 'KH0004', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 12, 15), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0001', 1, None),
                ('SP0011', 2, None),
                ('SP0012', 5, None),
            ], 'Đơn quà tặng cuối năm Á Đông.'),
            ('DH202612003', 'KH0006', bh_hn, branches['HN'], warehouses['HN_SR'], date(2026, 12, 23), PaymentMethod.CASH, 'COMPLETE', [
                ('SP0002', 1, None),
                ('SP0008', 1, None),
            ], 'Đơn bán trực tiếp Showroom Cầu Giấy.'),
            ('DH202612004', 'KH0005', bh_hn, branches['HN'], warehouses['HN_MAIN'], date(2026, 12, 26), PaymentMethod.BANK_TRANSFER, 'COMPLETE', [
                ('SP0004', 1, None),
                ('SP0009', 1, None),
                ('SP0010', 4, None),
            ], 'Đơn đại lý Hoàng Hà cận Tết.'),
            ('DH202612005', 'KH0007', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 12, 28), PaymentMethod.CASH, 'COMPLETE', [
                ('SP0007', 1, None),
                ('SP0012', 2, None),
            ], 'Đơn showroom TP.HCM trong tuần.'),

            # Draft & Cancelled orders
            ('DH202612006', 'KH0010', bh_hn, branches['HN'], warehouses['HN_SR'], date(2026, 12, 29), PaymentMethod.BANK_TRANSFER, 'DRAFT', [
                ('SP0001', 1, None),
                ('SP0010', 2, None),
            ], 'Đơn nháp khách đặt giữ hàng qua hotline, chờ thanh toán.'),
            ('DH202612007', 'KH0009', bh_hcm, branches['HCM'], warehouses['HCM_MAIN'], date(2026, 12, 21), PaymentMethod.CASH, 'CANCEL', [
                ('SP0003', 1, None),
            ], 'Khách đổi ý hủy đơn trước khi xuất kho.'),
        ]

        orders = {}
        for code, c_code, staff, branch, wh, o_date, method, action, lines, notes in specs:
            order, created = SalesOrder.objects.get_or_create(
                code=code,
                defaults={
                    'customer': customers[c_code],
                    'staff': staff,
                    'branch': branch,
                    'warehouse': wh,
                    'order_date': make_aware_dt(o_date, 10, 0),
                    'status': OrderStatus.DRAFT,
                    'payment_method': method,
                    'payment_status': PaymentStatus.UNPAID,
                    'notes': notes,
                    'created_by': staff,
                },
            )
            if created:
                for p_code, qty, sn_text in lines:
                    p = products[p_code]
                    SalesOrderDetail.objects.create(
                        order=order,
                        product=p,
                        quantity=qty,
                        unit_price=p.price,
                        selected_serials_text=sn_text or '',
                        created_by=staff,
                    )
                order.recalculate_total()

                if action == 'COMPLETE':
                    complete_sales_order(order, payment_method=method, user=staff)
                    # Backdate timestamps cleanly so charts, KPIs, and commissions match o_date
                    created_dt = make_aware_dt(o_date, 10, 0)
                    completed_dt = make_aware_dt(o_date, 10, 45)
                    SalesOrder.objects.filter(pk=order.pk).update(
                        created_at=created_dt,
                        order_date=created_dt,
                        completed_at=completed_dt,
                    )
                    InventoryTransaction.objects.filter(reference_code=order.code).update(
                        transaction_date=completed_dt,
                    )
                    CashLedger.objects.filter(
                        reference_type=ReferenceType.SALES_ORDER,
                        reference_id=order.code,
                    ).update(entry_date=completed_dt)
                    # Backdate warranty activation dates on sold items
                    for item in ProductItem.objects.filter(sales_order=order):
                        item.warranty_start_date = o_date
                        item.warranty_end_date = o_date + timedelta(days=item.warranty_months * 30)
                        item.save(update_fields=['warranty_start_date', 'warranty_end_date'])
                elif action == 'CANCEL':
                    cancel_sales_order(order, user=staff, reason='Khách hàng thay đổi kế hoạch mua sắm.')
            orders[code] = order

        self.stdout.write(f"  [F] SalesOrders ({len(orders)}) ready.")
        return orders

    # ------------------------------------------------------------------
    # G. Warranty Claims across all statuses
    # ------------------------------------------------------------------
    def _seed_warranties(self, users, customers, products, orders):
        bh_hn = users['bh_hn']
        bh_hcm = users['bh_hcm']

        def pick_sold_item(order_code, product_code):
            return ProductItem.objects.filter(
                sales_order=orders[order_code],
                product=products[product_code],
                status=ItemStatus.SOLD,
            ).first()

        # 1. PENDING (REPAIR)
        if not WarrantyReturn.objects.filter(code='BH2026001').exists():
            item = pick_sold_item('DH202612001', 'SP0001')
            if item:
                claim = create_warranty_claim(
                    item=item,
                    customer=orders['DH202612001'].customer,
                    issue_description='Loa ngoài bị rè nhẹ khi mở âm lượng tối đa.',
                    action_type=WarrantyAction.REPAIR,
                    user=bh_hn,
                    notes='Đã tiếp nhận kiểm tra ngoại quan nguyên vẹn.',
                )
                WarrantyReturn.objects.filter(pk=claim.pk).update(code='BH2026001')

        # 2. PROCESSING (REPAIR)
        if not WarrantyReturn.objects.filter(code='BH2026002').exists():
            item = pick_sold_item('DH202608001', 'SP0003')
            if item:
                claim = create_warranty_claim(
                    item=item,
                    customer=orders['DH202608001'].customer,
                    issue_description='Màn hình thỉnh thoảng xuất hiện vệt sáng cạnh phải.',
                    action_type=WarrantyAction.REPAIR,
                    user=bh_hcm,
                    notes='Đã chuyển trung tâm bảo hành ủy quyền Samsung kiểm tra.',
                )
                WarrantyReturn.objects.filter(pk=claim.pk).update(
                    code='BH2026002',
                    status=WarrantyStatus.PROCESSING,
                )

        # 3. COMPLETED (REPAIR)
        if not WarrantyReturn.objects.filter(code='BH2026003').exists():
            item = pick_sold_item('DH202607001', 'SP0005')
            if item:
                claim = create_warranty_claim(
                    item=item,
                    customer=orders['DH202607001'].customer,
                    issue_description='Bản lề hơi cứng khi mở góc > 90 độ.',
                    action_type=WarrantyAction.REPAIR,
                    user=bh_hn,
                    notes='Bảo hành căn chỉnh bản lề miễn phí.',
                )
                resolve_warranty_claim(
                    claim=claim,
                    status=WarrantyStatus.COMPLETED,
                    resolution_notes='Đã căn chỉnh và kiểm tra đạt chuẩn, bàn giao lại cho khách hàng.',
                    user=bh_hn,
                )
                WarrantyReturn.objects.filter(pk=claim.pk).update(code='BH2026003')

        # 4. COMPLETED (REPLACE 1-1)
        if not WarrantyReturn.objects.filter(code='BH2026004').exists():
            item = pick_sold_item('DH202607002', 'SP0002')
            replacement = ProductItem.objects.filter(
                product=products['SP0002'],
                status=ItemStatus.IN_STOCK,
                warehouse=orders['DH202607002'].warehouse,
            ).first()
            if item and replacement:
                claim = create_warranty_claim(
                    item=item,
                    customer=orders['DH202607002'].customer,
                    issue_description='Máy tự sập nguồn liên tục khi sạc nhanh.',
                    action_type=WarrantyAction.REPLACE,
                    user=bh_hn,
                    notes='Xác nhận lỗi nguồn từ nhà sản xuất, áp dụng chính sách đổi 1-1.',
                )
                resolve_warranty_claim(
                    claim=claim,
                    status=WarrantyStatus.COMPLETED,
                    replacement_item=replacement,
                    resolution_notes=f'Đã đổi máy mới Serial {replacement.serial_number} và kích hoạt bảo hành mới.',
                    user=bh_hn,
                )
                # Keep warehouse audit trail clean for the warranty out tx
                InventoryTransaction.objects.filter(reference_code=claim.code).update(
                    reference_code='BH2026004',
                    warehouse=replacement.warehouse,
                )
                WarrantyReturn.objects.filter(pk=claim.pk).update(code='BH2026004')

        # 5. REJECTED
        if not WarrantyReturn.objects.filter(code='BH2026005').exists():
            item = pick_sold_item('DH202611001', 'SP0008')
            if item:
                claim = create_warranty_claim(
                    item=item,
                    customer=orders['DH202611001'].customer,
                    issue_description='Nứt kính góc trên bên trái, cảm ứng chập chờn.',
                    action_type=WarrantyAction.REPAIR,
                    user=bh_hn,
                    notes='Kiểm tra có dấu hiệu va đập ngoại lực.',
                )
                resolve_warranty_claim(
                    claim=claim,
                    status=WarrantyStatus.REJECTED,
                    resolution_notes='Từ chối bảo hành miễn phí do rơi vỡ (lỗi người sử dụng). Đã báo giá sửa chữa dịch vụ.',
                    user=bh_hn,
                )
                WarrantyReturn.objects.filter(pk=claim.pk).update(code='BH2026005')

        self.stdout.write("  [G] Warranty claims (5) ready.")

    # ------------------------------------------------------------------
    # H. Finance: Payable payments, Other income/expense, Reversal
    # ------------------------------------------------------------------
    def _seed_finance(self, users, receipts):
        kt = users['ketoan_th']

        # Payables settlement plans
        pay_plans = [
            ('PN202607001', [Decimal('500000000'), 'REST'], FinancePaymentMethod.BANK_TRANSFER, 'Thanh toán đủ lô Apple quý 3'),
            ('PN202607002', [Decimal('100000000')], FinancePaymentMethod.BANK_TRANSFER, 'Trả đợt 1 lô Samsung S24 Ultra (còn quá hạn)'),
            ('PN202608001', [Decimal('250000000')], FinancePaymentMethod.BANK_TRANSFER, 'Thanh toán 50% lô hàng kho HCM'),
            # PN202609001 stays UNPAID (OVERDUE)
            ('PN202610001', ['REST'], FinancePaymentMethod.BANK_TRANSFER, 'Thanh toán ngay theo điều khoản NCC phụ kiện'),
            ('PN202611001', ['REST'], FinancePaymentMethod.CASH, 'Thanh toán đủ lô phụ kiện tháng 11'),
            # PN202612001 stays UNPAID (NOT overdue yet)
        ]

        for rc_code, amounts, method, note in pay_plans:
            payable = Payable.objects.filter(purchase_receipt=receipts[rc_code]).first()
            if not payable or payable.paid_amount > 0:
                continue
            for idx, amt in enumerate(amounts, start=1):
                payable.refresh_from_db()
                if payable.remaining_amount <= 0:
                    break
                pay_amt = payable.remaining_amount if amt == 'REST' else min(amt, payable.remaining_amount)
                if pay_amt > 0:
                    pay_payable(
                        payable=payable,
                        amount=pay_amt,
                        payment_method=method,
                        notes=f"{note} (Đợt {idx})",
                        user=kt,
                    )

        # Manual other income / expense entries (idempotent via reason marker)
        other_entries = [
            ('', LedgerType.RECEIPT, Decimal('2500000'), FinancePaymentMethod.BANK_TRANSFER, 'Hoàn phí vận chuyển từ đối tác giao nhận quý 4'),
            ('', LedgerType.RECEIPT, Decimal('4500000'), FinancePaymentMethod.CASH, 'Thu phí dịch vụ cài đặt & chuyển dữ liệu doanh nghiệp'),
            ('', LedgerType.PAYMENT, Decimal('35000000'), FinancePaymentMethod.BANK_TRANSFER, 'Chi thuê mặt bằng showroom Hà Nội tháng 12/2026'),
            ('', LedgerType.PAYMENT, Decimal('8500000'), FinancePaymentMethod.BANK_TRANSFER, 'Chi tiền điện, nước, internet văn phòng & kho vận'),
            ('', LedgerType.PAYMENT, Decimal('4200000'), FinancePaymentMethod.CASH, 'Chi phí giao nhận, đóng gói đơn hàng liên tỉnh'),
        ]
        for marker, ltype, amt, method, text in other_entries:
            if not CashLedger.objects.filter(reason=text).exists():
                create_other_ledger_entry(
                    transaction_type=ltype,
                    amount=amt,
                    payment_method=method,
                    reason=text,
                    user=kt,
                )

        # Reversal demonstration entry (create an expense mistake, then reverse it)
        rev_marker = ''
        if not CashLedger.objects.filter(reason__contains='Nhập nhầm trùng phí cước chuyển phát nhanh').exists():
            wrong_entry = create_other_ledger_entry(
                transaction_type=LedgerType.PAYMENT,
                amount=Decimal('1200000'),
                payment_method=FinancePaymentMethod.CASH,
                reason='Nhập nhầm trùng phí cước chuyển phát nhanh tháng 12',
                user=kt,
            )
            reverse_ledger_entry(
                original_entry=wrong_entry,
                reason='Phát hiện ghi trùng chứng từ chi cước chuyển phát, lập bút toán đảo điều chỉnh.',
                user=kt,
            )

        self.stdout.write("  [H] Finance payables payments, cash ledger entries & reversal ready.")

    # ------------------------------------------------------------------
    # I. CRM: Leads, Opportunities, Conversion, Activities
    # ------------------------------------------------------------------
    def _seed_crm(self, users, branches, customers, products, warehouses):
        bh_hn = users['bh_hn']
        bh_hcm = users['bh_hcm']

        leads_spec = [
            ('TN2026001', 'Nguyễn Tuấn Anh', '0977200001', 'tuananh@fintechviet.vn', 'Công ty CP Fintech Việt', LeadSource.WEBSITE, LeadStatus.NEW, bh_hn, branches['HN'], 'Quan tâm gói 15 MacBook Pro M4 cho đội ngũ lập trình.'),
            ('TN2026002', 'Lê Thị Hồng Nhung', '0977200002', 'nhung@globaledu.vn', 'Trung tâm Anh ngữ Global', LeadSource.REFERRAL, LeadStatus.CONTACTED, bh_hn, branches['HN'], 'Cần tư vấn 20 iPad Air M2 cho lớp học tương tác.'),
            ('TN2026003', 'Phạm Quốc Bảo', '0977200003', 'bao@anhduongmedia.vn', 'Công ty Truyền thông Ánh Dương', LeadSource.EXHIBITION, LeadStatus.QUALIFIED, bh_hcm, branches['HCM'], 'Hỏi báo giá 10 iPhone 16 Pro Max phục vụ quay dựng.'),
            ('TN2026004', 'Trần Minh Quân', '0977200004', 'quan@dongnamlogi.vn', 'Công ty Logistics Đông Nam', LeadSource.HOTLINE, LeadStatus.QUALIFIED, bh_hcm, branches['HCM'], 'Tìm nhà cung cấp Samsung Galaxy S24 Ultra cho đội sales.'),
            ('TN2026005', 'Hoàng Thảo Vy', '0977200005', 'vy@nhakhoasmile.vn', 'Phòng khám Nha khoa Smile', LeadSource.DIRECT, LeadStatus.CONVERTED, bh_hn, branches['HN'], 'Đã chốt đơn chuyển đổi sang khách hàng chính thức.'),
            ('TN2026006', 'Vũ Văn Hùng', '0977200006', 'hung@techzonebn.vn', 'Cửa hàng TechZone Bắc Ninh', LeadSource.OTHER, LeadStatus.LOST, bh_hn, branches['HN'], 'Chọn nhà cung cấp địa phương vì gần hơn.'),
            ('TN2026007', 'Đặng Phương Linh', '0977200007', 'linh@creativestudio.vn', 'Studio Thiết kế Creative', LeadSource.WEBSITE, LeadStatus.CONTACTED, bh_hcm, branches['HCM'], 'Quan tâm Dell XPS 13 và chuột MX Master 3S.'),
            ('TN2026008', 'Bùi Đức Anh', '0977200008', 'anh@ailab.vn', 'Công ty TNHH Startup AI Lab', LeadSource.REFERRAL, LeadStatus.QUALIFIED, bh_hn, branches['HN'], 'Dự kiến mua sắm thiết bị văn phòng tháng 1/2027.'),
        ]
        leads = {}
        for code, name, phone, email, company, src, status, owner, branch, notes in leads_spec:
            lead, _ = Lead.objects.get_or_create(
                code=code,
                defaults={
                    'name': name,
                    'phone': phone,
                    'email': email,
                    'company': company,
                    'source': src,
                    'status': status,
                    'assigned_to': owner,
                    'branch': branch,
                    'notes': notes,
                    'created_by': owner,
                },
            )
            leads[code] = lead

        opps_spec = [
            ('CH2026001', 'Trang bị 15 MacBook Pro M4 - Fintech Việt', leads['TN2026001'], None, OpportunityStage.PROSPECTING, 15, Decimal('644850000'), date(2027, 1, 25), bh_hn, branches['HN'], ''),
            ('CH2026002', 'Gói 20 iPad Air M2 - Anh ngữ Global', leads['TN2026002'], None, OpportunityStage.QUALIFICATION, 35, Decimal('379800000'), date(2027, 1, 18), bh_hn, branches['HN'], ''),
            ('CH2026003', '10 iPhone 16 Pro Max - Truyền thông Ánh Dương', leads['TN2026003'], None, OpportunityStage.PROPOSAL, 60, Decimal('339900000'), date(2027, 1, 12), bh_hcm, branches['HCM'], ''),
            ('CH2026004', 'Gói 12 Galaxy S24 Ultra - Logistics Đông Nam', leads['TN2026004'], None, OpportunityStage.NEGOTIATION, 80, Decimal('383880000'), date(2027, 1, 5), bh_hcm, branches['HCM'], ''),
            ('CH2026005', 'Combo văn phòng - Studio Creative', leads['TN2026007'], None, OpportunityStage.CLOSED_LOST, 0, Decimal('125000000'), date(2026, 12, 20), bh_hcm, branches['HCM'], 'Khách hàng tạm hoãn ngân sách đầu tư Q4.'),
            ('CH2026006', 'Gói thiết bị lễ tân - Nha khoa Smile', leads['TN2026005'], None, OpportunityStage.NEGOTIATION, 85, Decimal('55980000'), date(2026, 12, 29), bh_hn, branches['HN'], ''),
            ('CH2026007', 'Cung cấp phụ kiện định kỳ - Sao Việt', None, customers['KH0001'], OpportunityStage.PROPOSAL, 65, Decimal('45000000'), date(2027, 1, 15), bh_hn, branches['HN'], ''),
        ]
        opps = {}
        for code, name, lead, cust, stage, prob, rev, close_dt, owner, branch, loss_reason in opps_spec:
            opp, _ = Opportunity.objects.get_or_create(
                code=code,
                defaults={
                    'name': name,
                    'lead': lead,
                    'customer': cust,
                    'stage': stage,
                    'probability': prob,
                    'expected_revenue': rev,
                    'expected_close_date': close_dt,
                    'assigned_to': owner,
                    'branch': branch,
                    'loss_reason': loss_reason,
                    'notes': 'Cơ hội kinh doanh đang theo dõi.',
                    'created_by': owner,
                },
            )
            opps[code] = opp

        # Convert CH2026006 -> real Customer + Draft SalesOrder in F04 (idempotent!)
        opp6 = opps['CH2026006']
        if not opp6.converted_order_id:
            cust, order = convert_opportunity_to_customer_and_order(
                opp6,
                user=bh_hn,
                initial_notes='Đơn hàng sinh tự động từ quy trình chuyển đổi CRM (TN2026005 → CH2026006).',
            )
            order.warehouse = warehouses['HN_SR']
            order.save(update_fields=['warehouse'])
            # Attach real line items matching expected revenue (1 iPhone 16 + 1 iPhone 16 Pro Max)
            if not order.details.exists():
                SalesOrderDetail.objects.create(
                    order=order,
                    product=products['SP0002'],
                    quantity=1,
                    unit_price=products['SP0002'].price,
                    created_by=bh_hn,
                )
                SalesOrderDetail.objects.create(
                    order=order,
                    product=products['SP0001'],
                    quantity=1,
                    unit_price=products['SP0001'].price,
                    created_by=bh_hn,
                )
                order.recalculate_total()

        # Activities covering all types & statuses
        now = timezone.now()
        activities_spec = [
            ('', ActivityType.CALL, 'Gọi xác nhận nhu cầu 15 MacBook Pro M4', leads['TN2026001'], opps['CH2026001'], now - timedelta(days=5), ActivityStatus.COMPLETED, bh_hn, 'Khách yêu cầu báo giá kèm chiết khấu doanh nghiệp.'),
            ('', ActivityType.QUOTE, 'Gửi bảng báo giá iPhone 16 Pro Max cho Ánh Dương', leads['TN2026003'], opps['CH2026003'], now - timedelta(days=3), ActivityStatus.COMPLETED, bh_hcm, 'Đã gửi PDF báo giá qua email.'),
            ('', ActivityType.MEETING, 'Họp thương thảo hợp đồng Galaxy S24 Ultra', leads['TN2026004'], opps['CH2026004'], now + timedelta(days=2), ActivityStatus.PENDING, bh_hcm, ''),
            ('', ActivityType.EMAIL, 'Gửi cấu hình chi tiết iPad Air M2 & chính sách BH', leads['TN2026002'], opps['CH2026002'], now - timedelta(days=2), ActivityStatus.COMPLETED, bh_hn, 'Khách hẹn phản hồi sau cuộc họp ban giám hiệu.'),
            ('', ActivityType.TASK, 'Nhắc lịch gọi lại chốt đơn Startup AI Lab', leads['TN2026008'], None, now + timedelta(days=1), ActivityStatus.PENDING, bh_hn, ''),
            ('', ActivityType.CALL, 'Chăm sóc sau báo giá combo văn phòng', leads['TN2026007'], opps['CH2026005'], now - timedelta(days=10), ActivityStatus.COMPLETED, bh_hcm, 'Khách báo lùi ngân sách sang năm sau.'),
            ('', ActivityType.MEETING, 'Trình diễn thiết bị trực tiếp tại Nha khoa Smile', leads['TN2026005'], opps['CH2026006'], now - timedelta(days=4), ActivityStatus.COMPLETED, bh_hn, 'Khách hài lòng, đã chốt chuyển thành đơn bán.'),
            ('', ActivityType.TASK, 'Lên lịch gửi catalog phụ kiện Q1/2027', None, opps['CH2026007'], now + timedelta(days=4), ActivityStatus.PENDING, bh_hn, ''),
            ('', ActivityType.CALL, 'Nhắc lại cuộc hẹn khách hủy lịch', leads['TN2026006'], None, now - timedelta(days=7), ActivityStatus.CANCELLED, bh_hn, 'Khách đã chọn nhà cung cấp khác.'),
        ]
        for marker, atype, subj, lead, opp, due, status, owner, res in activities_spec:
            full_subj = subj
            CrmActivity.objects.get_or_create(
                subject=full_subj,
                defaults={
                    'activity_type': atype,
                    'lead': lead,
                    'opportunity': opp,
                    'due_date': due,
                    'status': status,
                    'assigned_to': owner,
                    'result': res,
                    'created_by': owner,
                },
            )

        self.stdout.write("  [I] CRM Leads (8), Opportunities (7), Activities (9) ready.")

    # ------------------------------------------------------------------
    # J. HR & Payroll
    # ------------------------------------------------------------------
    def _seed_hr_and_payroll(self, users, branches, today):
        hr = users['nhansu']
        kt = users['ketoan_th']
        ql = users['giamdoc']

        emps_spec = [
            ('NV0001', 'Nguyễn Quản Trị', 'IT', 'Trưởng phòng Công nghệ', '0989000001', 'quantri@g14tech.vn', users['quantri_ht'], branches['HN'], 'M', 0, date(2024, 3, 1), ContractType.INDEFINITE, Decimal('22000000'), Decimal('3000000'), 'ACTIVE'),
            ('NV0002', 'Trần Minh Quang', 'BQL', 'Tổng Giám đốc', '0989000002', 'giamdoc@g14tech.vn', users['giamdoc'], branches['HN'], 'M', 2, date(2023, 1, 10), ContractType.INDEFINITE, Decimal('40000000'), Decimal('6000000'), 'ACTIVE'),
            ('NV0003', 'Lê Quốc Khánh', 'BQL', 'Giám đốc Chi nhánh TP.HCM', '0989000003', 'quanly.hcm@g14tech.vn', users['ql_hcm'], branches['HCM'], 'M', 1, date(2024, 1, 15), ContractType.DEFINITE_3Y, Decimal('28000000'), Decimal('4000000'), 'ACTIVE'),
            ('NV0004', 'Phạm Minh Anh', 'KD', 'Chuyên viên Kinh doanh HN', '0989000004', 'minhanh.hn@g14tech.vn', users['bh_hn'], branches['HN'], 'F', 0, date(2025, 2, 1), ContractType.DEFINITE_1Y, Decimal('14000000'), Decimal('2000000'), 'ACTIVE'),
            ('NV0005', 'Hoàng Gia Bảo', 'KD', 'Chuyên viên Kinh doanh HCM', '0989000005', 'giabao.hcm@g14tech.vn', users['bh_hcm'], branches['HCM'], 'M', 1, date(2025, 3, 10), ContractType.DEFINITE_1Y, Decimal('14000000'), Decimal('2000000'), 'ACTIVE'),
            ('NV0006', 'Đặng Quốc Huy', 'KHO', 'Thủ kho Hà Nội', '0989000006', 'quochuy.hn@g14tech.vn', users['kho_hn'], branches['HN'], 'M', 1, date(2024, 6, 1), ContractType.DEFINITE_3Y, Decimal('12000000'), Decimal('1500000'), 'ACTIVE'),
            ('NV0007', 'Bùi Thanh Tùng', 'KHO', 'Nhân viên kho TP.HCM', '0989000007', 'thanhtung.hcm@g14tech.vn', users['kho_hcm'], branches['HCM'], 'M', 0, date(2026, 11, 1), ContractType.PROBATION, Decimal('10500000'), Decimal('1000000'), 'ACTIVE'),
            ('NV0008', 'Vũ Thu Hà', 'KT', 'Kế toán tổng hợp', '0989000008', 'thuha.kt@g14tech.vn', users['ketoan_th'], branches['HN'], 'F', 1, date(2024, 4, 15), ContractType.INDEFINITE, Decimal('18000000'), Decimal('2500000'), 'ACTIVE'),
            ('NV0009', 'Đỗ Ngọc Lan', 'HR', 'Trưởng nhóm Nhân sự', '0989000009', 'ngoclan.hr@g14tech.vn', users['nhansu'], branches['HN'], 'F', 0, date(2024, 5, 20), ContractType.DEFINITE_3Y, Decimal('19000000'), Decimal('2500000'), 'ACTIVE'),
            ('NV0010', 'Ngô Văn Cựu', 'KD', 'Cựu nhân viên bán hàng', '0989000010', 'cuu@g14.vn', None, branches['HN'], 'M', 0, date(2024, 2, 1), ContractType.DEFINITE_1Y, Decimal('12000000'), Decimal('1000000'), 'RESIGNED'),
        ]

        emps = {}
        for idx, (code, name, dept, pos, phone, email, user, branch, gender, deps, join_dt, ctype, base, allow, status) in enumerate(emps_spec, start=1):
            emp, created = Employee.objects.update_or_create(
                code=code,
                defaults={
                    'full_name': name,
                    'department': dept,
                    'position': pos,
                    'phone': phone,
                    'email': email,
                    'status': status,
                    'join_date': join_dt,
                    'user': user,
                    'branch': branch,
                    'gender': gender,
                    'dob': date(1990 + (idx % 9), (idx % 12) + 1, 10 + idx),
                    'address': 'Hà Nội' if branch.code == 'CN-HN' else 'TP. Hồ Chí Minh',
                    'id_card_number': f"00109{idx:07d}",
                    'id_card_date': date(2021, 5, 10),
                    'id_card_place': 'Cục CSQLHC về TTXH',
                    'tax_code': f"830000{idx:04d}",
                    'social_insurance_code': f"BHXH{idx:06d}",
                    'bank_account_number': f"190360000{idx:03d}",
                    'bank_name': 'Techcombank' if idx % 2 == 0 else 'Vietcombank',
                    'dependents_count': deps,
                    'created_by': hr,
                },
            )
            emps[code] = emp
            if not emp.contracts.exists():
                end_dt = None if ctype == ContractType.INDEFINITE else join_dt + timedelta(days=365 if ctype != ContractType.PROBATION else 60)
                create_labor_contract(
                    employee=emp,
                    contract_type=ctype,
                    start_date=join_dt,
                    end_date=end_dt,
                    base_salary=base,
                    allowance=allow,
                    insurance_salary=base,
                    position=pos,
                    branch=branch,
                    notes=f'Hợp đồng lao động chính thức ({code}).',
                    user=hr,
                )
            LeaveEntitlement.objects.get_or_create(
                employee=emp,
                year=today.year,
                defaults={
                    'total_days': Decimal('12.00'),
                    'used_days': Decimal('0.00'),
                    'remaining_days': Decimal('12.00'),
                    'created_by': hr,
                },
            )

        # History: 1 salary raise for NV0004, 1 resignation for NV0010
        if not emps['NV0004'].history_records.filter(decision_number='QD2026-TL01').exists():
            EmployeeHistory.objects.create(
                employee=emps['NV0004'],
                event_type=HistoryEventType.SALARY_CHANGE,
                event_date=date(2026, 7, 1),
                decision_number='QD2026-TL01',
                old_value='Lương CB 12,000,000 đ',
                new_value='Lương CB 14,000,000 đ',
                reason='Hoàn thành vượt chỉ tiêu doanh số 6 tháng đầu năm.',
                created_by=hr,
            )
        if not emps['NV0010'].history_records.filter(decision_number='QD2026-TV01').exists():
            resign_employee(
                emps['NV0010'],
                reason='Chuyển công tác sang đơn vị mới theo nguyện vọng cá nhân.',
                decision_number='QD2026-TV01',
                user=hr,
            )

        # Work Shifts
        shift_hc, _ = WorkShift.objects.update_or_create(
            code='CA-HC',
            defaults={'name': 'Ca Hành chính (8h00 - 17h30)', 'start_time': time(8, 0), 'end_time': time(17, 30), 'standard_work_units': Decimal('1.00'), 'is_active': True, 'created_by': hr},
        )
        shift_sang, _ = WorkShift.objects.update_or_create(
            code='CA-SANG',
            defaults={'name': 'Ca Sáng Showroom (8h00 - 12h00)', 'start_time': time(8, 0), 'end_time': time(12, 0), 'standard_work_units': Decimal('0.50'), 'is_active': True, 'created_by': hr},
        )
        WorkShift.objects.update_or_create(
            code='CA-CHIEU',
            defaults={'name': 'Ca Chiều Showroom (13h00 - 21h00)', 'start_time': time(13, 0), 'end_time': time(21, 0), 'standard_work_units': Decimal('1.00'), 'is_active': True, 'created_by': hr},
        )

        active_emps = [e for e in emps.values() if e.status == 'ACTIVE']

        # Schedules for current week (batch-checked for low latency on remote DB)
        sched_dates = [
            today + timedelta(days=offset)
            for offset in range(-2, 5)
            if (today + timedelta(days=offset)).weekday() != 6
        ]
        existing_scheds = set(
            WorkSchedule.objects.filter(
                employee__in=active_emps,
                date__in=sched_dates,
                shift=shift_hc,
            ).values_list('employee_id', 'date')
        )
        new_scheds = [
            WorkSchedule(employee=emp, date=d, shift=shift_hc, notes='Phân ca tuần mẫu', created_by=hr)
            for d in sched_dates
            for emp in active_emps
            if (emp.id, d) not in existing_scheds
        ]
        if new_scheds:
            WorkSchedule.objects.bulk_create(new_scheds, ignore_conflicts=True)

        # Attendance records for Nov 2026 & Dec 2026 (including today!)
        def seed_month_attendance(year, month, up_to_day):
            dates = [
                date(year, month, day)
                for day in range(1, up_to_day + 1)
                if date(year, month, day).weekday() != 6
            ]
            existing_att = set(
                AttendanceRecord.objects.filter(
                    employee__in=active_emps,
                    date__in=dates,
                    shift=shift_hc,
                ).values_list('employee_id', 'date')
            )
            to_create = []
            for d in dates:
                for emp in active_emps:
                    if (emp.id, d) in existing_att:
                        continue
                    status = AttendanceStatus.PRESENT
                    units = Decimal('1.00')
                    ci, co = time(8, 0), time(17, 30)
                    ot = Decimal('0.00')
                    note = ''
                    if emp.code == 'NV0006' and d == date(2026, 11, 10):
                        status, units, ci, note = AttendanceStatus.LATE_EARLY, Decimal('1.00'), time(8, 25), 'Đi muộn 25 phút do kẹt xe'
                    elif emp.code == 'NV0004' and d in (date(2026, 11, 12), date(2026, 11, 13)):
                        status, units, ci, co, note = AttendanceStatus.LEAVE_PAID, Decimal('1.00'), None, None, 'Nghỉ phép năm đã duyệt'
                    elif emp.code == 'NV0005' and d == date(2026, 11, 19):
                        status, units, ci, co, note = AttendanceStatus.LEAVE_UNPAID, Decimal('1.00'), None, None, 'Nghỉ việc riêng không lương'
                    elif emp.code == 'NV0007' and d == date(2026, 12, 16):
                        status, units, co, note = AttendanceStatus.HALF_DAY, Decimal('0.50'), time(12, 0), 'Làm nửa ngày sáng'
                    elif emp.code == 'NV0006' and d.weekday() == 5 and month == 11:
                        ot = Decimal('2.00')
                        note = 'Tăng ca kiểm kê cuối tuần'
                    elif emp.code == 'NV0004' and d == date(2026, 12, 18):
                        ot = Decimal('1.50')
                        note = 'Tăng ca xử lý đơn hàng cuối năm'

                    to_create.append(AttendanceRecord(
                        employee=emp,
                        date=d,
                        shift=shift_hc,
                        check_in=ci,
                        check_out=co,
                        work_units=units,
                        ot_hours=ot,
                        status=status,
                        notes=note,
                        recorded_by=hr,
                        created_by=hr,
                    ))
            if to_create:
                AttendanceRecord.objects.bulk_create(to_create, ignore_conflicts=True)

        seed_month_attendance(2026, 11, 30)
        seed_month_attendance(2026, 12, min(today.day, 31))

        # Two AttendanceAuditLog entries via update_attendance_manual
        att_edit_target = AttendanceRecord.objects.filter(
            employee=emps['NV0006'], date=date(2026, 11, 10), shift=shift_hc
        ).first()
        if att_edit_target and not att_edit_target.audit_logs.exists():
            update_attendance_manual(
                record=att_edit_target,
                new_work_units=Decimal('1.00'),
                new_status=AttendanceStatus.LATE_EARLY,
                reason='Cập nhật lại giờ vào thực tế theo xác nhận trưởng bộ phận kho.',
                new_check_in=time(8, 25),
                new_check_out=time(17, 45),
                new_ot_hours=Decimal('0.00'),
                notes='Đã đối chiếu camera cửa kho.',
                user=hr,
            )

        # Leave Requests (via submit_leave_request -> creates ApprovalRequest!)
        leaves_spec = [
            ('', emps['NV0004'], LeaveType.ANNUAL, date(2026, 11, 12), date(2026, 11, 13), Decimal('2.0'), 'Giải quyết việc gia đình tại quê nhà.', 'APPROVE'),
            ('', emps['NV0005'], LeaveType.UNPAID, date(2026, 11, 19), date(2026, 11, 19), Decimal('1.0'), 'Việc cá nhân đột xuất (không hưởng lương).', 'APPROVE'),
            ('', emps['NV0006'], LeaveType.ANNUAL, date(2026, 12, 30), date(2026, 12, 31), Decimal('2.0'), 'Xin nghỉ phép cuối năm đi khám sức khỏe định kỳ.', 'PENDING'),
            ('', emps['NV0008'], LeaveType.SICK, date(2026, 12, 30), date(2026, 12, 30), Decimal('1.0'), 'Xin nghỉ ốm có giấy xác nhận bệnh viện.', 'PENDING'),
            ('', emps['NV0007'], LeaveType.ANNUAL, date(2026, 12, 24), date(2026, 12, 26), Decimal('3.0'), 'Xin nghỉ du lịch cuối năm.', 'REJECT'),
        ]
        ct_leave = ContentType.objects.get_for_model(LeaveRequest)
        for marker, emp, ltype, s_dt, e_dt, days, reason, action in leaves_spec:
            full_reason = reason
            if LeaveRequest.objects.filter(employee=emp, start_date=s_dt, end_date=e_dt).exists():
                continue
            lv = submit_leave_request(
                employee=emp,
                leave_type=ltype,
                start_date=s_dt,
                end_date=e_dt,
                days_count=days,
                reason=full_reason,
                user=emp.user or hr,
            )
            app_req = ApprovalRequest.objects.filter(content_type=ct_leave, object_id=str(lv.pk)).first()
            if app_req:
                if action == 'APPROVE':
                    approve_request(app_req, user=ql, comment='Đồng ý phê duyệt đơn nghỉ phép.')
                elif action == 'REJECT':
                    reject_request(app_req, user=ql, comment='Đang mùa cao điểm kiểm kho cuối năm, chưa thể bố trí người thay.')

        # Monthly attendance summaries are computed by generate_payroll_period() below;
        # only compute directly if a payroll period already exists.

        # Payroll Periods across ALL 5 statuses:
        # 2026-08: PAID | 2026-09: LOCKED | 2026-10: APPROVED | 2026-11: PENDING | 2026-12: DRAFT
        payroll_plans = [
            (2026, 8, 'PAID'),
            (2026, 9, 'LOCKED'),
            (2026, 10, 'APPROVED'),
            (2026, 11, 'PENDING'),
            (2026, 12, 'DRAFT'),
        ]
        for year, month, target_status in payroll_plans:
            p_code = f"BL-{year:04d}-{month:02d}"
            if PayrollPeriod.objects.filter(code=p_code).exists():
                continue
            period = generate_payroll_period(
                year=year,
                month=month,
                standard_work_days=Decimal('26.0'),
                user=hr,
                notes=f'Bảng lương kỳ {month:02d}/{year} kỳ lương chính thức.',
            )
            if target_status in ('PENDING', 'APPROVED', 'LOCKED', 'PAID'):
                app_req = submit_payroll_for_approval(period, user=hr)
                if target_status in ('APPROVED', 'LOCKED', 'PAID'):
                    approve_request(app_req, user=kt, comment='Kế toán đã đối chiếu công, BHXH và thuế TNCN khớp.')
                    approve_request(app_req, user=ql, comment='Ban Giám đốc phê duyệt bảng lương.')
                    period.refresh_from_db()
                    if target_status in ('LOCKED', 'PAID'):
                        lock_payroll_period(period, user=ql)
                        if target_status == 'PAID':
                            disburse_payroll(period, payment_method=FinancePaymentMethod.BANK_TRANSFER, user=kt)

        self.stdout.write("  [J] HR Employees (10), Contracts, Shifts (3), Attendance, Leaves (5), Payroll (5 periods) ready.")

    # ------------------------------------------------------------------
    # K. DSS ForecastResults computed strictly from real historical sales
    # ------------------------------------------------------------------
    def _seed_dss_forecasts(self, products, today):
        from dss.services import get_monthly_sales_history

        def avg_sales(product, periods):
            hist = dict(get_monthly_sales_history(product, num_months=12))
            vals = [hist.get(p, 0) for p in periods]
            if any(hist.get(p) is not None for p in periods):
                return round(Decimal(str(sum(vals))) / Decimal(str(len(periods))), 2)
            return None

        created_cnt = 0
        for p_code in ['SP0001', 'SP0002', 'SP0003', 'SP0010', 'SP0012']:
            p = products[p_code]
            # Closed period 2026-11 forecast using SMA of 2026-08, 2026-09, 2026-10
            val_nov = avg_sales(p, ['2026-08', '2026-09', '2026-10'])
            if val_nov is not None and val_nov > 0:
                fr, _ = ForecastResult.objects.update_or_create(
                    product=p,
                    forecast_period='2026-11',
                    defaults={
                        'method': 'SMA_3M',
                        'forecasted_quantity': val_nov,
                    },
                )
                update_forecast_accuracy(fr)
                created_cnt += 1

            # Open period 2026-12 forecast using SMA of 2026-09, 2026-10, 2026-11
            val_dec = avg_sales(p, ['2026-09', '2026-10', '2026-11'])
            if val_dec is not None and val_dec > 0:
                ForecastResult.objects.update_or_create(
                    product=p,
                    forecast_period='2026-12',
                    defaults={
                        'method': 'SMA_3M',
                        'forecasted_quantity': val_dec,
                        'actual_quantity': None,
                        'error_rate': None,
                    },
                )
                created_cnt += 1

        self.stdout.write(f"  [K] DSS ForecastResults ({created_cnt}) computed from real sales history.")

    # ------------------------------------------------------------------
    # L. Sample login audit logs
    # ------------------------------------------------------------------
    def _seed_demo_audit_logs(self, users):
        if AuditLog.objects.filter(action='LOGIN', user__username='giamdoc').exists():
            return
        for uname in ['quantri_ht', 'giamdoc', 'bh_hn', 'kho_hn', 'ketoan_th', 'nhansu']:
            u = users[uname]
            AuditLog.objects.create(
                user=u,
                action='LOGIN',
                app_label='accounts',
                model_name='user',
                object_id=str(u.pk),
                object_repr=f"{u.username}",
                changes_json={'status': 'Đăng nhập hệ thống thành công', 'role': u.role},
                ip_address='127.0.0.1',
            )
