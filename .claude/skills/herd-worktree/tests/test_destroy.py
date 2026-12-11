"""Lead tests for 02-03 S2 audit findings: `destroy` keeps work held anywhere
in the copy, not only on the slug's branch.

A commit on another local branch, a HEAD on another branch holding a commit,
a stash, a branch the source has since deleted (its stale remote-tracking ref
left in the copy), and a commit only a tag holds each make `destroy --confirm`
refuse and remove nothing; with `--discard` it proceeds. They reuse Story 2's fixture
(tests/02-03-epic-status-and-destroy-2/destroy_fixture_02_03_2.py).
"""

import os
import shutil
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STORY = HERE / "02-03-epic-status-and-destroy-2"


@pytest.fixture
def fx(monkeypatch):
    monkeypatch.syspath_prepend(str(STORY))
    import destroy_fixture_02_03_2

    return destroy_fixture_02_03_2


def _side_branch(fx, copy):
    fx.git(copy, "checkout", "-q", "-b", "side")
    fx.write(copy / "side.txt", "work on a side branch\n")
    fx.commit(copy, "side work", "side.txt")
    fx.git(copy, "checkout", "-q", fx.SLUG)


def _head_on_new_branch(fx, copy):
    fx.git(copy, "checkout", "-q", "-b", "fix-2")
    fx.write(copy / "fix.txt", "a fix on another branch\n")
    fx.commit(copy, "fix", "fix.txt")


def _stash(fx, copy):
    with open(copy / "artisan", "a", encoding="utf-8") as fh:
        fh.write("// stashed change\n")
    fx.git(copy, "stash", "-q")


def _branch_the_source_deleted(fx, copy):
    """`side` pushed to the source and fetched, then deleted in the source."""
    _side_branch(fx, copy)
    fx.git(copy, "push", "-q", "origin", "side")
    fx.git(copy, "fetch", "-q", "origin")
    fx.git(copy, "push", "-q", "origin", "--delete", "side")
    fx.git(copy, "update-ref", "refs/remotes/origin/side", fx.git(copy, "rev-parse", "side").strip())


def _tag_only_commit(fx, copy):
    fx.git(copy, "checkout", "-q", "--detach")
    fx.write(copy / "tagged.txt", "work only a tag holds\n")
    fx.commit(copy, "tagged", "tagged.txt")
    fx.git(copy, "tag", "keep")
    fx.git(copy, "checkout", "-q", fx.SLUG)


WORK = {
    "side-branch": _side_branch,
    "head-on-new-branch": _head_on_new_branch,
    "stash": _stash,
    "branch-the-source-deleted": _branch_the_source_deleted,
    "tag-only-commit": _tag_only_commit,
}

# What each refusal must name, so the user knows where to look.
WHERE = {
    "side-branch": "branches",
    "head-on-new-branch": "HEAD",
    "stash": "stash",
    "branch-the-source-deleted": "branches",
    "tag-only-commit": "tags",
}


