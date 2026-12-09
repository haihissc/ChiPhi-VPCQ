"""Module 2: Procurement & Expense Execution linked to PUBLISHED Budget Items."""

import uuid
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.auth import ensure_group_permission
from app.database import get_db


def list_expenses(
    current_user: Dict[str, Any],
    plan_year: int = 2026,
    item_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List actual expense records, scoped by assigned_groups for STAFF."""
    query = """
        SELECT er.*, bi.item_code, bi.content AS item_content, bi.group_id,
               bg.name AS group_name, u.full_name AS created_by_name
        FROM EXPENSE_RECORDS er
        JOIN BUDGET_ITEMS bi ON bi.id = er.budget_item_id
        JOIN BUSINESS_GROUPS bg ON bg.id = bi.group_id
        JOIN USERS u ON u.id = er.created_by
        WHERE bi.plan_year = ?
    """
    params: List[Any] = [plan_year]
    if item_id:
        query += " AND er.budget_item_id = ?"
        params.append(item_id)

    if current_user["role"] == "STAFF":
        groups = current_user.get("assigned_groups", [])
        if not groups:
            return []
        placeholders = ",".join("?" for _ in groups)
        query += f" AND bi.group_id IN ({placeholders})"
        params.extend(groups)

    query += " ORDER BY er.expense_date DESC, er.created_at DESC"
    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def create_expense_record(payload: Dict[str, Any], current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Record an actual purchase/expense against a PUBLISHED budget item."""
    budget_item_id = payload["budget_item_id"]
    amount = float(payload["amount"])
    is_variance = bool(payload.get("is_variance", False))
    variance_reason = (payload.get("variance_reason") or "").strip()

    if is_variance and not variance_reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Khi chọn 'Phát sinh / Thay đổi', bắt buộc phải nhập lý do giải trình.",
        )

    exp_date_str = payload["expense_date"]
    try:
        parsed_date = date.fromisoformat(exp_date_str)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Định dạng ngày không hợp lệ (YYYY-MM-DD).",
        ) from exc

    with get_db() as conn:
        item = conn.execute(
            """
            SELECT bi.*, bp.status AS plan_status
            FROM BUDGET_ITEMS bi
            JOIN BUDGET_PLANS bp ON bp.id = bi.plan_id
            WHERE bi.id = ?
            """,
            (budget_item_id,),
        ).fetchone()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hạng mục dự trù.")
        if item["plan_status"] != "PUBLISHED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Chỉ được ghi nhận mua sắm thực tế đối với Bản dự trù đã ban hành (PUBLISHED).",
            )

        ensure_group_permission(current_user, item["group_id"])

        # Check cumulative actual vs total_budget; require variance flag & reason if exceeding budget
        spent_row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total_spent FROM EXPENSE_RECORDS WHERE budget_item_id = ?",
            (budget_item_id,),
        ).fetchone()
        new_total = float(spent_row["total_spent"]) + amount
        if new_total > float(item["total_budget"]) and not is_variance:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Tổng thực chi ({new_total:,.0f}) vượt dự trù ({item['total_budget']:,.0f}). "
                    "Vui lòng tích chọn 'Phát sinh / Thay đổi' và nhập lý do giải trình."
                ),
            )

        exp_id = f"EXP_{uuid.uuid4().hex[:10].upper()}"
        exp_status = payload.get("status", "COMPLETED")
        conn.execute(
            """
            INSERT INTO EXPENSE_RECORDS (
                id, budget_item_id, expense_type, title, amount,
                expense_date, expense_month, due_date,
                is_variance, variance_reason, status, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exp_id,
                budget_item_id,
                payload["expense_type"],
                payload["title"],
                amount,
                exp_date_str,
                parsed_date.month,
                payload.get("due_date"),
                1 if is_variance else 0,
                variance_reason,
                exp_status,
                current_user["id"],
            ),
        )

        # Update item completion status
        if payload.get("mark_item_completed"):
            conn.execute(
                "UPDATE BUDGET_ITEMS SET completion_status = 'COMPLETED' WHERE id = ?",
                (budget_item_id,),
            )
        elif item["completion_status"] == "NOT_STARTED":
            conn.execute(
                "UPDATE BUDGET_ITEMS SET completion_status = 'IN_PROGRESS' WHERE id = ?",
                (budget_item_id,),
            )

        row = conn.execute("SELECT * FROM EXPENSE_RECORDS WHERE id = ?", (exp_id,)).fetchone()
    return dict(row)


def mark_item_completed(item_id: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Mark a budget item as COMPLETED so savings & % savings can be finalized."""
    with get_db() as conn:
        item = conn.execute("SELECT * FROM BUDGET_ITEMS WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hạng mục.")
        ensure_group_permission(current_user, item["group_id"])
        conn.execute("UPDATE BUDGET_ITEMS SET completion_status = 'COMPLETED' WHERE id = ?", (item_id,))
        updated = conn.execute("SELECT * FROM BUDGET_ITEMS WHERE id = ?", (item_id,)).fetchone()
    return dict(updated)
