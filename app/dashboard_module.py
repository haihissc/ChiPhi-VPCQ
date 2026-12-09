"""Module 5: Visual Dashboard Aggregations (KPIs, 12-Month Planned vs Actual, Group Breakdown)."""

from typing import Any, Dict, List

from app.database import get_db
from app.reconciliation_module import get_reconciliation_report


def get_dashboard_summary(year: int, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Return KPI cards, 12-month dual-bar chart data, group pie chart, and item progress bars."""
    recon = get_reconciliation_report(year, current_user)
    items = recon["items"]

    # Scope filter for monthly planned & actual
    staff_filter = ""
    params: List[Any] = [year]
    if current_user["role"] == "STAFF":
        groups = current_user.get("assigned_groups", [])
        if groups:
            placeholders = ",".join("?" for _ in groups)
            staff_filter = f" AND (bi.group_id IN ({placeholders}) OR bi.owner_id = ?)"
            params.extend(groups)
            params.append(current_user["id"])
        else:
            staff_filter = " AND bi.owner_id = ?"
            params.append(current_user["id"])

    with get_db() as conn:
        planned_row = conn.execute(
            f"""
            SELECT
                COALESCE(SUM(m01), 0) AS m01, COALESCE(SUM(m02), 0) AS m02,
                COALESCE(SUM(m03), 0) AS m03, COALESCE(SUM(m04), 0) AS m04,
                COALESCE(SUM(m05), 0) AS m05, COALESCE(SUM(m06), 0) AS m06,
                COALESCE(SUM(m07), 0) AS m07, COALESCE(SUM(m08), 0) AS m08,
                COALESCE(SUM(m09), 0) AS m09, COALESCE(SUM(m10), 0) AS m10,
                COALESCE(SUM(m11), 0) AS m11, COALESCE(SUM(m12), 0) AS m12
            FROM BUDGET_ITEMS bi
            WHERE bi.plan_year = ? {staff_filter}
            """,
            params,
        ).fetchone()

        actual_rows = conn.execute(
            f"""
            SELECT er.expense_month, COALESCE(SUM(er.amount), 0) AS total_amount
            FROM EXPENSE_RECORDS er
            JOIN BUDGET_ITEMS bi ON bi.id = er.budget_item_id
            WHERE bi.plan_year = ? {staff_filter}
            GROUP BY er.expense_month
            """,
            params,
        ).fetchall()

    actual_by_month = {int(r["expense_month"]): float(r["total_amount"]) for r in actual_rows}
    monthly_chart = [
        {
            "month": m,
            "label": f"T{m}",
            "planned": float(planned_row[f"m{m:02d}"] or 0) if planned_row else 0.0,
            "actual": actual_by_month.get(m, 0.0),
        }
        for m in range(1, 13)
    ]

    group_map: Dict[str, Dict[str, Any]] = {}
    items_progress: List[Dict[str, Any]] = []
    for it in items:
        gid = it["group_id"]
        if gid not in group_map:
            group_map[gid] = {
                "group_id": gid,
                "group_name": it["group_name"],
                "planned": 0.0,
                "actual": 0.0,
                "variance": 0.0,
                "completed_planned": 0.0,
                "completed_actual": 0.0,
            }
        group_map[gid]["planned"] += it["total_budget"]
        group_map[gid]["actual"] += it["total_actual"]
        group_map[gid]["variance"] += it["variance_amount"]
        # Only count savings when item is COMPLETED and has actual expense recorded
        if it["completion_status"] == "COMPLETED" and it["total_actual"] > 0:
            group_map[gid]["completed_planned"] += it["total_budget"]
            group_map[gid]["completed_actual"] += it["total_actual"]

        pct = round((it["total_actual"] / it["total_budget"]) * 100, 1) if it["total_budget"] > 0 else 0.0
        items_progress.append(
            {
                "id": it["id"],
                "item_code": it["item_code"],
                "content": it["content"],
                "group_name": it["group_name"],
                "total_budget": it["total_budget"],
                "total_actual": it["total_actual"],
                "variance_amount": it["variance_amount"],
                "progress_percent": pct,
                "completion_status": it["completion_status"],
            }
        )

    for g in group_map.values():
        # Saving % is only calculated when there are completed items with actual expenses
        g["saving_percent"] = (
            round(((g["completed_planned"] - g["completed_actual"]) / g["completed_planned"]) * 100, 2)
            if g["completed_planned"] > 0 and g["completed_actual"] > 0
            else 0.0
        )

    return {
        "year": year,
        "scope": recon["scope"],
        "kpi": recon["summary"],
        "monthly_chart": monthly_chart,
        "group_chart": list(group_map.values()),
        "items_progress": items_progress,
    }