@pytest.mark.parametrize("work", list(WORK))
def test_work_outside_the_slug_branch_refuses_without_discard(fx, work, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    WORK[work](fx, copy)
    assert fx.porcelain(copy) == [], "fixture: the work must leave the tree clean"
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code != 0, f"{work}: destroy removed a copy holding work\n{out}"
    assert WHERE[work] in out, f"{work}: the refusal does not say where the work is\n{out}"
    fx.assert_removed_nothing(before, layout, server, out)


@pytest.mark.parametrize("work", list(WORK))
def test_work_outside_the_slug_branch_goes_with_discard(fx, work, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    WORK[work](fx, copy)
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--discard", "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)


# --- the config files create writes do not make the tree dirty --------------------


def _create_files_showing(fx, copy):
    """As a create that stopped before keep_clean leaves them: `.env` not
    excluded, `phpunit.xml` rewritten without skip-worktree."""
    exclude = copy / ".git" / "info" / "exclude"
    exclude.write_text(exclude.read_text().replace("/.env\n", ""))
    fx.git(copy, "update-index", "--no-skip-worktree", "--", "phpunit.xml")
    shown = sorted(line[3:] for line in fx.porcelain(copy))
    assert shown == [".env", "phpunit.xml"], f"fixture: expected .env and phpunit.xml showing, got {shown!r}"


def test_create_files_alone_do_not_block_destroy(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    _create_files_showing(fx, copy)
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)


@pytest.mark.parametrize("other", ["notes.txt", "config/app.php", ".env.local"])
def test_any_other_change_beside_create_files_still_refuses(fx, other, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    _create_files_showing(fx, copy)
    path = copy / other
    if path.exists():
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("// changed in the copy\n")
    else:
        fx.write(path, "a change\n")
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code != 0, f"destroy removed a copy holding a change to {other}\n{out}"
    fx.assert_removed_nothing(before, layout, server, out)


# --- unchanged copies of source files do not make the tree dirty -------------------


@pytest.mark.parametrize("path", ["local-notes.txt", "storage/app/uploads/a.txt"])
def test_unchanged_copy_of_an_untracked_source_file_does_not_block_destroy(
    fx, path, tmp_path, monkeypatch, capsys
):
    """As `create --copy {path}` that stopped before keep_clean leaves it: the
    source hides the file in its own exclude, the copy shows it."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    for root in (layout.src, copy):
        fx.write(root / path, "notes kept out of git\n")
    with open(layout.src / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
        fh.write(f"/{path}\n")
    assert path in [line[3:] for line in fx.porcelain(copy, "--untracked-files=all")]
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)


def test_changed_copy_of_an_untracked_source_file_still_refuses(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    fx.write(layout.src / "local-notes.txt", "notes kept out of git\n")
    fx.write(copy / "local-notes.txt", "notes kept out of git, edited in the copy\n")
    with open(layout.src / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
        fh.write("/local-notes.txt\n")
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code != 0 and "local-notes.txt" in out, f"destroy removed a copy holding edited work\n{out}"
    fx.assert_removed_nothing(before, layout, server, out)


# --- a removal that stops part-way is finished by the next run ---------------------


class _Stop(BaseException):
    """Stands in for Ctrl-C part-way through deleting the copy."""


def test_removal_stopped_part_way_is_finished_by_the_next_run(fx, tmp_path, monkeypatch, capsys):
    import destroy

    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    deleted = []
    real_unlink = os.unlink

    def unlink_then_stop(path, *args, **kwargs):
        real_unlink(path, *args, **kwargs)
        deleted.append(path)
        if len(deleted) == 3:
            raise _Stop()

    with monkeypatch.context() as patch:
        patch.setattr(destroy.os, "unlink", unlink_then_stop)
        with pytest.raises(_Stop):
            fx.run_destroy(layout, capsys, fx.DestroyServer(layout), fx.SLUG, "--confirm")
    assert copy.is_dir() and (copy / destroy.REMOVING).is_file(), "fixture: the first run did not stop part-way"
    second = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, second, fx.SLUG, "--confirm")

    assert code == 0, f"the second run did not finish the removal (exit {code})\n{out}"
    assert not os.path.lexists(str(copy)), out
    assert fx.dropped(second.calls) == [], f"the second run dropped a database\n{out}"


def test_empty_directory_left_by_a_stopped_removal_is_removed(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    shutil.rmtree(str(copy))
    copy.mkdir()

    code, out = fx.run_destroy(layout, capsys, fx.DestroyServer(layout), fx.SLUG, "--confirm")

    assert code == 0 and not os.path.lexists(str(copy)), out


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_failed_removal_is_reported_and_finished_by_the_next_run(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    locked = copy / "vendor" / "locked"
    fx.write(locked / "kept.php", "<?php\n")
    os.chmod(str(locked), 0o500)
    try:
        code, out = fx.run_destroy(layout, capsys, fx.DestroyServer(layout), fx.SLUG, "--confirm")
    finally:
        os.chmod(str(locked), 0o700)

    assert code == 1, f"a removal that failed returned {code}\n{out}"
    assert "destroy stopped: removing" in out and "--confirm again" in out, out
    assert "Traceback" not in out, out

    code, out = fx.run_destroy(layout, capsys, fx.DestroyServer(layout), fx.SLUG, "--confirm")

    assert code == 0 and not os.path.lexists(str(copy)), out


def _hide_in_source(fx, layout, path):
    with open(layout.src / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
        fh.write(f"/{path}\n")


@pytest.mark.parametrize("target, copy_target", [("shared/a.txt", "shared/a.txt"), ("shared/a.txt", "shared/b.txt")])
def test_copied_symlink_counts_as_unchanged_only_when_it_points_where_the_source_does(
    fx, target, copy_target, tmp_path, monkeypatch, capsys
):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    os.symlink(target, str(layout.src / "link.txt"))
    os.symlink(copy_target, str(copy / "link.txt"))
    _hide_in_source(fx, layout, "link.txt")
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    if copy_target == target:
        fx.assert_proceeded(code, out, server, copy, layout.derived)
    else:
        assert code != 0 and "link.txt" in out, f"destroy removed a copy whose link was changed\n{out}"
        fx.assert_removed_nothing(before, layout, server, out)


def test_sqlite_database_create_copied_does_not_block_destroy(fx, tmp_path, monkeypatch, capsys):
    """`create` copies a SQLite database by backup, so the copy's header bytes
    differ from the source's though nobody worked in it."""
    import sqlite3

    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    for root, rows in ((layout.src, 3), (copy, 1)):
        (root / "database").mkdir(exist_ok=True)
        db = sqlite3.connect(str(root / "database" / "local.sqlite"))
        db.execute("CREATE TABLE t (n INTEGER)")
        for n in range(rows):
            db.execute("INSERT INTO t VALUES (?)", (n,))
            db.commit()
        db.close()
    assert (layout.src / "database" / "local.sqlite").read_bytes() != (copy / "database" / "local.sqlite").read_bytes()
    _hide_in_source(fx, layout, "database/local.sqlite")
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)


# --- a file or directory destroy cannot read is a refusal, not a traceback ---------


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_unreadable_copied_file_counts_as_a_change(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    fx.write(layout.src / "local-notes.txt", "notes kept out of git\n")
    fx.write(copy / "local-notes.txt", "notes written in the copy by another user\n")
    _hide_in_source(fx, layout, "local-notes.txt")
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)
    os.chmod(str(copy / "local-notes.txt"), 0)
    try:
        code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")
    finally:
        os.path.lexists(str(copy / "local-notes.txt")) and os.chmod(str(copy / "local-notes.txt"), 0o600)

    assert code == 1 and "destroy refused" in out and "local-notes.txt" in out, out
    fx.assert_removed_nothing(before, layout, server, out)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
def test_unreadable_copy_directory_is_refused(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    server = fx.DestroyServer(layout)
    os.chmod(str(copy), 0)
    try:
        code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")
    finally:
        os.chmod(str(copy), 0o755)

    assert code == 1 and "destroy refused" in out, out
    assert copy.is_dir() and fx.dropped(server.calls) == [], out


# --- code review fixes (02-04 S2) ---------------------------------------------------


@pytest.mark.real_processes
@pytest.mark.parametrize("separator", [" ", "\t", "/"])
def test_process_pattern_finds_the_copy_path_with_real_pgrep(fx, separator, tmp_path, monkeypatch, capsys):
    """pgrep compiles POSIX ERE; the pattern must find a process whose
    arguments name the copy's path followed by a space, a tab or a slash, and
    not one naming a longer directory name."""
    import subprocess
    import sys

    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    server = fx.DestroyServer(layout)
    fx.run_destroy(layout, capsys, server, fx.SLUG)
    pattern = fx.pgrep_calls(server.calls)[0][-1]
    sleep = [sys.executable, "-c", "import time; time.sleep(60)"]
    inside = subprocess.Popen(sleep + [f"{copy}{separator}artisan"])
    beside = subprocess.Popen(sleep + [f"{copy}-other/artisan"])
    try:
        found = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True)
    finally:
        for process in (inside, beside):
            process.kill()
            process.wait()

    assert found.stdout.split() == [str(inside.pid)], (pattern, found)


def _lsof_server(fx, layout, entries):
    class LsofServer(fx.DestroyServer):
        def run(self, argv, cwd, env=None):
            result = super().run(argv, cwd, env)
            if argv and os.path.basename(argv[0]) == "lsof":
                text = "".join(f"p{pid}\nc{command}\nfcwd\nn{path}\n" for pid, command, path in entries)
                return type(result)(0, text, "")
            return result

    return LsofServer(layout)


def _process_calls(server):
    return [c.argv for c in server.calls if not c.is_pipe and os.path.basename(c.argv[0]) in ("kill", "ps")]


def test_dry_run_lists_the_copys_processes_and_stops_none(fx, tmp_path, monkeypatch, capsys):
    """Amended 02-03 S2 criterion 1 (user, 2026-12-11): a process in the copy
    is the copy's, so destroy lists it rather than refusing."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    real = os.path.realpath(str(copy))
    server = _lsof_server(fx, layout, [("4242", "zsh", real), ("7", "zsh", "/tmp")])

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG)

    assert code == 0 and "process: pid 4242 (zsh)" in out and "pid 7 " not in out, out
    assert not [a for a in _process_calls(server) if a[0] == "kill"], "the dry run stopped a process"


def test_confirm_stops_the_copys_processes_before_removing_anything(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    real = os.path.realpath(str(copy))
    server = _lsof_server(fx, layout, [("4242", "php", os.path.join(real, "storage"))])
    server.pgrep = fx.PGREP_FOUND._replace(stdout="5151\n")

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)
    kinds = [os.path.basename(c.argv[0]) for c in server.calls if not c.is_pipe]
    kills = [c.argv for c in server.calls if not c.is_pipe and os.path.basename(c.argv[0]) == "kill"]
    assert kills and kills[0] == ["kill", "-TERM", "5151", "4242"], kills
    assert kinds.index("kill") < min(i for i, k in enumerate(kinds) if k in ("herd",)), kinds
    assert not fx.any_drop(server.calls[: kinds.index("kill")]), "a database was dropped before the processes were stopped"


def test_a_process_that_will_not_exit_stops_destroy_before_it_removes_anything(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    fx.base_copy(layout)
    real = os.path.realpath(str(layout.src)) + "-" + fx.SLUG

    server = _lsof_server(fx, layout, [("4242", "php", real)])
    answer = server.run

    def stuck(argv, cwd, env=None):
        if argv and os.path.basename(argv[0]) == "ps" and "pid=,stat=" in argv:
            return fx.PGREP_FOUND._replace(stdout="4242\n")
        return answer(argv, cwd, env)

    server.run = stuck
    import destroy
    monkeypatch.setattr(destroy.time, "sleep", lambda s: None)
    monkeypatch.setattr(destroy.time, "monotonic", iter(range(0, 1000, 10)).__next__)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code == 1 and "did not exit" in out, out
    fx.assert_removed_nothing(before, layout, server, out)


def test_destroy_run_from_inside_the_copy_refuses(fx, tmp_path, monkeypatch, capsys):
    """destroy never stops itself or the shell or session that started it."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    fx.base_copy(layout)
    server = fx.DestroyServer(layout)
    server.pgrep = fx.PGREP_FOUND._replace(stdout=f"{os.getpid()}\n")
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code == 1 and "running inside" in out, out
    fx.assert_removed_nothing(before, layout, server, out)


def test_destroy_whose_parent_runs_in_the_copy_refuses(fx, tmp_path, monkeypatch, capsys):
    """A session or shell in the copy that runs destroy for the source: its
    PID is destroy's parent, never destroy's own."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    fx.base_copy(layout)
    real = os.path.realpath(str(layout.src)) + "-" + fx.SLUG
    server = _lsof_server(fx, layout, [("31337", "claude", real)])
    answer = server.run

    def parents(argv, cwd, env=None):
        if argv and os.path.basename(argv[0]) == "ps" and "ppid=" in argv:
            return fx.PGREP_FOUND._replace(stdout="31337\n" if argv[-1] == str(os.getpid()) else "1\n")
        return answer(argv, cwd, env)

    server.run = parents
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code == 1 and "running inside" in out, out
    fx.assert_removed_nothing(before, layout, server, out)


def test_dry_run_names_a_process_found_only_by_its_arguments(fx, tmp_path, monkeypatch, capsys):
    """pgrep finds it (an editor opened on the copy's path); its name comes from ps."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    fx.base_copy(layout)
    server = fx.DestroyServer(layout)
    server.pgrep = fx.PGREP_FOUND._replace(stdout="5151\n")
    answer = server.run

    def named(argv, cwd, env=None):
        if argv and os.path.basename(argv[0]) == "ps" and "pid=,comm=" in argv:
            return fx.PGREP_FOUND._replace(stdout=" 5151 /usr/local/bin/php\n")
        return answer(argv, cwd, env)

    server.run = named

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG)

    assert code == 0 and "process: pid 5151 (php)" in out, out


@pytest.mark.real_processes
def test_stop_ends_a_real_process(tmp_path):
    import subprocess
    import sys

    import destroy
    from runner import Runner

    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=tmp_path)
    try:
        left = destroy._stop(Runner(), [str(process.pid)], str(tmp_path))
        process.wait(timeout=5)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    assert left == [] and process.returncode is not None, "the process is still running"


