from .base_adapter import BaseAdapter
from .mysql_adapter import MySQLAdapter
from .postgres_adapter import PostgresAdapter
from .sqlite_adapter import SQLiteAdapter
from .sqlserver_adapter import SQLServerAdapter


def get_adapter(db_type: str):
    normalized = (db_type or "").strip().lower()
    if normalized in {"postgres", "postgresql"}:
        return PostgresAdapter()
    if normalized == "mysql":
        return MySQLAdapter()
    if normalized in {"sqlserver", "mssql"}:
        return SQLServerAdapter()
    if normalized == "sqlite":
        return SQLiteAdapter()
    raise ValueError(f"Unsupported data source type: {db_type}")


__all__ = [
    "BaseAdapter",
    "PostgresAdapter",
    "MySQLAdapter",
    "SQLServerAdapter",
    "SQLiteAdapter",
    "get_adapter",
]