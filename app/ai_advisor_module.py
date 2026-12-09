"""Module 6: Free Internal AI Advisor (Rule-based + Text Similarity on SQLite Data)."""

from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

from app.budget_module import MONTH_KEYS
from app.database import get_db


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def analyze_budget_item_or_plan(
    plan_year: int,
    content: Optional[str] = None,
    group_id: Optional[str] = None,
    total_budget: Optional[float] = None,
    prev_year_cost: Optional[float] = None,
    est_curr_year_cost: Optional[float] = None,
    monthly_allocation: Optional[Dict[str, float]] = None,
    exclude_item_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Analyze either a single proposed item or the entire budget plan for:
      1. Potential duplicate items (text similarity >= 0.65).
      2. Cost overrun vs previous year / current year estimate (> 15% increase).
      3. Monthly concentration risk (single month > 40% of item/plan budget, or empty months).
    """
    warnings: List[Dict[str, str]] = []
    suggestions: List[str] = []

    with get_db() as conn:
        existing_items = conn.execute(
            "SELECT * FROM BUDGET_ITEMS WHERE plan_year = ?",
            (plan_year,),
        ).fetchall()

    # Case 1: Single-item consultation
    if content is not None:
        for row in existing_items:
            if exclude_item_id and row["id"] == exclude_item_id:
                continue
            sim = _similarity(content, row["content"])
            if sim >= 0.65:
                warnings.append({
                    "type": "DUPLICATE",
                    "severity": "HIGH",
                    "message": (
                        f"Nội dung gần giống hạng mục '{row['item_code']} - {row['content']}' "
                        f"(độ tương đồng {int(sim * 100)}%). Vui lòng kiểm tra tránh trùng lắp."
                    ),
                })

        if total_budget is not None:
            if est_curr_year_cost and est_curr_year_cost > 0 and total_budget > est_curr_year_cost * 1.15:
                pct = round(((total_budget - est_curr_year_cost) / est_curr_year_cost) * 100, 1)
                warnings.append({
                    "type": "OVER_ESTIMATE",
                    "severity": "MEDIUM",
                    "message": f"Dự trù ({total_budget:,.0f} ₫) vượt {pct}% so với ước chi năm nay ({est_curr_year_cost:,.0f} ₫).",
                })
            if prev_year_cost and prev_year_cost > 0 and total_budget > prev_year_cost * 1.2:
                pct = round(((total_budget - prev_year_cost) / prev_year_cost) * 100, 1)
                warnings.append({
                    "type": "OVER_PREV_YEAR",
                    "severity": "MEDIUM",
                    "message": f"Dự trù tăng {pct}% so với chi phí năm trước ({prev_year_cost:,.0f} ₫).",
                })

        if monthly_allocation and total_budget and total_budget > 0:
            for k in MONTH_KEYS:
                val = float(monthly_allocation.get(k, 0) or 0)
                if val > total_budget * 0.4:
                    warnings.append({
                        "type": "CONCENTRATION",
                        "severity": "LOW",
                        "message": f"Tháng {int(k[1:])} chiếm {round(val / total_budget * 100, 1)}% tổng chi phí hạng mục.",
                    })

        if not warnings:
            suggestions.append("Hạng mục hợp lý: không phát hiện trùng lắp hay vượt định mức bất thường.")
        else:
            suggestions.append("Nên rà soát lại các cảnh báo trùng lắp/vượt định mức trước khi trình duyệt.")

        return {
            "mode": "ITEM_CONSULTATION",
            "warnings_count": len(warnings),
            "warnings": warnings,
            "suggestions": suggestions,
        }

    # Case 2: Whole-plan consultation
    items = [dict(r) for r in existing_items]
    # Check pairwise duplicates
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            sim = _similarity(items[i]["content"], items[j]["content"])
            if sim >= 0.7:
                warnings.append({
                    "type": "DUPLICATE",
                    "severity": "HIGH",
                    "message": f"Có thể trùng lắp giữa {items[i]['item_code']} và {items[j]['item_code']} ({int(sim * 100)}%).",
                })

    # Check monthly distribution across whole plan
    month_totals = {m: 0.0 for m in range(1, 13)}
    grand_total = 0.0
    for it in items:
        grand_total += float(it["total_budget"] or 0)
        for m in range(1, 13):
            month_totals[m] += float(it[f"m{m:02d}"] or 0)

        if it["est_curr_year_cost"] > 0 and it["total_budget"] > it["est_curr_year_cost"] * 1.15:
            warnings.append({
                "type": "OVER_ESTIMATE",
                "severity": "MEDIUM",
                "message": f"{it['item_code']} vượt >15% so với ước chi năm nay.",
            })

    empty_months = [f"T{m}" for m, v in month_totals.items() if v == 0]
    if empty_months:
        suggestions.append(f"Các tháng chưa có kế hoạch chi: {', '.join(empty_months)}. Cân nhắc rà soát lại tiến độ phân bổ.")
    if grand_total > 0:
        for m, v in month_totals.items():
            if v > grand_total * 0.3:
                warnings.append({
                    "type": "CONCENTRATION",
                    "severity": "MEDIUM",
                    "message": f"Tháng {m} đang dồn {round(v / grand_total * 100, 1)}% tổng ngân sách cả năm ({v:,.0f} ₫).",
                })

    if not warnings:
        suggestions.append("Tổng thể hồ sơ dự trù cân đối, không phát hiện trùng lắp hay vượt định mức.")

    return {
        "mode": "PLAN_CONSULTATION",
        "plan_year": plan_year,
        "warnings_count": len(warnings),
        "warnings": warnings,
        "suggestions": suggestions,
    }
