# Kịch bản Demo G14 Management theo 7 phân hệ

## 1. Mục tiêu và phạm vi

Tài liệu này xây dựng kịch bản trình diễn theo **đúng 7 phân hệ nghiệp vụ trong báo cáo Word NHOM_14**. Tên phân hệ, mã FR và nội dung chức năng giữ nguyên; các Django app là mô-đun kỹ thuật triển khai FR, không được coi là phân hệ độc lập.

Danh mục trong mục 2.2 của prompt chứa **23 mã FR**, gồm `FR-01`, `FR-02`, `FR-03`, `FR-04`, `FR-05`, `FR-06`, `FR-07`, `FR-08`, `FR-09`, `FR-10`, `FR-11`, `FR-12`, `FR-13`, `FR-14`, `FR-15`, `FR-16`, `FR-17`, `FR-18`, `FR-19`, `FR-20`, `FR-21`, `FR-22`, `FR-23`. Vì yêu cầu đầu tiên nêu “19 mã FR” nhưng danh sách cụ thể có 23 mã, tài liệu này theo danh mục cụ thể và ghi nhận sự không nhất quán trong phần lưu ý nghiệm thu.

Không reset, flush, seed lại hoặc thay đổi dữ liệu staging khi thực hiện tài liệu này.

## 2. Hai mươi ba FR thuộc bảy phân hệ

| Phân hệ | Mã FR | Tên chức năng |
|---|---|---|
| PH1 | FR-01 | Tài khoản, phân quyền, phê duyệt đa cấp |
| PH1 | FR-10 | Nhật ký và truy vết |
| PH2 | FR-02 | Sản phẩm |
| PH2 | FR-03 | Khách hàng |
| PH2 | FR-04 | Nhà cung cấp |
| PH3 | FR-20 | Khách hàng tiềm năng - Lead |
| PH3 | FR-21 | Cơ hội bán hàng - Opportunity |
| PH3 | FR-22 | Hoạt động chăm sóc |
| PH3 | FR-23 | Chuyển đổi |
| PH3 | FR-05 | Bán hàng và thu tiền |
| PH3 | FR-11 | Serial/IMEI, bảo hành, đổi máy |
| PH4 | FR-17 | Đề nghị nhập hàng |
| PH4 | FR-16 | Hồ sơ, đánh giá nhà cung cấp |
| PH4 | FR-06 | Nhập hàng |
| PH4 | FR-07 | Kho và kiểm kê |
| PH4 | FR-12 | Đa kho, đa chi nhánh |
| PH5 | FR-14 | Sổ quỹ thu - chi |
| PH5 | FR-15 | Công nợ phải trả |
| PH6 | FR-09 | Báo cáo quản trị |
| PH6 | FR-18 | Dashboard, biên lợi nhuận |
| PH6 | FR-19 | Dự báo, gợi ý nhập, tối ưu ngân sách |
| PH7 | FR-08 | Hồ sơ nhân viên |
| PH7 | FR-13 | Hợp đồng, chấm công, lương |

## 3. Ánh xạ 7 phân hệ với Django app

| Phân hệ Word | App kỹ thuật |
|---|---|
| PH1 - Quản trị hệ thống và kiểm soát | `accounts`, `approvals`, `auditlog` |
| PH2 - Dữ liệu nền | `catalog` |
| PH3 - Khách hàng, bán hàng và hậu mãi | `crm`, `sales`, `devices`, `catalog` |
| PH4 - Mua hàng, kho và phân phối | `scm`, `purchasing`, `inventory`, `catalog`, `accounts` |
| PH5 - Tài chính, công nợ và dòng tiền | `finance`, `purchasing`, `sales`, `hr` |
| PH6 - Thông tin quản trị và phân tích | `reports`, `dss`, `crm`, `finance`, `inventory`, `sales`, `purchasing` |
| PH7 - Nhân sự và thu nhập | `hr`, `approvals`, `finance`, `sales` |

## 4. Bảng đối chiếu FR với source code

