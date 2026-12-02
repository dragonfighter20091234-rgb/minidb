# SQL reference

Statements are case-insensitive for keywords and identifiers. Identifiers use ASCII letters, digits, and underscores, and are stored in lowercase. String literals use single quotes; double a quote to include it in a string (`'Ada''s index'`). A semicolon is optional. Exactly one statement may be submitted per call.

## Supported statements

```sql
CREATE TABLE table_name (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  score REAL,
  active BOOLEAN
);

INSERT INTO table_name (id, name, score, active)
VALUES (1, 'Ada', 9.5, TRUE);

SELECT id, name FROM table_name
WHERE score >= 8 AND active = TRUE
ORDER BY score DESC LIMIT 10;

UPDATE table_name SET score = 10 WHERE id = 1;
DELETE FROM table_name WHERE id = 1;

CREATE INDEX score_lookup ON table_name (score);
CREATE UNIQUE INDEX name_lookup ON table_name (name);
EXPLAIN SELECT name FROM table_name WHERE score >= 8;

BEGIN;
COMMIT;
ROLLBACK;
```

## Types and constraints

Supported types are `TEXT`, `INTEGER`, `REAL`, and `BOOLEAN`. Values must match their column type; `INTEGER` does not accept booleans, and `BOOLEAN` accepts only `TRUE` or `FALSE`. Unspecified columns receive `NULL` unless constrained `NOT NULL`. A primary key is both unique and non-null. Unique constraints and unique indexes skip `NULL` values.

## Query behavior

`WHERE` accepts comparisons `=`, `!=`, `<>`, `<`, `<=`, `>`, and `>=`; conditions are combined using `AND`. `ORDER BY` accepts one column and optional `ASC` or `DESC`. `LIMIT` accepts a non-negative integer. `EXPLAIN` currently supports `SELECT` only.
