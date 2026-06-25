from __future__ import annotations

from typing import Any

from sqlalchemy import text


MAX_SAMPLE_ROWS = 50  # số dòng lỗi tối đa lưu lại để hiển thị


def run_checks(
    engine,
    checks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Chạy từng check SQL, trả về failed rows thực tế.
    """
    results: list[dict[str, Any]] = []

    for check in checks:
        failed_rows: list[dict[str, Any]] = []
        failed_count = 0
        status = "PASS"
        error_message = ""

        try:
            with engine.connect() as conn:
                # lấy sample rows để hiển thị
                sample_sql = text(
                    f"SELECT * FROM ({check['sql']}) AS _check LIMIT {MAX_SAMPLE_ROWS}"
                )
                rows = conn.execute(sample_sql).mappings().fetchall()
                failed_rows = [dict(r) for r in rows]

                if failed_rows:
                    status = "FAIL"
                    # đếm tổng thực sự (có thể nhiều hơn MAX_SAMPLE_ROWS)
                    count_sql = text(
                        f"SELECT COUNT(*) FROM ({check['sql']}) AS _count"
                    )
                    failed_count = int(conn.execute(count_sql).scalar() or 0)
                else:
                    status = "PASS"
                    failed_count = 0

        except Exception as exc:
            status = "ERROR"
            error_message = str(exc)

        results.append({
            "check_id": check["check_id"],
            "dataset": check["dataset"],
            "column": check["column"],
            "rule_type": check["rule_type"],
            "description": check["description"],
            "severity": check["severity"],
            "status": status,
            "failed_count": failed_count,
            "failed_rows": failed_rows,
            "error_message": error_message,
        })

    return results
