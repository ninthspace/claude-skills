"""Story 02-02 S3: the `sqlite` step copies in-source SQLite files with the backup API.

Criterion:
- the `sqlite` step copies each untracked SQLite file inside the source —
  including Laravel's default `database/database.sqlite` when `DB_DATABASE` is
  unset — to the same relative path with `sqlite3.Connection.backup()`; on a
  fixture whose source connection stays open with `wal_autocheckpoint=0` and
  a non-empty `-wal` file, the copy holds the WAL's committed rows; with
  control: a plain file copy of the main database file alone lacks those
  rows; `:memory:` is skipped `[integration]`

The SQLite sources use ankor's real files: `.env.example`'s database block
(`DB_CONNECTION=sqlite`, `DB_DATABASE` unset), `phpunit.xml` (`sqlite`,
`:memory:`) and `database/.gitignore` (`*.sqlite*`, which keeps the source
clean). Each database holds table `t` with 50 rows. The probe (Python
`sqlite3`, SQLite 3.54.1) showed that, with the source open in WAL mode and
automatic checkpoints off, a copy of the main file alone has no table `t`
while `Connection.backup()` gives all 50 rows.

`create` runs with the working directory set to a directory outside the
source and the copy, so a path resolved against the working directory
instead of the source is not found there. What the step does with a
`DB_DATABASE` naming a file that does not exist is left open.

Interfaces (where the file is found, what "untracked" and "inside the
source" mean, how the backup is observed): see clone_fixture_02_02_3.
"""

import os
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from clone_fixture_02_02_3 import (  # noqa: E402
    ANKOR_SQLITE_BLOCK,
    ROWS,
    BackupSpy,
    CloneServer,
    add_source_exclude,
    commit,
    fill,
    git,
    make_layout,
    real,
    rows_in,
    run_create,
    sqlite_source,
    tree_names,
    write,
)

APP_DB = "database/app.sqlite"
DEFAULT_DB = "database/database.sqlite"


