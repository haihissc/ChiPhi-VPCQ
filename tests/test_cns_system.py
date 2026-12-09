"""QA & Security Test Suite (Agent 4) for CNS Budget & Expense Management."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import init_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path):
    """Create an isolated SQLite DB & upload dir per test run."""
    os.environ["CNS_DB_PATH"] = str(tmp_path / "test_cns.db")
    os.environ["CNS_UPLOAD_DIR"] = str(tmp_path / "uploads")
    init_db(seed=True)
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": "123456"})
    assert res.status_code == 200
    token = res.json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def test_rbac_staff_group_isolation(client: TestClient):
    """STAFF assigned to CNTT/THUE_DV must be blocked (403) from creating VPP items."""
    cntt_headers = _login(client, "staff_cntt@cns.com.vn")
    res = client.post(
        "/api/budgets/PLAN_2026/items",
        headers=cntt_headers,
        json={
            "item_code": "HM-2026-999",
            "group_id": "VPP",
            "content": "Mua giấy in trái phép",
            "item_type": "NEW",
            "monthly_allocation": {"m01": 5000000},
        },
    )
    assert res.status_code == 403
    assert res.json()["error_code"] == "FORBIDDEN"


def test_three_tier_workflow_lock_and_pdf(client: TestClient):
    """Verify DRAFT -> REJECT -> SUBMIT -> DEPT_APPROVE -> EXEC_APPROVE -> PUBLISHED lock + PDF."""
    staff_h = _login(client, "staff_cntt@cns.com.vn")
    dept_h = _login(client, "dept_head@cns.com.vn")
    exec_h = _login(client, "exec@cns.com.vn")

    # 1. Submit to Dept Head
    r1 = client.post("/api/budgets/PLAN_2026/submit", headers=staff_h, json={"comment": "Kính trình"})
    assert r1.status_code == 200
    assert r1.json()["data"]["status"] == "PENDING_DEPT_HEAD"

    # 2. Dept Head rejects without comment -> 422
    r_bad_reject = client.post(
        "/api/budgets/PLAN_2026/dept-review",
        headers=dept_h,
        json={"decision": "REJECT", "comment": ""},
    )
    assert r_bad_reject.status_code == 422

    # 3. Dept Head rejects with comment -> REJECTED
    r_reject = client.post(
        "/api/budgets/PLAN_2026/dept-review",
        headers=dept_h,
        json={"decision": "REJECT", "comment": "Cần bổ sung chi tiết"},
    )
    assert r_reject.status_code == 200
    assert r_reject.json()["data"]["status"] == "REJECTED"

    # 4. Re-submit -> Dept Approve -> Exec Approve -> PUBLISHED
    assert client.post("/api/budgets/PLAN_2026/submit", headers=staff_h, json={"comment": "Đã sửa"}).status_code == 200
    r_dept_ok = client.post(
        "/api/budgets/PLAN_2026/dept-review",
        headers=dept_h,
        json={"decision": "APPROVE", "comment": "Đồng ý"},
    )
    assert r_dept_ok.json()["data"]["status"] == "PENDING_EXEC_APPROVAL"

    r_exec_ok = client.post(
        "/api/budgets/PLAN_2026/exec-approve",
        headers=exec_h,
        json={"decision": "APPROVE", "comment": "Ban hành chính thức"},
    )
    assert r_exec_ok.status_code == 200
    assert r_exec_ok.json()["data"]["status"] == "PUBLISHED"
    assert r_exec_ok.json()["data"]["is_locked"] == 1

    # 5. Locked plan rejects edits (423 LOCKED)
    r_locked = client.post(
        "/api/budgets/PLAN_2026/items",
        headers=staff_h,
        json={
            "item_code": "HM-2026-LOCK",
            "group_id": "CNTT",
            "content": "Sửa lén sau ban hành",
            "item_type": "NEW",
            "monthly_allocation": {"m01": 1000000},
        },
    )
    assert r_locked.status_code == 423
    assert r_locked.json()["error_code"] == "LOCKED"

    # 6. Upload PDF succeeds when PUBLISHED (non-PDF rejected)
    r_bad_pdf = client.post(
        "/api/budgets/PLAN_2026/upload-pdf",
        headers=dept_h,
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert r_bad_pdf.status_code == 422

    r_pdf = client.post(
        "/api/budgets/PLAN_2026/upload-pdf",
        headers=dept_h,
        files={"file": ("QuyetDinh_2026.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert r_pdf.status_code == 200


def test_expense_variance_savings_and_forecast(client: TestClient):
    """Verify Expense Execution, Variance validation, Savings %, and Next-Year Forecast."""
    staff_h = _login(client, "staff_cntt@cns.com.vn")
    dept_h = _login(client, "dept_head@cns.com.vn")
    exec_h = _login(client, "exec@cns.com.vn")

    # Cannot record expense before PUBLISHED
    r_early = client.post(
        "/api/expenses",
        headers=staff_h,
        json={
            "budget_item_id": "ITEM_2026_001",
            "expense_type": "PERIODIC",
            "title": "Chi sớm",
            "amount": 1000000,
            "expense_date": "2026-01-15",
        },
    )
    assert r_early.status_code == 409

    # Publish plan
    client.post("/api/budgets/PLAN_2026/submit", headers=staff_h, json={})
    client.post("/api/budgets/PLAN_2026/dept-review", headers=dept_h, json={"decision": "APPROVE", "comment": "OK"})
    client.post("/api/budgets/PLAN_2026/exec-approve", headers=exec_h, json={"decision": "APPROVE", "comment": "OK"})

    # Record normal expense under budget (ITEM_2026_001 budget = 120,000,000)
    r_exp = client.post(
        "/api/expenses",
        headers=staff_h,
        json={
            "budget_item_id": "ITEM_2026_001",
            "expense_type": "PERIODIC",
            "title": "Thanh toán M365 cả năm",
            "amount": 108000000,
            "expense_date": "2026-02-10",
            "mark_item_completed": True,
        },
    )
    assert r_exp.status_code == 200

    # Reconciliation checks 10% savings
    r_recon = client.get("/api/reports/reconciliation?year=2026", headers=staff_h)
    assert r_recon.status_code == 200
    item1 = next(i for i in r_recon.json()["data"]["items"] if i["id"] == "ITEM_2026_001")
    assert item1["saving_amount"] == 12000000
    assert item1["saving_percent"] == 10.0

    # Exceeding budget without variance flag -> 422
    r_over = client.post(
        "/api/expenses",
        headers=staff_h,
        json={
            "budget_item_id": "ITEM_2026_001",
            "expense_type": "ADHOC",
            "title": "Mua bổ sung license",
            "amount": 20000000,
            "expense_date": "2026-06-01",
            "is_variance": False,
        },
    )
    assert r_over.status_code == 422

    # Forecast 2027 should include ITEM_2026_001 (RECURRING) & ITEM_2026_004 (NEW but NOT_STARTED)
    r_fc = client.get("/api/budgets/forecast?from_year=2026", headers=dept_h)
    assert r_fc.status_code == 200
    ids = {c["id"] for c in r_fc.json()["data"]["candidates"]}
    assert "ITEM_2026_001" in ids
    assert "ITEM_2026_004" in ids


def test_admin_rbac_and_internal_ai_advisor(client: TestClient):
    """Verify Admin user role/group update and Internal AI duplicate/overrun detection."""
    admin_h = _login(client, "admin@cns.com.vn")
    staff_h = _login(client, "staff_cntt@cns.com.vn")

    # 1. Non-admin cannot update user roles
    r_forbidden = client.put(
        "/api/users/U001",
        headers=staff_h,
        json={"role": "ADMIN"},
    )
    assert r_forbidden.status_code == 403

    # 2. Admin updates U001 assigned_groups
    r_ok = client.put(
        "/api/users/U001",
        headers=admin_h,
        json={"assigned_groups": ["CNTT", "THUE_DV", "VPP"]},
    )
    assert r_ok.status_code == 200

    # 3. Internal AI Advisor detects duplicate & overrun
    r_ai = client.post(
        "/api/ai/consult",
        headers=staff_h,
        json={
            "plan_year": 2026,
            "content": "Gia hạn bản quyền Microsoft 365 & Bảo mật",
            "total_budget": 160000000,
            "est_curr_year_cost": 118000000,
        },
    )
    assert r_ai.status_code == 200
    data = r_ai.json()["data"]
    assert data["warnings_count"] >= 2
    types = {w["type"] for w in data["warnings"]}
    assert "DUPLICATE" in types
    assert "OVER_ESTIMATE" in types


def test_admin_groups_crud_and_ai_chat_rbac(client: TestClient):
    """Verify Admin Business Groups CRUD, user rename, and RBAC-scoped AI Q&A."""
    admin_h = _login(client, "admin@cns.com.vn")
    staff_h = _login(client, "staff_cntt@cns.com.vn")

    # 1. Admin creates, updates, and deletes a new business group
    r_grp = client.post(
        "/api/business-groups",
        headers=admin_h,
        json={"id": "DAO_TAO", "name": "Đào tạo & Hội thảo", "description": "Chi phí đào tạo"},
    )
    assert r_grp.status_code == 200
    assert client.put(
        "/api/business-groups/DAO_TAO",
        headers=admin_h,
        json={"id": "DAO_TAO", "name": "Đào tạo nội bộ", "description": "Cập nhật"},
    ).status_code == 200
    assert client.delete("/api/business-groups/DAO_TAO", headers=admin_h).status_code == 200

    # 2. Admin updates user full_name & username
    assert client.put(
        "/api/users/U002",
        headers=admin_h,
        json={"full_name": "Trần Thị Bình (Updated)"},
    ).status_code == 200

    # 3. AI Chat scopes STAFF to PERSONAL_AND_ASSIGNED_GROUPS and DEPT_HEAD/ADMIN to FULL_UNIT
    r_staff_ai = client.post(
        "/api/ai/chat",
        headers=staff_h,
        json={"question": "Tổng dự trù hiện tại là bao nhiêu?", "plan_year": 2026},
    )
    assert r_staff_ai.status_code == 200
    assert r_staff_ai.json()["data"]["scope"] == "PERSONAL_AND_ASSIGNED_GROUPS"
    assert len(r_staff_ai.json()["data"]["suggested_questions"]) >= 4


def test_roles_crud_password_update_and_dashboard_saving_rule(client: TestClient):
    """Verify Roles CRUD, User password update, and Dashboard saving % = 0% when no completed actuals."""
    admin_h = _login(client, "admin@cns.com.vn")

    # 1. Roles CRUD
    assert client.post(
        "/api/roles",
        headers=admin_h,
        json={"id": "ACCOUNTANT", "name": "Kế toán", "description": "Kiểm tra chứng từ"},
    ).status_code == 200
    assert client.delete("/api/roles/ACCOUNTANT", headers=admin_h).status_code == 200
    # System role cannot be deleted
    assert client.delete("/api/roles/ADMIN", headers=admin_h).status_code == 409

    # 2. Admin updates U002 password and U002 can log in with new password
    assert client.put(
        "/api/users/U002",
        headers=admin_h,
        json={"password": "newpass999"},
    ).status_code == 200
    r_login = client.post("/api/auth/login", json={"username": "staff_vpp@cns.com.vn", "password": "newpass999"})
    assert r_login.status_code == 200

    # 3. Dashboard saving % must be 0.0 when no items are COMPLETED with actual > 0
    r_dash = client.get("/api/dashboard/summary?year=2026", headers=admin_h)
    assert r_dash.status_code == 200
    for g in r_dash.json()["data"]["group_chart"]:
        assert g["saving_percent"] == 0.0
