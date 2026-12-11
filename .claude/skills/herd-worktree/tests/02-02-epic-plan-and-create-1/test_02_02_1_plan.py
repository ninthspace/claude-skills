"""Story 02-02 S1: `plan` on a clean source prints the preview and changes nothing.

Criteria:
- `main(["plan", "--description", …], runner=fake)` on a clean source fixture
  prints the derived names, the rewrites per file, each database with its size
  from `information_schema.TABLES`, the free space on the volume of the MySQL
  datadir (`SELECT @@datadir`), the non-blocking config reports and FR17's
  hardcoded prefixes, reports no blocking conflict and returns 0
  `[integration]`
- `plan` changes nothing: the fake runner's log holds only
  `git --no-optional-locks status`, `git rev-parse`, `git show-ref`,
  `SHOW DATABASES`, `SELECT @@datadir` and `SELECT … FROM information_schema`
  calls, and includes at least `SHOW DATABASES` and the size `SELECT` when
  MySQL databases are configured; every file under the source and Herd
  fixtures keeps its contents and mtime; no line of stdout or stderr contains
  the fixture password or `DB_URL` value; with control: a `plan` that runs
  `CREATE DATABASE` fails the log assertion `[integration]`
- (from the `mysql.client` criterion) every MySQL call in `plan` uses
  `mysql.client`'s options and env.
- (from the `system` criterion) `herd`, `git`, `mysql`, `mysqldump` and `npm`
  are checked with `system.which`; PHP and Composer are not checked as files.

Interfaces these tests fix (the story leaves them open):
- `herd_worktree.main(plan_argv, runner=fake)` with `plan`, `--description`,
  `--source`, `--herd-config-dir` and `--nvm-dir`; stdout and
  stderr captured by capsys. Where a value is printed (stdout or stderr) is
  left open; the format of sizes and free space is left open (raw bytes, or
  KB/MB/GB/TB in SI or binary units).
- `system.which` and `system.disk_free` are replaced with monkeypatch; the
  fake `which` finds only `herd`, `git`, `mysql`, `mysqldump` and `npm`, and
  `disk_free` returns 500 GiB.
- MySQL is reached as `runner.run(["mysql", *options, …], cwd, env)` with the
  SQL in `-e`/`--execute`; the fixture server answers in the real client's
  batch format (see plan_fixture_02_02_1.MysqlServer).

The clean fixture (plan_fixture_02_02_1.build_layout) is ankor's
`.env.example` and `phpunit.xml` made to name MySQL databases `ankor` (in
`.env`, `DB_HOST=localhost`) and `ankor_testing` (in `phpunit.xml`), ankor's
`config/cache.php` with a literal prefix, a parked Herd parent, and an `.nvmrc`
of `24` with `v24.22.2` installed.
"""

import importlib
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from plan_fixture_02_02_1 import (  # noqa: E402
    COPY_APP_NAME,
    COPY_NAME,
    COPY_URL,
    DERIVED_DATABASES,
    FIXTURE_PASSWORD,
    FREE,
    REQUIRED_BINARIES,
    SIZES,
    SLUG,
    SOURCE_DATABASES,
    MysqlServer,
    build_layout,
    env_settings,
    is_subsequence,
    isolate_git,
    mysql_calls,
    mysql_sql,
    plan_argv,
    read_only_violations,
    secrets_in,
    shows_quantity,
    snapshot,
)


@pytest.fixture
def layout(tmp_path, monkeypatch):
    isolate_git(monkeypatch, tmp_path)
    lay = build_layout(tmp_path)
    system = importlib.import_module("system")
    lay.which_asked = []
    lay.disk_asked = []

    def fake_which(name, *args, **kwargs):
        lay.which_asked.append(name)
        return f"/fixture/bin/{name}" if name in lay.available else None

    def fake_disk_free(path):
        lay.disk_asked.append(os.fspath(path))
        return lay.free

    monkeypatch.setattr(system, "which", fake_which)
    monkeypatch.setattr(system, "disk_free", fake_disk_free)
    return lay


def run_plan(layout, capsys, runner=None):
    herd_worktree = importlib.import_module("herd_worktree")
    runner = runner if runner is not None else MysqlServer(layout)
    capsys.readouterr()
    code = herd_worktree.main(plan_argv(layout), runner=runner)
    captured = capsys.readouterr()
    for stream in (captured.out, captured.err):
        assert secrets_in(stream) == [], "a fixture secret appears in plan's output"
    return code, captured.out + captured.err, runner


def test_clean_plan_prints_the_preview_and_returns_0(layout, capsys):
    code, out, _ = run_plan(layout, capsys)
    assert code == 0, out

    # Derived names: slug and branch, copy directory and site, APP_NAME, URL, databases.
    for text in (SLUG, COPY_NAME, COPY_APP_NAME, COPY_URL):
        assert text in out, f"{text!r} not printed"
    for derived in DERIVED_DATABASES.values():
        assert derived in out, f"derived database {derived!r} not printed"

    # Rewrites per file: each file, each key it rewrites, each new value.
    rewrites = {
        ".env": {
            "APP_NAME": COPY_APP_NAME,
            "APP_URL": COPY_URL,
            "DB_DATABASE": "ankor_invoice_export",
            "CACHE_PREFIX": "ankor_cache_invoice_export_",
        },
        "phpunit.xml": {"DB_DATABASE": "ankor_testing_invoice_export"},
    }
    for file_name, keys in rewrites.items():
        assert file_name in out, f"{file_name} not printed"
        for key, value in keys.items():
            assert key in out, f"{key} not printed"
            assert value in out, f"{key}'s new value {value!r} not printed"

    # Each database with its size, and the free space.
    for db in SOURCE_DATABASES:
        assert db in out
        assert shows_quantity(out, SIZES[db]), f"size of {db} ({SIZES[db]} bytes) not printed"
    assert shows_quantity(out, FREE), f"free space ({FREE} bytes) not printed"

    # Non-blocking config reports, and FR17's literal cache prefix.
    assert "VITE_DEV_SERVER_URL" in out, "the key holding the source host is not reported"
    assert "ADMIN_ROUTE_PREFIX" in out, "the other _PREFIX key is not reported"
    assert "config/cache.php" in out, "the literal cache prefix is not reported"


