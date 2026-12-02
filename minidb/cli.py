"""Command-line REPL for MiniDB."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import Database, MiniDBError


def render(result) -> str:
    if result.columns:
        rows = [
            [str(row[column]) if row[column] is not None else "NULL" for column in result.columns]
            for row in result.rows
        ]
        widths = [
            max(len(column), *(len(row[i]) for row in rows))
            for i, column in enumerate(result.columns)
        ]
        border = "+-" + "-+-".join("-" * width for width in widths) + "-+"
        header = (
            "| "
            + " | ".join(column.ljust(widths[i]) for i, column in enumerate(result.columns))
            + " |"
        )
        body = [
            "| " + " | ".join(row[i].ljust(widths[i]) for i in range(len(widths))) + " |"
            for row in rows
        ]
        output = "\n".join([border, header, border, *body, border, f"{result.row_count} row(s)"])
    else:
        output = f"{result.row_count} row(s) affected"
    if result.plan:
        output += f"\n{result.plan}"
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MiniDB educational database engine")
    parser.add_argument(
        "database",
        nargs="?",
        default=os.getenv("MINIDB_PATH", "./minidb.json"),
        help="database snapshot path",
    )
    parser.add_argument("-c", "--command", help="execute one SQL statement and exit")
    args = parser.parse_args(argv)
    db = Database(Path(args.database))
    if args.command:
        try:
            print(render(db.execute(args.command)))
            return 0
        except MiniDBError as exc:
            print(f"MiniDB: {exc}", file=sys.stderr)
            return 1
        finally:
            db.close()
    print(f"MiniDB 0.1.0 — {Path(args.database)}")
    print("Type SQL; enter .help for examples or .quit to exit.")
    try:
        while True:
            try:
                line = input("minidb> ").strip()
            except EOFError:
                print()
                break
            if not line:
                continue
            if line.lower() in {".quit", ".exit", "\\q"}:
                break
            if line.lower() == ".help":
                print(
                    "CREATE TABLE · INSERT · SELECT · UPDATE · DELETE · CREATE INDEX · BEGIN · COMMIT · ROLLBACK · EXPLAIN"
                )
                print(
                    "Example: SELECT name, score FROM players WHERE score >= 10 ORDER BY score DESC LIMIT 5;"
                )
                continue
            try:
                print(render(db.execute(line)))
            except MiniDBError as exc:
                print(f"MiniDB: {exc}", file=sys.stderr)
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
