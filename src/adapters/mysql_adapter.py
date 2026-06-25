from dataclasses import dataclass

from .base_adapter import BaseAdapter


@dataclass
class MySQLAdapter(BaseAdapter):
    name: str = "mysql"

    def text_cast_expression(self, expression: str) -> str:
        return f"CAST({expression} AS CHAR)"
