# Contributing

Thanks for helping improve MiniDB. Keep changes focused on the documented SQL subset or on clearly documented educational extensions.

## Development setup

Use Python 3.11 or newer:

```bash
python -m pip install -e ".[dev]"
ruff check minidb tests
pytest
python -m build
```

## Pull requests

- Add tests for parser, storage, query, and transaction behavior you change.
- Preserve the single-statement parser boundary and avoid executing SQL through `eval` or shell commands.
- Update `docs/SQL_REFERENCE.md`, `docs/ARCHITECTURE.md`, and README limitations when behavior changes.
- Keep generated databases, virtual environments, and secrets out of commits.
- Explain the design trade-off in the pull request description.

## Reporting issues

Include a minimal SQL example, the Python version, and whether the issue reproduces on a newly created database file. Do not attach private database contents.
