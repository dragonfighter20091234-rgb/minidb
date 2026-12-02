"""MiniDB's storage, transaction, index, and query execution layer."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ConstraintError, ExecutionError, TransactionError
from .parser import parse


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...] = ()
    rows: tuple[dict[str, Any], ...] = ()
    row_count: int = 0
    plan: str | None = None


class Database:
    """A small, single-process database stored in one atomically replaced JSON file.

    MiniDB is educational software. It demonstrates query planning and transaction
    boundaries; it does not provide multi-process locking or production durability.
    """

    FORMAT_VERSION = 1

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._transaction_snapshot: dict[str, Any] | None = None
        self._state: dict[str, Any] = {"format_version": self.FORMAT_VERSION, "tables": {}}
        if self.path.exists():
            self._load()
        self._indexes: dict[str, dict[str, list[tuple[Any, int]]]] = {}
        self._rebuild_indexes()

    @property
    def in_transaction(self) -> bool:
        return self._transaction_snapshot is not None

    def execute(self, sql: str) -> QueryResult:
        """Execute one SQL statement from MiniDB's documented subset."""
        statement = parse(sql)
        with self._lock:
            op = statement["op"]
            if op == "begin":
                if self.in_transaction:
                    raise TransactionError("A transaction is already active")
                self._transaction_snapshot = copy.deepcopy(self._state)
                return QueryResult(row_count=0)
            if op == "commit":
                if not self.in_transaction:
                    raise TransactionError("No transaction is active")
                self._persist()
                self._transaction_snapshot = None
                return QueryResult(row_count=0)
            if op == "rollback":
                if not self.in_transaction:
                    raise TransactionError("No transaction is active")
                self._state = self._transaction_snapshot
                self._transaction_snapshot = None
                self._rebuild_indexes()
                return QueryResult(row_count=0)
            if op == "explain":
                return self._explain(statement["statement"])

            mutating = op in {"create_table", "create_index", "insert", "update", "delete"}
            # Every statement is atomic even inside an explicit transaction. A
            # failed statement rolls back to its entry state but leaves the outer
            # transaction open for the caller to decide what to do next.
            snapshot = copy.deepcopy(self._state) if mutating else None
            try:
                result = self._execute(statement)
                if mutating:
                    self._rebuild_indexes()
                    if not self.in_transaction:
                        self._persist()
                return result
            except Exception:
                if snapshot is not None:
                    self._state = snapshot
                    self._rebuild_indexes()
                raise

    def _execute(self, statement: dict[str, Any]) -> QueryResult:
        op = statement["op"]
        if op == "create_table":
            return self._create_table(statement)
        if op == "create_index":
            return self._create_index(statement)
        if op == "insert":
            return self._insert(statement)
        if op == "select":
            return self._select(statement)
        if op == "update":
            return self._update(statement)
        if op == "delete":
            return self._delete(statement)
        raise ExecutionError(f"Unsupported operation {op!r}")

    def _load(self) -> None:
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ExecutionError(f"Could not read database file {self.path}: {exc}") from exc
        if state.get("format_version") != self.FORMAT_VERSION or not isinstance(
            state.get("tables"), dict
        ):
            raise ExecutionError("Database file has an unsupported or invalid format")
        self._state = state

    def _persist(self) -> None:
        """Write a complete snapshot then atomically replace the previous one."""
        encoded = json.dumps(self._state, ensure_ascii=False, separators=(",", ":"))
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temp_path = Path(handle.name)
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.path)
        except OSError as exc:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            raise ExecutionError(f"Could not persist database file {self.path}: {exc}") from exc

    def _table(self, name: str) -> dict[str, Any]:
        try:
            return self._state["tables"][name]
        except KeyError as exc:
            raise ExecutionError(f"Table {name!r} does not exist") from exc

    @staticmethod
    def _column(table: dict[str, Any], name: str) -> dict[str, Any]:
        for column in table["columns"]:
            if column["name"] == name:
                return column
        raise ExecutionError(f"Column {name!r} does not exist")

    def _create_table(self, statement: dict[str, Any]) -> QueryResult:
        name = statement["table"]
        if name in self._state["tables"]:
            raise ExecutionError(f"Table {name!r} already exists")
        columns = statement["columns"]
        names = [column["name"] for column in columns]
        if not columns or len(names) != len(set(names)):
            raise ExecutionError("A table needs at least one uniquely named column")
        indexes = []
        for column in columns:
            if column["primary_key"] or column["unique"]:
                indexes.append(
                    {"name": f"unique_{column['name']}", "column": column["name"], "unique": True}
                )
        self._state["tables"][name] = {
            "columns": columns,
            "rows": [],
            "next_rowid": 1,
            "indexes": indexes,
        }
        return QueryResult(row_count=0)

    def _create_index(self, statement: dict[str, Any]) -> QueryResult:
        table = self._table(statement["table"])
        self._column(table, statement["column"])
        if any(index["name"] == statement["index"] for index in table["indexes"]):
            raise ExecutionError(f"Index {statement['index']!r} already exists")
        index = {
            "name": statement["index"],
            "column": statement["column"],
            "unique": statement["unique"],
        }
        table["indexes"].append(index)
        if index["unique"]:
            self._validate_unique(table)
        return QueryResult(row_count=0)

    def _coerce(self, value: Any, column: dict[str, Any]) -> Any:
        if value is None:
            if column["not_null"]:
                raise ConstraintError(f"Column {column['name']!r} cannot be NULL")
            return None
        kind = column["type"]
        valid = {
            "TEXT": lambda v: isinstance(v, str),
            "INTEGER": lambda v: isinstance(v, int) and not isinstance(v, bool),
            "REAL": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "BOOLEAN": lambda v: isinstance(v, bool),
        }[kind](value)
        if not valid:
            raise ConstraintError(
                f"Column {column['name']!r} expects {kind}, received {type(value).__name__}"
            )
        return float(value) if kind == "REAL" else value

    def _insert(self, statement: dict[str, Any]) -> QueryResult:
        table = self._table(statement["table"])
        if len(statement["columns"]) != len(statement["values"]):
            raise ExecutionError("INSERT column and value counts do not match")
        if len(set(statement["columns"])) != len(statement["columns"]):
            raise ExecutionError("INSERT contains a duplicate column")
        values = dict(zip(statement["columns"], statement["values"], strict=True))
        row = {}
        for column in table["columns"]:
            row[column["name"]] = self._coerce(values.get(column["name"]), column)
        unknown = set(values) - {column["name"] for column in table["columns"]}
        if unknown:
            raise ExecutionError(f"Unknown column(s): {', '.join(sorted(unknown))}")
        row["__rowid"] = table["next_rowid"]
        table["rows"].append(row)
        try:
            self._validate_unique(table)
        except Exception:
            table["rows"].pop()
            raise
        table["next_rowid"] += 1
        return QueryResult(row_count=1)

    def _condition_matches(
        self, row: dict[str, Any], conditions: list[tuple[str, str, Any]], table: dict[str, Any]
    ) -> bool:
        for name, operator, raw_expected in conditions:
            column = self._column(table, name)
            expected = self._coerce(raw_expected, {**column, "not_null": False})
            actual = row[name]
            if actual is None or expected is None:
                matched = operator == "=" and actual is None and expected is None
                if operator in ("!=", "<>"):
                    matched = (actual is None) != (expected is None)
            else:
                matched = {
                    "=": actual == expected,
                    "!=": actual != expected,
                    "<>": actual != expected,
                    "<": actual < expected,
                    "<=": actual <= expected,
                    ">": actual > expected,
                    ">=": actual >= expected,
                }[operator]
            if not matched:
                return False
        return True

    def _candidate_rowids(
        self, table_name: str, table: dict[str, Any], conditions: list[tuple[str, str, Any]]
    ) -> set[int] | None:
        indexes = self._indexes.get(table_name, {})
        for name, operator, value in conditions:
            entries = indexes.get(name)
            if entries is None or value is None:
                continue
            try:
                value = self._coerce(value, {**self._column(table, name), "not_null": False})
            except ConstraintError:
                continue
            if operator == "=":
                left = bisect_left(entries, (value, -1))
                right = bisect_right(entries, (value, float("inf")))
                return {rowid for _, rowid in entries[left:right]}
            if operator in ("!=", "<>"):
                left = bisect_left(entries, (value, -1))
                right = bisect_right(entries, (value, float("inf")))
                equal = {rowid for _, rowid in entries[left:right]}
                return {rowid for _, rowid in entries} - equal
            if operator in ("<", "<=", ">", ">="):
                left = bisect_left(entries, (value, -1))
                right = bisect_right(entries, (value, float("inf")))
                selected = (
                    entries[:left]
                    if operator == "<"
                    else entries[:right]
                    if operator == "<="
                    else entries[right:]
                    if operator == ">"
                    else entries[left:]
                )
                return {rowid for _, rowid in selected}
        return None

    def _select(self, statement: dict[str, Any]) -> QueryResult:
        name = statement["table"]
        table = self._table(name)
        selected = self._candidate_rowids(name, table, statement["where"])
        rows = [
            row
            for row in table["rows"]
            if (selected is None or row["__rowid"] in selected)
            and self._condition_matches(row, statement["where"], table)
        ]
        order = statement["order"]
        if order:
            self._column(table, order)
            rows.sort(
                key=lambda row: (row[order] is None, row[order]), reverse=statement["descending"]
            )
        limit = statement["limit"]
        if limit is not None:
            if not isinstance(limit, int) or limit < 0:
                raise ExecutionError("LIMIT must be a non-negative integer")
            rows = rows[:limit]
        columns = statement["columns"]
        if columns == ["*"]:
            columns = [column["name"] for column in table["columns"]]
        for column in columns:
            self._column(table, column)
        projected = tuple({column: row[column] for column in columns} for row in rows)
        return QueryResult(
            tuple(columns), projected, len(rows), self._plan(name, statement["where"])
        )

    def _update(self, statement: dict[str, Any]) -> QueryResult:
        table = self._table(statement["table"])
        columns = {column["name"]: column for column in table["columns"]}
        for name in statement["changes"]:
            if name not in columns:
                raise ExecutionError(f"Column {name!r} does not exist")
        count = 0
        for row in table["rows"]:
            if self._condition_matches(row, statement["where"], table):
                for name, value in statement["changes"].items():
                    row[name] = self._coerce(value, columns[name])
                count += 1
        self._validate_unique(table)
        return QueryResult(row_count=count)

    def _delete(self, statement: dict[str, Any]) -> QueryResult:
        table = self._table(statement["table"])
        before = len(table["rows"])
        table["rows"] = [
            row
            for row in table["rows"]
            if not self._condition_matches(row, statement["where"], table)
        ]
        return QueryResult(row_count=before - len(table["rows"]))

    @staticmethod
    def _validate_unique(table: dict[str, Any]) -> None:
        unique_columns = {
            column["name"]
            for column in table["columns"]
            if column["primary_key"] or column["unique"]
        }
        unique_columns.update(index["column"] for index in table["indexes"] if index["unique"])
        for name in unique_columns:
            seen = set()
            for row in table["rows"]:
                value = row[name]
                if value is None:
                    continue
                if value in seen:
                    raise ConstraintError(f"Unique constraint on {name!r} was violated")
                seen.add(value)

    def _rebuild_indexes(self) -> None:
        self._indexes = {}
        for table_name, table in self._state["tables"].items():
            indexed_columns = {index["column"] for index in table["indexes"]}
            indexed_columns.update(
                column["name"]
                for column in table["columns"]
                if column["primary_key"] or column["unique"]
            )
            self._indexes[table_name] = {
                column: sorted(
                    (row[column], row["__rowid"])
                    for row in table["rows"]
                    if row[column] is not None
                )
                for column in indexed_columns
            }

    def _plan(self, table_name: str, conditions: list[tuple[str, str, Any]]) -> str:
        for name, operator, value in conditions:
            if (
                value is not None
                and operator in {"=", "!=", "<>", "<", "<=", ">", ">="}
                and name in self._indexes.get(table_name, {})
            ):
                return f"index scan on {table_name}.{name}"
        return f"table scan on {table_name}"

    def _explain(self, statement: dict[str, Any]) -> QueryResult:
        if statement["op"] != "select":
            raise ExecutionError("EXPLAIN currently supports SELECT only")
        self._table(statement["table"])
        return QueryResult(
            ("plan",), ({"plan": self._plan(statement["table"], statement["where"])},), 1
        )

    def close(self) -> None:
        """Roll back any uncommitted transaction before releasing the connection."""
        if self.in_transaction:
            self._state = self._transaction_snapshot or self._state
            self._transaction_snapshot = None
            self._rebuild_indexes()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
