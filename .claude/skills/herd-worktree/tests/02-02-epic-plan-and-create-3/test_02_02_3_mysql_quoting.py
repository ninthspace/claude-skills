"""Story 02-02 S3: a hyphenated database name is quoted in every SQL statement.

Criterion:
- a hyphenated database name is backtick-quoted in every SQL statement issued
  `[integration]`

The source `.env` names MySQL `ankor-app` (derived `ankor-app_invoice_export`);
`phpunit.xml` still names `ankor_testing`. Every SQL statement any `mysql`
call of the run carries (the `check` step's reads included) is searched for
each occurrence of `ankor-app` or `ankor-app_invoice_export`. A name used as
an identifier must sit in backticks; a name compared as a value (the
`information_schema` lookups' `WHERE … = 'ankor-app'`) is a string literal
(single or double quotes),
since a backtick-quoted name there would be read as a column. So each
occurrence must be wrapped whole in backticks or in string quotes, and the
CREATE of the derived database must use backticks. An unquoted occurrence
fails.

Interfaces: see clone_fixture_02_02_3.
"""

import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from clone_fixture_02_02_3 import (  # noqa: E402
    CloneServer,
    all_statements,
    create_database_re,
    creates,
    dump_database,
    loads,
    make_layout,
    mysql_block,
    mysql_targets,
    run_create,
    write_env,
)

SOURCE = "ankor-app"
DERIVED = "ankor-app_invoice_export"
MiB = 1024 ** 2


@pytest.fixture
def layout(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    write_env(lay, mysql_block(SOURCE))
    lay.databases.append(SOURCE)
    lay.sizes[SOURCE] = 12 * MiB
    return lay


def _occurrences(statement):
    """(start, end) of each maximal `ankor-app` or `ankor-app_invoice_export`."""
    return [m.span() for m in re.finditer(re.escape(SOURCE) + r"(?:_invoice_export)?", statement)]


def test_hyphenated_name_is_quoted_in_every_statement(layout, capsys):
    runner = CloneServer(layout)
    code, out = run_create(layout, capsys, runner)
    assert code == 0, out

    seen = 0
    for _, statement in all_statements(runner.calls):
        for start, end in _occurrences(statement):
            seen += 1
            before = statement[start - 1] if start > 0 else ""
            after = statement[end] if end < len(statement) else ""
            assert before in ("`", "'", '"') and after == before, (
                f"{statement[start:end]} is not quoted in: {statement!r}"
            )
    assert seen, "no statement names the hyphenated database"

    made = [s for _, s in creates(runner.calls) if create_database_re(DERIVED).match(s)]
    assert len(made) == 1, f"no single CREATE DATABASE `{DERIVED}`: {creates(runner.calls)!r}"


def test_hyphenated_name_reaches_the_clients_as_one_argument(layout, capsys):
    """Outside SQL the names are whole arguments of mysqldump and mysql."""
    runner = CloneServer(layout)
    code, out = run_create(layout, capsys, runner)
    assert code == 0, out
    dumps = [c for c in loads(runner.calls) if dump_database(c.argv) == SOURCE]
    assert len(dumps) == 1, f"{SOURCE} was not dumped once: {[c.argv for c in loads(runner.calls)]!r}"
    assert mysql_targets(dumps[0].argv2) == [DERIVED]
