"""Module 4: Next-Year Budget Forecast & Carry-Forward Algorithm."""

import uuid
from typing import Any, Dict, List

from fastapi import HTTPException, status

from app.budget_module import MONTH_KEYS
from app.database import get_db


def generate_next_year_forecast(from_year: int) -> Dict[str, Any]:
    """
    Filter items from `from_year` eligible for carry-forward to `from_year + 1`:
      1. Recurring / service-renewal items (`item_type == 'RECURRING'`).
      2. Unused (`total_actual == 0`) or incomplete (`completion_status != 'COMPLETED'`) items.
    """
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT bi.*, bg.name AS group_name, u.full_name AS owner_name,
                   COALESCE(SUM(er.amount), 0) AS total_actual
            FROM BUDGET_ITEMS bi
            JOIN BUSINESS_GROUPS bg ON bg.id = bi.group_id
            JOIN USERS u ON u.id = bi.owner_id
            LEFT JOIN EXPENSE_RECORDS er ON er.budget_item_id = bi.id
            WHERE bi.plan_year = ?
            GROUP BY bi.id
            ORDER BY bi.item_code ASC
            """,
            (from_year,),
        ).fetchall()

    candidates: List[Dict[str, Any]] = []
    for r in rows:
        reasons: List[str] = []
        if r["item_type"] == "RECURRING":
            reasons.append("Thường xuyên / Gia hạn dịch vụ")
        if r["completion_status"] != "COMPLETED" or float(r["total_actual"] or 0) == 0:
            reasons.append("Chưa sử dụng hoặc chưa hoàn thành")

        if reasons:
            item_dict = dict(r)
            item_dict["forecast_reasons"] = reasons
            candidates.append(item_dict)

    return {
        "from_year": from_year,
        "to_year": from_year + 1,
        "total_candidates": len(candidates),
        "candidates": candidates,
    }


def apply_forecast_to_next_year(
    from_year: int,
    selected_item_ids: List[str],
    current_user: Dict[str, Any],
) -> Dict[str, Any]:
    """Create or populate the DRAFT plan for `from_year + 1` with selected carry-forward items."""
    if not selected_item_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Vui lòng chọn ít nhất 1 hạng mục để chuyển tiếp.",
        )

    to_year = from_year + 1
    to_plan_id = f"PLAN_{to_year}"

    with get_db() as conn:
        target_plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE plan_year = ?", (to_year,)).fetchone()
        if target_plan and (target_plan["is_locked"] == 1 or target_plan["status"] == "PUBLISHED"):
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Hồ sơ năm {to_year} đã ban hành và khóa dữ liệu.",
            )
        if not target_plan:
            conn.execute(
                """
                INSERT INTO BUDGET_PLANS (id, plan_year, title, status, is_locked, created_by)
                VALUES (?, ?, ?, 'DRAFT', 0, ?)
                """,
                (to_plan_id, to_year, f"Dự trù Chi phí Văn phòng Cơ quan CNS năm {to_year}", current_user["id"]),
            )
        else:
            to_plan_id = target_plan["id"]

        placeholders = ",".join("?" for _ in selected_item_ids)
        source_items = conn.execute(
            f"SELECT * FROM BUDGET_ITEMS WHERE plan_year = ? AND id IN ({placeholders})",
            [from_year, *selected_item_ids],
        ).fetchall()

        created_count = 0
        for idx, src in enumerate(source_items, start=1):
            # Avoid duplicate carry-forward from the same source_item_id
            exists = conn.execute(
                "SELECT id FROM BUDGET_ITEMS WHERE plan_id = ? AND source_item_id = ?",
                (to_plan_id, src["id"]),
            ).fetchone()
            if exists:
                continue

            new_id = f"ITEM_{uuid.uuid4().hex[:10].upper()}"
            new_code = f"HM-{to_year}-{idx:03d}-{uuid.uuid4().hex[:3].upper()}"
            month_vals = [float(src[k] or 0) for k in MONTH_KEYS]
            conn.execute(
                """
                INSERT INTO BUDGET_ITEMS (
                    id, plan_id, item_code, plan_year, group_id, content, item_type,
                    prev_year_cost, est_curr_year_cost, total_budget,
                    m01, m02, m03, m04, m05, m06, m07, m08, m09, m10, m11, m12,
                    owner_id, completion_status, source_item_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NOT_STARTED', ?)
                """,
                (
                    new_id,
                    to_plan_id,
                    new_code,
                    to_year,
                    src["group_id"],
                    src["content"],
                    src["item_type"],
                    float(src["total_budget"] or 0),
                    float(src["total_budget"] or 0),
                    float(src["total_budget"] or 0),
                    *month_vals,
                    src["owner_id"],
                    src["id"],
                ),
            )
            created_count += 1

    return {
        "to_year": to_year,
        "to_plan_id": to_plan_id,
        "created_items_count": created_count,
    }
