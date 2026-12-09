"""Module 3B: Automated Email Alerts for Workflow Events and Upcoming Payment/Purchase Deadlines."""

import os
import smtplib
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from typing import Any, Dict, List

from app.database import get_db


def send_email_notification(
    alert_type: str,
    ref_id: str,
    recipient_emails: List[str],
    subject: str,
    body: str,
) -> List[Dict[str, Any]]:
    """Send email via SMTP (if configured) and record every attempt in EMAIL_ALERTS_LOG."""
    smtp_host = os.environ.get("CNS_SMTP_HOST", "")
    smtp_port = int(os.environ.get("CNS_SMTP_PORT", "587"))
    smtp_user = os.environ.get("CNS_SMTP_USER", "")
    smtp_pass = os.environ.get("CNS_SMTP_PASS", "")
    sender = os.environ.get("CNS_SMTP_FROM", smtp_user or "noreply@cns.com.vn")

    results: List[Dict[str, Any]] = []
    for recipient in set(e for e in recipient_emails if e):
        status_str = "SENT"
        if smtp_host and smtp_user:
            try:
                msg = EmailMessage()
                msg["Subject"] = subject
                msg["From"] = sender
                msg["To"] = recipient
                msg.set_content(body)
                with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            except Exception:
                status_str = "FAILED"
        # When SMTP is not configured (local/test), log as SENT (simulated delivery)
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO EMAIL_ALERTS_LOG (alert_type, ref_id, recipient_email, subject, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (alert_type, ref_id, recipient, subject, status_str),
            )
        results.append(
            {
                "alert_type": alert_type,
                "ref_id": ref_id,
                "recipient_email": recipient,
                "subject": subject,
                "status": status_str,
            }
        )
    return results


def notify_workflow_event(plan_id: str, event_type: str, plan_title: str, comment: str = "") -> List[Dict[str, Any]]:
    """Send workflow notification emails to the appropriate role(s)."""
    role_map = {
        "WORKFLOW_SUBMIT": ("DEPT_HEAD",),
        "WORKFLOW_REJECT": ("STAFF",),
        "WORKFLOW_PUBLISH": ("STAFF", "DEPT_HEAD", "EXECUTIVE"),
    }
    target_roles = role_map.get(event_type, ("DEPT_HEAD",))
    placeholders = ",".join("?" for _ in target_roles)

    with get_db() as conn:
        rows = conn.execute(
            f"SELECT username FROM USERS WHERE role IN ({placeholders}) AND is_active = 1",
            target_roles,
        ).fetchall()
    recipients = [r["username"] for r in rows]

    subjects = {
        "WORKFLOW_SUBMIT": f"[CNS Dự trù] Hồ sơ chờ Trưởng Phòng/Ban duyệt: {plan_title}",
        "WORKFLOW_REJECT": f"[CNS Dự trù] Hồ sơ bị trả lại chỉnh sửa: {plan_title}",
        "WORKFLOW_PUBLISH": f"[CNS Dự trù] Hồ sơ đã ban hành chính thức: {plan_title}",
    }
    subject = subjects.get(event_type, f"[CNS Dự trù] Cập nhật hồ sơ {plan_title}")
    body = f"Hồ sơ: {plan_title} ({plan_id})\nSự kiện: {event_type}\nGhi chú: {comment or 'Không có'}\n"
    return send_email_notification(event_type, plan_id, recipients, subject, body)


def check_and_send_due_alerts(reference_date: date | None = None, days_ahead: int = 7) -> List[Dict[str, Any]]:
    """Scan monthly budget allocations and adhoc expense due_dates; send reminders without daily duplicates."""
    today = reference_date or date.today()
    current_month = today.month
    month_col = f"m{current_month:02d}"
    cutoff_date = (today + timedelta(days=days_ahead)).isoformat()
    today_str = today.isoformat()

    sent_alerts: List[Dict[str, Any]] = []
    with get_db() as conn:
        # 1. Check PUBLISHED items with budget allocated in current month that have not been completed
        items = conn.execute(
            f"""
            SELECT bi.id, bi.item_code, bi.content, bi.{month_col} AS month_budget,
                   u.username AS owner_email
            FROM BUDGET_ITEMS bi
            JOIN BUDGET_PLANS bp ON bp.id = bi.plan_id
            JOIN USERS u ON u.id = bi.owner_id
            WHERE bp.status = 'PUBLISHED'
              AND bi.plan_year = ?
              AND bi.completion_status != 'COMPLETED'
              AND bi.{month_col} > 0
            """,
            (today.year,),
        ).fetchall()

        # 2. Check pending expense records with due_date within [today, today + days_ahead]
        due_expenses = conn.execute(
            """
            SELECT er.id, er.title, er.due_date, u.username AS owner_email
            FROM EXPENSE_RECORDS er
            JOIN USERS u ON u.id = er.created_by
            WHERE er.status = 'PENDING'
              AND er.due_date IS NOT NULL
              AND er.due_date >= ?
              AND er.due_date <= ?
            """,
            (today_str, cutoff_date),
        ).fetchall()

        already_sent = {
            (r["ref_id"], r["recipient_email"])
            for r in conn.execute(
                "SELECT ref_id, recipient_email FROM EMAIL_ALERTS_LOG WHERE alert_type = 'DUE_SOON' AND DATE(sent_at) = ?",
                (today_str,),
            ).fetchall()
        }

    for item in items:
        if (item["id"], item["owner_email"]) in already_sent:
            continue
        sent_alerts.extend(
            send_email_notification(
                "DUE_SOON",
                item["id"],
                [item["owner_email"]],
                f"[CNS Nhắc hạn] Hạng mục {item['item_code']} có kế hoạch chi trong Tháng {current_month}",
                f"Hạng mục '{item['content']}' có dự trù Tháng {current_month}: {item['month_budget']:,.0f} VNĐ.",
            )
        )

    for exp in due_expenses:
        if (exp["id"], exp["owner_email"]) in already_sent:
            continue
        sent_alerts.extend(
            send_email_notification(
                "DUE_SOON",
                exp["id"],
                [exp["owner_email"]],
                f"[CNS Nhắc hạn] Phiếu chi '{exp['title']}' sắp đến hạn {exp['due_date']}",
                f"Phiếu chi '{exp['title']}' có hạn thanh toán ngày {exp['due_date']}.",
            )
        )

    return sent_alerts


def list_alert_logs(limit: int = 50) -> List[Dict[str, Any]]:
    """Return recent email alert logs."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM EMAIL_ALERTS_LOG ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