def test_control_lsof_itself_working_in_the_copy_does_not_refuse(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    real = os.path.realpath(str(copy))
    server = _lsof_server(fx, layout, [("99", "lsof", real), ("7", "zsh", real + "-other")])

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)


def test_edit_to_a_tracked_create_file_beyond_its_rewrite_refuses(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    fx.git(copy, "update-index", "--no-skip-worktree", "--", "phpunit.xml")
    text = (copy / "phpunit.xml").read_text(encoding="utf-8")
    (copy / "phpunit.xml").write_text(text.replace("</phpunit>", "  <!-- a testsuite the user added -->\n</phpunit>"))
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code == 1 and "phpunit.xml" in out, f"destroy removed a copy with an edit to phpunit.xml\n{out}"
    fx.assert_removed_nothing(before, layout, server, out)


def test_source_tag_outside_every_branch_does_not_block_destroy(fx, tmp_path, monkeypatch, capsys):
    layout = fx.guard_layout(tmp_path, monkeypatch)
    fx.git(layout.src, "checkout", "-q", "-b", "release")
    fx.write(layout.src / "release.txt", "a release fix\n")
    fx.commit(layout.src, "release fix", "release.txt")
    fx.git(layout.src, "tag", "v1.2")
    fx.git(layout.src, "checkout", "-q", "main")
    fx.git(layout.src, "branch", "-q", "-D", "release")
    copy = fx.base_copy(layout)
    assert "v1.2" in fx.git(copy, "tag"), "fixture: the clone did not copy the source's tag"
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)


