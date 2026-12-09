"""Module 1B: 3-Tier Approval Workflow, Immutable Locking on PUBLISHED, and Official PDF Attachment."""

import uuid
from pathlib import Path
from typing import Any, Dict, List

from fastapi import HTTPException, UploadFile, status

from app.alert_module import notify_workflow_event
from app.database import get_db, get_upload_dir


def _log_approval(
    conn: Any,
    plan_id: str,
    action: str,
    from_status: str,
    to_status: str,
    actor_id: str,
    comment: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO APPROVAL_LOGS (plan_id, action, from_status, to_status, actor_id, comment)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (plan_id, action, from_status, to_status, actor_id, comment),
    )


def submit_plan_to_dept_head(
    plan_id: str,
    current_user: Dict[str, Any],
    comment: str = "",
    selected_item_ids: List[str] | None = None,
) -> Dict[str, Any]:
    """Tier 1 -> Tier 2: Submit DRAFT or REJECTED plan (or selected items) to Department Head."""
    with get_db() as conn:
        plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ dự trù.")
        if plan["status"] not in ("DRAFT", "REJECTED"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Chỉ có thể trình duyệt khi hồ sơ ở trạng thái DRAFT hoặc REJECTED (hiện tại: {plan['status']}).",
            )
        item_count = conn.execute("SELECT COUNT(*) AS cnt FROM BUDGET_ITEMS WHERE plan_id = ?", (plan_id,)).fetchone()["cnt"]
        if item_count == 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Hồ sơ dự trù chưa có hạng mục nào, không thể trình duyệt.",
            )

        note = comment.strip()
        if selected_item_ids:
            note = f"[Trình {len(selected_item_ids)} hạng mục: {', '.join(selected_item_ids)}] {note}".strip()

        conn.execute(
            "UPDATE BUDGET_PLANS SET status = 'PENDING_DEPT_HEAD', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (plan_id,),
        )
        _log_approval(conn, plan_id, "SUBMIT", plan["status"], "PENDING_DEPT_HEAD", current_user["id"], note)
        updated = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()

    notify_workflow_event(plan_id, "WORKFLOW_SUBMIT", updated["title"], note)
    return dict(updated)


def dept_head_review(plan_id: str, decision: str, comment: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Tier 2: Department Head approves to Executive or rejects back to Staff."""
    decision = decision.upper()
    if decision not in ("APPROVE", "REJECT"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Quyết định phải là APPROVE hoặc REJECT.")
    if decision == "REJECT" and not comment.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Bắt buộc nhập lý do khi trả lại chỉnh sửa.")

    with get_db() as conn:
        plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ dự trù.")
        if plan["status"] != "PENDING_DEPT_HEAD":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Hồ sơ không ở trạng thái chờ Trưởng Phòng duyệt (hiện tại: {plan['status']}).",
            )

        new_status = "PENDING_EXEC_APPROVAL" if decision == "APPROVE" else "REJECTED"
        action = "DEPT_APPROVE" if decision == "APPROVE" else "DEPT_REJECT"
        conn.execute(
            "UPDATE BUDGET_PLANS SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (new_status, plan_id),
        )
        _log_approval(conn, plan_id, action, plan["status"], new_status, current_user["id"], comment.strip())
        updated = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()

    if decision == "REJECT":
        notify_workflow_event(plan_id, "WORKFLOW_REJECT", updated["title"], comment)
    return dict(updated)


def executive_approve(plan_id: str, decision: str, comment: str, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Tier 3: Executive approves and locks plan as PUBLISHED, or rejects back."""
    decision = decision.upper()
    if decision not in ("APPROVE", "REJECT"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Quyết định phải là APPROVE hoặc REJECT.")
    if decision == "REJECT" and not comment.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Bắt buộc nhập lý do khi trả lại chỉnh sửa.")

    with get_db() as conn:
        plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ dự trù.")
        if plan["status"] != "PENDING_EXEC_APPROVAL":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Hồ sơ không ở trạng thái chờ Lãnh đạo TCT duyệt (hiện tại: {plan['status']}).",
            )

        if decision == "APPROVE":
            new_status = "PUBLISHED"
            action = "EXEC_APPROVE"
            conn.execute(
                """
                UPDATE BUDGET_PLANS
                SET status = 'PUBLISHED', is_locked = 1,
                    published_at = CURRENT_TIMESTAMP, published_by = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (current_user["id"], plan_id),
            )
        else:
            new_status = "REJECTED"
            action = "EXEC_REJECT"
            conn.execute(
                "UPDATE BUDGET_PLANS SET status = 'REJECTED', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (plan_id,),
            )

        _log_approval(conn, plan_id, action, plan["status"], new_status, current_user["id"], comment.strip())
        updated = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()

    event = "WORKFLOW_PUBLISH" if decision == "APPROVE" else "WORKFLOW_REJECT"
    notify_workflow_event(plan_id, event, updated["title"], comment)
    return dict(updated)


async def upload_published_pdf(plan_id: str, file: UploadFile, current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Attach an official signed PDF document to a PUBLISHED budget plan."""
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Chỉ cho phép đính kèm file định dạng .PDF.")

    with get_db() as conn:
        plan = conn.execute("SELECT * FROM BUDGET_PLANS WHERE id = ?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ dự trù.")
        if plan["status"] != "PUBLISHED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Chỉ được phép đính kèm văn bản PDF sau khi hồ sơ đã được duyệt ban hành (PUBLISHED).",
            )

    content = await file.read()
    upload_dir = get_upload_dir()
    att_id = f"ATT_{uuid.uuid4().hex[:10].upper()}"
    safe_name = f"{plan_id}_{att_id}_{Path(filename).name}"
    dest_path = upload_dir / safe_name
    dest_path.write_bytes(content)

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO ATTACHMENTS (id, plan_id, file_name, file_path_or_url, uploaded_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (att_id, plan_id, Path(filename).name, str(dest_path), current_user["id"]),
        )
        row = conn.execute("SELECT * FROM ATTACHMENTS WHERE id = ?", (att_id,)).fetchone()
    return dict(row)


def get_approval_logs(plan_id: str) -> List[Dict[str, Any]]:
    """Return full approval audit trail for a budget plan."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT al.*, u.full_name AS actor_name, u.role AS actor_role
            FROM APPROVAL_LOGS al
            JOIN USERS u ON u.id = al.actor_id
            WHERE al.plan_id = ?
            ORDER BY al.id DESC
            """,
            (plan_id,),
        ).fetchall()
    return [dict(r) for r in rows]
