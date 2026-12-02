# Architecture

## Data flow

1. `parser.py` converts a single statement into a small dictionary AST. It rejects unknown characters, unsupported grammar, and trailing statements rather than interpreting untrusted text as executable Python.
2. `Database.execute()` serializes access with a process-local reentrant lock.
3. Mutating statements operate on a snapshot of in-memory state. Constraint failures restore the statement's entry state.
4. `SELECT` chooses candidate row identifiers from an equality or range index when its first usable `WHERE` predicate is indexed, then applies all predicates and projection.
5. An ordinary successful mutation persists the full catalog as JSON through a sibling temporary file and atomic replace. Explicit transactions stage memory changes until `COMMIT`; `ROLLBACK` restores the transaction snapshot.

## Catalog format

The single JSON document has a format version and a mapping of table names. Each table stores its column definitions, rows (with private integer row identifiers), next row identifier, and index definitions. The database rebuilds sorted index entries at open, so the on-disk format stays inspectable and the index behavior stays easy to follow.

`REAL` values are normalized to Python floats before serialization. `TEXT` and Boolean values preserve their type. `NULL` is represented as JSON `null` and is omitted from indexes.

## Indexes and query plans

An index is a sorted sequence of `(column value, row id)` pairs. `bisect` finds equality ranges and comparison boundaries. The current planner picks the first indexed column in an `AND` predicate list, obtains candidate row identifiers, and evaluates every predicate against those rows. `EXPLAIN SELECT ...` exposes `index scan on table.column` or `table scan on table` so learners can compare plans.

## Transaction model

MiniDB supports one explicit transaction per `Database` object. Starting a transaction copies the current catalog. Each statement inside it is atomic. Commit serializes the staged catalog once; rollback replaces it with the saved copy. An unclosed transaction is rolled back when `close()` or the context manager exits. This model is intentionally simple and does not claim isolation between multiple connections.

## Error handling

Expected parser, execution, constraint, and transaction errors use `MiniDBError` subclasses. The CLI reports those errors and stays available for the next command. Filesystem and format errors are converted to `ExecutionError` with the underlying detail. Unexpected programmer errors still surface normally during development.

## Security and durability

Identifiers follow a restricted ASCII grammar and SQL values are tokenized as data literals. MiniDB does not interpolate SQL into another database engine. Input SQL is limited to a single statement. The database file is local user data, not a secure credential store. Atomic replacement protects against a partially written snapshot, but no `fsync` of the containing directory, journal, lock manager, permissions policy, encryption, or backup mechanism is provided. Use the engine for learning and small local examples only.
