"""Lead tests for 02-02 S5 criterion 2, as amended: the NFR4 write check
(tests/02-02-epic-plan-and-create-5/boundary_02_02_5.py) over each `create`
arrangement of Stories 2-4 that Story 5's own runs do not reach.

Story 5's tests run the plain fixture with every Herd part, two MySQL
databases and npm; these add SQLite (an open WAL file), `--copy` of
untracked and ignored directories (by `cp -c` and by its `cp -R -p`
fallback), `.env` symlinked absolutely outside the source and relatively
inside it, a tracked `.env.testing` symlinked outside the source, `solo.yml`
tracked and untracked, a source whose `.git` is a gitfile, SQLite in rollback
mode and as a closed WAL file, and MySQL with `--schema-only` and with a
source database missing from the server. Each run must succeed and leave
everything outside the copy as it was, except the `-shm` read marks the
amended criterion allows.
"""

import os
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STORY1 = HERE / "02-02-epic-plan-and-create-1"
STORY2 = HERE / "02-02-epic-plan-and-create-2"
STORY3 = HERE / "02-02-epic-plan-and-create-3"
STORY5 = HERE / "02-02-epic-plan-and-create-5"

APP_DB = "database/app.sqlite"


@pytest.fixture
def fx(monkeypatch):
    for story in (STORY5, STORY3, STORY1, STORY2):
        monkeypatch.syspath_prepend(str(story))
    import create_fixture_02_02_2

    return create_fixture_02_02_2


@pytest.fixture
def clone(fx):
    import clone_fixture_02_02_3

    return clone_fixture_02_02_3


@pytest.fixture
def boundary(fx):
    import boundary_02_02_5

    return boundary_02_02_5


@pytest.fixture
def layout(fx, tmp_path, monkeypatch):
    return fx.make_layout(tmp_path, monkeypatch)


def _create_checked(fx, boundary, layout, capsys, copies=(), runner=None):
    before = boundary.take_snapshot(layout)
    code, out, runner = fx.run_create(layout, capsys, runner=runner, copies=copies)
    assert code == 0, out
    boundary.assert_within_copy(layout, before, runner.calls)
    return runner


def _sqlite(clone, layout):
    clone.sqlite_source(layout, f"DB_CONNECTION=sqlite\nDB_DATABASE={layout.src / APP_DB}\n")


def test_open_wal_sqlite_source_stays_as_it_was(fx, clone, boundary, layout, capsys):
    _sqlite(clone, layout)
    conn = clone.fill(layout.src / APP_DB, wal=True)
    try:
        _create_checked(fx, boundary, layout, capsys, runner=clone.CloneServer(layout))
        assert clone.rows_in(layout.copy / APP_DB) == clone.ROWS
    finally:
        conn.close()


def test_copy_of_untracked_and_ignored_directories_stays_in_the_copy(fx, boundary, layout, capsys):
    fx.add_notes(layout)
    uploads = fx.add_storage(layout)
    _create_checked(fx, boundary, layout, capsys, copies=["notes", "storage/app"])
    assert (layout.copy / "notes" / "todo.md").is_file()
    for rel in uploads:
        assert (layout.copy / rel).is_file(), rel


def test_env_symlinked_outside_the_source_stays_as_it_was(fx, boundary, layout, capsys):
    env = layout.src / ".env"
    shared = layout.work / "shared.env"
    shared.write_bytes(env.read_bytes())
    env.unlink()
    os.symlink(str(shared), str(env))
    _create_checked(fx, boundary, layout, capsys)
    assert not (layout.copy / ".env").is_symlink()


@pytest.mark.parametrize("tracked", [True, False], ids=["tracked", "untracked"])
def test_solo_config_stays_as_it_was(fx, boundary, layout, capsys, tracked):
    fx.add_solo(layout, "02_02_2_solo.yml", tracked)
    _create_checked(fx, boundary, layout, capsys)
    assert (layout.copy / "solo.yml").is_file()


def test_gitfile_source_stays_as_it_was(fx, boundary, layout, capsys):
    fx.add_tracked_env_testing(layout)
    fx.add_notes(layout)
    gitdir = layout.root / "gitdirs" / "ankor.git"
    gitdir.parent.mkdir()
    fx.git(layout.src, "init", "-q", f"--separate-git-dir={gitdir}")
    assert (layout.src / ".git").is_file()
    _create_checked(fx, boundary, layout, capsys, copies=["notes"])


def test_relative_symlinked_env_stays_as_it_was(fx, boundary, layout, capsys):
    env = layout.src / ".env"
    (layout.src / ".env.real").write_bytes(env.read_bytes())
    fx.add_source_exclude(layout, "/.env.real")
    env.unlink()
    os.symlink(".env.real", str(env))
    _create_checked(fx, boundary, layout, capsys)
    assert not (layout.copy / ".env").is_symlink()


def test_tracked_config_symlinked_outside_the_source_stays_as_it_was(fx, boundary, layout, capsys):
    shared = layout.work / "shared.env.testing"
    shared.write_text(fx.env_testing_text())
    os.symlink(str(shared), str(layout.src / ".env.testing"))
    fx.commit(layout.src, "linked env.testing", ".env.testing")
    _create_checked(fx, boundary, layout, capsys)
    assert not (layout.copy / ".env.testing").is_symlink()


def test_cp_clone_fallback_stays_in_the_copy(fx, boundary, layout, capsys):
    from runner import Result

    fx.add_storage(layout)
    runner = fx.CreateServer(layout)
    runner.script(["cp", "-c"], Result(1, "", "cp: clonefile failed: Operation not supported\n"))
    _create_checked(fx, boundary, layout, capsys, copies=["storage/app", ".env.local"], runner=runner)


@pytest.mark.parametrize("wal", [False, True], ids=["rollback", "closed-wal"])
def test_closed_sqlite_source_of_either_mode_stays_as_it_was(fx, clone, boundary, layout, capsys, wal):
    _sqlite(clone, layout)
    conn = clone.fill(layout.src / APP_DB, wal=wal)
    if conn is not None:
        conn.close()
    _create_checked(fx, boundary, layout, capsys, runner=clone.CloneServer(layout))
    assert clone.rows_in(layout.copy / APP_DB) == clone.ROWS


def _mysql_checked(clone, boundary, layout, capsys, extra=()):
    runner = clone.CloneServer(layout)
    before = boundary.take_snapshot(layout)
    code, out = clone.run_create(layout, capsys, runner, extra=extra)
    assert code == 0, out
    boundary.assert_within_copy(layout, before, runner.calls)
    return out


def test_schema_only_clone_writes_only_derived_databases(fx, clone, boundary, layout, capsys):
    _mysql_checked(clone, boundary, layout, capsys, extra=["--schema-only", "ankor"])


def test_missing_source_database_writes_only_derived_databases(fx, clone, boundary, layout, capsys):
    layout.databases.remove("ankor_testing")
    out = _mysql_checked(clone, boundary, layout, capsys)
    assert "ankor_testing does not exist" in out
