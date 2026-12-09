# TÀI LIỆU PHÂN TÍCH NGHIỆP VỤ & THIẾT KẾ HỆ THỐNG (AGENT 1)
**Dự án:** Quản lý Dự trù & Chi phí Phòng/Ban - Tổng Công ty Công nghiệp Sài Gòn - TNHH MTV (CNS)  
**Vai trò thực hiện:** `[AGENT 1 - BA & SYSTEM ARCHITECT]`  
**Trạng thái:** Chờ kiểm duyệt thiết kế (Mandatory Design Review Gate)

---

## 1. TỔNG QUAN NGHIỆP VỤ & KIẾN TRÚC 5 PHÂN HỆ

Hệ thống phục vụ quy trình khép kín từ lập kế hoạch ngân sách cuối năm (Tháng 10–12), phê duyệt 3 cấp, khóa số liệu ban hành, thực hiện mua sắm, đối soát tiết kiệm, cảnh báo tự động đến dự báo chuyển tiếp sang năm sau:

1. **Phân hệ 1 – Lập, Phê duyệt 3 Cấp & Ban hành Dự trù Chi phí Năm:**
   - Lập kế hoạch theo từng **Nhóm nghiệp vụ** (nhân viên chỉ nhập/sửa nhóm nghiệp vụ mình phụ trách).
   - Quy trình duyệt 3 cấp: `DRAFT` → `PENDING_DEPT_HEAD` → `PENDING_EXEC_APPROVAL` → `PUBLISHED` (hỗ trợ nhánh `REJECTED` trả về chỉnh sửa kèm lý do).
   - Khi đạt `PUBLISHED`, hệ thống **khóa cứng toàn bộ số liệu dự trù** (Read-only) và mở chức năng **đính kèm file PDF** văn bản đã ký duyệt chính thức.
   - Ghi nhận toàn bộ lịch sử thao tác vào `APPROVAL_LOGS`.

2. **Phân hệ 2 – Quản lý Thực hiện Mua sắm (Định kỳ & Đột xuất):**
   - Ghi nhận chi phí thực tế liên kết với 1 hạng mục thuộc Bản dự trù đã `PUBLISHED`.
   - Nếu khoản chi nằm ngoài dự trù, thay đổi phạm vi hoặc vượt định mức phân bổ/tổng dự trù, bắt buộc bật cờ **`Phát sinh / Thay đổi`** và nhập **`Lý do giải trình`**.

3. **Phân hệ 3 – Đối soát, Báo cáo Tiết kiệm & Cảnh báo Email:**
   - **Phạm vi xem:** Nhân viên xem tổng hợp chi phí của mình/nhóm phụ trách; Trưởng Phòng/Ban & Lãnh đạo TCT xem toàn đơn vị.
   - **Công thức đối soát & % Tiết kiệm (khi hạng mục đánh dấu hoàn thành):**
     - `Dư / Hụt = Dự_trù_ban_hành - Tổng_thực_chi` (Dương = Dư/Tiết kiệm, Âm = Hụt/Vượt dự trù).
     - `Tiền tiết kiệm = Dự_trù_ban_hành - Thực_chi_hoàn_thành`
     - `% Tiết kiệm = ((Dự_trù_ban_hành - Thực_chi_hoàn_thành) / Dự_trù_ban_hành) * 100%` *(Nếu `Dự_trù_ban_hành = 0`, `% Tiết kiệm = 0%` để tránh chia cho 0).*
   - **Cảnh báo Email tự động:**
     - Gửi ngay khi có sự kiện trình duyệt, phê duyệt, hoặc trả lại hồ sơ.
     - Gửi nhắc nhở trước hạn mua sắm/thanh toán theo phân bổ `Tháng 1..12` hoặc theo ngày hẹn của khoản chi đột xuất.

4. **Phân hệ 4 – Dự báo & Chuyển tiếp Dự trù Năm Kế tiếp:**
   - Cuối năm, tự động lọc và đề xuất danh sách hạng mục chuyển tiếp sang bản `DRAFT` của năm `N+1` dựa trên 2 tiêu chí:
     1. Hạng mục có `Loại hình = Thường xuyên / Gia hạn dịch vụ`.
     2. Hạng mục trong năm hiện tại `Chưa sử dụng` (Thực chi = 0) hoặc `Chưa hoàn thành`.

