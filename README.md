# MiniDB

MiniDB is a lightweight educational database engine in Python. It accepts a documented SQL subset, maintains sorted in-memory indexes, persists a single-file catalog, and demonstrates explicit `BEGIN` / `COMMIT` / `ROLLBACK` transactions.

> **Status:** educational single-process engine. The implementation favours readable storage and query-execution code over production database guarantees.

## Features

- `CREATE TABLE`, typed `INSERT`, filtered `SELECT`, `UPDATE`, and `DELETE`.
- `TEXT`, `INTEGER`, `REAL`, and `BOOLEAN` columns with `NOT NULL`, `PRIMARY KEY`, and `UNIQUE` constraints.
- `CREATE INDEX` and `CREATE UNIQUE INDEX` for equality and range predicates.
- `WHERE` comparisons joined with `AND`, `ORDER BY`, and `LIMIT`.
- `EXPLAIN SELECT` reports whether a query uses an index or scans a table.
- Explicit transactions with rollback and atomicity at both statement and transaction boundaries.
- Persistent JSON snapshots replaced atomically after each successful write.
- Python API and an interactive command-line REPL.
- No runtime dependencies; test, lint, and wheel-build tools are optional development extras.

## Technology

- Python 3.11+
- Python standard library for parsing, indexing, persistence, and CLI
- pytest, Ruff, and `build` for development and CI

## Architecture

`minidb.parser` tokenizes and parses one SQL statement into a small operation tree. `minidb.engine.Database` validates values and constraints, selects indexed row identifiers where possible, executes the operation, and returns a `QueryResult`. Index definitions are part of the persisted catalog; sorted index entries are rebuilt from table rows when a database opens. Writes serialize one complete snapshot to a temporary sibling file, flush it, and replace the prior snapshot atomically. See [the architecture guide](docs/ARCHITECTURE.md) and [SQL reference](docs/SQL_REFERENCE.md).

## Install

Python 3.11 or newer is required.

```bash
python -m venv .venv
```

Activate the environment, then install the project:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

# macOS / Linux
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

To install only the application, run `python -m pip install .`.

## Configuration

The database path can be given as a positional argument or through `MINIDB_PATH`:

```bash
cp .env.example .env   # optional; export the value in your shell
export MINIDB_PATH=./data/catalog.json
```

MiniDB does not load `.env` files automatically. Environment values are read by the shell and never contain credentials.

## Use the CLI

```bash
minidb ./data/catalog.json
```

Then enter SQL at the `minidb>` prompt:

```sql
CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT NOT NULL, score REAL);
INSERT INTO players (id, name, score) VALUES (1, 'Ada', 9.5);
CREATE INDEX score_lookup ON players (score);
EXPLAIN SELECT name FROM players WHERE score >= 8;
SELECT name, score FROM players ORDER BY score DESC;
```

The CLI also accepts a single statement with `minidb ./data/catalog.json --command "SELECT * FROM players"`. Type `.help` for a short command guide and `.quit` to exit.

## Use the Python API

```python
from minidb import Database

with Database("./data/catalog.json") as db:
    db.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
    db.execute("INSERT INTO notes (id, body) VALUES (1, 'Read the storage guide')")
    result = db.execute("SELECT id, body FROM notes WHERE id = 1")
    print(result.rows[0]["body"])

    db.execute("BEGIN")
    db.execute("UPDATE notes SET body = 'Draft' WHERE id = 1")
    db.execute("ROLLBACK")
```

## Screenshots

![MiniDB command-line session showing table creation, indexed query planning, and the matching query rows.](docs/screenshots/minidb-terminal.png)

## Test and build

```bash
python -m pip install -e ".[dev]"
ruff check minidb tests
pytest
python -m build
```

GitHub Actions runs lint, the test suite, and wheel creation on Python 3.11 through 3.14.

## Limitations

- One process should own a database file at a time; there is no cross-process lock manager.
- A database is stored as one JSON snapshot. The engine has no write-ahead log, page cache, or crash-recovery protocol beyond atomic file replacement.
- SQL is intentionally limited. It does not support joins, aggregates, subqueries, `OR`, foreign keys, or schema changes.
- Indexes are rebuilt in memory at open and are intended for teaching, not large datasets.
- Transactions are isolated within one `Database` instance but do not provide concurrent transaction isolation.

## Future work

- Add a page-oriented storage format and write-ahead log.
- Add a cost-aware planner and composite indexes.
- Add joins and aggregate functions with a broader grammar.
- Add multi-process file locking and transaction isolation.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). MiniDB is licensed under MIT; see [LICENSE](LICENSE).

