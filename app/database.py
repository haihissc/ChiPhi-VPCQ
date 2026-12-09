"""Database initialization, connection helper, and seed data for CNS Budget & Expense Management."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "cns_budget.db"
DEFAULT_UPLOAD_DIR = BASE_DIR / "uploads"


def get_db_path() -> Path:
    """Return configured SQLite database path."""
    return Path(os.environ.get("CNS_DB_PATH", str(DEFAULT_DB_PATH)))


def get_upload_dir() -> Path:
    """Return configured PDF upload directory."""
    path = Path(os.environ.get("CNS_UPLOAD_DIR", str(DEFAULT_UPLOAD_DIR)))
    path.mkdir(parents=True, exist_ok=True)
    return path


def hash_password(password: str) -> str:
    """Hash a plaintext password using SHA-256 with a static application salt."""
    salted = f"cns_vpcq_2026::{password}".encode("utf-8")
    return hashlib.sha256(salted).hexdigest()


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row_factory=sqlite3.Row and foreign keys enabled."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ROLES (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    is_system INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS USERS (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    department TEXT NOT NULL,
    assigned_groups TEXT DEFAULT '[]',
    is_active INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS BUSINESS_GROUPS (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS BUDGET_PLANS (
    id TEXT PRIMARY KEY,
    plan_year INTEGER UNIQUE NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('DRAFT', 'PENDING_DEPT_HEAD', 'PENDING_EXEC_APPROVAL', 'PUBLISHED', 'REJECTED')),
    is_locked INTEGER DEFAULT 0,
    published_at DATETIME,
    published_by TEXT REFERENCES USERS(id),
    created_by TEXT REFERENCES USERS(id),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS BUDGET_ITEMS (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES BUDGET_PLANS(id) ON DELETE CASCADE,
    item_code TEXT NOT NULL,
    plan_year INTEGER NOT NULL,
    group_id TEXT NOT NULL REFERENCES BUSINESS_GROUPS(id),
    content TEXT NOT NULL,
    item_type TEXT NOT NULL CHECK(item_type IN ('RECURRING', 'NEW')),
    prev_year_cost REAL DEFAULT 0,
    est_curr_year_cost REAL DEFAULT 0,
    total_budget REAL NOT NULL DEFAULT 0,
    m01 REAL DEFAULT 0,
    m02 REAL DEFAULT 0,
    m03 REAL DEFAULT 0,
    m04 REAL DEFAULT 0,
    m05 REAL DEFAULT 0,
    m06 REAL DEFAULT 0,
    m07 REAL DEFAULT 0,
    m08 REAL DEFAULT 0,
    m09 REAL DEFAULT 0,
    m10 REAL DEFAULT 0,
    m11 REAL DEFAULT 0,
    m12 REAL DEFAULT 0,
    owner_id TEXT NOT NULL REFERENCES USERS(id),
    completion_status TEXT NOT NULL DEFAULT 'NOT_STARTED' CHECK(completion_status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED')),
    source_item_id TEXT,
    UNIQUE(plan_id, item_code)
);

CREATE TABLE IF NOT EXISTS APPROVAL_LOGS (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL REFERENCES BUDGET_PLANS(id) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK(action IN ('SUBMIT', 'DEPT_APPROVE', 'DEPT_REJECT', 'EXEC_APPROVE', 'EXEC_REJECT')),
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    actor_id TEXT NOT NULL REFERENCES USERS(id),
    comment TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ATTACHMENTS (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES BUDGET_PLANS(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    file_path_or_url TEXT NOT NULL,
    uploaded_by TEXT NOT NULL REFERENCES USERS(id),
    uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS EXPENSE_RECORDS (
    id TEXT PRIMARY KEY,
    budget_item_id TEXT NOT NULL REFERENCES BUDGET_ITEMS(id) ON DELETE RESTRICT,
    expense_type TEXT NOT NULL CHECK(expense_type IN ('PERIODIC', 'ADHOC')),
    title TEXT NOT NULL,
    amount REAL NOT NULL CHECK(amount >= 0),
    expense_date TEXT NOT NULL,
    expense_month INTEGER NOT NULL CHECK(expense_month BETWEEN 1 AND 12),
    due_date TEXT,
    is_variance INTEGER DEFAULT 0,
    variance_reason TEXT,
    status TEXT NOT NULL DEFAULT 'COMPLETED' CHECK(status IN ('PENDING', 'COMPLETED')),
    created_by TEXT NOT NULL REFERENCES USERS(id),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS EMAIL_ALERTS_LOG (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_type TEXT NOT NULL CHECK(alert_type IN ('WORKFLOW_SUBMIT', 'WORKFLOW_REJECT', 'WORKFLOW_PUBLISH', 'DUE_SOON')),
    ref_id TEXT NOT NULL,
    recipient_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL CHECK(status IN ('SENT', 'FAILED'))
);
"""