| Phân hệ | Mã FR | Chức năng theo Word | Mô-đun code thực hiện | URL chính | Trạng thái |
|---|---|---|---|---|---|
| PH1 | FR-01 | Tài khoản, phân quyền, phê duyệt đa cấp | `accounts`, `approvals` | `/accounts/login/`, `/accounts/users/`, `/approvals/workflows/`, `/approvals/pending/` | Đã triển khai và demo được |
| PH1 | FR-10 | Nhật ký và truy vết | `auditlog`, `auditlog.middleware`, `auditlog.services` | `/auditlog/`, `/auditlog/<id>/` | Đã triển khai và demo được |
| PH2 | FR-02 | Sản phẩm | `catalog` | `/catalog/products/`, `/catalog/products/create/` | Đã triển khai và demo được |
| PH2 | FR-03 | Khách hàng | `catalog`, `sales` | `/catalog/customers/`, `/catalog/customers/create/` | Đã triển khai và demo được |
| PH2 | FR-04 | Nhà cung cấp | `catalog`, `purchasing`, `scm` | `/catalog/suppliers/`, `/catalog/suppliers/create/` | Đã triển khai và demo được |
| PH3 | FR-20 | Khách hàng tiềm năng - Lead | `crm` | `/crm/leads/` | Đã triển khai và demo được |
| PH3 | FR-21 | Cơ hội bán hàng - Opportunity | `crm` | `/crm/opportunities/` | Đã triển khai và demo được |
| PH3 | FR-22 | Hoạt động chăm sóc | `crm` | `/crm/activities/` | Đã triển khai và demo được |
| PH3 | FR-23 | Chuyển đổi | `crm`, `sales`, `catalog` | `/crm/leads/<id>/convert/`, `/crm/opportunities/<id>/`, `/sales/<id>/` | Đã triển khai; cần kiểm chứng dữ liệu thực tế |
| PH3 | FR-05 | Bán hàng và thu tiền | `sales`, `inventory`, `finance` | `/sales/`, `/sales/create/`, `/sales/<id>/complete/`, `/sales/<id>/invoice/` | Đã triển khai và demo được |
| PH3 | FR-11 | Serial/IMEI, bảo hành, đổi máy | `devices`, `catalog`, `sales` | `/devices/`, `/devices/lookup/`, `/devices/warranty/` | Triển khai một phần: đổi máy 1-1, chưa có đổi trả thương mại hoàn tiền |
| PH4 | FR-17 | Đề nghị nhập hàng | `scm`, `approvals`, `purchasing` | `/scm/requests/`, `/scm/requests/create/`, `/approvals/pending/` | Đã triển khai và demo được |
| PH4 | FR-16 | Hồ sơ, đánh giá nhà cung cấp | `catalog`, `scm`, `purchasing` | `/catalog/suppliers/`, `/scm/suppliers/evaluation/` | Triển khai một phần: có hồ sơ, giá nhập, đánh giá; thiếu một số tiêu chí vận hành nâng cao |
| PH4 | FR-06 | Nhập hàng | `purchasing`, `inventory`, `devices`, `finance` | `/purchasing/`, `/purchasing/create/`, `/purchasing/<id>/complete/` | Đã triển khai và demo được |
| PH4 | FR-07 | Kho và kiểm kê | `inventory` | `/inventory/`, `/inventory/transactions/`, `/inventory/adjustments/` | Đã triển khai và demo được |
| PH4 | FR-12 | Đa kho, đa chi nhánh | `accounts`, `inventory`, `sales`, `purchasing` | `/inventory/`, lọc kho/chi nhánh | Triển khai một phần: có dữ liệu và scoping; chuyển kho có service nhưng chưa có màn hình thao tác đầy đủ |
| PH5 | FR-14 | Sổ quỹ thu - chi | `finance` | `/finance/ledger/`, `/finance/ledger/create-other/` | Đã triển khai và demo được |
| PH5 | FR-15 | Công nợ phải trả | `finance`, `purchasing` | `/finance/payables/`, `/finance/reconciliation/` | Đã triển khai và demo được |
| PH6 | FR-09 | Báo cáo quản trị | `reports` | `/reports/revenue/`, `/reports/inventory/`, `/reports/purchasing/`, `/reports/customers/`, `/reports/finance/` | Đã triển khai và demo được |
| PH6 | FR-18 | Dashboard, biên lợi nhuận | `reports`, `dss` | `/reports/`, `/dss/analytics/` | Đã triển khai; báo cáo theo chi nhánh cụ thể còn hạn chế |
| PH6 | FR-19 | Dự báo, gợi ý nhập, tối ưu ngân sách | `dss`, `scm` | `/dss/forecast/`, `/dss/suggestions/`, `/dss/optimizer/` | Đã triển khai; gợi ý không tự tạo phiếu nhập |
| PH7 | FR-08 | Hồ sơ nhân viên | `hr`, `accounts` | `/hr/`, `/hr/create/`, `/hr/<id>/` | Đã triển khai và demo được |
| PH7 | FR-13 | Hợp đồng, chấm công, lương | `hr`, `approvals`, `finance` | `/hr/payroll/`, `/hr/attendance/`, `/hr/leave/` | Đã triển khai; chi lương tạo bút toán sổ quỹ |

