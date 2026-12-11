"""Story 02-02 S5: the two rules criterion 2 gained on 2026-12-11.

Criterion (as amended):
- in every `create` arrangement of this epic (...), a check of writes fails
  when anything outside the copy changed: the copy's parent gains only the
  copy's directory, and every file under the source keeps its contents and
  mtime, except the `-shm` file beside a SQLite database the source app
  holds open, whose shared-memory read marks SQLite's reader updates;
  read-only commands may run with cwd the source, and every `herd` call runs
  with cwd the copy; with control: ... `[integration]`

The check is boundary_02_02_5; its docstring states both rules. Each rule is
proved here with its control:

- `herd`: a `herd` call appended to `create.STEPS` with cwd the copy passes;
  the same call with cwd the source fails, as does one in a subdirectory of
  the copy or in the copy's parent while the copy exists. The destroy case
  (02-03 S3): once the copy is gone, an undo call naming the copy's site may
  run in the copy's parent; a call that is not an undo, or names no site or
  another site, still fails there.
- `-shm`: a `create` from a source whose SQLite database is held open in WAL
  mode passes, and a read-only backup of that open database (the lead's
  probe on the story's **Probed** line), which changes only its `-shm`,
  passes; a change to the `-wal` or the database beside it fails, and so do
  a `-shm` whose mtime changed, one added or removed, one beside a file that
  is not SQLite, and one beside a SQLite file with no `-wal`.
"""

import os
import sqlite3
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from boundary_02_02_5 import take_snapshot, violations  # noqa: E402
from report_fixture_02_02_5 import (  # noqa: E402
    arrange_all_parts,
    create_module,
    make_layout,
    run_create,
)
from clone_fixture_02_02_3 import (  # noqa: E402
    ANKOR_SQLITE_BLOCK,
    CloneServer,
    fill,
    sqlite_source,
)
from clone_fixture_02_02_3 import run_create as run_create_with  # noqa: E402
from fakes import Call  # noqa: E402



def _names(found, path):
    """The violations reported against exactly `path`."""
    return [v for v in found if v.endswith(": " + str(path))]