5. **Phân hệ 5 – Dashboard Đồ họa Trực quan (Gmail Material Design 3):**
   - Thẻ KPI: Tổng dự trù, Tổng thực chi, Dư/Hụt, Tổng phát sinh, % Tiết kiệm.
   - Biểu đồ cột kép: Kế hoạch vs Thực chi theo 12 tháng (T1–T12).
   - Biểu đồ tròn: Tỷ trọng chi phí theo Nhóm nghiệp vụ.
   - Thanh tiến độ giải ngân từng hạng mục & thanh tiến trình duyệt 3 cấp.

---

## 2. SƠ ĐỒ LUỒNG PHÊ DUYỆT 3 CẤP & NGHIỆP VỤ (MERMAID DIAGRAMS)

### 2.1. Sơ đồ trạng thái & Luồng phê duyệt 3 cấp (State & Approval Flow)

```mermaid
flowchart TD
    A["Bắt đầu lập dự trù (Tháng 10-12)"] --> B["DRAFT: Bản Dự thảo<br/>Nhân viên nhập liệu theo Nhóm nghiệp vụ"]
    B -->|"Bấm 'Gửi Trưởng Phòng/Ban kiểm tra'"| C["PENDING_DEPT_HEAD: Chờ duyệt cấp Phòng"]
    
    C -->|"Trưởng Phòng chọn 'Trả lại chỉnh sửa'<br/>(Bắt buộc nhập ghi chú)"| R1["REJECTED: Trả lại<br/>Ghi APPROVAL_LOGS + Gửi Email nhắc NV"]
    R1 -->|"Nhân viên chỉnh sửa lại số liệu"| B
    
    C -->|"Trưởng Phòng chọn 'Xác nhận & Trình Lãnh đạo TCT'"| D["PENDING_EXEC_APPROVAL: Chờ duyệt Lãnh đạo TCT"]
    
    D -->|"Lãnh đạo TCT trả lại chỉnh sửa<br/>(Bắt buộc nhập ghi chú)"| R2["REJECTED: Trả lại<br/>Ghi APPROVAL_LOGS + Gửi Email"]
    R2 -->|"Nhân viên chỉnh sửa & trình lại"| B
    
    D -->|"Lãnh đạo TCT chọn 'Duyệt Ban hành'"| E["PUBLISHED: Bản Ban hành Chính thức"]
    
    E --> F["Khóa cứng toàn bộ số liệu (is_locked = true)<br/>Read-only: Cấm sửa/xóa hạng mục"]
    E --> G["Cho phép Upload/Attach file PDF<br/>văn bản ký duyệt chính thức"]
    E --> H["Mở khóa Phân hệ 2: Ghi nhận Thực hiện Mua sắm"]
```

### 2.2. Sơ đồ luồng Thực hiện Mua sắm & Cảnh báo Email

```mermaid
flowchart LR
    P["Bản dự trù PUBLISHED"] --> M["Nhân viên tạo Phiếu Mua sắm Thực tế"]
    M --> K{"Kiểm tra khoản chi:<br/>Ngoài dự trù hoặc Vượt định mức?"}
    K -->|"Không (Trong định mức)"| S1["Lưu phiếu bình thường"]
    K -->|"Có"| S2["Bắt buộc tích 'Phát sinh / Thay đổi'<br/>+ Nhập Lý do giải trình"]
    S1 --> C["Cập nhật Thực chi & Tính Dư/Hụt/% Tiết kiệm"]
    S2 --> C
    C --> D["Cập nhật Dashboard & Báo cáo đối soát"]
```

---

## 3. THIẾT KẾ CƠ SỞ DỮ LIỆU (DATABASE SCHEMA)

Thiết kế dưới đây chuẩn hóa cho **SQLite** (và có thể ánh xạ 1-1 thành các Sheet/Tab nếu triển khai trên **Google Sheets**).

### 3.1. Sơ đồ quan hệ thực thể (ER Diagram)

