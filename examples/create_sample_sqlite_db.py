from __future__ import annotations

import sqlite3
from pathlib import Path


def main() -> None:
    output_path = Path("examples/sample.db")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(output_path)
    cur = conn.cursor()

    cur.executescript(
        """
        DROP TABLE IF EXISTS dim_parent;
        DROP TABLE IF EXISTS fact_child;

        CREATE TABLE dim_parent (
            parent_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL,
            created_at TEXT
        );

        CREATE TABLE fact_child (
            child_id INTEGER PRIMARY KEY,
            parent_id INTEGER,
            amount REAL,
            code TEXT,
            created_at TEXT,
            FOREIGN KEY(parent_id) REFERENCES dim_parent(parent_id)
        );
        """
    )

    parent_rows = [
        (1, "ACTIVE", "2026-01-01"),
        (2, "ACTIVE", "2026-01-02"),
        (3, "INACTIVE", "2026-01-03"),
    ]
    child_rows = [
        (100, 1, 15.5, "A-001", "2026-02-01"),
        (101, 2, 0.0, "A-002", "2026-02-02"),
        (102, 999, -5.0, "bad_code", "2026-02-03"),
        (103, None, 8.0, "A-004", "2026-02-04"),
    ]

    cur.executemany(
        "INSERT INTO dim_parent(parent_id, status, created_at) VALUES (?, ?, ?)",
        parent_rows,
    )
    cur.executemany(
        "INSERT INTO fact_child(child_id, parent_id, amount, code, created_at) VALUES (?, ?, ?, ?, ?)",
        child_rows,
    )

    conn.commit()
    conn.close()

    print(f"SQLite sample database created: {output_path}")


if __name__ == "__main__":
    main()