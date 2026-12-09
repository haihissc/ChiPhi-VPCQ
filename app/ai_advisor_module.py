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


def get_suggested_questions(role: str) -> List[str]:
    """Return realistic Vietnamese sample questions tailored to user's role."""
    base = [
        "Tổng dự trù, thực chi và % tiết kiệm hiện tại là bao nhiêu?",
        "Những hạng mục nào đang có phát sinh hoặc vượt định mức?",
        "Tháng nào trong năm có kế hoạch chi cao nhất?",
        "Trạng thái phê duyệt hồ sơ dự trù hiện tại đang ở bước nào?",
    ]
    if role == "STAFF":
        base.append("Các hạng mục thuộc nhóm nghiệp vụ của tôi gồm những gì?")
    else:
        base.append("So sánh tổng dự trù giữa các nhóm nghiệp vụ?")
    return base


def answer_user_query(question: str, plan_year: int, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """
    Free internal AI Q&A & data extraction strictly scoped by user's RBAC permissions:
      - STAFF: only sees items/expenses in their assigned_groups or owned by them.
      - DEPT_HEAD / EXECUTIVE / ADMIN: sees full unit data.
    """
    q = (question or "").lower().strip()
    role = current_user["role"]
    assigned = current_user.get("assigned_groups", [])

    scope_sql = ""
    params: List[Any] = [plan_year]
    if role == "STAFF":
        if assigned:
            placeholders = ",".join("?" for _ in assigned)
            scope_sql = f" AND (bi.group_id IN ({placeholders}) OR bi.owner_id = ?)"
            params.extend(assigned)
            params.append(current_user["id"])
        else:
            scope_sql = " AND bi.owner_id = ?"
            params.append(current_user["id"])

    with get_db() as conn:
        plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE plan_year = ?", (plan_year,)).fetchone()
        items = conn.execute(
            f"""
            SELECT bi.*, bg.name AS group_name,
                   COALESCE(SUM(er.amount), 0) AS total_actual,
                   COALESCE(SUM(CASE WHEN er.is_variance = 1 THEN er.amount ELSE 0 END), 0) AS variance_amount
            FROM BUDGET_ITEMS bi
            JOIN BUSINESS_GROUPS bg ON bg.id = bi.group_id
            LEFT JOIN EXPENSE_RECORDS er ON er.budget_item_id = bi.id
            WHERE bi.plan_year = ? {scope_sql}
            GROUP BY bi.id
            ORDER BY bi.total_budget DESC
            """,
            params,
        ).fetchall()

    items_list = [dict(r) for r in items]
    total_budget = sum(float(i["total_budget"] or 0) for i in items_list)
    total_actual = sum(float(i["total_actual"] or 0) for i in items_list)
    total_variance = sum(float(i["variance_amount"] or 0) for i in items_list)
    balance = total_budget - total_actual
    saving_pct = round((balance / total_budget) * 100, 2) if total_budget > 0 else 0.0

    scope_label = "nhóm nghiệp vụ bạn phụ trách" if role == "STAFF" else "toàn đơn vị"
    answer_lines: List[str] = []

    if any(k in q for k in ["phê duyệt", "trạng thái", "bước nào", "duyệt"]):
        if plan:
            answer_lines.append(
                f"Hồ sơ **{plan['title']}** hiện đang ở trạng thái **`{plan['status']}`** "
                f"({'Đã khóa cứng số liệu' if plan['is_locked'] else 'Đang mở chỉnh sửa'})."
            )
        else:
            answer_lines.append(f"Chưa có hồ sơ dự trù cho năm {plan_year}.")

    elif any(k in q for k in ["phát sinh", "vượt", "thay đổi"]):
        var_items = [i for i in items_list if float(i["variance_amount"] or 0) > 0 or float(i["total_actual"] or 0) > float(i["total_budget"] or 0)]
        if var_items:
            answer_lines.append(f"Phát hiện **{len(var_items)}** hạng mục có phát sinh/vượt dự trù ({scope_label}):")
            for it in var_items[:5]:
                answer_lines.append(f"- `{it['item_code']}` ({it['content']}): Dự trù {it['total_budget']:,.0f} ₫ | Thực chi {it['total_actual']:,.0f} ₫")
        else:
            answer_lines.append(f"Hiện chưa có hạng mục nào phát sinh hoặc vượt định mức trong phạm vi {scope_label}.")

    elif any(k in q for k in ["tháng", "cao nhất", "dồn"]):
        m_totals = {m: sum(float(i[f"m{m:02d}"] or 0) for i in items_list) for m in range(1, 13)}
        top_m = max(m_totals, key=lambda m: m_totals[m])
        empty_m = [f"T{m}" for m, v in m_totals.items() if v == 0]
        answer_lines.append(f"Trong phạm vi {scope_label}, **Tháng {top_m}** có kế hoạch chi cao nhất: **{m_totals[top_m]:,.0f} ₫**.")
        if empty_m:
            answer_lines.append(f"Các tháng đang trống (0 ₫): {', '.join(empty_m)}.")

    elif any(k in q for k in ["nhóm", "so sánh", "hạng mục"]):
        grp_map: Dict[str, float] = {}
        for i in items_list:
            grp_map[i["group_name"]] = grp_map.get(i["group_name"], 0.0) + float(i["total_budget"] or 0)
        answer_lines.append(f"Tổng hợp dự trù theo nhóm nghiệp vụ ({scope_label}, {len(items_list)} hạng mục):")
        for gname, val in grp_map.items():
            answer_lines.append(f"- **{gname}**: {val:,.0f} ₫")

    else:
        answer_lines.append(f"Tổng hợp số liệu năm {plan_year} ({scope_label}, {len(items_list)} hạng mục):")
        answer_lines.append(f"- **Tổng dự trù:** {total_budget:,.0f} ₫")
        answer_lines.append(f"- **Tổng thực chi:** {total_actual:,.0f} ₫")
        answer_lines.append(f"- **Dư (+) / Hụt (-):** {balance:,.0f} ₫ (Tiết kiệm ước tính: {saving_pct}%)")
        answer_lines.append(f"- **Tổng phát sinh:** {total_variance:,.0f} ₫")

    return {
        "question": question,
        "scope": "PERSONAL_AND_ASSIGNED_GROUPS" if role == "STAFF" else "FULL_UNIT",
        "answer": "\n".join(answer_lines),
        "suggested_questions": get_suggested_questions(role),
    }