```mermaid
erDiagram
    USERS ||--o{ BUDGET_ITEMS : "phụ trách"
    USERS ||--o{ APPROVAL_LOGS : "thực hiện"
    USERS ||--o{ EXPENSE_RECORDS : "tạo phiếu"
    BUSINESS_GROUPS ||--o{ BUDGET_ITEMS : "phân loại"
    BUDGET_PLANS ||--o{ BUDGET_ITEMS : "chứa"
    BUDGET_PLANS ||--o{ APPROVAL_LOGS : "lịch sử duyệt"
    BUDGET_PLANS ||--o{ ATTACHMENTS : "đính kèm PDF"
    BUDGET_ITEMS ||--o{ EXPENSE_RECORDS : "liên kết thực chi"
```

### 3.2. Chi tiết các bảng dữ liệu

#### 1. `USERS` (Tài khoản & Phân quyền)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | TEXT / INTEGER | PK | Mã định danh người dùng |
| `username` | TEXT | UNIQUE, NOT NULL | Tên đăng nhập / Email công vụ |
| `password_hash` | TEXT | NOT NULL | Mật khẩu băm (nếu dùng Python/SQLite) |
| `full_name` | TEXT | NOT NULL | Họ và tên |
| `role` | TEXT | NOT NULL | `STAFF`, `DEPT_HEAD`, `EXECUTIVE`, `ADMIN` |
| `department` | TEXT | NOT NULL | Phòng/Ban trực thuộc |
| `assigned_groups` | TEXT (JSON) | NULL | Danh sách `group_id` được phép nhập/sửa (dành cho `STAFF`) |
| `is_active` | INTEGER | DEFAULT 1 | Trạng thái hoạt động (1: Active, 0: Locked) |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Ngày tạo |

#### 2. `BUSINESS_GROUPS` (Danh mục Nhóm nghiệp vụ)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | TEXT | PK | Mã nhóm (VD: `CNTT`, `VPP`, `SUA_CHUA`, `THUE_DV`) |
| `name` | TEXT | NOT NULL | Tên nhóm nghiệp vụ |
| `description` | TEXT | NULL | Mô tả phạm vi |

#### 3. `BUDGET_PLANS` (Hồ sơ Dự trù Chi phí theo Năm)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | TEXT | PK | Mã hồ sơ (VD: `PLAN_2026`) |
| `plan_year` | INTEGER | UNIQUE, NOT NULL | Năm kế hoạch (VD: `2026`) |
| `title` | TEXT | NOT NULL | Tên kỳ dự trù |
| `status` | TEXT | NOT NULL | `DRAFT`, `PENDING_DEPT_HEAD`, `PENDING_EXEC_APPROVAL`, `PUBLISHED`, `REJECTED` |
| `is_locked` | INTEGER | DEFAULT 0 | `1` khi `PUBLISHED` (khóa cứng toàn bộ số liệu) |
| `published_at` | DATETIME | NULL | Thời điểm Lãnh đạo TCT duyệt ban hành |
| `published_by` | TEXT | FK -> `USERS.id` | Người duyệt ban hành |
| `created_by` | TEXT | FK -> `USERS.id` | Người khởi tạo |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Ngày tạo |
| `updated_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Ngày cập nhật cuối |

#### 4. `BUDGET_ITEMS` (Chi tiết Hạng mục Dự trù)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | TEXT | PK | ID nội bộ |
| `plan_id` | TEXT | FK -> `BUDGET_PLANS.id` | Thuộc hồ sơ dự trù năm nào |
| `item_code` | TEXT | NOT NULL | **Mã hạng mục** (VD: `HM-2026-001`) |
| `plan_year` | INTEGER | NOT NULL | **Năm kế hoạch** |
| `group_id` | TEXT | FK -> `BUSINESS_GROUPS.id` | **Nhóm nghiệp vụ** |
| `content` | TEXT | NOT NULL | **Nội dung mua sắm** |
| `item_type` | TEXT | NOT NULL | **Loại hình**: `RECURRING` (Thường xuyên/Gia hạn dịch vụ) \| `NEW` (Mua sắm mới) |
| `prev_year_cost` | REAL | DEFAULT 0 | **Chi phí năm trước** |
| `est_curr_year_cost` | REAL | DEFAULT 0 | **Ước chi phí năm nay** |
| `total_budget` | REAL | NOT NULL | **Tổng chi phí dự trù** (= tổng T1..T12) |
| `m01` .. `m12` | REAL | DEFAULT 0 | **Phân bổ chi tiết 12 tháng** (`m01` -> `m12`) |
| `owner_id` | TEXT | FK -> `USERS.id` | **Người phụ trách** |
| `completion_status` | TEXT | DEFAULT 'NOT_STARTED' | `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED` (dùng cho tính % tiết kiệm & dự báo năm sau) |
| `source_item_id` | TEXT | NULL | ID hạng mục năm trước nếu được chuyển tiếp từ Dự báo |

#### 5. `APPROVAL_LOGS` (Nhật ký Phê duyệt)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK AUTOINCREMENT | Mã log |
| `plan_id` | TEXT | FK -> `BUDGET_PLANS.id` | Hồ sơ dự trù |
| `action` | TEXT | NOT NULL | `SUBMIT`, `DEPT_APPROVE`, `DEPT_REJECT`, `EXEC_APPROVE`, `EXEC_REJECT` |
| `from_status` | TEXT | NOT NULL | Trạng thái trước |
| `to_status` | TEXT | NOT NULL | Trạng thái sau |
| `actor_id` | TEXT | FK -> `USERS.id` | Người thực hiện |
| `comment` | TEXT | NULL | Ghi chú / Lý do trả lại (bắt buộc khi Reject) |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Thời gian thực hiện |

#### 6. `ATTACHMENTS` (Lưu trữ File PDF Ban hành Chính thức)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | TEXT | PK | Mã file |
| `plan_id` | TEXT | FK -> `BUDGET_PLANS.id` | Hồ sơ dự trù đã `PUBLISHED` |
| `file_name` | TEXT | NOT NULL | Tên file PDF gốc |
| `file_path_or_url` | TEXT | NOT NULL | Đường dẫn file local hoặc Google Drive File ID/URL |
| `uploaded_by` | TEXT | FK -> `USERS.id` | Người tải lên |
| `uploaded_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Thời gian tải lên |

