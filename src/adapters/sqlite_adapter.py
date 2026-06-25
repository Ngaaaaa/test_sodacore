from dataclasses import dataclass

from .base_adapter import BaseAdapter


@dataclass
class SQLiteAdapter(BaseAdapter):
    name: str = "sqlite"