## 5. Tài khoản demo staging

Dữ liệu đọc staging ngày rà soát: 14 tài khoản, 15 hồ sơ nhân viên, 2 chi nhánh, 3 kho.

| Tài khoản | Vai trò | Phạm vi | Chi nhánh |
|---|---|---|---|
| `quantri_ht` | ADMIN | ALL | Toàn hệ thống |
| `giamdoc` | QL | ALL | CN-HN |
| `ql_hcm` | QL | BRANCH | CN-HCM |
| `bh_hn` | BH | PERSONAL | CN-HN |
| `bh_hcm` | BH | PERSONAL | CN-HCM |
| `kho_hn` | KHO | BRANCH | CN-HN |
| `kho_hcm` | KHO | BRANCH | CN-HCM |
| `ketoan_th` | KT | ALL | CN-HN |
| `nhansu` | HR | ALL | CN-HN |

Ngoài 9 tài khoản seed chuẩn, staging còn `admin`, `banhang`, `ketoan`, `kho`, `quanly` theo nhóm tài khoản legacy và vẫn hoạt động. Không đổi hoặc đặt mật khẩu tùy tiện.

Mật khẩu khởi tạo tài khoản chuẩn bởi `seed_demo_data` mặc định là `Demo@2026`, trừ trường mật khẩu staging đã được cấu hình bằng `DEMO_SEED_PASSWORD`. Nếu không chắc, dùng Quick Login staging hoặc xác nhận tài khoản bằng quản trị viên được cấp; không ghi mật khẩu vào URL hay tài liệu demo.

## 6. Dữ liệu chuẩn bị staging hiện có

Không cần seed lại. Dữ liệu thực tế đã có:

| Nhóm | Số lượng hiện tại |
|---|---|
| Chi nhánh | 2: `CN-HN`, `CN-HCM` |
| Kho | 3: `KHO-HN-01`, `KHO-HN-02`, `KHO-HCM-01` |
| Sản phẩm | 19 |
| Khách hàng | 15 |
| Nhà cung cấp | 9 |
| Lead | 8 |
| Opportunity | 7 |
| Hoạt động CRM | 9 |
| Đơn bán | 24 |
| Phiếu nhập | 11 |
| Đề nghị nhập | 8 |
| Phiếu kiểm kê | 4 |
| Giao dịch kho | 77 |
| Sổ quỹ | 34 |
| Công nợ phải trả | 9 |
| Serial/IMEI | 99 |
| Phiếu bảo hành | 6 |
| Chấm công | 450 |
| Đơn nghỉ phép | 5 |
| Kỳ lương | 5 |
| Dự báo | 11 |
| Yêu cầu phê duyệt | 14 |
| Nhật ký | 192 |

Sử dụng mã sản phẩm `SP0001`–`SP0019`, mã khái niệm mẫu `KH...`, `NCC...`, `DH...`, `PN...`, `DN...`, `NV...`, `CH...`, `BH...`, `KK...` nếu có trong danh sách; không tạo mã mới khi dữ liệu hiện có đã phù hợp.

## 7. PH1 – Quản trị hệ thống và kiểm soát

### FR-01 – Tài khoản, phân quyền, phê duyệt đa cấp

**Mục tiêu nghiệp vụ:** Kiểm soát truy cập theo vai trò, phạm vi dữ liệu và quy trình phê duyệt.

**Tài khoản:** `quantri_ht` quản trị, `giamdoc` duyệt, `ql_hcm` duyệt chi nhánh, `bh_hn`, `kho_hn`, `ketoan_th`, `nhansu` thử quyền.

**Đường dẫn:**
- `/accounts/login/`
- `/accounts/users/`
- `/accounts/users/create/`
- `/approvals/workflows/`
- `/approvals/pending/`

**Dữ liệu chuẩn bị:** Bất kỳ tài khoản demo còn active. Có workflow dược áp dụng cho đề nghị nhập, nghỉ phép và bảng lương.

**Các bước:**
1. Đăng nhập bằng vai trò cần kiểm tra.
2. Mở trang `/accounts/users/` bằng tài khoản quản trị.
3. Kiểm tra tên đăng nhập, vai trò, trạng thái active và phạm vi dữ liệu.
4. Đăng xuất, đăng nhập vai trò không đủ quyền và truy cập URL bị hạn chế.
5. Mở `/approvals/workflows/` để xem hoặc cấu hình cấp duyệt.
6. Mở `/approvals/pending/` để xem yêu cầu thuộc bước hiện tại.