#### 7. `EXPENSE_RECORDS` (Quản lý Thực hiện Mua sắm Thực tế)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | TEXT | PK | Mã phiếu mua sắm |
| `budget_item_id` | TEXT | FK -> `BUDGET_ITEMS.id` | Liên kết hạng mục trong bản dự trù `PUBLISHED` |
| `expense_type` | TEXT | NOT NULL | `PERIODIC` (Định kỳ) \| `ADHOC` (Đột xuất) |
| `title` | TEXT | NOT NULL | Tên/Nội dung đợt mua sắm |
| `amount` | REAL | NOT NULL | Số tiền thực chi |
| `expense_date` | DATE | NOT NULL | Ngày thực hiện / thanh toán |
| `expense_month` | INTEGER | NOT NULL | Tháng thực hiện (1..12) |
| `due_date` | DATE | NULL | Hạn thanh toán/mua sắm (dùng cho cảnh báo trước hạn) |
| `is_variance` | INTEGER | DEFAULT 0 | Cờ **Phát sinh / Thay đổi** (`1`: Có, `0`: Không) |
| `variance_reason` | TEXT | NULL | **Lý do giải trình** (Bắt buộc nếu `is_variance = 1`) |
| `status` | TEXT | DEFAULT 'PENDING' | `PENDING`, `COMPLETED` |
| `created_by` | TEXT | FK -> `USERS.id` | Nhân viên tạo phiếu |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Thời gian tạo |

