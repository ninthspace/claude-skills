"""Story 02-02 S3: the `mysql` step clones each distinct MySQL database.

Criterion:
- for each distinct MySQL database the resolved settings name, the `mysql`
  step issues: a `SELECT` of `DEFAULT_CHARACTER_SET_NAME` and
  `DEFAULT_COLLATION_NAME` from `information_schema.SCHEMATA`;
  `` CREATE DATABASE `{derived}` `` with that character set and collation;
  and `pipe(mysqldump --single-transaction --routines --triggers
  --no-tablespaces --column-statistics=0 --set-gtid-purged=OFF {db}, mysql
  {derived})`; on a fixture naming two databases, plus one named in both
  `.env` and `phpunit.xml`, exactly two creates and two loads are issued, and
  every `mysql` target is a derived name and never a source name
  `[integration]`

Also from FR7 and NFR2, which the story satisfies: connection settings come
from the effective settings of the file that names the database
(`mysql.client` of those settings), and `MYSQL_PWD` is set only in the child
process's environment.

The two source databases get different character sets and collations
(`ankor`: utf8mb4 / utf8mb4_unicode_ci; `ankor_testing`: latin1 /
latin1_swedish_ci), so a CREATE carrying the other database's values fails.
The lookup must come before its CREATE, and the CREATE before its load, as
each step uses the one before it. How many lookups are made (one per
database or one naming both) and the exact clause spelling (`CHARACTER SET`
or `CHARSET`, `=` or not) are left open.

Interfaces: see clone_fixture_02_02_3.
"""

import os
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from clone_fixture_02_02_3 import (  # noqa: E402
    DERIVED_DATABASES,
    DUMP_OPTIONS,
    FIXTURE_PASSWORD,
    CloneServer,
    all_statements,
    charset_lookups,
    commit_phpunit,
    create_database_re,
    creates,
    dump_database,
    env_settings,
    env_testing_text,
    loads,
    make_layout,
    mysql_runs,
    mysql_targets,
    names_charset,
    phpunit_text,
    replaced,
    run_create,
    write,
)

CHARSETS = {
    "ankor": ("utf8mb4", "utf8mb4_unicode_ci"),
    "ankor_testing": ("latin1", "latin1_swedish_ci"),
}
SOURCES = set(DERIVED_DATABASES)
DERIVED = set(DERIVED_DATABASES.values())


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


def _create_ok(layout, capsys, **kwargs):
    runner = CloneServer(layout, charsets=CHARSETS, **kwargs)
    code, out = run_create(layout, capsys, runner)
    assert code == 0, out
    return runner


def _first(indexes):
    return min(indexes) if indexes else None


def test_each_database_is_looked_up_created_and_loaded(layout, capsys):
    runner = _create_ok(layout, capsys)
    calls = runner.calls
    for source, derived in DERIVED_DATABASES.items():
        charset, collation = CHARSETS[source]

        lookups = charset_lookups(calls, source)
        assert lookups, f"no SELECT of the character set and collation from information_schema.SCHEMATA for {source}"

        made = [(i, s) for i, s in creates(calls) if create_database_re(derived).match(s)]
        assert len(made) == 1, f"CREATE DATABASE `{derived}` issued {len(made)} times: {made!r}"
        index, statement = made[0]
        assert names_charset(statement, charset, collation), (
            f"CREATE DATABASE `{derived}` does not carry {source}'s character set {charset} "
            f"and collation {collation}: {statement!r}"
        )

        load_ids = {id(c) for c in loads(calls)}
        piped = [
            (i, c)
            for i, c in enumerate(calls)
            if id(c) in load_ids and dump_database(c.argv) == source
        ]
        assert len(piped) == 1, f"{source} was dumped {len(piped)} times"
        pipe_index, load = piped[0]
        for option in DUMP_OPTIONS:
            assert option in load.argv, f"the dump of {source} lacks {option}: {load.argv!r}"
        assert mysql_targets(load.argv2) == [derived], (
            f"the dump of {source} is not loaded into {derived}: {load.argv2!r}"
        )

        assert _first(lookups) < index < pipe_index, (
            f"for {source}: lookup at call {_first(lookups)}, CREATE at {index}, load at {pipe_index}"
        )


def test_dump_selects_one_database_only(layout, capsys):
    """The dump names its database as the positional argument, never with
    `--databases`/`--all-databases`, whose output would `USE` the source."""
    runner = _create_ok(layout, capsys)
    dumps = loads(runner.calls)
    assert sorted(dump_database(c.argv) for c in dumps) == sorted(SOURCES)
    for call in dumps:
        for flag in ("--databases", "-B", "--all-databases", "-A"):
            assert flag not in call.argv, f"the dump uses {flag}: {call.argv!r}"