**Kết quả mong đợi:** Không đủ quyền bị chặn; đúng vai trò truy cập; workflow hiển thị đúng bước; tài khoản khóa không đăng nhập.

**BR liên quan:** BR01 và quy tắc phân quyền hiện có trong decorators.

**Liên thông:** Mọi thao tác có thể được ghi ở AuditLog và ảnh hưởng SCM/HR/Finance.

### FR-10 – Nhật ký và truy vết

**Mục tiêu:** Trình bày lịch sử ai đã làm gì, lúc nào, trên đối tượng nào.

**Tài khoản:** `quantri_ht` hoặc `giamdoc`.

**Đường dẫn:** `/auditlog/`, `/auditlog/<id>/`

**Các bước:**
1. Thực hiện đăng nhập hoặc thao tác tạo/sửa/hoàn tất trước.
2. Mở `/auditlog/`.
3. Tìm theo người thực hiện, hành động, đối tượng.
4. Mở chi tiết một bản ghi quan trọng.

**Kết quả mong đợi:** Có action, người thực hiện, thời điểm, mô tả đối tượng và dữ liệu thay đổi.

**Liên thông:** Kết nối với tất cả FR khi thao tác ghi audit.

## 8. PH2 – Dữ liệu nền

### FR-02 – Sản phẩm

**Mục tiêu:** Quản lý danh mục sản phẩm, giá, nhóm hàng, quản lý Serial/IMEI và ngưỡng tồn.

**Tài khoản:** `quantri_ht` hoặc `giamdoc`.

**Đường dẫn:** `/catalog/products/`, `/catalog/products/create/`, `/catalog/products/<id>/edit/`.

**Thao tác:** Chọn một sản phẩm `SP0001` trở đi, xem chi tiết, sửa giá hoặc ngừng kinh doanh. Không tạo trùng mã.

**Kết quả:** Mã duy nhất; thay đổi không làm sai giao dịch cũ; cảnh báo tồn thấp hoạt động.

**Liên thông:** Sales, Purchasing, Inventory, DSS, Devices.

### FR-03 – Khách hàng

**Mục tiêu:** Tạo và truy vết khách hàng.

**Tài khoản:** `bh_hn`, `bh_hcm` hoặc `giamdoc`.

**Đường dẫn:** `/catalog/customers/`, `/catalog/customers/create/`, `/catalog/customers/<id>/`.

**Thao tác:** Tìm khách hàng theo tên/SĐT, mở chi tiết, xem đơn gần đây. Không tạo hai khách hàng trùng SĐT.

**Kết quả:** Hình ảnh khách hàng, số điện thoại duy nhất, lịch sử đơn đúng chi nhánh.

**Liên thông:** CRM, Sales, bảo hành.

### FR-04 – Nhà cung cấp

**Mục tiêu:** Quản lý nhà cung cấp và lịch sử mua.

**Tài khoản:** `kho_hn`, `ketoan_th`, `giamdoc`.

**Đường dẫn:** `/catalog/suppliers/`, `/catalog/suppliers/create/`, `/catalog/suppliers/<id>/`.

**Thao tác:** Tìm nhà cung cấp `NCC...`, xem phiếu nhập, công nợ, giá nhập.

**Kết quả:** Hồ sơ nhà cung cấp và lịch sử nhập liên tục, không trùng mã/SĐT.

**Liên thông:** Purchasing, SCM, Finance.

## 9. PH3 – Khách hàng, bán hàng và hậu mãi

### FR-20 – Khách hàng tiềm năng - Lead

**Tài khoản:** `bh_hn` hoặc `bh_hcm`.

**Đường dẫn:** `/crm/leads/`, `/crm/leads/create/`.

**Thao tác:** Tạo hoặc chọn Lead hiện có, phân công nhân viên, chọn nguồn, cập nhật trạng thái.

**Kết quả:** Lead có mã, chi nhánh, người phụ trách và trạng thái hợp lệ.

**Liên thông:** FR-21, FR-22.

### FR-21 – Cơ hội bán hàng - Opportunity

**Tài khoản:** `bh_hn`, `bh_hcm`, `giamdoc`.

**Đường dẫn:** `/crm/opportunities/`, `/crm/opportunities/create/`, `/crm/opportunities/<id>/`.

**Thao tác:** Chọn Lead hoặc khách hàng, nhập doanh thu dự kiến, xác suất, giai đoạn và người phụ trách.

**Kết quả:** Opportunity ở đúng giai đoạn và chi nhánh; xác suất tự đồng bộ khi chuyển Won.

**Liên thông:** FR-22, FR-23, FR-09.

### FR-22 – Hoạt động chăm sóc

