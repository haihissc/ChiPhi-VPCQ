# HỢP ĐỒNG GIAO TIẾP API (API_CONTRACT.md)
**Dự án:** Quản lý Dự trù & Chi phí Phòng/Ban - CNS  
**Phiên bản:** v1.0  
**Quy ước chung:**
- Mọi endpoint trả về JSON theo cấu trúc chuẩn:
  ```json
  {
    "success": true,
    "data": { ... },
    "message": "Thông báo kết quả",
    "error_code": null
  }
  ```
- **Mã lỗi chuẩn hóa (Error Codes):**
  - `401 UNAUTHORIZED`: Chưa đăng nhập hoặc token hết hạn.
  - `403 FORBIDDEN`: Không đủ quyền theo vai trò (`role`) hoặc sửa hạng mục không thuộc `assigned_groups` của nhân viên.
  - `404 NOT_FOUND`: Không tìm thấy hồ sơ/hạng mục.
  - `409 CONFLICT`: Trạng thái hồ sơ không hợp lệ cho hành động hiện tại (VD: Duyệt cấp 3 khi đang ở `DRAFT`).
  - `422 VALIDATION_ERROR`: Thiếu dữ liệu bắt buộc (VD: Trả lại hồ sơ không có lý do; tích `Phát sinh / Thay đổi` mà thiếu `variance_reason`).
  - `423 LOCKED`: Hồ sơ đã `PUBLISHED` (`is_locked = 1`), nghiêm cấm mọi thao tác thêm/sửa/xóa hạng mục dự trù.

*(Lưu ý: Nếu chọn triển khai Google Apps Script, các endpoint này sẽ được ánh xạ trực tiếp thành các hàm Public trong `api_router.gs` gọi qua `google.script.run` với cùng Payload & Response Schema).*

---

## 1. XÁC THỰC & NGƯỜI DÙNG (AUTH & USERS)

### `POST /api/auth/login`
- **Request:** `{ "username": "nva@cns.com.vn", "password": "..." }`
- **Response (`200`):**
  ```json
  {
    "success": true,
    "data": {
      "token": "jwt_or_session_token",
      "user": {
        "id": "U001",
        "full_name": "Nguyễn Văn A",
        "role": "STAFF",
        "department": "Văn phòng Cơ quan",
        "assigned_groups": ["CNTT", "VPP"]
      }
    }
  }
  ```

### `GET /api/users` *(Chỉ `ADMIN` hoặc dùng để chọn Người phụ trách)*
- **Response (`200`):** Danh sách user (ẩn `password_hash`).

### `POST /api/users` / `PUT /api/users/{id}` *(Chỉ `ADMIN`)*
- Tạo/cập nhật vai trò, phòng ban, `assigned_groups`.

---

## 2. QUẢN LÝ DỰ TRÙ & HẠNG MỤC (PHÂN HỆ 1)

### `GET /api/budgets?year=2026`
- Lấy thông tin `BUDGET_PLANS` theo năm + danh sách `BUDGET_ITEMS` (tự động lọc theo quyền xem, kèm `attachments` và tổng hợp sơ bộ).

### `POST /api/budgets`
- Khởi tạo hồ sơ dự trù năm mới ở trạng thái `DRAFT`.

### `POST /api/budgets/{plan_id}/items`
- **Quyền:** `STAFF` (chỉ được thêm `group_id` nằm trong `assigned_groups`), `DEPT_HEAD`.
- **Ràng buộc:** Trả về `423 LOCKED` nếu `plan.is_locked == 1` hoặc `status` không phải `DRAFT`/`REJECTED`.
- **Request:**
  ```json
  {
    "item_code": "HM-2026-001",
    "group_id": "CNTT",
    "content": "Gia hạn bản quyền Microsoft 365",
    "item_type": "RECURRING",
    "prev_year_cost": 120000000,
    "est_curr_year_cost": 120000000,
    "monthly_allocation": {
      "m01": 10000000, "m02": 10000000, "m03": 10000000, "m04": 10000000,
      "m05": 10000000, "m06": 10000000, "m07": 10000000, "m08": 10000000,
      "m09": 10000000, "m10": 10000000, "m11": 10000000, "m12": 10000000
    },
    "owner_id": "U001"
  }
  ```
- **Lưu ý Backend:** Tự động tính `total_budget = sum(m01..m12)` để đảm bảo nhất quán số liệu.

### `PUT /api/budgets/{plan_id}/items/{item_id}` & `DELETE /api/budgets/{plan_id}/items/{item_id}`
- **Ràng buộc:** Kiểm tra `plan.is_locked == 0`, `status IN ('DRAFT', 'REJECTED')`, và `STAFF` chỉ sửa/xóa hạng mục thuộc `assigned_groups` của mình (nếu sai trả về `403 FORBIDDEN`).

---

## 3. LUỒNG PHÊ DUYỆT 3 CẤP & KHÓA DỮ LIỆU (WORKFLOW)

### `POST /api/budgets/{plan_id}/submit` *(Bước 1 -> Bước 2)*
- **Quyền:** `STAFF` (hoặc `DEPT_HEAD`).
- **Chuyển trạng thái:** `DRAFT` / `REJECTED` -> `PENDING_DEPT_HEAD`.
- **Side effect:** Ghi `APPROVAL_LOGS` (`SUBMIT`), gửi Email thông báo cho `DEPT_HEAD`.

### `POST /api/budgets/{plan_id}/dept-review` *(Bước 2)*
- **Quyền:** `DEPT_HEAD`.
- **Request:**
  ```json
  {
    "decision": "APPROVE", 
    "comment": "Đã kiểm tra, kính trình Lãnh đạo TCT xem xét."
  }
  ```
  *(Nếu `"decision": "REJECT"`, bắt buộc `comment` không rỗng -> chuyển sang `REJECTED`; nếu `"APPROVE"` -> chuyển sang `PENDING_EXEC_APPROVAL`).*
