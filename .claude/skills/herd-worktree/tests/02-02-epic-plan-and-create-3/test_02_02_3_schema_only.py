"""Story 02-02 S3: `--schema-only {db}` dumps that database without data.

Criterion:
- `--schema-only {db}` adds `--no-data` to that database's dump only
  `[integration]`

`--schema-only` takes the source database's name and is passed on `create`'s
command line (repeatable). The fixture clones `ankor` and `ankor_testing`.
With no `--schema-only`, no dump has `--no-data`; naming one database gives
`--no-data` to its dump and not the other's; naming both gives it to both.
Each dump still carries FR7's options.

Interfaces: see clone_fixture_02_02_3.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from clone_fixture_02_02_3 import (  # noqa: E402
    DUMP_OPTIONS,
    CloneServer,
    dump_database,
    loads,
    make_layout,
    run_create,
)

DATABASES = ("ankor", "ankor_testing")


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


@pytest.mark.parametrize(
    "schema_only",
    [(), ("ankor",), ("ankor_testing",), ("ankor", "ankor_testing")],
    ids=["none", "ankor", "ankor_testing", "both"],
)
def test_no_data_only_for_named_databases(layout, capsys, schema_only):
    extra = []
    for db in schema_only:
        extra += ["--schema-only", db]
    runner = CloneServer(layout)
    code, out = run_create(layout, capsys, runner, extra=extra)
    assert code == 0, out

    dumps = {}
    for call in loads(runner.calls):
        dumps.setdefault(dump_database(call.argv), []).append(call)
    assert sorted(dumps) == sorted(DATABASES), f"dumps issued: {sorted(dumps)!r}"
    for db in DATABASES:
        assert len(dumps[db]) == 1
        argv = dumps[db][0].argv
        if db in schema_only:
            assert "--no-data" in argv, f"--schema-only {db} but its dump lacks --no-data: {argv!r}"
        else:
            assert "--no-data" not in argv, f"{db} is not schema-only but its dump has --no-data: {argv!r}"
            assert "-d" not in argv, f"{db} is not schema-only but its dump has -d: {argv!r}"
        for option in DUMP_OPTIONS:
            assert option in argv, f"the dump of {db} lacks {option}"