@pytest.fixture
def layout(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    monkeypatch.chdir(lay.elsewhere)
    return lay


def _absolute_block(layout, rel):
    return f"DB_CONNECTION=sqlite\nDB_DATABASE={layout.src / rel}\n"


def _create(layout, capsys):
    runner = CloneServer(layout)
    code, out = run_create(layout, capsys, runner)
    assert code == 0, out
    return runner


@pytest.fixture
def wal_source(layout):
    """`.env` names the untracked `database/app.sqlite`, held open in WAL mode
    with automatic checkpoints off and its 50 committed rows in the `-wal`."""
    sqlite_source(layout, _absolute_block(layout, APP_DB))
    path = layout.src / APP_DB
    conn = fill(path, wal=True)
    try:
        wal = Path(str(path) + "-wal")
        assert wal.is_file() and wal.stat().st_size > 0, "the fixture's -wal file is empty"
        assert git(layout.src, "ls-files", "--", APP_DB) == "", "the fixture's database is tracked"
        yield path
    finally:
        conn.close()


def test_wal_rows_are_in_the_copy(layout, capsys, wal_source):
    _create(layout, capsys)
    copied = layout.copy / APP_DB
    assert copied.is_file(), f"{APP_DB} was not copied to the same relative path in the copy"
    assert rows_in(copied) == ROWS, "the copy lacks the rows committed to the source's WAL"


def test_control_plain_copy_of_main_file_lacks_wal_rows(layout, wal_source):
    plain = layout.elsewhere / "plain-copy.sqlite"
    shutil.copyfile(str(wal_source), str(plain))
    assert rows_in(plain) != ROWS, "a plain copy of the main file holds the WAL's rows; the fixture proves nothing"
    assert rows_in(wal_source) == ROWS


def test_copy_is_made_with_the_backup_api(layout, capsys, monkeypatch, wal_source):
    spy = BackupSpy(monkeypatch)
    _create(layout, capsys)
    assert (real(wal_source), real(layout.copy / APP_DB)) in spy.backups, (
        f"no Connection.backup() from {APP_DB} to the copy's {APP_DB}: {spy.backups!r}"
    )


@pytest.fixture
def default_source(layout):
    """ankor's own settings: `.env` with `DB_CONNECTION=sqlite` and no
    `DB_DATABASE`, `phpunit.xml` with `:memory:`; the untracked default file exists."""
    sqlite_source(layout, ANKOR_SQLITE_BLOCK)
    fill(layout.src / DEFAULT_DB)
    return layout.src / DEFAULT_DB


def test_default_database_file_is_copied_when_db_database_is_unset(layout, capsys, default_source):
    _create(layout, capsys)
    copied = layout.copy / DEFAULT_DB
    assert copied.is_file(), f"Laravel's default {DEFAULT_DB} was not copied"
    assert rows_in(copied) == ROWS


def _memory_paths(layout):
    found = []
    for root in (layout.work, layout.elsewhere):
        found += [name for name in tree_names(root) if ":memory:" in name]
    return found


def test_memory_in_phpunit_is_skipped(layout, capsys, default_source):
    _create(layout, capsys)
    assert _memory_paths(layout) == [], "a file was made for :memory:"
    # Floor: the step ran and copied the file database in the same run.
    assert rows_in(layout.copy / DEFAULT_DB) == ROWS


def test_memory_in_env_is_skipped(layout, capsys):
    sqlite_source(layout, "DB_CONNECTION=sqlite\nDB_DATABASE=:memory:\n")
    _create(layout, capsys)
    assert _memory_paths(layout) == [], "a file was made for :memory:"


def test_untracked_directory_of_the_file_is_made_in_the_copy(layout, capsys):
    """`var/data/app.sqlite`: its directory is not in the clone (the source
    ignores `/var/` in its own `.git/info/exclude`)."""
    rel = "var/data/app.sqlite"
    add_source_exclude(layout, "/var/")
    sqlite_source(layout, _absolute_block(layout, rel))
    fill(layout.src / rel)
    _create(layout, capsys)
    assert rows_in(layout.copy / rel) == ROWS, f"{rel} was not copied to the same relative path"


def test_relative_db_database_is_taken_relative_to_the_source(layout, capsys):
    rel = "database/relative.sqlite"
    sqlite_source(layout, f"DB_CONNECTION=sqlite\nDB_DATABASE={rel}\n")
    fill(layout.src / rel)
    _create(layout, capsys)
    assert rows_in(layout.copy / rel) == ROWS, f"{rel} was not copied to the same relative path"


def test_tracked_sqlite_file_is_left_to_the_clone(layout, capsys, monkeypatch):
    """`.env.testing` names a tracked `database/seed.sqlite`; `.env` the untracked
    `database/app.sqlite`. Only the untracked one is backed up."""
    seed = "database/seed.sqlite"
    sqlite_source(layout, _absolute_block(layout, APP_DB))
    fill(layout.src / APP_DB)
    fill(layout.src / seed, rows=[(1, "seed")])
    git(layout.src, "add", "-f", "--", seed)
    commit(layout.src, "seed database")
    write(
        layout.src / ".env.testing",
        "APP_NAME=Ankor\nAPP_ENV=testing\nAPP_URL=http://ankor.test\n"
        f"DB_CONNECTION=sqlite\nDB_DATABASE={layout.src / seed}\n",
    )
    seed_bytes = (layout.src / seed).read_bytes()

    spy = BackupSpy(monkeypatch)
    _create(layout, capsys)

    sources = [source for source, _ in spy.backups]
    assert real(layout.src / APP_DB) in sources, f"the untracked {APP_DB} was not backed up: {spy.backups!r}"
    assert real(layout.src / seed) not in sources, f"the tracked {seed} was backed up: {spy.backups!r}"
    assert (layout.copy / seed).read_bytes() == seed_bytes, f"the clone's tracked {seed} was changed"
    assert os.path.isfile(str(layout.copy / APP_DB))