**Tài khoản:** nhân viên BH hoặc QL.

**Đường dẫn:** `/crm/activities/`, `/crm/activities/create/`.

**Thao tác:** Chọn Lead hoặc Opportunity, ghi cuộc gọi/cuộc họp/email/báo giá, hạn và kết quả.

**Kết quả:** Hoạt động lưu đúng người phụ trách và thời hạn.

**Liên thông:** Opportunity, Lead, phễu CRM.

### FR-23 – Chuyển đổi

**Tài khoản:** `bh_hn` hoặc `giamdoc`.

**Đường dẫn:** `/crm/leads/<id>/convert/`, `/crm/opportunities/<id>/`.

**Thao tác:** Chuyển Lead thành Opportunity, sau đó chuyển Won để tạo Customer và đơn bán nháp.

**Kết quả:** Lead chuyển trạng thái CONVERTED; Opportunity giữ converted_order; lịch sử không bị xóa.

**Liên thông:** Sales, Catalog.

### FR-05 – Bán hàng và thu tiền

**Tài khoản:** `bh_hn` hoặc `bh_hcm`; `ketoan_th` kiểm tra.

**Đường dẫn:** `/sales/`, `/sales/create/`, `/sales/<id>/complete/`, `/sales/<id>/invoice/`.

**Thao tác:** Tạo đơn, chọn khách hàng/sản phẩm/IMEI, chọn thanh toán, hoàn tất và in hóa đơn.

**Kết quả:** Đơn nháp không ảnh hưởng tồn/doanh thu; hoàn tất trừ tồn, kích hoạt bảo hành và tạo sổ quỹ thu.

**BR:** BR04, BR08, BR11, BR13, BR17.

**Liên thông:** Inventory, Finance, Devices, HR hoa hồng, DSS.

### FR-11 – Serial/IMEI, bảo hành, đổi máy

**Tài khoản:** `kho_hn`, `bh_hn`, `giamdoc`.

**Đường dẫn:** `/devices/`, `/devices/lookup/`, `/devices/warranty/`.

**Thao tác:** Tra cứu IMEI/SĐT; mở phiếu bảo hành; resolve bằng sửa chữa hoặc thay thế.

**Kết quả:** Serial/Sản phẩm đúng trạng thái, bảo hành kích hoạt sau bán và lịch sử thay đổi rõ.

**Liên thông:** Sales, Inventory.

**Hạn chế:** Chưa có quy trình đổi trả thương mại hoàn tiền.

## 10. PH4 – Mua hàng, kho và phân phối

### FR-17 – Đề nghị nhập hàng

**Tài khoản:** `kho_hn` lập/gửi; `giamdoc` duyệt.

**Đường dẫn:** `/scm/requests/`, `/scm/requests/create/`, `/scm/requests/<id>/submit/`, `/scm/requests/<id>/approve/`, `/scm/requests/<id>/convert/`.

**Thao tác:** Lập đề nghị, gửi duyệt, duyệt/từ chối, chuyển sang phiếu nhập.

**Kết quả:** Chưa duyệt không chuyển; đã chuyển không tạo lặp; dữ liệu gắn nhà cung cấp/sản phẩm.

**Liên thông:** Purchasing, Inventory, Finance.

### FR-16 – Hồ sơ, đánh giá nhà cung cấp

**Tài khoản:** `giamdoc`, `kho_hn`, `ketoan_th`.

**Đường dẫn:** `/catalog/suppliers/`, `/scm/suppliers/evaluation/`.

**Thao tác:** Xem hồ sơ, lịch sử nhập, công nợ và kết quả đánh giá.

**Kết quả:** Dữ liệu hoàn tất nhập và giá nhập hỗ trợ so sánh nhà cung cấp.

**Hạn chế:** Một số tiêu chí hợp đồng hoặc EDI nâng cao chưa có.

### FR-06 – Nhập hàng

**Tài khoản:** `kho_hn` hoặc `kho_hcm`.

**Đường dẫn:** `/purchasing/`, `/purchasing/create/`, `/purchasing/<id>/complete/`.

**Thao tác:** Chọn nhà cung cấp/kho/sản phẩm, nhập Serial/IMEI nếu cần, hoàn tất phiếu.

**Kết quả:** Tồn tăng; công nợ duy nhất được tạo; Serial/IMEI không trùng.

**Liên thông:** Inventory, Finance, Devices, Approval.

### FR-07 – Kho và kiểm kê

**Tài khoản:** `kho_hn`/`kho_hcm`; `giamdoc` phê duyệt khác biệt lớn.

