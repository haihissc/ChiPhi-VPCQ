# Hệ thống Quản lý Dự trù & Chi phí Phòng/Ban - CNS

Ứng dụng Web App kiến trúc **Modular Python (FastAPI) + SQLite**, giao diện **Gmail Workspace Material Design 3**.

## 1. Cấu trúc Dự án (Modular Architecture)

- `app/database.py` — Khởi tạo SQLite schema (8 bảng) & dữ liệu mẫu CNS.
- `app/auth.py` — Xác thực Bearer Token & kiểm tra phân quyền 4 vai trò (`STAFF`, `DEPT_HEAD`, `EXECUTIVE`, `ADMIN`) + nhóm nghiệp vụ.
- `app/budget_module.py` — **Phân hệ 1A:** Lập dự trù, quản lý hạng mục, tính tổng T1..T12, kiểm tra khóa dữ liệu.
- `app/workflow_module.py` — **Phân hệ 1B:** Luồng duyệt 3 cấp (`DRAFT` → `PENDING_DEPT_HEAD` → `PENDING_EXEC_APPROVAL` → `PUBLISHED`), `APPROVAL_LOGS`, khóa cứng & upload PDF.
- `app/expense_module.py` — **Phân hệ 2:** Ghi nhận chi phí thực tế, kiểm tra cờ `Phát sinh / Thay đổi` & giải trình.
- `app/reconciliation_module.py` — **Phân hệ 3A:** Đối soát Dư/Hụt, tính Tiền tiết kiệm & `% Tiết kiệm`.
- `app/alert_module.py` — **Phân hệ 3B:** Gửi email thông báo duyệt/trả về & cảnh báo trước hạn tự động.
- `app/forecast_module.py` — **Phân hệ 4:** Dự báo & chuyển tiếp hạng mục sang năm kế tiếp.
- `app/dashboard_module.py` — **Phân hệ 5:** Tổng hợp KPI, biểu đồ 12 tháng, tỷ trọng nhóm nghiệp vụ.
- `app/main.py` — FastAPI server & static hosting cho `frontend/`.
- `frontend/` — Giao diện Web App chuẩn Gmail Material Design 3 (`index.html`, `styles.css`, `app.js`).
- `tests/test_cns_system.py` — Bộ kiểm thử tự động QA & Bảo mật phân quyền.

## 2. Hướng dẫn Cài đặt & Chạy Hệ thống

Yêu cầu **Python 3.11+**:

```powershell
# 1. Cài đặt thư viện
pip install -r requirements.txt

# 2. Chạy server Web App
uvicorn app.main:app --reload --port 8000
```

Mở trình duyệt tại: `http://localhost:8000`

### Tài khoản Demo (Mật khẩu chung: `123456`)
- **Nhân viên CNTT & Thuê DV:** `staff_cntt@cns.com.vn`
- **Nhân viên VPP & Sửa chữa:** `staff_vpp@cns.com.vn`
- **Trưởng Phòng/Ban:** `dept_head@cns.com.vn`
- **Lãnh đạo TCT:** `exec@cns.com.vn`
- **Quản trị viên:** `admin@cns.com.vn`

## 3. Chạy Kiểm thử Tự động (QA & Security)

```powershell
pytest -v
```
