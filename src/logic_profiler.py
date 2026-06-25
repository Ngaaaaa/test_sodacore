from __future__ import annotations

from typing import Any

from sqlalchemy import text

from error_reporter import build_error_row


def profile_business_logic(
    engine,
    rules: list[dict[str, Any]],
    error_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for rule in rules:
        rule_id = rule.get("rule_id", "")
        dataset = rule.get("dataset", "")
        description = rule.get("description", "")
        severity = rule.get("severity", "warn")
        failed_rows_sql = (rule.get("failed_rows_sql") or "").strip()

        failed_count = 0
        status = "PASS"
        error_message = ""

        if not failed_rows_sql:
            status = "ERROR"
            error_message = "failed_rows_sql is empty"
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "business_logic_profile_config",
                        dataset_name=dataset,
                        rule_id=rule_id,
                        error_type="InvalidConfig",
                        error_message=error_message,
                    )
                )
            rows.append(
                {
                    "rule_id": rule_id,
                    "dataset": dataset,
                    "description": description,
                    "severity": severity,
                    "failed_count": failed_count,
                    "status": status,
                    "error_message": error_message,
                }
            )
            continue

        wrapped_count_sql = text(
            f"SELECT COUNT(*) AS failed_count FROM ({failed_rows_sql}) AS failed_rows"
        )

        try:
            with engine.connect() as conn:
                failed_count = int(conn.execute(wrapped_count_sql).scalar_one() or 0)
            status = "FAIL" if failed_count > 0 else "PASS"
        except Exception as exc:  # pragma: no cover
            status = "ERROR"
            error_message = str(exc)
            print(f"[WARN] business logic profiler failed for '{rule_id}': {exc}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "business_logic_profile",
                        dataset_name=dataset,
                        rule_id=rule_id,
                        error_message=error_message,
                        exception=exc,
                        sql_excerpt=failed_rows_sql,
                    )
                )

        rows.append(
            {
                "rule_id": rule_id,
                "dataset": dataset,
                "description": description,
                "severity": severity,
                "failed_count": failed_count,
                "status": status,
                "error_message": error_message,
            }
        )

    return rows