def test_database_reached_by_two_users_on_one_server_is_dropped_once(fx, tmp_path, monkeypatch, capsys):
    import dataclasses

    import destroy
    import mysql

    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    real_connections = destroy.plan_module._connections

    def two_users(resolved):
        for connection in real_connections(resolved):
            yield connection
            other = [o for o in connection.client.options if not o.startswith("--user=")] + ["--user=app"]
            yield dataclasses.replace(connection, client=mysql.Client(other, connection.client.env))

    monkeypatch.setattr(destroy.plan_module, "_connections", lambda resolved: list(two_users(resolved)))
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)
    drops = fx.dropped(server.calls)
    assert len(drops) == len(set(drops)), f"a database was dropped twice: {drops}"


def test_status_prunes_so_a_deleted_upstream_is_not_counted_as_merged(fx, tmp_path, monkeypatch, capsys):
    """status and destroy fetch alike: once the source deletes the branch a
    copy tracks, status cannot count, as destroy cannot."""
    import herd_worktree

    layout = fx.guard_layout(tmp_path, monkeypatch)
    fx.git(layout.src, "branch", "-q", "feat")
    copy = fx.base_copy(layout)
    fx.git(copy, "branch", "-q", "--set-upstream-to=origin/feat", fx.SLUG)
    fx.git(layout.src, "branch", "-q", "-D", "feat")
    argv = ["status"] + fx.destroy_argv(layout, fx.SLUG)[2:]
    capsys.readouterr()

    herd_worktree.main(argv, runner=fx.DestroyServer(layout))

    out = capsys.readouterr().out
    assert "unmerged: 0" not in out, f"status counted against a branch the source deleted\n{out}"
    assert "unmerged: unknown" in out, out