**Đường dẫn:** `/inventory/`, `/inventory/transactions/`, `/inventory/adjustments/`.

**Thao tác:** Xem tồn theo kho, lọc tồn thấp, lập phiếu kiểm kê, nhập thực tế và lý do.

**Kết quả:** Tồn hệ thống và thực tế; chênh lệch tạo điều chỉnh; giá trị chênh lệch được tính.

**Liên thông:** Purchasing, Sales, DSS.

### FR-12 – Đa kho, đa chi nhánh

**Tài khoản:** `giamdoc`, `ql_hcm`, `kho_hn`, `kho_hcm`.

**Đường dẫn:** `/inventory/` và bộ lọc chi nhánh/kho.

**Dữ liệu:** `CN-HN`, `CN-HCM`, `KHO-HN-01`, `KHO-HN-02`, `KHO-HCM-01`.

**Thao tác:** Lọc kho/chi nhánh, xem tồn theo phạm vi. Với chuyển kho qua service, dùng mã chứng từ seed có marker `CK202601`, `CK202602` để đối chiếu.

**Kết quả:** Tổng tồn công ty không thay đổi sau chuyển; Serial/IMEI đổi kho; không vượt quyền chi nhánh.

**Hạn chế:** Chưa có màn hình chuyển kho tự tạo đầy đủ cho người dùng; service chuyển kho đã có và được test.

## 11. PH5 – Tài chính, công nợ và dòng tiền

### FR-14 – Sổ quỹ thu - chi

**Tài khoản:** `ketoan_th`, `giamdoc`, `quantri_ht`.

**Đường dẫn:** `/finance/ledger/`, `/finance/ledger/create-other/`, `/finance/ledger/<id>/reverse/`.

**Thao tác:** Xem bút toán thu bán hàng; tạo thu/chi khác; đảo bút toán có lý do.

**Kết quả:** Không sửa/xóa trực tiếp bút toán; đảo tạo giao dịch đảo và bảo toàn lịch sử.

**Liên thông:** Sales, Purchase, Payroll.

### FR-15 – Công nợ phải trả

**Tài khoản:** `ketoan_th`, `giamdoc`.

**Đường dẫn:** `/finance/payables/`, `/finance/payables/<id>/pay/`, `/finance/reconciliation/`.

**Thao tác:** Mở công nợ phiếu nhập, xem hạn, thanh toán một phần/toàn phần.

**Kết quả:** Số còn nợ giảm đúng; không vượt số nợ; công nợ quá hạn có nhận diện.

**Liên thông:** Purchasing, Ledger.

## 12. PH6 – Thông tin quản trị và phân tích

### FR-09 – Báo cáo quản trị

**Tài khoản:** `giamdoc`, `ketoan_th`, `quantri_ht`.

**Đường dẫn:** `/reports/revenue/`, `/reports/inventory/`, `/reports/purchasing/`, `/reports/customers/`, `/reports/finance/`.

**Thao tác:** Lọc kỳ, xem bảng; đối chiếu số liệu đã hoàn tất.

**Kết quả:** Chỉ dữ liệu giao dịch hoàn tất/hợp lệ được báo cáo.

### FR-18 – Dashboard, biên lợi nhuận

**Tài khoản:** `giamdoc`, `ketoan_th`, `quantri_ht`.

**Đường dẫn:** `/reports/`, `/dss/analytics/`.

**Thao tác:** Mở dashboard, xem doanh thu, tồn, dòng tiền, công nợ và biên lợi nhuận theo sản phẩm.

**Kết quả:** KPI đúng dữ liệu live và không cộng đơn nháp/hủy.

**Hạn chế:** Báo cáo tổng hợp theo chi nhánh riêng vẫn cần mở rộng.

### FR-19 – Dự báo, gợi ý nhập, tối ưu ngân sách

**Tài khoản:** `giamdoc`, `ql_hcm`, `kho_hn`.

**Đường dẫn:** `/dss/forecast/`, `/dss/suggestions/`, `/dss/optimizer/`.

**Thao tác:** Mở dự báo, kiểm tra lịch sử ít nhất 3 kỳ; xem gợi ý nhập; nhập ngân sách và chạy tối ưu.

**Kết quả:** Thiếu đủ 3 kỳ sẽ không dự báo; gợi ý chỉ đề xuất, không tự tạo phiếu nhập.

**Liên thông:** SCM tạo đề nghị thủ công sau gợi ý.

## 13. PH7 – Nhân sự và thu nhập

### FR-08 – Hồ sơ nhân viên

**Tài khoản:** `nhansu`, `giamdoc`, `quantri_ht`.

