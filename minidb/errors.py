"""Errors raised by MiniDB's parser and execution engine."""


class MiniDBError(Exception):
    """Base class for all expected MiniDB errors."""


class ParseError(MiniDBError):
    """The input is not part of MiniDB's supported SQL subset."""


class ExecutionError(MiniDBError):
    """A valid statement could not be executed against the current database."""


class ConstraintError(ExecutionError):
    """A NOT NULL, PRIMARY KEY, or UNIQUE constraint was violated."""


class TransactionError(ExecutionError):
    """A transaction command was invalid for the current transaction state."""