def test_staged_edit_under_an_unstaged_rewrite_refuses(fx, tmp_path, monkeypatch, capsys):
    """`git status` shows MM: the user's staged edit, create's rewrite on top."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    fx.git(copy, "update-index", "--no-skip-worktree", "--", "phpunit.xml")
    rewritten = (copy / "phpunit.xml").read_text(encoding="utf-8")
    fx.git(copy, "checkout", "--", "phpunit.xml")
    head = (copy / "phpunit.xml").read_text(encoding="utf-8")
    edit = "  <!-- a testsuite the user added -->\n</phpunit>"
    (copy / "phpunit.xml").write_text(head.replace("</phpunit>", edit))
    fx.git(copy, "add", "phpunit.xml")
    (copy / "phpunit.xml").write_text(rewritten.replace("</phpunit>", edit))
    assert [line[:2] for line in fx.porcelain(copy)] == ["MM"], "fixture: expected a staged and an unstaged change"
    server = fx.DestroyServer(layout)
    before = fx.paths(layout.root)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    assert code == 1 and "phpunit.xml" in out, f"destroy removed a copy with a staged edit\n{out}"
    fx.assert_removed_nothing(before, layout, server, out)


def test_source_tag_made_after_the_clone_does_not_block_destroy(fx, tmp_path, monkeypatch, capsys):
    """The copy never fetched it; its hash must not break the count."""
    layout = fx.guard_layout(tmp_path, monkeypatch)
    copy = fx.base_copy(layout)
    fx.git(layout.src, "checkout", "-q", "-b", "release")
    fx.write(layout.src / "release.txt", "a release fix\n")
    fx.commit(layout.src, "release fix", "release.txt")
    fx.git(layout.src, "tag", "v2")
    fx.git(layout.src, "checkout", "-q", "main")
    fx.git(layout.src, "branch", "-q", "-D", "release")
    server = fx.DestroyServer(layout)

    code, out = fx.run_destroy(layout, capsys, server, fx.SLUG, "--confirm")

    fx.assert_proceeded(code, out, server, copy, layout.derived)
