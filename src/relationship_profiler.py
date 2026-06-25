from __future__ import annotations

from typing import Any

from sqlalchemy import text

from error_reporter import build_error_row


def profile_relationships(
    engine,
    adapter,
    schema: str | None,
    relationships: list[dict[str, Any]],
    sample_enabled: bool,
    sample_row_limit: int,
    error_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for rel in relationships:
        relationship_id = rel.get("relationship_id", "")
        child_dataset = rel.get("child_dataset")
        child_column = rel.get("child_column")
        parent_dataset = rel.get("parent_dataset")
        parent_column = rel.get("parent_column")
        allow_null_child = bool(rel.get("allow_null_child", True))

        orphan_count = 0
        orphan_percent = 0.0
        examples = ""

        if not all([child_dataset, child_column, parent_dataset, parent_column]):
            print(f"[WARN] invalid relationship config: {rel}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "relationship_profile_config",
                        dataset_name=child_dataset or parent_dataset,
                        column_name=child_column or parent_column,
                        rule_id=relationship_id,
                        error_type="InvalidConfig",
                        error_message=f"Invalid relationship config: {rel}",
                    )
                )
            rows.append(
                {
                    "relationship_id": relationship_id,
                    "child_dataset": child_dataset,
                    "child_column": child_column,
                    "parent_dataset": parent_dataset,
                    "parent_column": parent_column,
                    "orphan_count": orphan_count,
                    "orphan_percent": orphan_percent,
                    "example_orphan_values": examples,
                }
            )
            continue

        child_from = adapter.sampled_from_clause(
            engine,
            child_dataset,
            schema,
            sample_enabled,
            sample_row_limit,
        )
        parent_from = adapter.sampled_from_clause(
            engine,
            parent_dataset,
            schema,
            sample_enabled,
            sample_row_limit,
        )

        q_child_col = adapter.quote_identifier(engine, child_column)
        q_parent_col = adapter.quote_identifier(engine, parent_column)

        if allow_null_child:
            orphan_condition = f"c.{q_child_col} IS NOT NULL AND p.{q_parent_col} IS NULL"
            denominator_condition = f"WHERE c.{q_child_col} IS NOT NULL"
        else:
            orphan_condition = f"p.{q_parent_col} IS NULL"
            denominator_condition = ""

        orphan_count_sql = text(
            f"""
            SELECT COUNT(*)
            FROM {child_from} c
            LEFT JOIN {parent_from} p
                ON c.{q_child_col} = p.{q_parent_col}
            WHERE {orphan_condition}
            """
        )

        denominator_sql = text(
            f"""
            SELECT COUNT(*)
            FROM {child_from} c
            {denominator_condition}
            """
        )

        example_sql = text(
            f"""
            SELECT DISTINCT c.{q_child_col} AS orphan_value
            FROM {child_from} c
            LEFT JOIN {parent_from} p
                ON c.{q_child_col} = p.{q_parent_col}
            WHERE {orphan_condition}
            """
        )

        try:
            with engine.connect() as conn:
                orphan_count = int(conn.execute(orphan_count_sql).scalar_one() or 0)
                denominator = int(conn.execute(denominator_sql).scalar_one() or 0)
                example_values = [
                    str(item[0])
                    for item in conn.execute(example_sql).fetchmany(5)
                    if item[0] is not None
                ]
                examples = " | ".join(example_values)
                orphan_percent = (orphan_count / denominator * 100) if denominator else 0.0
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] relationship profiler failed for '{relationship_id}': {exc}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "relationship_profile",
                        dataset_name=child_dataset,
                        column_name=child_column,
                        rule_id=relationship_id,
                        error_message=str(exc),
                        exception=exc,
                        sql_excerpt=(
                            f"LEFT JOIN {parent_from} ON c.{q_child_col} = p.{q_parent_col}"
                        ),
                    )
                )

        rows.append(
            {
                "relationship_id": relationship_id,
                "child_dataset": child_dataset,
                "child_column": child_column,
                "parent_dataset": parent_dataset,
                "parent_column": parent_column,
                "orphan_count": orphan_count,
                "orphan_percent": round(orphan_percent, 6),
                "example_orphan_values": examples,
            }
        )

    return rows