def test_every_mysql_target_is_derived_never_source(layout, capsys):
    runner = _create_ok(layout, capsys)
    calls = runner.calls

    targets = [t for c in loads(calls) for t in mysql_targets(c.argv2)]
    assert sorted(targets) == sorted(DERIVED), f"load targets: {targets!r}"
    for call in loads(calls):
        for arg in call.argv2[1:]:
            value = arg.split("=", 1)[1] if arg.startswith("--") and "=" in arg else arg
            assert value not in SOURCES, f"a load's mysql names the source {value}: {call.argv2!r}"
        for arg in call.argv[1:]:
            assert arg not in DERIVED, f"a dump names the derived {arg}: {call.argv!r}"

    for call in mysql_runs(calls):
        for target in mysql_targets(call.argv):
            assert target not in SOURCES, f"a mysql call targets the source {target}: {call.argv!r}"

    # Every statement that is not a read changes only derived databases.
    writes = [s for _, s in all_statements(calls) if not re.match(r"^\s*(SELECT|SHOW)\b", s, re.I)]
    assert writes, "no CREATE or other statement was issued"
    for statement in writes:
        # Backtick-quoted names of the fixture's databases (not charset names).
        named = [n for n in re.findall(r"`([^`]+)`", statement) if n.startswith("ankor")]
        assert set(named) <= DERIVED, f"a statement names a non-derived database: {statement!r}"
        for source in SOURCES:
            assert not re.search(r"[`'\"]" + re.escape(source) + r"[`'\"]", statement), (
                f"a statement names the source {source}: {statement!r}"
            )


def test_database_named_in_env_and_phpunit_is_cloned_once(layout, capsys):
    """`.env` and `phpunit.xml` both name `ankor`; `.env.testing` names
    `ankor_testing`: two distinct databases, three naming files."""
    commit_phpunit(layout, phpunit_text(database="ankor"))
    write(layout.src / ".env.testing", env_testing_text())
    runner = _create_ok(layout, capsys)
    calls = runner.calls

    made = creates(calls)
    assert len(made) == 2, f"expected two CREATE DATABASE statements, got {made!r}"
    for derived in DERIVED:
        assert any(create_database_re(derived).match(s) for _, s in made), f"no CREATE DATABASE `{derived}`"

    dumps = loads(calls)
    assert len(dumps) == 2, f"expected two loads, got {[c.argv for c in dumps]!r}"
    assert sorted(dump_database(c.argv) for c in dumps) == sorted(SOURCES)
    assert sorted(t for c in dumps for t in mysql_targets(c.argv2)) == sorted(DERIVED)


def test_connection_comes_from_the_file_naming_the_database(layout, capsys, monkeypatch):
    """phpunit.xml reaches its database on port 3307; `.env` on 3306 via
    `DB_HOST=localhost`. Each database's calls use `mysql.client` of its own
    file's effective settings, the password only as MYSQL_PWD."""
    import mysql

    text = phpunit_text()
    text = replaced(
        text,
        '<env name="DB_DATABASE" value="ankor_testing"/>',
        '<env name="DB_DATABASE" value="ankor_testing"/>\n        <env name="DB_PORT" value="3307"/>',
    )
    commit_phpunit(layout, text)
    monkeypatch.delenv("MYSQL_PWD", raising=False)

    runner = _create_ok(layout, capsys)
    calls = runner.calls
    assert "MYSQL_PWD" not in os.environ, "create set MYSQL_PWD in its own environment"

    clients = {
        "ankor": mysql.client(env_settings(layout.src, ".env")),
        "ankor_testing": mysql.client(env_settings(layout.src, "phpunit.xml")),
    }
    assert "--port=3307" in clients["ankor_testing"].options
    assert "--port=3307" not in clients["ankor"].options
    assert "--protocol=TCP" in clients["ankor"].options and "--host=127.0.0.1" in clients["ankor"].options

    for source, derived in DERIVED_DATABASES.items():
        expected = clients[source]
        other = clients["ankor" if source == "ankor_testing" else "ankor_testing"]
        wrong = [o for o in other.options if o not in expected.options]

        dumps = [c for c in loads(calls) if dump_database(c.argv) == source]
        assert len(dumps) == 1
        load = dumps[0]
        for argv in (load.argv, load.argv2):
            for option in expected.options:
                assert option in argv, f"{option} missing from {argv!r} for {source}"
            for option in wrong:
                assert option not in argv, f"{option} (the other file's) in {argv!r} for {source}"
        assert load.env.get("MYSQL_PWD") == FIXTURE_PASSWORD, f"the load of {source} has no MYSQL_PWD"

        made = [
            calls[i]
            for i, s in creates(calls)
            if create_database_re(derived).match(s)
        ]
        assert len(made) == 1
        for option in expected.options:
            assert option in made[0].argv, f"{option} missing from the CREATE of {derived}"
        for option in wrong:
            assert option not in made[0].argv, f"{option} (the other file's) in the CREATE of {derived}"
        assert made[0].env.get("MYSQL_PWD") == FIXTURE_PASSWORD

    for call in calls:
        argvs = [call.argv] + ([call.argv2] if call.is_pipe else [])
        for argv in argvs:
            if os.path.basename(argv[0]) in ("mysql", "mysqldump"):
                assert not any(FIXTURE_PASSWORD in a for a in argv)
                assert not any(
                    a.startswith("--password") or (a.startswith("-p") and not a.startswith("--"))
                    for a in argv
                ), f"a password option in {argv!r}"
