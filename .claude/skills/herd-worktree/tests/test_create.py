"""Tests for `create` written by the lead for audit findings on 02-02 S2.

They reuse the Story 2 fixture: `create` runs through `herd_worktree.main`
with a CreateServer fake, git and cp running for real.
"""

import os
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STORY2 = HERE / "02-02-epic-plan-and-create-2"
STORY1 = HERE / "02-02-epic-plan-and-create-1"
STORY3 = HERE / "02-02-epic-plan-and-create-3"


@pytest.fixture
def fx(monkeypatch):
    monkeypatch.syspath_prepend(str(STORY1))
    monkeypatch.syspath_prepend(str(STORY2))
    import create_fixture_02_02_2

    return create_fixture_02_02_2


@pytest.fixture
def layout(fx, tmp_path, monkeypatch):
    return fx.make_layout(tmp_path, monkeypatch)


def _run(fx, layout, capsys, copies=()):
    try:
        code, out, runner = fx.run_create(layout, capsys, copies=copies)
    except OSError as exc:
        return None, f"raised {exc!r}", None
    return code, out, runner


def _point_env_at(layout, target, link_text):
    """The source's untracked `.env` becomes a symlink; its text moves to `target`."""
    env = layout.src / ".env"
    target.write_bytes(env.read_bytes())
    env.unlink()
    os.symlink(link_text, str(env))


def test_symlinked_env_outside_the_source_is_not_written_through(fx, layout, capsys):
    shared = layout.work / "shared.env"
    _point_env_at(layout, shared, str(shared))
    before = shared.read_bytes()
    code, out, _ = _run(fx, layout, capsys)
    assert code == 0, out
    assert shared.read_bytes() == before, "create wrote through the copy's .env into the source's target"
    copied = layout.copy / ".env"
    assert not copied.is_symlink()
    assert "DB_DATABASE=ankor_invoice_export" in copied.read_text()


def test_relative_symlinked_env_is_copied_as_its_content(fx, layout, capsys):
    real = layout.src / ".env.real"
    _point_env_at(layout, real, ".env.real")
    fx.add_source_exclude(layout, "/.env.real")
    code, out, _ = _run(fx, layout, capsys)
    assert code == 0, out
    copied = layout.copy / ".env"
    assert not copied.is_symlink()
    assert "DB_DATABASE=ankor_invoice_export" in copied.read_text()


def test_tracked_symlinked_config_is_replaced_not_written_through(fx, layout, capsys):
    shared = layout.work / "shared.env.testing"
    shared.write_text(fx.env_testing_text())
    os.symlink(str(shared), str(layout.src / ".env.testing"))
    fx.commit(layout.src, "linked env.testing", ".env.testing")
    before = shared.read_bytes()
    code, out, _ = _run(fx, layout, capsys)
    assert code == 0, out
    assert shared.read_bytes() == before, "create wrote through a tracked symlink into its target"
    copied = layout.copy / ".env.testing"
    assert not copied.is_symlink()
    assert "DB_DATABASE=ankor_testing_invoice_export" in copied.read_text()
    assert fx.porcelain(layout.copy) == []


def test_os_error_in_a_step_is_reported_not_raised(fx, layout, capsys, monkeypatch):
    create = fx.create_module()

    def broken(ctx):
        raise PermissionError(13, "Permission denied", "/fixture/blocked")

    steps = [entry for entry in create.STEPS if entry[0] == "check"] + [("clone", broken)]
    monkeypatch.setattr(create, "STEPS", steps)
    code, out, _ = _run(fx, layout, capsys)
    assert code == 1, out
    assert "create stopped at clone" in out and "Permission denied" in out


def test_source_with_a_gitfile_is_checked_and_kept_clean(fx, layout, capsys, tmp_path):
    fx.add_tracked_env_testing(layout)
    fx.add_notes(layout)
    gitdir = tmp_path / "gitdirs" / "ankor.git"
    gitdir.parent.mkdir()
    fx.git(layout.src, "init", "-q", f"--separate-git-dir={gitdir}")
    assert (layout.src / ".git").is_file()
    code, out, _ = _run(fx, layout, capsys, copies=["notes"])
    assert code == 0, out
    assert (layout.copy / "notes" / "todo.md").is_file(), "--copy notes was not copied"
    assert fx.porcelain(layout.copy) == []
    assert fx.skip_worktree_files(layout.copy) == [".env.testing", "phpunit.xml"]


def test_absolute_copy_is_refused_on_a_gitfile_source(fx, layout, capsys, tmp_path):
    gitdir = tmp_path / "gitdirs" / "ankor.git"
    gitdir.parent.mkdir()
    fx.git(layout.src, "init", "-q", f"--separate-git-dir={gitdir}")
    code, out, runner = _run(fx, layout, capsys, copies=[str(layout.elsewhere)])
    assert code != 0, out
    assert fx.git_calls(runner.calls, "clone") == []


def test_copy_of_a_tracked_directory_leaves_new_files_visible(fx, layout, capsys):
    fx.add_source_exclude(layout, "/config/local.php")
    fx.write(layout.src / "config" / "local.php", "<?php return [];\n")
    code, out, _ = _run(fx, layout, capsys, copies=["config"])
    assert code == 0, out
    assert (layout.copy / "config" / "local.php").is_file()
    assert fx.porcelain(layout.copy) == [], "the copied untracked config/local.php shows as untracked"
    fx.write(layout.copy / "config" / "new.php", "<?php return [];\n")
    assert fx.porcelain(layout.copy) == ["?? config/new.php"], "a new file in a tracked directory is hidden"


