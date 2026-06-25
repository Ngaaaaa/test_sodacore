from dataclasses import dataclass

from .base_adapter import BaseAdapter


@dataclass
class PostgresAdapter(BaseAdapter):
    name: str = "postgres"