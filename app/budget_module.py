"""Module 1A: Annual Budget Plan & Line-Item Management with Group-Level RBAC and Lock Checks."""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.auth import ensure_group_permission
from app.database import get_db

MONTH_KEYS = [f"m{m:02d}" for m in range(1, 13)]


def _compute_total(monthly: Dict[str, float]) -> float:
    """Compute total_budget strictly as the sum of m01..m12."""
    return float(sum(float(monthly.get(k, 0) or 0) for k in MONTH_KEYS))


def _ensure_plan_editable(conn: Any, plan_id: str) -> Any:
    """Verify plan exists, is not locked, and is in DRAFT or REJECTED state."""
    plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ dự trù.")
    if plan["is_locked"] == 1 or plan["status"] == "PUBLISHED":
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Hồ sơ đã được ban hành chính thức (PUBLISHED) và khóa cứng số liệu.",
        )
    if plan["status"] not in ("DRAFT", "REJECTED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Không thể chỉnh sửa khi hồ sơ đang ở trạng thái '{plan['status']}'.",
        )
    return plan


def get_budget_plan_by_year(year: int, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Return budget plan, items (filtered for STAFF if needed), and attached PDFs."""
    with get_db() as conn:
        plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE plan_year = ?", (year,)).fetchone()
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Chưa có hồ sơ dự trù năm {year}.")

        items_rows = conn.execute(
            """
            SELECT bi.*, bg.name AS group_name, u.full_name AS owner_name
            FROM BUDGET_ITEMS bi
            JOIN BUSINESS_GROUPS bg ON bg.id = bi.group_id
            JOIN USERS u ON u.id = bi.owner_id
            WHERE bi.plan_id = ?
            ORDER BY bi.item_code ASC
            """,
            (plan["id"],),
        ).fetchall()

        attachments = conn.execute(
            """
            SELECT a.*, u.full_name AS uploaded_by_name
            FROM ATTACHMENTS a
            JOIN USERS u ON u.id = a.uploaded_by
            WHERE a.plan_id = ?
            ORDER BY a.uploaded_at DESC
            """,
            (plan["id"],),
        ).fetchall()

    items = [dict(r) for r in items_rows]
    # Note: STAFF can view all or filter by assigned groups; mark editable flag per item
    assigned = set(current_user.get("assigned_groups", []))
    is_plan_editable = (plan["is_locked"] == 0) and (plan["status"] in ("DRAFT", "REJECTED"))
    for item in items:
        if current_user["role"] == "STAFF":
            item["can_edit"] = is_plan_editable and (item["group_id"] in assigned)
        elif current_user["role"] == "DEPT_HEAD":
            item["can_edit"] = is_plan_editable
        else:
            item["can_edit"] = False

    return {
        "plan": dict(plan),
        "items": items,
        "attachments": [dict(a) for a in attachments],
    }


def create_budget_plan(plan_year: int, title: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new annual budget plan in DRAFT status."""
    plan_id = f"PLAN_{plan_year}"
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM BUDGET_PLANS WHERE plan_year = ?", (plan_year,)).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Hồ sơ dự trù năm {plan_year} đã tồn tại.",
            )
        conn.execute(
            """
            INSERT INTO BUDGET_PLANS (id, plan_year, title, status, is_locked, created_by)
            VALUES (?, ?, ?, 'DRAFT', 0, ?)
            """,
            (plan_id, plan_year, title, current_user["id"]),
        )
        row = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()
    return dict(row)


