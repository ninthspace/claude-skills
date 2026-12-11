"""Story 02-02 S2: `clone` and `branch`, and a failed clone.

Criteria:
- `clone` runs `git clone {source} {copy}` from the copy's parent; `branch`
  runs `git checkout -b {slug} --track origin/{source branch}` in the copy, so
  the cloned branch is `{slug}`'s upstream; after both, the copy holds the
  source's tracked files at the source's HEAD and
  `git rev-parse --abbrev-ref {slug}@{upstream}` in the copy prints
  `origin/{source branch}` `[integration]`
- when `git clone` fails on a directory that did not exist before the run,
  `create` removes what the clone left and returns non-zero (failure injected
  by scripting `git clone` in `FakeRunner`) `[integration]`

The source branch is `main` and, in a second case, `release-2`, so a branch
name fixed in the code fails. `git clone` may carry options (`-q`); its two
paths may be absolute or relative to the call's cwd. `git checkout` may carry
`-q`; its other arguments are exactly those stated.

Interfaces: see create_fixture_02_02_2.
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import (  # noqa: E402
    SLUG,
    CreateServer,
    LeavesPartialClone,
    checkout_branch,
    entries,
    gather,
    git,
    git_calls,
    make_layout,
    real,
    resolve_arg,
    run_create,
    tracked_files,
)
from runner import Result  # noqa: E402


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


@pytest.mark.parametrize("source_branch", ["main", "release-2"])
def test_clone_and_branch_track_the_source_branch(layout, capsys, source_branch):
    if source_branch != "main":
        checkout_branch(layout, source_branch)
    source_head = git(layout.src, "rev-parse", "HEAD").strip()
    changes = gather(layout).changes

    code, out, runner = run_create(layout, capsys)
    assert code == 0, out

    clones = git_calls(runner.calls, "clone")
    assert len(clones) == 1, [c.argv for c in clones]
    clone = clones[0]
    assert real(clone.cwd) == real(layout.work), "git clone did not run from the copy's parent"
    operands = [a for a in clone.argv[2:] if not a.startswith("-")]
    assert [resolve_arg(clone, a) for a in operands] == [real(layout.src), real(layout.copy)]

    expected = ["git", "checkout", "-b", SLUG, "--track", f"origin/{source_branch}"]
    checkouts = [
        c
        for c in git_calls(runner.calls, "checkout")
        if [a for a in c.argv if a not in ("-q", "--quiet")] == expected
    ]
    assert checkouts, f"no {' '.join(expected)} call"
    assert all(real(c.cwd) == real(layout.copy) for c in checkouts)

    copy = layout.copy
    assert git(copy, "rev-parse", "HEAD").strip() == source_head
    assert git(copy, "symbolic-ref", "--short", "HEAD").strip() == SLUG
    assert git(copy, "rev-parse", "--abbrev-ref", f"{SLUG}@{{upstream}}").strip() == f"origin/{source_branch}"
    assert tracked_files(copy) == tracked_files(layout.src)
    rewritten = {name for name, keys in changes.items() if keys}
    for rel in tracked_files(layout.src):
        if rel in rewritten:
            continue
        assert (copy / rel).read_bytes() == (layout.src / rel).read_bytes(), f"{rel} differs from the source"


def test_failed_clone_leaving_a_partial_directory_is_removed(layout, capsys):
    before = entries(layout.work)
    assert not layout.copy.exists()
    code, out, runner = run_create(layout, capsys, runner=LeavesPartialClone(layout))
    assert git_calls(runner.calls, "clone"), "git clone was not run"
    assert code != 0, out
    assert not os.path.lexists(str(layout.copy)), "what the failed clone left was not removed"
    assert entries(layout.work) == before


def test_failed_clone_scripted_in_fakerunner_returns_non_zero(layout, capsys):
    runner = CreateServer(layout)
    runner.script(["git", "clone"], Result(128, "", "fatal: could not read from remote repository\n"))
    before = entries(layout.work)
    code, out, runner = run_create(layout, capsys, runner=runner)
    assert git_calls(runner.calls, "clone"), "git clone was not run"
    assert code != 0, out
    assert not os.path.lexists(str(layout.copy))
    assert entries(layout.work) == before
