from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BaseAdapter:
    name: str = "base"

    def quote_identifier(self, engine, identifier: str) -> str:
        if identifier is None:
            raise ValueError("Identifier cannot be None")
        return engine.dialect.identifier_preparer.quote(identifier)

    def qualified_table_name(self, engine, dataset: str, schema: str | None = None) -> str:
        table_name = self.quote_identifier(engine, dataset)
        if schema:
            schema_name = self.quote_identifier(engine, schema)
            return f"{schema_name}.{table_name}"
        return table_name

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
        return f"(SELECT * FROM {table_ref} LIMIT {int(row_limit)}) AS sampled_rows"

    def text_cast_expression(self, expression: str) -> str:
        return f"CAST({expression} AS TEXT)"

    def length_expression(self, expression: str) -> str:
        return f"LENGTH({self.text_cast_expression(expression)})"