def add_budget_item(plan_id: str, payload: Dict[str, Any], current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Add a budget item after checking plan lock, status, and group permission."""
    ensure_group_permission(current_user, payload["group_id"])
    monthly = payload.get("monthly_allocation", {})
    total_budget = _compute_total(monthly)
    item_id = f"ITEM_{uuid.uuid4().hex[:10].upper()}"
    owner_id = payload.get("owner_id") or current_user["id"]

    with get_db() as conn:
        plan = _ensure_plan_editable(conn, plan_id)
        dup = conn.execute(
            "SELECT id FROM BUDGET_ITEMS WHERE plan_id = ? AND item_code = ?",
            (plan_id, payload["item_code"]),
        ).fetchone()
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Mã hạng mục '{payload['item_code']}' đã tồn tại trong hồ sơ.",
            )

        month_vals = [float(monthly.get(k, 0) or 0) for k in MONTH_KEYS]
        conn.execute(
            """
            INSERT INTO BUDGET_ITEMS (
                id, plan_id, item_code, plan_year, group_id, content, item_type,
                prev_year_cost, est_curr_year_cost, total_budget,
                m01, m02, m03, m04, m05, m06, m07, m08, m09, m10, m11, m12,
                owner_id, completion_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NOT_STARTED')
            """,
            (
                item_id,
                plan_id,
                payload["item_code"],
                plan["plan_year"],
                payload["group_id"],
                payload["content"],
                payload["item_type"],
                float(payload.get("prev_year_cost", 0) or 0),
                float(payload.get("est_curr_year_cost", 0) or 0),
                total_budget,
                *month_vals,
                owner_id,
            ),
        )
        row = conn.execute("SELECT * FROM BUDGET_ITEMS WHERE id = ?", (item_id,)).fetchone()
    return dict(row)


def update_budget_item(plan_id: str, item_id: str, payload: Dict[str, Any], current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Update an existing budget item if unlocked and within user's group permission."""
    with get_db() as conn:
        _ensure_plan_editable(conn, plan_id)
        existing = conn.execute(
            "SELECT * FROM BUDGET_ITEMS WHERE id = ? AND plan_id = ?",
            (item_id, plan_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hạng mục dự trù.")

        # Verify permission on both existing group and target group
        ensure_group_permission(current_user, existing["group_id"])
        target_group = payload.get("group_id", existing["group_id"])
        ensure_group_permission(current_user, target_group)

        monthly = payload.get("monthly_allocation")
        if monthly is None:
            monthly = {k: existing[k] for k in MONTH_KEYS}
        total_budget = _compute_total(monthly)
        month_vals = [float(monthly.get(k, 0) or 0) for k in MONTH_KEYS]

        conn.execute(
            """
            UPDATE BUDGET_ITEMS SET
                item_code = ?, group_id = ?, content = ?, item_type = ?,
                prev_year_cost = ?, est_curr_year_cost = ?, total_budget = ?,
                m01 = ?, m02 = ?, m03 = ?, m04 = ?, m05 = ?, m06 = ?,
                m07 = ?, m08 = ?, m09 = ?, m10 = ?, m11 = ?, m12 = ?,
                owner_id = ?
            WHERE id = ? AND plan_id = ?
            """,
            (
                payload.get("item_code", existing["item_code"]),
                target_group,
                payload.get("content", existing["content"]),
                payload.get("item_type", existing["item_type"]),
                float(payload.get("prev_year_cost", existing["prev_year_cost"])),
                float(payload.get("est_curr_year_cost", existing["est_curr_year_cost"])),
                total_budget,
                *month_vals,
                payload.get("owner_id", existing["owner_id"]),
                item_id,
                plan_id,
            ),
        )
        updated = conn.execute("SELECT * FROM BUDGET_ITEMS WHERE id = ?", (item_id,)).fetchone()
    return dict(updated)


def delete_budget_item(plan_id: str, item_id: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Delete a budget item if plan is unlocked and user has group permission."""
    with get_db() as conn:
        _ensure_plan_editable(conn, plan_id)
        existing = conn.execute(
            "SELECT * FROM BUDGET_ITEMS WHERE id = ? AND plan_id = ?",
            (item_id, plan_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hạng mục.")
        ensure_group_permission(current_user, existing["group_id"])
        conn.execute("DELETE FROM BUDGET_ITEMS WHERE id = ? AND plan_id = ?", (item_id, plan_id))
    return {"deleted_id": item_id}


def list_business_groups() -> List[Dict[str, Any]]:
    """Return all business groups."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM BUSINESS_GROUPS ORDER BY id ASC").fetchall()
    return [dict(r) for r in rows]
