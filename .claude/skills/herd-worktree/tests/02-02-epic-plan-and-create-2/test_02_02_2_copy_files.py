"""Story 02-02 S2: `copy_files` and the `--copy` paths.

Criterion:
- `copy_files` copies the untracked ones of `.env`, `.env.testing`,
  `phpunit.xml` and `phpunit.xml.dist`, and each `--copy` path with
  `cp -c -R -p`, copying a directory's contents into an existing directory of
  the same path (`storage/app` with a tracked `storage/app/.gitignore` ends
  with no `storage/app/app`), and retries with `cp -R -p` when `cp -c` fails
  (scripted failure); `--copy` paths that are absolute, leave the source, or
  are tracked by git are refused before any step runs `[integration]`

Fixtures: Story 1's clean source, plus ankor's tracked `storage/app`,
`storage/app/private` and `storage/app/public` `.gitignore` files (byte copies
from ankor) with ignored uploads in them; a `notes/` directory the source
ignores only in its own `.git/info/exclude`; and, for the untracked config
files, a source whose `phpunit.xml.dist` is tracked and whose `phpunit.xml`
(git-ignored) and `.env.testing` are untracked.

Interfaces: see create_fixture_02_02_2 (one `cp` call per path, argv
`cp -c -R -p {src} {dst}`, fallback `cp -R -p {src} {dst}`).
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import (  # noqa: E402
    CreateServer,
    add_notes,
    add_storage,
    cp_c_calls_for,
    cp_calls,
    cp_fallback_calls_for,
    cp_operands,
    entries,
    git_calls,
    make_layout,
    real,
    run_create,
    snapshot,
    use_untracked_phpunit,
    write_calls,
)
from runner import Result  # noqa: E402


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


def _assert_copied_by(calls, layout, rel, finder):
    found = finder(calls, layout.src / rel)
    assert found, f"no matching cp call for {rel}"
    for call in found:
        assert cp_operands(call)[1] == real(layout.copy / rel), f"{rel} was not copied to the same path"
    return found


def test_untracked_config_files_are_copied_with_cp_c(layout, capsys):
    use_untracked_phpunit(layout)
    code, out, runner = run_create(layout, capsys)
    assert code == 0, out
    for rel in (".env", ".env.testing", "phpunit.xml"):
        _assert_copied_by(runner.calls, layout, rel, cp_c_calls_for)
        assert (layout.copy / rel).is_file(), f"{rel} is not in the copy"
    sources = [cp_operands(c)[0] for c in cp_calls(runner.calls)]
    assert real(layout.src / "phpunit.xml.dist") not in sources, "a tracked file was copied with cp"
    assert not (layout.copy / ".env.local").exists(), ".env.local was copied without being named"


def test_copy_file_path_is_copied_unrewritten(layout, capsys):
    code, out, runner = run_create(layout, capsys, copies=[".env.local"])
    assert code == 0, out
    _assert_copied_by(runner.calls, layout, ".env.local", cp_c_calls_for)
    assert (layout.copy / ".env.local").read_bytes() == (layout.src / ".env.local").read_bytes()


def test_copy_directory_fills_the_existing_directory(layout, capsys):
    uploads = add_storage(layout)
    add_notes(layout)
    code, out, runner = run_create(layout, capsys, copies=["storage/app", "notes"])
    assert code == 0, out
    _assert_copied_by(runner.calls, layout, "storage/app", cp_c_calls_for)
    _assert_copied_by(runner.calls, layout, "notes", cp_c_calls_for)
    for rel in uploads + ["notes/todo.md", "notes/deep/idea.md"]:
        copied = layout.copy / rel
        assert copied.is_file(), f"{rel} is not in the copy"
        assert copied.read_bytes() == (layout.src / rel).read_bytes()
        assert int(copied.stat().st_mtime) == int((layout.src / rel).stat().st_mtime), f"{rel} lost its mtime"
    for rel in ("storage/app/.gitignore", "storage/app/private/.gitignore", "storage/app/public/.gitignore"):
        assert (layout.copy / rel).read_bytes() == (layout.src / rel).read_bytes()
    assert not os.path.lexists(str(layout.copy / "storage" / "app" / "app")), "storage/app/app was created"
    assert not os.path.lexists(str(layout.copy / "notes" / "notes")), "notes/notes was created"


def test_cp_c_failure_retries_with_cp_r_p(layout, capsys):
    uploads = add_storage(layout)
    runner = CreateServer(layout)
    runner.script(["cp", "-c"], Result(1, "", "cp: clonefile failed: Operation not supported\n"))
    code, out, runner = run_create(layout, capsys, runner=runner, copies=["storage/app", ".env.local"])
    assert code == 0, out
    for rel in (".env", "storage/app", ".env.local"):
        tried = _assert_copied_by(runner.calls, layout, rel, cp_c_calls_for)
        retried = _assert_copied_by(runner.calls, layout, rel, cp_fallback_calls_for)
        first_try = runner.calls.index(tried[0])
        assert any(runner.calls.index(c) > first_try for c in retried), f"{rel}: no retry after cp -c failed"
    for rel in uploads + [".env.local"]:
        assert (layout.copy / rel).read_bytes() == (layout.src / rel).read_bytes(), f"{rel} not copied"
    assert (layout.copy / ".env").is_file()
    assert not os.path.lexists(str(layout.copy / "storage" / "app" / "app")), "storage/app/app was created"


@pytest.mark.parametrize(
    "case",
    ["absolute_inside_source", "absolute_elsewhere", "parent_dir", "dotdot_inside_path", "tracked_file"],
)
def test_bad_copy_path_is_refused_before_any_step(layout, capsys, case):
    """Control: test_copy_file_path_is_copied_unrewritten names `.env.local`
    relatively in the same fixture and is copied."""
    path = {
        "absolute_inside_source": str(layout.src / ".env.local"),
        "absolute_elsewhere": str(layout.elsewhere),
        "parent_dir": "../elsewhere",
        "dotdot_inside_path": "config/../../elsewhere",
        "tracked_file": "config/app.php",
    }[case]
    before_parent = entries(layout.work)
    before_files = snapshot(layout.src, layout.herd, layout.elsewhere)
    code, out, runner = run_create(layout, capsys, copies=[path])
    assert code != 0, out
    assert git_calls(runner.calls, "clone") == [], "a step ran: git clone"
    assert write_calls(runner.calls) == []
    assert not layout.copy.exists()
    assert entries(layout.work) == before_parent
    assert snapshot(layout.src, layout.herd, layout.elsewhere) == before_files