def test_free_space_is_read_on_the_mysql_datadir_volume(layout, capsys):
    code, out, runner = run_plan(layout, capsys)
    assert code == 0, out
    assert any("@@datadir" in sql.lower() for sql in mysql_sql(runner.calls))
    datadir = os.path.realpath(str(layout.datadir))
    on_datadir = [
        p
        for p in layout.disk_asked
        if datadir == os.path.realpath(p) or datadir.startswith(os.path.realpath(p).rstrip("/") + "/")
    ]
    assert on_datadir, f"disk_free was not asked about the datadir: {layout.disk_asked!r}"


def test_sizes_come_from_information_schema_tables(layout, capsys):
    code, out, runner = run_plan(layout, capsys)
    assert code == 0, out
    sqls = [s.upper() for s in mysql_sql(runner.calls)]
    assert any("INFORMATION_SCHEMA" in s and "TABLES" in s for s in sqls), sqls


def test_required_binaries_are_checked_with_system_which(layout, capsys):
    code, out, _ = run_plan(layout, capsys)
    assert code == 0, out
    missing = set(REQUIRED_BINARIES) - set(layout.which_asked)
    assert missing == set(), f"not checked with system.which: {sorted(missing)}"


def test_php_and_composer_are_not_checked_as_files(layout, capsys, tmp_path):
    # system.which finds neither php nor composer; plan still passes.
    assert not {"php", "composer"} & layout.available
    code, out, _ = run_plan(layout, capsys)
    assert code == 0, out


def test_every_mysql_call_uses_mysql_client(layout, capsys):
    mysql = importlib.import_module("mysql")
    code, out, runner = run_plan(layout, capsys)
    assert code == 0, out
    built = mysql.client(env_settings(layout.src))
    if hasattr(built, "options") and hasattr(built, "env"):
        options, env = list(built.options), dict(built.env)
    else:
        options, env = list(built[0]), dict(built[1] or {})
    assert "--protocol=TCP" in options or "TCP" in [o.upper() for o in options], options
    calls = mysql_calls(runner.calls)
    assert calls, "plan ran no mysql call"
    for call in calls:
        assert is_subsequence(options, call.argv[1:]), (options, call.argv)
        assert call.env.get("MYSQL_PWD") == FIXTURE_PASSWORD, "MYSQL_PWD not set for a mysql call"
        for key, value in env.items():
            assert call.env.get(key) == value


def test_plan_changes_nothing(layout, capsys):
    roots = (layout.src, layout.herd, layout.nvm, layout.datadir)
    before = snapshot(*roots)
    parent_before = sorted(os.listdir(layout.work))

    code, out, runner = run_plan(layout, capsys)
    assert code == 0, out

    assert read_only_violations(runner.calls) == []
    sqls = [s.strip().upper() for s in mysql_sql(runner.calls)]
    assert any(s.rstrip(";").split() == ["SHOW", "DATABASES"] for s in sqls), sqls
    assert any("INFORMATION_SCHEMA" in s and "TABLES" in s for s in sqls), sqls

    assert snapshot(*roots) == before, "a file under the source, Herd or nvm fixture changed"
    assert sorted(os.listdir(layout.work)) == parent_before, "the copy's parent changed"


def test_log_check_control_create_database_fails(layout, capsys):
    # Control: a plan that also runs CREATE DATABASE fails the log assertion.
    mysql = importlib.import_module("mysql")
    code, out, runner = run_plan(layout, capsys)
    assert code == 0, out
    assert read_only_violations(runner.calls) == []

    built = mysql.client(env_settings(layout.src))
    if hasattr(built, "options") and hasattr(built, "env"):
        options, env = list(built.options), dict(built.env)
    else:
        options, env = list(built[0]), dict(built[1] or {})
    runner.run(
        ["mysql"] + options + ["-e", "CREATE DATABASE `ankor_invoice_export`"],
        cwd=str(layout.src),
        env=env,
    )
    assert read_only_violations(runner.calls) != []


def test_log_check_control_other_writes_fail():
    # Control for the log check's other branches: a git write, a pipe, a plain
    # git status (which may refresh the index) and another program all fail it.
    from fakes import Call

    for call in (
        Call(["git", "checkout", "-b", "x"], "/src"),
        Call(["git", "status", "--porcelain"], "/src"),
        Call(["mysqldump", "ankor"], "/src", argv2=["mysql", "x"]),
        Call(["herd", "link", "x"], "/src"),
        Call(["mysql", "-e", "SHOW DATABASES; DROP DATABASE `ankor`"], "/src"),
    ):
        assert read_only_violations([call]) != [], call
    assert read_only_violations([Call(["git", "--no-optional-locks", "status", "--porcelain"], "/src")]) == []