def init_db(seed: bool = True) -> None:
    """Create tables and seed initial CNS demo data only once (when USERS is empty)."""
    with get_db() as conn:
        conn.executescript(SCHEMA_SQL)
        if not seed:
            return

        # Seed only on a fresh database so user/admin edits persist across restarts
        existing_users = conn.execute("SELECT COUNT(*) AS cnt FROM USERS").fetchone()["cnt"]
        if existing_users > 0:
            return

        roles = [
            ("STAFF", "Nhân viên mua sắm", "Lập dự trù & ghi nhận mua sắm theo nhóm nghiệp vụ được giao", 1),
            ("DEPT_HEAD", "Trưởng Phòng/Ban", "Kiểm tra, duyệt cấp Phòng/Ban và theo dõi toàn đơn vị", 1),
            ("EXECUTIVE", "Lãnh đạo Tổng Công ty", "Duyệt ban hành chính thức (PUBLISHED) và khóa số liệu", 1),
            ("ADMIN", "Quản trị hệ thống", "Quản lý tài khoản, vai trò, nhóm nghiệp vụ", 1),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO ROLES (id, name, description, is_system) VALUES (?, ?, ?, ?)",
            roles,
        )

        groups = [
            ("CNTT", "Công nghệ thông tin", "Phần mềm, bản quyền, thiết bị CNTT"),
            ("VPP", "Văn phòng phẩm & Tạp phẩm", "Giấy in, mực in, văn phòng phẩm định kỳ"),
            ("SUA_CHUA", "Sửa chữa & Bảo trì", "Bảo trì cơ sở vật chất, điều hòa, thang máy"),
            ("THUE_DV", "Thuê dịch vụ & Hạ tầng", "Internet, điện nước, bảo vệ, vệ sinh"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO BUSINESS_GROUPS (id, name, description) VALUES (?, ?, ?)",
            groups,
        )

        default_pw = hash_password("123456")
        users = [
            ("U001", "staff_cntt@cns.com.vn", default_pw, "Nguyễn Văn An", "STAFF", "Văn phòng Cơ quan", json.dumps(["CNTT", "THUE_DV"])),
            ("U002", "staff_vpp@cns.com.vn", default_pw, "Trần Thị Bình", "STAFF", "Văn phòng Cơ quan", json.dumps(["VPP", "SUA_CHUA"])),
            ("U003", "dept_head@cns.com.vn", default_pw, "Lê Minh Cường", "DEPT_HEAD", "Văn phòng Cơ quan", json.dumps([])),
            ("U004", "exec@cns.com.vn", default_pw, "Phạm Hoàng Dũng", "EXECUTIVE", "Ban Tổng Giám đốc", json.dumps([])),
            ("U005", "admin@cns.com.vn", default_pw, "Quản trị viên CNS", "ADMIN", "Phòng CNTT", json.dumps([])),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO USERS (id, username, password_hash, full_name, role, department, assigned_groups)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            users,
        )

        # Seed a 2026 DRAFT budget plan if not present
        conn.execute(
            """
            INSERT OR IGNORE INTO BUDGET_PLANS (id, plan_year, title, status, is_locked, created_by)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("PLAN_2026", 2026, "Dự trù Chi phí Văn phòng Cơ quan CNS năm 2026", "DRAFT", 0, "U001"),
        )

        sample_items = [
            (
                "ITEM_2026_001", "PLAN_2026", "HM-2026-001", 2026, "CNTT",
                "Gia hạn bản quyền Microsoft 365 & Bảo mật", "RECURRING",
                115000000, 118000000, 120000000,
                10000000, 10000000, 10000000, 10000000, 10000000, 10000000,
                10000000, 10000000, 10000000, 10000000, 10000000, 10000000,
                "U001", "NOT_STARTED", None,
            ),
            (
                "ITEM_2026_002", "PLAN_2026", "HM-2026-002", 2026, "THUE_DV",
                "Thuê đường truyền Internet Leased Line", "RECURRING",
                96000000, 96000000, 96000000,
                8000000, 8000000, 8000000, 8000000, 8000000, 8000000,
                8000000, 8000000, 8000000, 8000000, 8000000, 8000000,
                "U001", "NOT_STARTED", None,
            ),
            (
                "ITEM_2026_003", "PLAN_2026", "HM-2026-003", 2026, "VPP",
                "Văn phòng phẩm & Giấy in định kỳ hàng quý", "RECURRING",
                58000000, 60000000, 60000000,
                15000000, 0, 0, 15000000, 0, 0,
                15000000, 0, 0, 15000000, 0, 0,
                "U002", "NOT_STARTED", None,
            ),
            (
                "ITEM_2026_004", "PLAN_2026", "HM-2026-004", 2026, "SUA_CHUA",
                "Nâng cấp hệ thống điều hòa phòng họp tầng 3", "NEW",
                0, 0, 85000000,
                0, 0, 0, 0, 85000000, 0,
                0, 0, 0, 0, 0, 0,
                "U002", "NOT_STARTED", None,
            ),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO BUDGET_ITEMS (
                id, plan_id, item_code, plan_year, group_id, content, item_type,
                prev_year_cost, est_curr_year_cost, total_budget,
                m01, m02, m03, m04, m05, m06, m07, m08, m09, m10, m11, m12,
                owner_id, completion_status, source_item_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sample_items,
        )
