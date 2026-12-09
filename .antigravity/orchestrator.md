\# ANTIGRAVITY MASTER ORCHESTRATOR CONFIGURATION



\## 1. THÔNG TIN TIẾN TRÌNH

\- Dự án: Auto-Generated Management System Pipeline

\- Bộ nhớ ngữ cảnh: Dựa trên tệp tin (File-based Handshake)

\- Giới hạn vòng lặp tự sửa lỗi (Max Self-Healing Loop): 3 vòng



\## 2. QUY TRÌNH THỰC THI (PIPELINE EXECUTION)



\### BƯỚC 1: XÁC ĐỊNH NGHIỆP VỤ (BA PHASE)

\- Kích hoạt: `.antigravity/agents/01\_ba.md`

\- Đọc: `PROJECT\_BRIEF.md`

\- Hành động: Phân tích nghiệp vụ, lập User Stories và Acceptance Criteria.

\- Tạo tệp: `docs/01\_PRD.md`

\- Điều kiện tiếp tục: Tệp `docs/01\_PRD.md` được ghi nhận hoàn tất.



\### BƯỚC 2: THIẾT KẾ GIẢI PHÁP \& SƠ ĐỒ (ARCHITECTURE PHASE)

\- Kích hoạt: `.antigravity/agents/02\_architect.md`

\- Đọc: `docs/01\_PRD.md`

\- Hành động: Lập kiến trúc hệ thống, vẽ sơ đồ Mermaid, định nghĩa API Endpoints.

\- Tạo tệp: `docs/02\_ARCHITECTURE.md`

\- Điều kiện tiếp tục: Tệp `docs/02\_ARCHITECTURE.md` được ghi nhận hoàn tất.



\### BƯỚC 3: DỮ LIỆU, BẢO MẬT \& THIẾT KẾ GIAO DIỆN (PARALLEL DESIGN)

Thực thi đồng thời hai Agent:

1\. Agent Dữ liệu \& Phân quyền:

&#x20;  - Kích hoạt: `.antigravity/agents/03\_data\_auth.md`

&#x20;  - Đọc: `docs/02\_ARCHITECTURE.md`

&#x20;  - Tạo tệp: `docs/03\_SCHEMA\_RBAC.md`

2\. Agent UI/UX:

&#x20;  - Kích hoạt: `.antigravity/agents/04\_uiux.md`

&#x20;  - Đọc: `docs/02\_ARCHITECTURE.md`

&#x20;  - Tạo tệp: `docs/04\_UIUX\_TOKENS.md`

\- Điều kiện tiếp tục: Cả hai tệp `03\_SCHEMA\_RBAC.md` và `04\_UIUX\_TOKENS.md` đã sẵn sàng.



\### BƯỚC 4: LẬP TRÌNH BACKEND (BACKEND BUILD)

\- Kích hoạt: `.antigravity/agents/05\_backend.md`

\- Đọc: `docs/02\_ARCHITECTURE.md`, `docs/03\_SCHEMA\_RBAC.md`

\- Hành động: Viết mã nguồn Google Apps Script, xử lý API và phân quyền.

\- Tạo tệp: Lưu toàn bộ mã nguồn vào `src/backend/`

\- Điều kiện tiếp tục: Thư mục `src/backend/` đã có mã nguồn hoạt động.



\### BƯỚC 5: LẬP TRÌNH GIAO DIỆN WEB \& MOBILE (CLIENT BUILD)

\- Kích hoạt: `.antigravity/agents/06\_client.md`

\- Đọc: `docs/04\_UIUX\_TOKENS.md`, `docs/02\_ARCHITECTURE.md`

\- Hành động: Viết mã nguồn giao diện Web Material Design 3 và ứng dụng di động.

\- Tạo tệp: Lưu toàn bộ mã nguồn vào `src/client/`

\- Điều kiện tiếp tục: Thư mục `src/client/` đã có mã nguồn hoàn chỉnh.



\### BƯỚC 6: VÒNG LẶP KIỂM THỬ VÀ TỰ SỬA LỖI (RECURSIVE QA LOOP)

\- Kích hoạt: `.antigravity/agents/07\_qa.md`

\- Đọc: `docs/01\_PRD.md`, `src/backend/`, `src/client/`

\- Hành động: Kiểm thử toàn diện và xuất file `docs/QA\_REPORT.json`



\- ĐIỀU KIỆN ĐIỀU HƯỚNG (DECISION TREE):

&#x20; \* TRƯỜNG HỢP 1: `status` == "FAIL" và `loop\_iteration` <= 3:

&#x20;   - Nếu `target\_agent` == "ANTIGRAVITY\_BACKEND\_ENGINEER": 

&#x20;     + Kích hoạt lại `.antigravity/agents/05\_backend.md` với đầu vào là lỗi trong `docs/QA\_REPORT.json`.

&#x20;     + Cập nhật lại mã nguồn trong `src/backend/`.

&#x20;   - Nếu `target\_agent` == "ANTIGRAVITY\_CLIENT\_ENGINEER": 

&#x20;     + Kích hoạt lại `.antigravity/agents/06\_client.md` với đầu vào là lỗi trong `docs/QA\_REPORT.json`.

&#x20;     + Cập nhật lại mã nguồn trong `src/client/`.

&#x20;   - Sau khi Agent sửa xong, tự động gọi lại BƯỚC 6 (`07\_qa.md`) để kiểm tra lại.

&#x20; 

&#x20; \* TRƯỜNG HỢP 2: `status` == "PASS":

&#x20;   - Thông báo: "DỰ ÁN ĐÃ HOÀN TẤT VÀ VƯỢT QUA TOÀN BỘ KIỂM THỬ".

&#x20;   - Tiến hành đóng gói mã nguồn tại thư mục `src/`.

