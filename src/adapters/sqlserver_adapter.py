from __future__ import annotations

from dataclasses import dataclass

from .base_adapter import BaseAdapter


@dataclass
class SQLServerAdapter(BaseAdapter):
    name: str = "sqlserver"

    def sampled_from_clause(
        self,
        engine,
        dataset: str,
        schema: str | None,
        sample_enabled: bool,
        row_limit: int,
    ) -> str:
        table_ref = self.qualified_table_name(engine, dataset, schema)
        if not sample_enabled:
            return table_ref
        return f"(SELECT TOP ({int(row_limit)}) * FROM {table_ref}) AS sampled_rows"

    def text_cast_expression(self, expression: str) -> str:
        return f"CAST({expression} AS NVARCHAR(MAX))"

    def length_expression(self, expression: str) -> str:
        return f"LEN({self.text_cast_expression(expression)})"
