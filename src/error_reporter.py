from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import traceback


ERROR_REPORT_COLUMNS = [
    "recorded_at",
    "stage",
    "dataset_name",
    "column_name",
    "rule_id",
    "error_type",
    "error_message",
    "source_file",
    "source_line",
    "sql_excerpt",
]


def _extract_exception_location(exc: Exception) -> tuple[str, int | None]:
    tb_entries = traceback.extract_tb(exc.__traceback__)
    if not tb_entries:
        return "", None
    last = tb_entries[-1]
    return Path(last.filename).name, int(last.lineno)


def build_error_row(
    stage: str,
    *,
    dataset_name: str | None = None,
    column_name: str | None = None,
    rule_id: str | None = None,
    error_message: str = "",
    error_type: str = "",
    source_file: str = "",
    source_line: int | None = None,
    sql_excerpt: str = "",
    exception: Exception | None = None,
) -> dict[str, Any]:
    if exception is not None:
        if not error_type:
            error_type = type(exception).__name__
        if not error_message:
            error_message = str(exception)
        if not source_file and source_line is None:
            source_file, source_line = _extract_exception_location(exception)

    return {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "dataset_name": dataset_name or "",
        "column_name": column_name or "",
        "rule_id": rule_id or "",
        "error_type": error_type or "UnknownError",
        "error_message": error_message,
        "source_file": source_file,
        "source_line": source_line,
        "sql_excerpt": sql_excerpt,
    }