#### 8. `EMAIL_ALERTS_LOG` (Nhật ký Cảnh báo Email Tự động)
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK AUTOINCREMENT | Mã log |
| `alert_type` | TEXT | NOT NULL | `WORKFLOW_SUBMIT`, `WORKFLOW_REJECT`, `WORKFLOW_PUBLISH`, `DUE_SOON` |
| `ref_id` | TEXT | NOT NULL | ID hồ sơ hoặc ID hạng mục/phiếu chi |
| `recipient_email` | TEXT | NOT NULL | Email người nhận |
| `subject` | TEXT | NOT NULL | Tiêu đề email |
| `sent_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Thời điểm gửi |
| `status` | TEXT | NOT NULL | `SENT`, `FAILED` |

---

## 4. MA TRẬN PHÂN QUYỀN 4 VAI TRÒ (RBAC MATRIX)

| Chức năng / Phân hệ | `STAFF` (Nhân viên mua sắm) | `DEPT_HEAD` (Trưởng Phòng/Ban) | `EXECUTIVE` (Lãnh đạo TCT) | `ADMIN` (Quản trị hệ thống) |
| :--- | :---: | :---: | :---: | :---: |
| **1. Lập dự trù (`DRAFT` / `REJECTED`)** | Nhập/Sửa/Xóa hạng mục thuộc **Nhóm nghiệp vụ được phân công** | Xem toàn bộ; Có thể sửa trước khi trình (hoặc trả lại NV) | Chỉ xem | Không can thiệp số liệu nghiệp vụ |
| **2. Trình duyệt Cấp 1 (Gửi Trưởng Phòng)** | Có (với các hạng mục của mình) | — | — | — |
| **3. Duyệt Cấp 2 (Trưởng Phòng/Ban)** | — | **Xác nhận & Trình Lãnh đạo** hoặc **Trả lại (`REJECTED`)** | — | — |
| **4. Duyệt Cấp 3 (Lãnh đạo TCT)** | — | — | **Duyệt Ban hành (`PUBLISHED`)** hoặc **Trả lại (`REJECTED`)** | — |
| **5. Khóa dữ liệu & Upload PDF Ban hành** | Chỉ xem & tải PDF | Upload PDF sau khi `PUBLISHED` | Upload PDF sau khi `PUBLISHED` | Upload PDF (hỗ trợ văn thư) |
| **6. Tạo Phiếu Mua sắm Thực tế** | Tạo/Sửa phiếu cho hạng mục thuộc nhóm mình | Tạo/Xem toàn đơn vị | Chỉ xem | Chỉ xem |
| **7. Đối soát & Báo cáo Tiết kiệm** | Xem số liệu **của bản thân / nhóm mình** | Xem **toàn đơn vị** | Xem **toàn đơn vị** | Xem **toàn đơn vị** |
| **8. Lập Dự báo Dự trù Năm sau** | Đề xuất cho nhóm mình | Tạo & tổng hợp toàn đơn vị | Xem | Cấu hình |
| **9. Quản trị User, Nhóm nghiệp vụ & Email** | — | — | — | **Toàn quyền** |

---

## 5. CÔNG NGHỆ TRIỂN KHAI ĐÃ CHỌN (TECHNOLOGY STACK)

**Lựa chọn chính thức từ người dùng:** **Python (FastAPI) + SQLite + Web App (HTML/CSS/JS Material Design 3)**

- **Backend (Modular Architecture):** Python 3.11+, FastAPI, Uvicorn, SQLite3 (hoặc SQLAlchemy/aiosqlite), APScheduler (quét cảnh báo email định kỳ), `smtplib` (gửi email thông báo).
- **Cấu trúc module Backend dự kiến (mỗi phân hệ 1 file độc lập):**
  - `app/database.py`: Khởi tạo SQLite schema & seed dữ liệu mẫu.
  - `app/auth.py`: Xác thực JWT/Session & kiểm tra phân quyền 4 vai trò + `assigned_groups`.
  - `app/budget_module.py`: Phân hệ 1 – Lập dự trù, quản lý hạng mục, tính tổng T1..T12.
  - `app/workflow_module.py`: Phân hệ 1 – Luồng duyệt 3 cấp, ghi `APPROVAL_LOGS`, khóa cứng `PUBLISHED`, upload file PDF.
  - `app/expense_module.py`: Phân hệ 2 – Ghi nhận mua sắm thực tế, kiểm tra cờ `Phát sinh / Thay đổi` & giải trình.
  - `app/reconciliation_module.py`: Phân hệ 3 – Đối soát Dư/Hụt, tính Tiền tiết kiệm & `% Tiết kiệm`.
  - `app/alert_module.py`: Phân hệ 3 – Gửi email thông báo duyệt/trả lại & cảnh báo trước hạn tự động.
  - `app/forecast_module.py`: Phân hệ 4 – Dự báo & chuyển tiếp dự trù sang năm kế tiếp.
  - `app/dashboard_module.py`: Phân hệ 5 – Tổng hợp KPI, dữ liệu biểu đồ 12 tháng, tỷ trọng nhóm nghiệp vụ.
- **Frontend:** Web App chuẩn **Gmail Workspace Material Design 3** (nền `#F6F8FC`, menu trái thu gọn có nút hành động nổi, bảng dữ liệu mật độ cao căn phải số tiền, Chart.js / ApexCharts).