**Đường dẫn:** `/hr/`, `/hr/create/`, `/hr/<id>/`, `/accounts/profile/`.

**Thao tác:** Mở hồ sơ; xem CCCD, thuế, BHXH, ngân hàng, người phụ thuộc, tài khoản liên kết; thực hiện điều chuyển nếu cần.

**Kết quả:** Hồ sơ liên kết tài khoản đúng; BHXH/lương chỉ quyền được xem có quyền.

**Liên thông:** Chấm công, Payroll.

### FR-13 – Hợp đồng, chấm công, lương

**Tài khoản:** `nhansu` tạo/gửi; `giamdoc` duyệt; `ketoan_th` chi lương; nhân viên xem phiếu lương.

**Đường dẫn:** `/hr/attendance/`, `/hr/leave/`, `/hr/payroll/`, `/hr/payroll/create/`, `/hr/my-payslips/`.

**Thao tác:** Tạo hợp đồng, chấm công/đơn nghỉ, tính bảng lương, gửi phê duyệt, khóa sổ, chi lương.

**Kết quả:** Lương có lương cơ bản, phụ cấp, hoa hồng, bảo hiểm, thuế TNCN và thực lĩnh; chi lương ghi sổ quỹ; Admin không mặc nhiên xem lương nếu không cấp quyền.

**Liên thông:** Sales hoa hồng, Approvals, Finance.

## 14. Sáu chuỗi nghiệp vụ liên thông

### Chuỗi 1 – Khách hàng – bán hàng – hậu mãi

**Sơ đồ:** Lead → Opportunity → Customer → SalesOrder → CashLedger → ProductItem warranty.

**Tài khoản:** BH, Kho, Kế toán.

**FR:** FR-20, FR-21, FR-22, FR-23, FR-05, FR-11.

**Thao tác:** Tạo Lead, chuyển Opportunity, tạo đơn, thanh toán/hoàn tất, tra cứu IMEI/bảo hành.

**Kiểm chứng:** Đơn, tồn, sổ quỹ, trạng thái bảo hành liên kết đúng.

### Chuỗi 2 – Nhu cầu – mua hàng – nhập kho – công nợ

**Sơ đồ:** DSS gợi ý → SCM đề nghị → Approval → PurchaseReceipt → InventoryTransaction → Payable.

**Tài khoản:** Kho, Giám đốc, Kế toán.

**FR:** FR-19, FR-17, FR-06, FR-07, FR-15.

**Thao tác:** Xem gợi ý, lập đề nghị, gửi duyệt, chuyển phiếu nhập, hoàn tất nhập.

**Kiểm chứng:** Tồn tăng, công nợ tồn đúng số tiền, không tạo phiếu nhập lặp.

### Chuỗi 3 – Kho – phân phối

**Sơ đồ:** Warehouse nguồn → Inventory transaction/service → Warehouse đích.

**Tài khoản:** Kho HCM/HN, Giám đốc.

**FR:** FR-07, FR-12.

**Thao tác:** Xem tồn từng kho, kiểm tra marker chuyển kho, theo dõi Serial/IMEI và tổng tồn.

**Kiểm chứng:** Tổng tồn công ty không đổi; tồn nguồn giảm; tồn đích tăng.

### Chuỗi 4 – Bán hàng – hoa hồng – lương

**Sơ đồ:** SalesOrder PAID → PayrollItem commission → Approval → Lock → CashLedger PAYMENT.

**Tài khoản:** BH, Nhân sự, Giám đốc, Kế toán.

**FR:** FR-05, FR-13.

**Thao tác:** Hoàn tất đơn đã thanh toán, tạo bảng lương tháng, kiểm tra hoa hồng, gửi duyệt, khóa, chi lương.

**Kiểm chứng:** Hoa hồng từ đơn PAID; lương thực lĩnh đúng công thức; sổ quỹ có chi.

### Chuỗi 5 – Dữ liệu – báo cáo – quyết định

**Sơ đồ:** Sales/Purchase/Inventory/Finance → Reports/DSS → Gợi ý/Optimizer.

**Tài khoản:** Giám đốc, Kế toán.

**FR:** FR-09, FR-18, FR-19.

**Thao tác:** Đối chiếu báo cáo bán hàng/tồn/tài chính, xem dashboard và DSS, nhập ngân sách.

**Kiểm chứng:** Số liệu dùng dữ liệu đã hoàn tất; gợi ý không tự tạo giao dịch.

### Chuỗi 6 – Kiểm soát xuyên suốt

**Sơ đồ:** Login/RBAC → Action → AuditLog/Approval → Reconciliation.

