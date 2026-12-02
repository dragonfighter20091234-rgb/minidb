"""MiniDB: a compact educational database engine."""

from .engine import Database, QueryResult
from .errors import ConstraintError, ExecutionError, MiniDBError, ParseError, TransactionError

__all__ = [
    "Database",
    "QueryResult",
    "MiniDBError",
    "ParseError",
    "ExecutionError",
    "ConstraintError",
    "TransactionError",
]
__version__ = "0.1.0"
