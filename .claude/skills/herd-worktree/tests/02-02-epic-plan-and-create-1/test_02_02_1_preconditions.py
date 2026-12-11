"""Story 02-02 S1: `preconditions.check` refuses a source that cannot be copied.

Criterion: `preconditions.check(source_dir, runner)` refuses with a reason
when the source has no `artisan`, no `.env`, no `.git`, a detached HEAD, or a
non-empty `git --no-optional-locks status --porcelain` other than untracked
root-level `.env*` files, each case in a real temporary git repository,
including a modified tracked `.env.example` and an untracked `config/.env.x`
(both refuse); with control: the same repository with the condition removed
passes `[integration]`.

Interface these tests fix (the story leaves it open):
- `scripts/preconditions.py` defines `check(source_dir, runner)`, with
  `source_dir` a `str` path and `runner` a Runner (here FakeRunner, which
  passes git through to the real binary).
- It returns a list of reasons (`str`), empty when the source passes.

Each case first checks the clean repository passes (the control), then makes
one change and checks it refuses; where the change can be undone, it is, and
the repository passes again. Git runs with the user's own config shut out
(plan_fixture_02_02_1.isolate_git).
"""

import importlib
import os
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from plan_fixture_02_02_1 import (  # noqa: E402
    TRACKED,
    build_layout,
    commit,
    env_text,
    git,
    isolate_git,
    remove,
    write,
)
from fakes import FakeRunner  # noqa: E402


@pytest.fixture
def layout(tmp_path, monkeypatch):
    isolate_git(monkeypatch, tmp_path)
    return build_layout(tmp_path)


def check(src, runner=None):
    preconditions = importlib.import_module("preconditions")
    runner = runner if runner is not None else FakeRunner()
    reasons = preconditions.check(str(src), runner)
    reasons = list(reasons or [])
    assert all(isinstance(r, str) and r.strip() for r in reasons), reasons
    return reasons


# --- cases: (apply, undo or None, words a reason must contain, any of) -------


def _no_artisan(lay):
    git(lay.src, "rm", "-q", "artisan")
    commit(lay.src, "remove artisan")


def _undo_no_artisan(lay):
    write(lay.src / "artisan", TRACKED["artisan"])
    commit(lay.src, "restore artisan", "artisan")


def _no_env(lay):
    (lay.src / ".env").unlink()


def _undo_no_env(lay):
    write(lay.src / ".env", env_text())


def _no_git(lay):
    shutil.rmtree(lay.src / ".git")


def _no_git_inside_outer_repo(lay):
    # The source has no .git of its own, but sits inside another repository,
    # so git commands run in it still succeed.
    shutil.rmtree(lay.src / ".git")
    git(lay.work, "init", "-q", "-b", "main")


def _detached(lay):
    git(lay.src, "checkout", "-q", "--detach")


def _undo_detached(lay):
    git(lay.src, "checkout", "-q", "main")


def _modified_env_example(lay):
    with open(lay.src / ".env.example", "a", encoding="utf-8") as fh:
        fh.write("NEW_KEY=1\n")


def _undo_checkout(path):
    def undo(lay):
        git(lay.src, "checkout", "-q", "--", path)

    return undo


def _untracked(path, text="x\n"):
    def apply(lay):
        write(lay.src / path, text)

    return apply


def _undo_remove(path):
    def undo(lay):
        remove(lay.src / path)

    return undo


def _untracked_dir(lay):
    write(lay.src / "newdir" / "file.txt", "x\n")


def _modified_subdir(lay):
    with open(lay.src / "config" / "app.php", "a", encoding="utf-8") as fh:
        fh.write("// changed\n")


def _staged(lay):
    write(lay.src / "staged.txt", "x\n")
    git(lay.src, "add", "--", "staged.txt")


def _undo_staged(lay):
    git(lay.src, "rm", "-q", "--cached", "--", "staged.txt")
    (lay.src / "staged.txt").unlink()


def _deleted_tracked(lay):
    (lay.src / "config" / "app.php").unlink()


REFUSALS = {
    "no_artisan": (_no_artisan, _undo_no_artisan, ("artisan",)),
    "no_env": (_no_env, _undo_no_env, (".env",)),
    "no_git": (_no_git, None, ("git",)),
    "no_git_inside_outer_repo": (_no_git_inside_outer_repo, None, ("git",)),
    "detached_head": (_detached, _undo_detached, ("detached", "HEAD", "branch")),
    "modified_tracked_env_example": (_modified_env_example, _undo_checkout(".env.example"), ()),
    "untracked_config_env_x": (_untracked("config/.env.x"), _undo_remove("config/.env.x"), ()),
    "untracked_directory": (_untracked_dir, _undo_remove("newdir"), ()),
    "untracked_root_file": (_untracked("notes.txt"), _undo_remove("notes.txt"), ()),
    "modified_tracked_in_subdir": (_modified_subdir, _undo_checkout("config/app.php"), ()),
    "staged_new_file": (_staged, _undo_staged, ()),
    "deleted_tracked_file": (_deleted_tracked, _undo_checkout("config/app.php"), ()),
}


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_refuses_with_a_reason(layout, case):
    apply, undo, words = REFUSALS[case]
    assert check(layout.src) == [], "control: the clean repository must pass"

    apply(layout)
    reasons = check(layout.src)
    assert reasons, f"{case}: the source was not refused"
    if words:
        text = " ".join(reasons).lower()
        assert any(w.lower() in text for w in words), reasons

    if undo is not None:
        undo(layout)
        assert check(layout.src) == [], f"{case}: the repository with the condition removed must pass"


def test_clean_fixture_holds_untracked_root_env_files(layout):
    # Floor for the control: the clean repository passes with untracked root
    # `.env*` files showing in `git status --porcelain`.
    porcelain = git(layout.src, "--no-optional-locks", "status", "--porcelain").splitlines()
    assert "?? .env" in porcelain
    assert "?? .env.local" in porcelain
    assert check(layout.src) == []


def test_more_untracked_root_env_files_pass(layout):
    write(layout.src / ".env.testing.local", "APP_ENV=testing\n")
    write(layout.src / ".env.backup", "APP_ENV=local\n")
    assert check(layout.src) == []


def test_status_runs_without_optional_locks_in_the_source(layout):
    runner = FakeRunner()
    assert check(layout.src, runner) == []
    git_calls = [c for c in runner.calls if c.argv and c.argv[0] == "git"]
    status = [c for c in git_calls if "status" in c.argv]
    assert status, "no git status was run"
    for call in status:
        assert call.argv[:3] == ["git", "--no-optional-locks", "status"], call.argv
        assert any(a.startswith("--porcelain") for a in call.argv), call.argv
    for call in git_calls:
        assert os.path.realpath(call.cwd) == os.path.realpath(str(layout.src)), call
