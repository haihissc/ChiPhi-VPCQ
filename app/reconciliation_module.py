"""Module 3A: Budget vs Actual Reconciliation, Balance (Surplus/Deficit), and Savings % Calculation."""

from typing import Any, Dict, List

from app.database import get_db


def get_reconciliation_report(year: int, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """
    Compute per-item and overall reconciliation:
    - STAFF sees only items in their assigned_groups (or owned by them).
    - DEPT_HEAD, EXECUTIVE, ADMIN see the entire unit.
    """
    query = """
        SELECT
            bi.id, bi.item_code, bi.group_id, bg.name AS group_name,
            bi.content, bi.item_type, bi.total_budget, bi.completion_status,
            bi.owner_id, u.full_name AS owner_name,
            COALESCE(SUM(er.amount), 0) AS total_actual,
            COALESCE(SUM(CASE WHEN er.is_variance = 1 THEN er.amount ELSE 0 END), 0) AS variance_amount
        FROM BUDGET_ITEMS bi
        JOIN BUSINESS_GROUPS bg ON bg.id = bi.group_id
        JOIN USERS u ON u.id = bi.owner_id
        LEFT JOIN EXPENSE_RECORDS er ON er.budget_item_id = bi.id
        WHERE bi.plan_year = ?
    """
    params: List[Any] = [year]
    if current_user["role"] == "STAFF":
        groups = current_user.get("assigned_groups", [])
        if groups:
            placeholders = ",".join("?" for _ in groups)
            query += f" AND (bi.group_id IN ({placeholders}) OR bi.owner_id = ?)"
            params.extend(groups)
            params.append(current_user["id"])
        else:
            query += " AND bi.owner_id = ?"
            params.append(current_user["id"])

    query += " GROUP BY bi.id ORDER BY bi.item_code ASC"

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()

    items: List[Dict[str, Any]] = []
    sum_budget = 0.0
    sum_actual = 0.0
    sum_variance = 0.0
    sum_completed_budget = 0.0
    sum_completed_actual = 0.0

    for r in rows:
        planned = float(r["total_budget"] or 0)
        actual = float(r["total_actual"] or 0)
        variance = float(r["variance_amount"] or 0)
        balance = planned - actual  # > 0: Dư, < 0: Hụt

        saving_amount = None
        saving_percent = None
        if r["completion_status"] == "COMPLETED":
            saving_amount = planned - actual
            saving_percent = round(((planned - actual) / planned) * 100, 2) if planned > 0 else 0.0
            sum_completed_budget += planned
            sum_completed_actual += actual

        sum_budget += planned
        sum_actual += actual
        sum_variance += variance

        items.append(
            {
                "id": r["id"],
                "item_code": r["item_code"],
                "group_id": r["group_id"],
                "group_name": r["group_name"],
                "content": r["content"],
                "item_type": r["item_type"],
                "owner_name": r["owner_name"],
                "completion_status": r["completion_status"],
                "total_budget": planned,
                "total_actual": actual,
                "variance_amount": variance,
                "balance": balance,
                "saving_amount": saving_amount,
                "saving_percent": saving_percent,
            }
        )

    total_saving = sum_completed_budget - sum_completed_actual
    avg_saving_percent = (
        round((total_saving / sum_completed_budget) * 100, 2)
        if sum_completed_budget > 0
        else 0.0
    )

    return {
        "year": year,
        "scope": "PERSONAL_AND_ASSIGNED_GROUPS" if current_user["role"] == "STAFF" else "FULL_UNIT",
        "summary": {
            "total_budget": sum_budget,
            "total_actual": sum_actual,
            "balance": sum_budget - sum_actual,
            "total_variance": sum_variance,
            "completed_saving_amount": total_saving,
            "avg_saving_percent": avg_saving_percent,
        },
        "items": items,
    }
