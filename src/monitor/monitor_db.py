from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


DB_PATH = Path("monitor.db")


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Tạo schema nếu chưa có."""
    with get_connection(db_path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id      TEXT PRIMARY KEY,
                run_at      TEXT NOT NULL,
                profile_run TEXT NOT NULL,
                total_checks INTEGER DEFAULT 0,
                total_fail   INTEGER DEFAULT 0,
                total_error  INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS check_results (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id       TEXT NOT NULL,
                check_id     TEXT NOT NULL,
                dataset      TEXT NOT NULL,
                column_name  TEXT NOT NULL,
                rule_type    TEXT NOT NULL,
                description  TEXT NOT NULL,
                severity     TEXT NOT NULL,
                status       TEXT NOT NULL,
                failed_count INTEGER DEFAULT 0,
                error_message TEXT DEFAULT '',
                FOREIGN KEY (run_id) REFERENCES runs(run_id)
            );

            CREATE TABLE IF NOT EXISTS failed_rows (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id       TEXT NOT NULL,
                check_id     TEXT NOT NULL,
                dataset      TEXT NOT NULL,
                row_data     TEXT NOT NULL,
                FOREIGN KEY (run_id) REFERENCES runs(run_id)
            );
        """)


def save_run(
    run_id: str,
    run_at: str,
    profile_run: str,
    check_results: list[dict[str, Any]],
    db_path: Path = DB_PATH,
) -> None:
    total_fail = sum(1 for r in check_results if r["status"] == "FAIL")
    total_error = sum(1 for r in check_results if r["status"] == "ERROR")

    with get_connection(db_path) as conn:
        conn.execute(
            """INSERT INTO runs (run_id, run_at, profile_run, total_checks, total_fail, total_error)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (run_id, run_at, profile_run, len(check_results), total_fail, total_error),
        )

        for result in check_results:
            conn.execute(
                """INSERT INTO check_results
                   (run_id, check_id, dataset, column_name, rule_type, description, severity, status, failed_count, error_message)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run_id,
                    result["check_id"],
                    result["dataset"],
                    result["column"],
                    result["rule_type"],
                    result["description"],
                    result["severity"],
                    result["status"],
                    result["failed_count"],
                    result["error_message"],
                ),
            )

            for row in result.get("failed_rows", []):
                conn.execute(
                    """INSERT INTO failed_rows (run_id, check_id, dataset, row_data)
                       VALUES (?, ?, ?, ?)""",
                    (run_id, result["check_id"], result["dataset"], json.dumps(row, default=str)),
                )


def load_runs(db_path: Path = DB_PATH) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM runs ORDER BY run_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def load_check_results(run_id: str, db_path: Path = DB_PATH) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM check_results WHERE run_id = ? ORDER BY status DESC, dataset, column_name",
            (run_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def load_failed_rows(run_id: str, check_id: str, db_path: Path = DB_PATH) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT row_data FROM failed_rows WHERE run_id = ? AND check_id = ?",
            (run_id, check_id),
        ).fetchall()
    return [json.loads(r["row_data"]) for r in rows]