@pytest.mark.parametrize("path", [".git", ".git/config", "./.git/hooks", ".GIT/config", "./.git/../.Git"])
def test_copy_inside_git_is_refused(fx, layout, capsys, path):
    code, out, runner = _run(fx, layout, capsys, copies=[path])
    assert code != 0, out
    assert ".git" in out
    assert fx.git_calls(runner.calls, "clone") == []
    assert not layout.copy.exists()


@pytest.fixture
def clone(fx, monkeypatch):
    monkeypatch.syspath_prepend(str(STORY3))
    import clone_fixture_02_02_3

    return clone_fixture_02_02_3


def test_missing_source_database_is_reported_and_not_made(fx, clone, layout, capsys):
    layout.databases.remove("ankor_testing")
    runner = clone.CloneServer(layout)
    code, out = clone.run_create(layout, capsys, runner)
    assert code == 0, out
    assert "ankor_testing does not exist" in out
    made = [s for _, s in clone.creates(runner.calls)]
    assert len(made) == 1 and clone.create_database_re("ankor_invoice_export").match(made[0]), made
    assert [clone.dump_database(c.argv) for c in clone.loads(runner.calls)] == ["ankor"]
    assert "ankor_testing_invoice_export (from" not in out, "a database that was not made is listed as made"


def test_character_set_that_is_not_a_plain_name_is_refused(fx, clone, layout, capsys):
    runner = clone.CloneServer(layout, charsets={"ankor": ("utf8mb4; DROP DATABASE x", "utf8mb4_bin")})
    code, out = clone.run_create(layout, capsys, runner)
    assert code == 1, out
    assert "is not a plain name" in out
    assert not [s for _, s in clone.all_statements(runner.calls) if "DROP" in s.upper()]


def test_closed_wal_database_leaves_no_file_beside_the_source(fx, clone, layout, capsys):
    rel = "database/app.sqlite"
    clone.sqlite_source(layout, f"DB_CONNECTION=sqlite\nDB_DATABASE={layout.src / rel}\n")
    clone.fill(layout.src / rel, wal=True).close()
    directory = layout.src / "database"
    before = sorted(os.listdir(str(directory)))
    assert before == [".gitignore", "app.sqlite"], before
    code, out = clone.run_create(layout, capsys, clone.CloneServer(layout))
    assert code == 0, out
    assert sorted(os.listdir(str(directory))) == before, "create left files beside the source's database"
    assert clone.rows_in(layout.copy / rel) == clone.ROWS


def test_schema_only_naming_no_source_database_is_refused(fx, clone, layout, capsys):
    runner = clone.CloneServer(layout)
    code, out = clone.run_create(layout, capsys, runner, extra=["--schema-only", "ankr"])
    assert code != 0, out
    assert "--schema-only ankr names no MySQL database" in out
    assert fx.git_calls(runner.calls, "clone") == []
    assert not layout.copy.exists()


def test_database_reached_by_two_users_is_cloned_once(fx, clone, layout, capsys):
    block = clone.mysql_block("ankor").replace("DB_USERNAME=root", "DB_USERNAME=tester")
    fx.write(layout.src / ".env.testing", "APP_NAME=Ankor\nAPP_URL=http://ankor.test\n" + block)
    runner = clone.CloneServer(layout)
    code, out = clone.run_create(layout, capsys, runner)
    assert code == 0, out
    made = [s for _, s in clone.creates(runner.calls) if clone.create_database_re("ankor_invoice_export").match(s)]
    assert len(made) == 1, made
    assert [clone.dump_database(c.argv) for c in clone.loads(runner.calls)].count("ankor") == 1
    assert out.count("ankor_invoice_export (from ankor)") == 1, out


def _record_opens(monkeypatch):
    import create

    opened = []
    real_connect = create.sqlite3.connect

    def connect(database, *args, **kwargs):
        opened.append(str(database))
        return real_connect(database, *args, **kwargs)

    monkeypatch.setattr(create.sqlite3, "connect", connect)
    return opened


@pytest.mark.parametrize("wal", [False, True], ids=["rollback", "wal"])
def test_only_a_closed_wal_file_is_opened_without_locks(fx, clone, layout, capsys, monkeypatch, wal):
    """A rollback-mode file is opened `mode=ro` (locked); a closed WAL file `immutable`."""
    rel = "database/app.sqlite"
    clone.sqlite_source(layout, f"DB_CONNECTION=sqlite\nDB_DATABASE={layout.src / rel}\n")
    conn = clone.fill(layout.src / rel, wal=wal)
    if conn is not None:
        conn.close()
    opened = _record_opens(monkeypatch)
    code, out = clone.run_create(layout, capsys, clone.CloneServer(layout))
    assert code == 0, out
    sources = [uri for uri in opened if uri.startswith("file:") and "/ankor/" in uri]
    assert len(sources) == 1, opened
    assert ("immutable=1" in sources[0]) == wal, sources[0]
    assert "mode=ro" in sources[0]


# --- --copy follows symlinks (code review, 02-04 S2) -------------------------------


def test_copy_path_holding_a_symlink_out_of_the_source_is_copied_as_files(fx, layout, capsys):
    """A write in the copy must not reach a link's target outside it."""
    shared = layout.root / "shared-uploads"
    fx.write(shared / "photo.jpg", "jpeg bytes\n")
    os.makedirs(str(layout.src / "storage" / "app"), exist_ok=True)
    os.symlink(str(shared), str(layout.src / "storage" / "app" / "uploads"))
    with open(layout.src / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
        fh.write("/storage/app/\n")

    code, out, _ = _run(fx, layout, capsys, copies=["storage/app"])

    assert code == 0, out
    copied = layout.copy / "storage" / "app" / "uploads"
    assert not copied.is_symlink(), "the copy's uploads still links to the shared directory"
    assert (copied / "photo.jpg").read_bytes() == (shared / "photo.jpg").read_bytes()
