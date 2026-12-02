from __future__ import annotations

import pytest

from minidb import ConstraintError, Database, ExecutionError, ParseError, TransactionError


def make_db(tmp_path):
    db = Database(tmp_path / "catalog.json")
    db.execute(
        "CREATE TABLE members (id INTEGER PRIMARY KEY, name TEXT NOT NULL, score REAL, active BOOLEAN)"
    )
    db.execute("INSERT INTO members (id, name, score, active) VALUES (1, 'Ada', 9.5, TRUE)")
    db.execute("INSERT INTO members (id, name, score, active) VALUES (2, 'Linus', 7, FALSE)")
    db.execute("INSERT INTO members (id, name, score, active) VALUES (3, 'Grace', 10, TRUE)")
    return db


def test_insert_select_order_and_limit(tmp_path):
    db = make_db(tmp_path)
    result = db.execute(
        "SELECT name, score FROM members WHERE active = TRUE ORDER BY score DESC LIMIT 1"
    )
    assert result.columns == ("name", "score")
    assert result.rows == ({"name": "Grace", "score": 10.0},)
    assert result.row_count == 1


def test_unique_constraint_and_failed_statement_are_atomic(tmp_path):
    db = make_db(tmp_path)
    with pytest.raises(ConstraintError, match="Unique constraint"):
        db.execute("INSERT INTO members (id, name, score, active) VALUES (1, 'Duplicate', 2, TRUE)")
    with pytest.raises(ConstraintError, match="Unique constraint"):
        db.execute("UPDATE members SET id = 7")
    assert [row["id"] for row in db.execute("SELECT id FROM members ORDER BY id").rows] == [1, 2, 3]


def test_index_range_lookup_and_explain(tmp_path):
    db = make_db(tmp_path)
    db.execute("CREATE INDEX score_lookup ON members (score)")
    plan = db.execute("EXPLAIN SELECT name FROM members WHERE score >= 9")
    assert plan.rows == ({"plan": "index scan on members.score"},)
    result = db.execute("SELECT name FROM members WHERE score >= 9 ORDER BY name")
    assert [row["name"] for row in result.rows] == ["Ada", "Grace"]
    assert result.plan == "index scan on members.score"


def test_index_not_equal_excludes_only_matching_values(tmp_path):
    db = make_db(tmp_path)
    db.execute("CREATE INDEX score_lookup ON members (score)")
    result = db.execute("SELECT name FROM members WHERE score != 9.5 ORDER BY id")
    assert [row["name"] for row in result.rows] == ["Linus", "Grace"]
    assert result.plan == "index scan on members.score"


def test_persistent_snapshot_survives_reopen(tmp_path):
    path = tmp_path / "catalog.json"
    db = make_db(tmp_path)
    db.close()
    reopened = Database(path)
    assert [
        row["name"] for row in reopened.execute("SELECT name FROM members ORDER BY id").rows
    ] == ["Ada", "Linus", "Grace"]


def test_commit_and_rollback_restore_expected_state(tmp_path):
    db = make_db(tmp_path)
    db.execute("BEGIN")
    db.execute("INSERT INTO members (id, name, score, active) VALUES (4, 'Katherine', 8, TRUE)")
    db.execute("COMMIT")
    db.execute("BEGIN TRANSACTION")
    db.execute("DELETE FROM members WHERE id = 1")
    db.execute("ROLLBACK")
    assert db.execute("SELECT id FROM members WHERE id = 1").row_count == 1
    assert db.execute("SELECT id FROM members WHERE id = 4").row_count == 1


def test_failed_update_does_not_break_an_open_transaction(tmp_path):
    db = make_db(tmp_path)
    db.execute("BEGIN")
    with pytest.raises(ConstraintError):
        db.execute("UPDATE members SET id = 5")
    assert db.in_transaction
    assert [row["id"] for row in db.execute("SELECT id FROM members ORDER BY id").rows] == [1, 2, 3]
    db.execute("ROLLBACK")


def test_update_delete_and_nullable_values(tmp_path):
    db = make_db(tmp_path)
    assert db.execute("UPDATE members SET score = NULL WHERE id = 2").row_count == 1
    assert db.execute("SELECT score FROM members WHERE score = NULL").rows == ({"score": None},)
    assert db.execute("DELETE FROM members WHERE active = FALSE").row_count == 1
    assert db.execute("SELECT * FROM members").row_count == 2


def test_unique_index_checks_existing_and_future_rows(tmp_path):
    db = make_db(tmp_path)
    with pytest.raises(ConstraintError):
        db.execute("CREATE UNIQUE INDEX name_unique ON members (active)")
    db.execute("CREATE UNIQUE INDEX name_unique ON members (name)")
    with pytest.raises(ConstraintError):
        db.execute("INSERT INTO members (id, name) VALUES (4, 'Ada')")


def test_parser_rejects_multiple_statements_and_unsupported_syntax(tmp_path):
    db = make_db(tmp_path)
    with pytest.raises(ParseError):
        db.execute("SELECT * FROM members; DELETE FROM members")
    with pytest.raises(ParseError):
        db.execute("SELECT * FROM members OR 1 = 1")


def test_unknown_columns_and_invalid_types_are_reported(tmp_path):
    db = make_db(tmp_path)
    with pytest.raises(ExecutionError, match="does not exist"):
        db.execute("SELECT missing FROM members")
    with pytest.raises(ConstraintError, match="expects INTEGER"):
        db.execute("INSERT INTO members (id, name) VALUES ('one', 'Ada')")


def test_transaction_state_errors(tmp_path):
    db = make_db(tmp_path)
    with pytest.raises(TransactionError):
        db.execute("COMMIT")
    db.execute("BEGIN")
    with pytest.raises(TransactionError):
        db.execute("BEGIN")
    db.close()
    assert not db.in_transaction
