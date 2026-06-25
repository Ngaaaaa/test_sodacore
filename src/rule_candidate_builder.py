from __future__ import annotations

from typing import Any


def build_rule_candidates(
    config: dict[str, Any],
    table_profile_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []

    def add_candidate(
        dataset_name: str,
        column_name: str,
        rule_type: str,
        suggested_sodacl: str,
        reason: str,
        confidence: str,
        source_profile_file: str,
    ) -> None:
        candidates.append(
            {
                "dataset_name": dataset_name,
                "column_name": column_name,
                "rule_type": rule_type,
                "suggested_sodacl": suggested_sodacl,
                "reason": reason,
                "confidence": confidence,
                "source_profile_file": source_profile_file,
                "review_status": "pending",
            }
        )

    for row in table_profile_rows:
        dataset_name = row.get("dataset_name")
        row_count = row.get("row_count")
        if dataset_name and isinstance(row_count, int) and row_count > 0:
            add_candidate(
                dataset_name=dataset_name,
                column_name="",
                rule_type="table_not_empty",
                suggested_sodacl="row_count > 0",
                reason="Dataset has data during profiling and should not be empty.",
                confidence="high",
                source_profile_file="table_profile.csv",
            )

    hints = config.get("column_rules_hint", {})

    for item in hints.get("required_columns", []):
        dataset = item.get("dataset", "")
        for column in item.get("columns", []):
            add_candidate(
                dataset_name=dataset,
                column_name=column,
                rule_type="completeness",
                suggested_sodacl=f"missing_count({column}) = 0",
                reason="Column is declared as required in config.",
                confidence="high",
                source_profile_file="profiling_config.yml",
            )

    for item in hints.get("unique_candidates", []):
        dataset = item.get("dataset", "")
        for column in item.get("columns", []):
            add_candidate(
                dataset_name=dataset,
                column_name=column,
                rule_type="uniqueness",
                suggested_sodacl=f"duplicate_count({column}) = 0",
                reason="Column is declared as unique candidate in config.",
                confidence="high",
                source_profile_file="profiling_config.yml",
            )

    for item in hints.get("regex_candidates", []):
        dataset = item.get("dataset", "")
        column = item.get("column", "")
        pattern = item.get("pattern", "")
        suggestion = (
            f"invalid_count({column}) = 0:\n"
            f"  valid regex: '{pattern}'"
        )
        add_candidate(
            dataset_name=dataset,
            column_name=column,
            rule_type="validity_regex",
            suggested_sodacl=suggestion,
            reason="Regex rule is declared in config.",
            confidence="high",
            source_profile_file="profiling_config.yml",
        )

    for item in hints.get("valid_value_candidates", []):
        dataset = item.get("dataset", "")
        column = item.get("column", "")
        values = item.get("values", [])
        suggestion = (
            f"invalid_count({column}) = 0:\n"
            f"  valid values: {values}"
        )
        add_candidate(
            dataset_name=dataset,
            column_name=column,
            rule_type="validity_values",
            suggested_sodacl=suggestion,
            reason="Valid values are declared in config.",
            confidence="high",
            source_profile_file="profiling_config.yml",
        )

    for item in hints.get("numeric_range_candidates", []):
        dataset = item.get("dataset", "")
        column = item.get("column", "")
        min_value = item.get("min")
        max_value = item.get("max")

        parts: list[str] = []
        if min_value is not None:
            parts.append(f"min({column}) >= {min_value}")
        if max_value is not None:
            parts.append(f"max({column}) <= {max_value}")

        if not parts:
            continue

        add_candidate(
            dataset_name=dataset,
            column_name=column,
            rule_type="range_check",
            suggested_sodacl="\n".join(parts),
            reason="Numeric range candidate is declared in config.",
            confidence="high",
            source_profile_file="profiling_config.yml",
        )

    for relation in config.get("relationships", []):
        relationship_id = relation.get("relationship_id", "")
        child_dataset = relation.get("child_dataset", "")
        child_column = relation.get("child_column", "")
        parent_dataset = relation.get("parent_dataset", "")
        parent_column = relation.get("parent_column", "")

        suggestion = (
            "failed rows:\n"
            f"  name: {relationship_id}\n"
            "  fail query: |\n"
            "    SELECT c.*\n"
            f"    FROM {child_dataset} c\n"
            f"    LEFT JOIN {parent_dataset} p\n"
            f"      ON c.{child_column} = p.{parent_column}\n"
            f"    WHERE c.{child_column} IS NOT NULL\n"
            f"      AND p.{parent_column} IS NULL"
        )
        add_candidate(
            dataset_name=child_dataset,
            column_name=child_column,
            rule_type="relationship_check",
            suggested_sodacl=suggestion,
            reason="Relationship integrity rule is declared in config.",
            confidence="high",
            source_profile_file="profiling_config.yml",
        )

    for rule in config.get("business_logic_rules", []):
        rule_id = rule.get("rule_id", "")
        dataset = rule.get("dataset", "")
        failed_rows_sql = (rule.get("failed_rows_sql") or "").strip()

        suggestion = (
            "failed rows:\n"
            f"  name: {rule_id}\n"
            "  fail query: |\n"
            + "\n".join([f"    {line}" for line in failed_rows_sql.splitlines()])
        )

        add_candidate(
            dataset_name=dataset,
            column_name="",
            rule_type="business_logic",
            suggested_sodacl=suggestion,
            reason="Business logic rule is declared in config.",
            confidence="high",
            source_profile_file="profiling_config.yml",
        )

    return candidates