- **Side effect:** Ghi `APPROVAL_LOGS`, gửi Email thông báo cho `EXECUTIVE` (nếu Approve) hoặc `STAFF` (nếu Reject).

### `POST /api/budgets/{plan_id}/exec-approve` *(Bước 3 -> Ban hành)*
- **Quyền:** `EXECUTIVE`.
- **Request:** `{ "decision": "APPROVE" | "REJECT", "comment": "..." }`
- **Side effect khi `APPROVE`:**
  - Chuyển `status = 'PUBLISHED'`.
  - Đặt **`is_locked = 1`**, `published_at = NOW()`, `published_by = current_user.id`.
  - Ghi `APPROVAL_LOGS`, gửi Email thông báo ban hành chính thức.

### `POST /api/budgets/{plan_id}/upload-pdf` *(Đính kèm văn bản ký duyệt)*
- **Quyền:** `DEPT_HEAD`, `EXECUTIVE`, `ADMIN`.
- **Ràng buộc:** Chỉ cho phép khi `plan.status == 'PUBLISHED'`. Chỉ nhận file `.pdf`.
- **Request:** `multipart/form-data` chứa `file`.
- **Response (`200`):** Thông tin bản ghi trong `ATTACHMENTS`.

### `GET /api/budgets/{plan_id}/logs`
- Trả về danh sách `APPROVAL_LOGS` sắp xếp theo thời gian giảm dần.

---

## 4. QUẢN LÝ THỰC HIỆN MUA SẮM (PHÂN HỆ 2)

### `GET /api/expenses?plan_year=2026&item_id=...`
- **Phân quyền:** `STAFF` chỉ thấy phiếu thuộc nhóm nghiệp vụ mình phụ trách (hoặc do mình tạo); `DEPT_HEAD`, `EXECUTIVE`, `ADMIN` thấy toàn bộ.

### `POST /api/expenses`
- **Quyền:** `STAFF`, `DEPT_HEAD`.
- **Ràng buộc:**
  - `budget_item_id` phải thuộc bản dự trù đã `PUBLISHED`.
  - Nếu `is_variance == true` (tích **Phát sinh / Thay đổi**), bắt buộc `variance_reason` không được để trống (lỗi `422`).
  - Backend cũng tự kiểm tra nếu `tổng thực chi + amount > total_budget` mà `is_variance == false` -> cảnh báo/yêu cầu bật cờ `Phát sinh / Thay đổi` và nhập giải trình.
- **Request:**
  ```json
  {
    "budget_item_id": "ITEM_001",
    "expense_type": "PERIODIC",
    "title": "Thanh toán Microsoft 365 Quý 1",
    "amount": 30000000,
    "expense_date": "2026-03-15",
    "due_date": "2026-03-20",
    "is_variance": false,
    "variance_reason": "",
    "mark_item_completed": false
  }
  ```

### `PATCH /api/budgets/items/{item_id}/complete`
- Đánh dấu hạng mục hoàn thành mua sắm (`completion_status = 'COMPLETED'`) để chốt số liệu **Tiền tiết kiệm** và **% Tiết kiệm**.

---

## 5. ĐỐI SOÁT, TIẾT KIỆM, DASHBOARD & DỰ BÁO (PHÂN HỆ 3, 4, 5)

### `GET /api/reports/reconciliation?year=2026`
- Trả về bảng đối soát từng hạng mục theo phạm vi quyền (`STAFF`: của mình/nhóm mình; `DEPT_HEAD`/`EXECUTIVE`: toàn đơn vị):
  - `total_budget` (Dự trù ban hành)
  - `total_actual` (Tổng thực chi)
  - `variance_amount` (Số tiền phát sinh)
  - `balance` (`Dư` nếu > 0, `Hụt` nếu < 0)
  - `saving_amount` & `saving_percent` (tính cho hạng mục `COMPLETED`)

### `GET /api/dashboard/summary?year=2026`
- Trả về dữ liệu tổng hợp cho Dashboard Material Design 3:
  - `kpi`: `{ total_budget, total_actual, balance, total_variance, avg_saving_percent }`
  - `monthly_chart`: Mảng 12 phần tử `{ month: 1..12, planned, actual }`
  - `group_chart`: Mảng theo nhóm nghiệp vụ `{ group_id, group_name, planned, actual }`
  - `items_progress`: Tiến độ giải ngân từng hạng mục.

### `GET /api/budgets/forecast?from_year=2026`
- **Phân hệ 4:** Tự động lọc từ năm `from_year` các hạng mục thỏa mãn 1 trong 2 điều kiện:
  1. `item_type == 'RECURRING'` (Thường xuyên / Gia hạn dịch vụ).
  2. `completion_status != 'COMPLETED'` hoặc `total_actual == 0` (Chưa sử dụng hoặc chưa hoàn thành).
- **Response (`200`):** Danh sách hạng mục đề xuất chuyển tiếp kèm lý do đề xuất (`"Thường xuyên/Gia hạn"` hoặc `"Chưa hoàn thành/Chưa sử dụng"`).

### `POST /api/budgets/forecast/apply`
- Tạo bản `DRAFT` cho năm `from_year + 1` từ danh sách hạng mục được người dùng chọn chuyển tiếp.

### `POST /api/alerts/check-due`
- Quét các hạng mục có phân bổ theo tháng sắp đến hạn hoặc phiếu chi đột xuất sắp tới `due_date`, gửi email nhắc nhở và ghi nhận vào `EMAIL_ALERTS_LOG` (chống gửi trùng lặp trong ngày).