def _layout(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    arrange_all_parts(lay)
    return lay


def _append(monkeypatch, step):
    create = create_module()
    monkeypatch.setattr(create, "STEPS", list(create.STEPS) + [("extra_02_02_5", step)])


def _run(lay, capsys):
    before = take_snapshot(lay)
    code, out, runner = run_create(lay, capsys)
    return code, out, violations(lay, before, runner.calls)


def _herd_found(found, argv):
    return [v for v in found if "herd" in v and repr(list(argv)) in v]


def _herd_calls(site):
    return [
        ["herd", "link", site],
        ["herd", "secure", site],
        ["herd", "isolate", "7.4"],
        ["herd", "composer", "install", "--no-interaction"],
        ["herd", "php", "artisan", "storage:link"],
    ]


_KINDS = ["link", "secure", "isolate", "composer", "php"]


# --- herd: cwd the copy ---------------------------------------------------------------


@pytest.mark.parametrize("kind", _KINDS)
def test_herd_call_with_cwd_the_copy_passes(tmp_path, monkeypatch, capsys, kind):
    lay = _layout(tmp_path, monkeypatch)
    copy = str(lay.copy)
    argv = _herd_calls(lay.copy.name)[_KINDS.index(kind)]

    def in_copy(ctx):
        ctx.runner.run(argv, cwd=copy)

    _append(monkeypatch, in_copy)
    code, out, found = _run(lay, capsys)
    assert code == 0, out
    assert found == []


@pytest.mark.parametrize("kind", _KINDS)
def test_control_herd_call_with_cwd_the_source_fails(tmp_path, monkeypatch, capsys, kind):
    lay = _layout(tmp_path, monkeypatch)
    src = str(lay.src)
    argv = _herd_calls(lay.copy.name)[_KINDS.index(kind)]

    def in_source(ctx):
        ctx.runner.run(argv, cwd=src)

    _append(monkeypatch, in_source)
    _, _, found = _run(lay, capsys)
    assert _herd_found(found, argv), found


def test_control_herd_isolate_and_link_in_the_source_fail(tmp_path, monkeypatch, capsys):
    """The audit's probe: `herd isolate 7.4` and `herd link` run in the source."""
    lay = _layout(tmp_path, monkeypatch)
    src = str(lay.src)
    isolate = ["herd", "isolate", "7.4"]
    link = ["herd", "link", "ankor-invoice-export"]

    def bad(ctx):
        ctx.runner.run(isolate, cwd=src)
        ctx.runner.run(link, cwd=src)

    _append(monkeypatch, bad)
    _, _, found = _run(lay, capsys)
    assert _herd_found(found, isolate), found
    assert _herd_found(found, link), found


def test_control_herd_call_in_a_subdirectory_of_the_copy_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    sub = str(lay.copy / "public")
    argv = ["herd", "link", lay.copy.name]

    def in_sub(ctx):
        os.makedirs(sub, exist_ok=True)
        ctx.runner.run(argv, cwd=sub)

    _append(monkeypatch, in_sub)
    _, _, found = _run(lay, capsys)
    assert _herd_found(found, argv), found


def test_control_herd_undo_in_the_parent_fails_while_the_copy_exists(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    parent = str(lay.copy.parent)
    argv = ["herd", "unlink", lay.copy.name]

    def in_parent(ctx):
        ctx.runner.run(argv, cwd=parent)

    _append(monkeypatch, in_parent)
    _, out, found = _run(lay, capsys)
    assert lay.copy.is_dir(), out
    assert _herd_found(found, argv), found


# --- herd: destroy once the copy is gone (02-03 S3) ------------------------------------


def _gone(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    assert not os.path.lexists(str(lay.copy))
    return lay, take_snapshot(lay)


@pytest.mark.parametrize(
    "tail",
    [
        ["unlink", "{site}"],
        ["unsecure", "{site}"],
        ["unisolate", "--site={site}"],
        ["unisolate", "--site", "{site}"],
    ],
)
def test_herd_undo_naming_the_site_in_the_parent_passes_once_the_copy_is_gone(tmp_path, monkeypatch, tail):
    lay, before = _gone(tmp_path, monkeypatch)
    site = lay.copy.name
    argv = ["herd"] + [t.format(site=site) for t in tail]
    assert violations(lay, before, [Call(argv, str(lay.copy.parent))]) == []
    # Control: the same call in the source fails.
    found = violations(lay, before, [Call(argv, str(lay.src))])
    assert _herd_found(found, argv), found


@pytest.mark.parametrize(
    "tail",
    [
        ["link", "{site}"],
        ["isolate", "8.5"],
        ["unisolate"],
        ["unlink", "another-site"],
        ["unsecure"],
    ],
)
def test_control_herd_call_in_the_parent_fails_unless_an_undo_naming_the_site(tmp_path, monkeypatch, tail):
    lay, before = _gone(tmp_path, monkeypatch)
    argv = ["herd"] + [t.format(site=lay.copy.name) for t in tail]
    found = violations(lay, before, [Call(argv, str(lay.copy.parent))])
    assert _herd_found(found, argv), found


# --- -shm of an open SQLite database ---------------------------------------------------


def _database(lay):
    return lay.src / "database" / "database.sqlite"


def _read_only_backup(db):
    """A `mode=ro` backup of `db` into memory, as the story's probe ran it."""
    source = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    target = sqlite3.connect(":memory:")
    try:
        source.backup(target)
        return target.execute("SELECT COUNT(*) FROM t").fetchone()[0]
    finally:
        target.close()
        source.close()


def _set_bytes_keep_mtime(path, data):
    st = os.stat(str(path))
    Path(path).write_bytes(data)
    os.utime(str(path), ns=(st.st_atime_ns, st.st_mtime_ns))


def _append_keep_mtime(path, data):
    st = os.stat(str(path))
    with open(str(path), "ab") as fh:
        fh.write(data)
    os.utime(str(path), ns=(st.st_atime_ns, st.st_mtime_ns))


@pytest.fixture
def open_wal(tmp_path, monkeypatch):
    """A layout whose source SQLite database is held open in WAL mode."""
    lay = make_layout(tmp_path, monkeypatch)
    db = _database(lay)
    conn = fill(db, wal=True)
    try:
        assert Path(str(db) + "-wal").is_file()
        assert Path(str(db) + "-shm").is_file()
        yield lay, db
    finally:
        conn.close()


def test_create_from_an_open_wal_source_passes(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    monkeypatch.chdir(lay.elsewhere)
    sqlite_source(lay, ANKOR_SQLITE_BLOCK)
    conn = fill(_database(lay), wal=True)
    try:
        before = take_snapshot(lay)
        runner = CloneServer(lay)
        code, out = run_create_with(lay, capsys, runner)
        found = violations(lay, before, runner.calls)
        assert code == 0, out
        assert found == [], found
    finally:
        conn.close()


def test_read_marks_in_an_open_databases_shm_pass(open_wal):
    lay, db = open_wal
    shm = Path(str(db) + "-shm")
    before = take_snapshot(lay)
    assert _read_only_backup(db) == 50
    changed = shm.read_bytes() != before[str(shm)][1]
    assert changed, "the read changed no byte of -shm; the arrangement proves nothing"
    assert violations(lay, before) == []


@pytest.mark.parametrize("suffix", ["-wal", ""])
def test_control_a_changed_sibling_of_the_shm_fails(open_wal, suffix):
    lay, db = open_wal
    sibling = Path(str(db) + suffix)
    before = take_snapshot(lay)
    assert _read_only_backup(db) == 50
    _append_keep_mtime(sibling, b"\0" * 16)
    found = violations(lay, before)
    assert _names(found, sibling), found
    assert not _names(found, str(db) + "-shm"), found


def test_control_shm_with_a_changed_mtime_fails(open_wal):
    lay, db = open_wal
    shm = str(db) + "-shm"
    before = take_snapshot(lay)
    _read_only_backup(db)
    st = os.stat(shm)
    os.utime(shm, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    found = violations(lay, before)
    assert _names(found, shm), found


def _closed_files(lay, header, with_wal):
    """A database file and its `-shm` (and `-wal`) written by hand, no connection open."""
    db = _database(lay)
    db.parent.mkdir(parents=True, exist_ok=True)
    if header:
        fill(db)
    else:
        db.write_bytes(b"not a database\n" * 8)
    if with_wal:
        Path(str(db) + "-wal").write_bytes(b"\0" * 32)
    shm = Path(str(db) + "-shm")
    shm.write_bytes(b"\0" * 64)
    return db, shm


@pytest.mark.parametrize(
    "header, with_wal",
    [(False, True), (True, False)],
    ids=["beside-a-non-sqlite-file", "sqlite-without-wal"],
)
def test_control_changed_shm_not_of_an_open_sqlite_database_fails(tmp_path, monkeypatch, header, with_wal):
    lay = make_layout(tmp_path, monkeypatch)
    db, shm = _closed_files(lay, header, with_wal)
    before = take_snapshot(lay)
    _set_bytes_keep_mtime(shm, b"\1" * 64)
    found = violations(lay, before)
    assert _names(found, shm), found


def test_shm_of_hand_written_open_wal_files_passes(tmp_path, monkeypatch):
    """The arrangement the two controls above vary: SQLite header and a `-wal`."""
    lay = make_layout(tmp_path, monkeypatch)
    db, shm = _closed_files(lay, True, True)
    before = take_snapshot(lay)
    _set_bytes_keep_mtime(shm, b"\1" * 64)
    assert violations(lay, before) == []


def test_control_shm_added_fails(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    db, shm = _closed_files(lay, True, True)
    shm.unlink()
    before = take_snapshot(lay)
    shm.write_bytes(b"\0" * 64)
    found = violations(lay, before)
    assert _names(found, shm), found


def test_control_shm_removed_fails(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    db, shm = _closed_files(lay, True, True)
    before = take_snapshot(lay)
    shm.unlink()
    found = violations(lay, before)
    assert _names(found, shm), found