**Tài khoản:** Mọi vai trò.

**FR:** FR-01, FR-10, FR-14, FR-15.

**Thao tác:** Kiểm tra quyền, phê duyệt, đảo bút toán, xem audit và đối soát.

**Kiểm chứng:** Không sửa trực tiếp giao dịch đã ghi; mọi hành động quan trọng truy vết được.

## 15. Kịch bản kiểm tra phân quyền và kiểm soát

| Tình huống | Tài khoản | Kết quả mong đợi |
|---|---|---|
| Nhân viên BH truy cập sổ quỹ | `bh_hn` | Bị chặn |
| Kế toán tạo sản phẩm | `ketoan_th` | Bị chặn |
| Kế toán xem bảng lương | `ketoan_th` | Được xem nếu có quyền `can_view_payroll` |
| Admin xem bảng lương | `quantri_ht` | Chỉ xem nếu được cấp `can_view_payroll` |
| QL HCM xem dữ liệu HN | `ql_hcm` | Bị giới hạn theo chi nhánh |
| Kho xem dữ liệu HCM | `kho_hn` | Bị giới hạn theo chi nhánh |
| Tài khoản bị khóa | bất kỳ tài khoản active false | Không đăng nhập |

## 16. Các chức năng chưa thể demo hoặc triển khai một phần

| Hạng mục | Trạng thái | Lý do |
|---|---|---|
| Đổi trả thương mại hoàn tiền | Chưa triển khai | Có bảo hành đổi máy 1-1, chưa có quy trình hoàn tiền thương mại |
| Chuyển kho qua giao diện người dùng | Triển khai một phần | Service `transfer_stock` và test có; chưa có URL/form chuyên biệt |
| Báo cáo chi nhánh riêng trên Dashboard | Triển khai một phần | Có lọc chi nhánh/kho ở số màn hình nhưng chưa thống nhất dashboard |
| Công nợ phải thu khách hàng | Chưa triển khai | Chưa có model/quy trình công nợ khách hàng đầy đủ |
| Bán hàng online/cổng thanh toán | Chưa triển khai | Chưa có storefront/payment gateway |
| Giao vận/vận chuyển | Chưa triển khai | Chưa có shipment/carrier workflow |
| Double-entry GL | Chưa triển khai | Sổ quỹ/công nợ chưa thay thế kế toán tổng hợp |
| EDI nhà cung cấp | Chưa triển khai | Chưa có chuẩn tích hợp EDI |

## 17. Checklist nghiệm thu

- [ ] Đăng nhập đúng tài khoản và vai trò.
- [ ] Mở đủ 7 phân hệ theo menu nhưng giữ mã FR trong nội dung demo.
- [ ] Xem đủ 23 FR trong danh mục cụ thể.
- [ ] Kiểm tra tên hiển thị không còn username trong ngữ cảnh nghiệp vụ.
- [ ] Kiểm tra sales, purchasing, SCM, HR, finance, CRM, inventory hiển thị đúng tên Employee/User.
- [ ] Kiểm tra tài khoản không đủ quyền bị chặn.
- [ ] Hoàn tất ít nhất một đơn bán và đối chiếu tồn/sổ quỹ/bảo hành.
- [ ] Hoàn tất một phiếu nhập và đối chiếu tồn/công nợ.
- [ ] Chạy ít nhất một đề nghị SCM: gửi duyệt -> duyệt -> chuyển phiếu nhập.
- [ ] Kiểm tra kiểm kê và điều chỉnh tồn.
- [ ] Kiểm tra đối soát tài chính.
- [ ] Kiểm tra dự báo/gợi ý/optimizer không tự tạo phiếu nhập.
- [ ] Tạo hoặc trình bày một bảng lương; gửi duyết; khóa; chi lương; kiểm tra sổ quỹ.
- [ ] Mở audit log cho thao tác quan trọng.
- [ ] Đọc lại các trường hợp “triển khai một phần/chưa triển khai” và không trình bày như đã hoàn chỉnh.

## 18. Câu hỏi thống nhất với tài liệu Word

Mục yêu cầu ban đầu ghi “19 mã FR”, nhưng danh sách chức năng trong chính prompt có 23 mã FR duy nhất. Trước khi khóa bản nghiệm thu cuối, nên thống nhất với tài liệu Word:

1. Giữ danh sách 23 FR hiện có trong tài liệu này và giải thích nếu tài liệu Word gộp FR.
2. Hoặc cung cấp bảng 19 FR chính thức để chỉnh lại tài liệu.

Tài liệu này không tự suy đoán hoặc thay đổi mã FR để làm số lượng khớp con số 19.
