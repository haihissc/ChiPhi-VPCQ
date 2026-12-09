"""Authentication, session tokens, and 4-role RBAC enforcement."""

import json
import secrets
from typing import Any, Dict, Iterable, Optional

from fastapi import Depends, Header, HTTPException, status

from app.database import get_db, hash_password

# In-memory session store: token -> user_id (sufficient for single-node FastAPI;
# can be swapped to Redis/JWT without changing module callers).
_SESSIONS: Dict[str, str] = {}


def _serialize_user(row: Any) -> Dict[str, Any]:
    """Convert a USERS sqlite3.Row into a safe public user dict."""
    assigned_groups = json.loads(row["assigned_groups"] or "[]")
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "department": row["department"],
        "assigned_groups": assigned_groups,
        "is_active": bool(row["is_active"]),
    }


def authenticate_user(username: str, password: str) -> Dict[str, Any]:
    """Verify credentials and issue a session token."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM USERS WHERE username = ? AND is_active = 1",
            (username.strip(),),
        ).fetchone()

    if not row or row["password_hash"] != hash_password(password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập hoặc mật khẩu không chính xác.",
        )

    token = secrets.token_urlsafe(32)
    _SESSIONS[token] = row["id"]
    return {"token": token, "user": _serialize_user(row)}


def get_current_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    """FastAPI dependency: resolve Bearer token to current active user."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Thiếu token xác thực.",
        )
    token = authorization.split(" ", 1)[1].strip()
    user_id = _SESSIONS.get(token)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
        )

    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM USERS WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tài khoản không tồn tại hoặc đã bị khóa.",
        )
    return _serialize_user(row)


def require_roles(allowed_roles: Iterable[str]):
    """Return a FastAPI dependency enforcing role membership."""
    allowed = set(allowed_roles)

    def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user["role"] not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Vai trò {user['role']} không có quyền thực hiện thao tác này.",
            )
        return user

    return _checker


def ensure_group_permission(user: Dict[str, Any], group_id: str) -> None:
    """Enforce that STAFF can only mutate items/expenses in their assigned_groups."""
    if user["role"] == "STAFF" and group_id not in user["assigned_groups"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Nhân viên không có quyền thao tác trên nhóm nghiệp vụ '{group_id}'.",
        )
