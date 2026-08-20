"""本地记录存储（SQLite）：防止重复投递 / 重复回复。"""
from __future__ import annotations

import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, db_path: str | Path = "data/records.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT UNIQUE,
                company TEXT,
                title TEXT,
                salary TEXT,
                url TEXT,
                applied_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS replied (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT UNIQUE,
                replied_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        # 旧库迁移：补充 salary 列
        cur.execute("PRAGMA table_info(applications)")
        cols = [r[1] for r in cur.fetchall()]
        if "salary" not in cols:
            cur.execute("ALTER TABLE applications ADD COLUMN salary TEXT")
        self._conn.commit()

    def is_applied(self, job_id: str) -> bool:
        cur = self._conn.cursor()
        cur.execute("SELECT 1 FROM applications WHERE job_id = ?", (job_id,))
        return cur.fetchone() is not None

    def mark_applied(
        self,
        job_id: str,
        company: str = "",
        title: str = "",
        url: str = "",
        salary: str = "",
    ) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO applications (job_id, company, title, salary, url) "
            "VALUES (?, ?, ?, ?, ?)",
            (job_id, company, title, salary, url),
        )
        self._conn.commit()

    def list_applications(self) -> list[dict]:
        """按投递时间倒序返回全部投递记录。"""
        cur = self._conn.cursor()
        cur.execute(
            "SELECT job_id, company, title, salary, url, applied_at "
            "FROM applications ORDER BY id DESC"
        )
        return [
            {
                "job_id": r[0],
                "company": r[1] or "",
                "title": r[2] or "",
                "salary": r[3] or "",
                "url": r[4] or "",
                "applied_at": r[5] or "",
            }
            for r in cur.fetchall()
        ]

    def stats(self) -> dict:
        """返回总投递数、今日投递数、已回复会话数。"""
        cur = self._conn.cursor()
        cur.execute("SELECT COUNT(*) FROM applications")
        total = cur.fetchone()[0]
        cur.execute(
            "SELECT COUNT(*) FROM applications WHERE date(applied_at) = date('now', 'localtime')"
        )
        today = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM replied")
        replied = cur.fetchone()[0]
        return {"total": total, "today": today, "replied": replied}

    def applied_count_today(self) -> int:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM applications WHERE date(applied_at) = date('now', 'localtime')"
        )
        return cur.fetchone()[0]

    def is_replied(self, conversation_id: str) -> bool:
        cur = self._conn.cursor()
        cur.execute("SELECT 1 FROM replied WHERE conversation_id = ?", (conversation_id,))
        return cur.fetchone() is not None

    def mark_replied(self, conversation_id: str) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO replied (conversation_id) VALUES (?)",
            (conversation_id,),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
