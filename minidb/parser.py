"""Tokenizer and recursive-descent parser for MiniDB's deliberately small SQL."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .errors import ParseError

_TOKEN = re.compile(
    r"(?P<SPACE>\s+)|(?P<NUMBER>-?\d+(?:\.\d+)?)|"
    r"(?P<STRING>'(?:''|[^'])*')|(?P<OP><=|>=|<>|!=|=|<|>)|"
    r"(?P<PUNCT>[(),.*;])|(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)|(?P<BAD>.)"
)


@dataclass(frozen=True)
class Token:
    kind: str
    value: str


class Parser:
    def __init__(self, sql: str):
        self.tokens = [
            Token(match.lastgroup or "BAD", match.group())
            for match in _TOKEN.finditer(sql)
            if match.lastgroup != "SPACE"
        ]
        self.position = 0

    def peek(self, value: str | None = None) -> bool:
        token = self.tokens[self.position] if self.position < len(self.tokens) else None
        return token is not None and (value is None or token.value.upper() == value)

    def take(self, value: str | None = None) -> Token:
        if self.position >= len(self.tokens):
            raise ParseError(f"Expected {value or 'a token'}, reached end of statement")
        token = self.tokens[self.position]
        if value is not None and token.value.upper() != value:
            raise ParseError(f"Expected {value}, found {token.value!r}")
        self.position += 1
        if token.kind == "BAD":
            raise ParseError(f"Unsupported character {token.value!r}")
        return token

    def ident(self) -> str:
        token = self.take()
        if token.kind != "IDENT":
            raise ParseError(f"Expected an identifier, found {token.value!r}")
        return token.value.lower()

    def finish(self) -> None:
        if self.peek(";"):
            self.take(";")
        if self.position != len(self.tokens):
            raise ParseError(f"Unexpected token {self.take().value!r}")

    def value(self) -> Any:
        token = self.take()
        if token.kind == "STRING":
            return token.value[1:-1].replace("''", "'")
        if token.kind == "NUMBER":
            return float(token.value) if "." in token.value else int(token.value)
        if token.kind == "IDENT":
            word = token.value.upper()
            if word == "NULL":
                return None
            if word == "TRUE":
                return True
            if word == "FALSE":
                return False
        raise ParseError(f"Expected a string, number, TRUE, FALSE, or NULL; found {token.value!r}")

    def conditions(self) -> list[tuple[str, str, Any]]:
        result = []
        while True:
            column = self.ident()
            operator = self.take()
            if operator.kind != "OP":
                raise ParseError(f"Expected a comparison operator, found {operator.value!r}")
            result.append((column, operator.value, self.value()))
            if not self.peek("AND"):
                return result
            self.take("AND")

    def parse(self) -> dict[str, Any]:
        command = self.take().value.upper()
        if command == "BEGIN":
            if self.peek("TRANSACTION"):
                self.take("TRANSACTION")
            result = {"op": "begin"}
        elif command in ("COMMIT", "ROLLBACK"):
            result = {"op": command.lower()}
        elif command == "CREATE":
            unique = False
            if self.peek("UNIQUE"):
                self.take("UNIQUE")
                unique = True
            if self.peek("TABLE"):
                self.take("TABLE")
                table = self.ident()
                self.take("(")
                columns = []
                while True:
                    name = self.ident()
                    kind = self.ident().upper()
                    if kind not in {"TEXT", "INTEGER", "REAL", "BOOLEAN"}:
                        raise ParseError(f"Unsupported column type {kind!r}")
                    flags = {"primary_key": False, "unique": False, "not_null": False}
                    while not self.peek(",") and not self.peek(")"):
                        flag = self.take().value.upper()
                        if flag == "PRIMARY":
                            self.take("KEY")
                            flags["primary_key"] = True
                            flags["not_null"] = True
                        elif flag == "UNIQUE":
                            flags["unique"] = True
                        elif flag == "NOT":
                            self.take("NULL")
                            flags["not_null"] = True
                        else:
                            raise ParseError(f"Unsupported column constraint {flag!r}")
                    columns.append({"name": name, "type": kind, **flags})
                    if self.peek(","):
                        self.take(",")
                        continue
                    self.take(")")
                    break
                result = {"op": "create_table", "table": table, "columns": columns}
            elif self.peek("INDEX"):
                self.take("INDEX")
                index = self.ident()
                self.take("ON")
                table = self.ident()
                self.take("(")
                column = self.ident()
                self.take(")")
                result = {
                    "op": "create_index",
                    "index": index,
                    "table": table,
                    "column": column,
                    "unique": unique,
                }
            else:
                raise ParseError("Expected TABLE or INDEX after CREATE")
        elif command == "INSERT":
            self.take("INTO")
            table = self.ident()
            self.take("(")
            columns = [self.ident()]
            while self.peek(","):
                self.take(",")
                columns.append(self.ident())
            self.take(")")
            self.take("VALUES")
            self.take("(")
            values = [self.value()]
            while self.peek(","):
                self.take(",")
                values.append(self.value())
            self.take(")")
            result = {"op": "insert", "table": table, "columns": columns, "values": values}
        elif command == "SELECT":
            columns = ["*"] if self.peek("*") else [self.ident()]
            if self.peek("*"):
                self.take("*")
            else:
                while self.peek(","):
                    self.take(",")
                    columns.append(self.ident())
            self.take("FROM")
            table = self.ident()
            where = []
            if self.peek("WHERE"):
                self.take("WHERE")
                where = self.conditions()
            order = None
            descending = False
            limit = None
            if self.peek("ORDER"):
                self.take("ORDER")
                self.take("BY")
                order = self.ident()
                if self.peek("ASC"):
                    self.take("ASC")
                elif self.peek("DESC"):
                    self.take("DESC")
                    descending = True
            if self.peek("LIMIT"):
                self.take("LIMIT")
                limit = self.value()
            result = {
                "op": "select",
                "table": table,
                "columns": columns,
                "where": where,
                "order": order,
                "descending": descending,
                "limit": limit,
            }
        elif command == "UPDATE":
            table = self.ident()
            self.take("SET")
            column = self.ident()
            self.take("=")
            changes = {column: self.value()}
            while self.peek(","):
                self.take(",")
                column = self.ident()
                self.take("=")
                changes[column] = self.value()
            where = []
            if self.peek("WHERE"):
                self.take("WHERE")
                where = self.conditions()
            result = {"op": "update", "table": table, "changes": changes, "where": where}
        elif command == "DELETE":
            self.take("FROM")
            table = self.ident()
            where = []
            if self.peek("WHERE"):
                self.take("WHERE")
                where = self.conditions()
            result = {"op": "delete", "table": table, "where": where}
        elif command == "EXPLAIN":
            if self.peek("QUERY"):
                self.take("QUERY")
                self.take("PLAN")
            nested_sql = " ".join(token.value for token in self.tokens[self.position :])
            result = {"op": "explain", "statement": Parser(nested_sql).parse()}
            self.position = len(self.tokens)
        else:
            raise ParseError(f"Unsupported statement {command!r}")
        self.finish()
        return result


def parse(sql: str) -> dict[str, Any]:
    """Parse one statement and reject trailing or multiple statements."""
    return Parser(sql).parse()
