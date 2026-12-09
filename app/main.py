"""Main FastAPI Application: Routes, Exception Handlers, Static Frontend Hosting."""

import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.alert_module import check_and_send_due_alerts, list_alert_logs
from app.auth import authenticate_user, get_current_user, require_roles
from app.budget_module import (
    add_budget_item,
    create_budget_plan,
    delete_budget_item,
    get_budget_plan_by_year,
    list_business_groups,
    update_budget_item,
)
from app.dashboard_module import get_dashboard_summary
from app.database import get_db, hash_password, init_db
from app.expense_module import create_expense_record, list_expenses, mark_item_completed
from app.forecast_module import apply_forecast_to_next_year, generate_next_year_forecast
from app.reconciliation_module import get_reconciliation_report
from app.workflow_module import (
    dept_head_review,
    executive_approve,
    get_approval_logs,
    submit_plan_to_dept_head,
    upload_published_pdf,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(seed=True)
    yield


app = FastAPI(
    title="CNS Budget & Expense Management API",
    version="1.0.0",
    lifespan=lifespan,
)


def ok(data: Any = None, message: str = "Thành công") -> Dict[str, Any]:
    return {"success": True, "data": data, "message": message, "error_code": None}


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    code_map = {
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        423: "LOCKED",
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "data": None,
            "message": exc.detail,
            "error_code": code_map.get(exc.status_code, f"HTTP_{exc.status_code}"),
        },
    )


# --- Pydantic Schemas ---
class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str = "123456"
    full_name: str
    role: str
    department: str = "Văn phòng Cơ quan"
    assigned_groups: List[str] = Field(default_factory=list)


class CreatePlanRequest(BaseModel):
    plan_year: int
    title: str


class BudgetItemRequest(BaseModel):
    item_code: str
    group_id: str
    content: str
    item_type: str = "RECURRING"
    prev_year_cost: float = 0
    est_curr_year_cost: float = 0
    monthly_allocation: Dict[str, float] = Field(default_factory=dict)
    owner_id: Optional[str] = None


class WorkflowActionRequest(BaseModel):
    decision: str = "APPROVE"
    comment: str = ""


class SubmitRequest(BaseModel):
    comment: str = ""


class CreateExpenseRequest(BaseModel):
    budget_item_id: str
    expense_type: str = "PERIODIC"
    title: str
    amount: float
    expense_date: str
    due_date: Optional[str] = None
    is_variance: bool = False
    variance_reason: str = ""
    mark_item_completed: bool = False


class ForecastApplyRequest(BaseModel):
    from_year: int
    selected_item_ids: List[str]


# --- Auth & Users ---
@app.post("/api/auth/login")
def api_login(req: LoginRequest):
    return ok(authenticate_user(req.username, req.password), "Đăng nhập thành công")


@app.get("/api/auth/me")
def api_me(user: Dict[str, Any] = Depends(get_current_user)):
    return ok(user)


