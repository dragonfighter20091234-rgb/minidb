"""MiniDB: a compact educational database engine."""

from .engine import Database, QueryResult
from .errors import ConstraintError, ExecutionError, MiniDBError, ParseError, TransactionError

__all__ = [
    "ConstraintError",
    "Database",
    "ExecutionError",
    "MiniDBError",
    "ParseError",
    "QueryResult",
    "TransactionError",
]
__version__ = "0.1.0"