@app.get("/api/users")
def api_list_users(_user: Dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, username, full_name, role, department, assigned_groups, is_active FROM USERS ORDER BY id ASC"
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["assigned_groups"] = json.loads(d["assigned_groups"] or "[]")
        d["is_active"] = bool(d["is_active"])
        result.append(d)
    return ok(result)


@app.post("/api/users")
def api_create_user(req: CreateUserRequest, _admin: Dict[str, Any] = Depends(require_roles(["ADMIN"]))):
    uid = f"U{uuid.uuid4().hex[:5].upper()}"
    with get_db() as conn:
        dup = conn.execute("SELECT id FROM USERS WHERE username = ?", (req.username,)).fetchone()
        if dup:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username đã tồn tại.")
        conn.execute(
            """
            INSERT INTO USERS (id, username, password_hash, full_name, role, department, assigned_groups)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                req.username,
                hash_password(req.password),
                req.full_name,
                req.role,
                req.department,
                json.dumps(req.assigned_groups),
            ),
        )
    return ok({"id": uid, "username": req.username}, "Tạo người dùng thành công")


@app.get("/api/business-groups")
def api_business_groups(_user: Dict[str, Any] = Depends(get_current_user)):
    return ok(list_business_groups())


# --- Module 1: Budgets & Items ---
@app.get("/api/budgets")
def api_get_budget(year: int = 2026, user: Dict[str, Any] = Depends(get_current_user)):
    return ok(get_budget_plan_by_year(year, user))


@app.post("/api/budgets")
def api_create_budget(req: CreatePlanRequest, user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD", "ADMIN"]))):
    return ok(create_budget_plan(req.plan_year, req.title, user), "Tạo hồ sơ dự trù thành công")


@app.post("/api/budgets/{plan_id}/items")
def api_add_item(
    plan_id: str,
    req: BudgetItemRequest,
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD"])),
):
    return ok(add_budget_item(plan_id, req.model_dump(), user), "Thêm hạng mục dự trù thành công")


@app.put("/api/budgets/{plan_id}/items/{item_id}")
def api_update_item(
    plan_id: str,
    item_id: str,
    req: BudgetItemRequest,
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD"])),
):
    return ok(update_budget_item(plan_id, item_id, req.model_dump(), user), "Cập nhật hạng mục thành công")


@app.delete("/api/budgets/{plan_id}/items/{item_id}")
def api_delete_item(
    plan_id: str,
    item_id: str,
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD"])),
):
    return ok(delete_budget_item(plan_id, item_id, user), "Đã xóa hạng mục")


# --- Module 1B: 3-Tier Workflow & PDF Attachment ---
@app.post("/api/budgets/{plan_id}/submit")
def api_submit_plan(
    plan_id: str,
    req: SubmitRequest = SubmitRequest(),
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD"])),
):
    return ok(submit_plan_to_dept_head(plan_id, user, req.comment), "Đã trình Trưởng Phòng/Ban kiểm tra")


@app.post("/api/budgets/{plan_id}/dept-review")
def api_dept_review(
    plan_id: str,
    req: WorkflowActionRequest,
    user: Dict[str, Any] = Depends(require_roles(["DEPT_HEAD"])),
):
    return ok(dept_head_review(plan_id, req.decision, req.comment, user), "Đã xử lý duyệt cấp Phòng/Ban")


@app.post("/api/budgets/{plan_id}/exec-approve")
def api_exec_approve(
    plan_id: str,
    req: WorkflowActionRequest,
    user: Dict[str, Any] = Depends(require_roles(["EXECUTIVE"])),
):
    return ok(executive_approve(plan_id, req.decision, req.comment, user), "Đã xử lý duyệt cấp Lãnh đạo TCT")


@app.post("/api/budgets/{plan_id}/upload-pdf")
async def api_upload_pdf(
    plan_id: str,
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(require_roles(["DEPT_HEAD", "EXECUTIVE", "ADMIN"])),
):
    return ok(await upload_published_pdf(plan_id, file, user), "Đính kèm văn bản PDF thành công")


@app.get("/api/attachments/{att_id}/download")
def api_download_pdf(att_id: str, _user: Dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        att = conn.execute("SELECT * FROM ATTACHMENTS WHERE id = ?", (att_id,)).fetchone()
    if not att or not Path(att["file_path_or_url"]).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy file đính kèm.")
    return FileResponse(att["file_path_or_url"], media_type="application/pdf", filename=att["file_name"])


@app.get("/api/budgets/{plan_id}/logs")
def api_approval_logs(plan_id: str, _user: Dict[str, Any] = Depends(get_current_user)):
    return ok(get_approval_logs(plan_id))


# --- Module 2: Expenses ---
@app.get("/api/expenses")
def api_list_expenses(
    plan_year: int = 2026,
    item_id: Optional[str] = None,
    user: Dict[str, Any] = Depends(get_current_user),
):
    return ok(list_expenses(user, plan_year, item_id))


@app.post("/api/expenses")
def api_create_expense(
    req: CreateExpenseRequest,
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD"])),
):
    return ok(create_expense_record(req.model_dump(), user), "Ghi nhận chi phí mua sắm thành công")


@app.patch("/api/budgets/items/{item_id}/complete")
def api_complete_item(
    item_id: str,
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD"])),
):
    return ok(mark_item_completed(item_id, user), "Đã chốt hoàn thành hạng mục")


# --- Module 3: Reconciliation & Alerts ---
@app.get("/api/reports/reconciliation")
def api_reconciliation(year: int = 2026, user: Dict[str, Any] = Depends(get_current_user)):
    return ok(get_reconciliation_report(year, user))


@app.post("/api/alerts/check-due")
def api_check_due_alerts(_user: Dict[str, Any] = Depends(require_roles(["DEPT_HEAD", "ADMIN"]))):
    return ok(check_and_send_due_alerts(), "Đã quét và gửi email cảnh báo đến hạn")


@app.get("/api/alerts/logs")
def api_alert_logs(_user: Dict[str, Any] = Depends(require_roles(["DEPT_HEAD", "EXECUTIVE", "ADMIN"]))):
    return ok(list_alert_logs())


# --- Module 4: Forecast ---
@app.get("/api/budgets/forecast")
def api_get_forecast(from_year: int = 2026, _user: Dict[str, Any] = Depends(get_current_user)):
    return ok(generate_next_year_forecast(from_year))


@app.post("/api/budgets/forecast/apply")
def api_apply_forecast(
    req: ForecastApplyRequest,
    user: Dict[str, Any] = Depends(require_roles(["STAFF", "DEPT_HEAD", "ADMIN"])),
):
    return ok(apply_forecast_to_next_year(req.from_year, req.selected_item_ids, user), "Đã chuyển tiếp dự trù sang năm kế tiếp")


# --- Module 5: Dashboard ---
@app.get("/api/dashboard/summary")
def api_dashboard(year: int = 2026, user: Dict[str, Any] = Depends(get_current_user)):
    return ok(get_dashboard_summary(year, user))


# --- Serve Frontend ---
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>CNS Budget App</h1><p>Frontend chưa được khởi tạo.</p>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))
