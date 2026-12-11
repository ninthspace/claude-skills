"""Story 02-03 S1: the unmerged count is taken after `git fetch origin`.

Criterion:
- `main(["status"])` shows for each copy ... the unmerged-commit count from
  `git fetch origin` then `git rev-list --count {slug}@{upstream}..{slug}` in
  the copy, and the dirty flag; ... a copy with two new commits ... shows `2`
  `[integration]`

One copy made by the real `create`, given two commits (its tree stays
clean). The source then gains a commit of its own on `main`, which the count
must not include (it counts commits on `{slug}` not in the upstream, not the
reverse), so `status` shows `2`. The source then merges the copy's branch, as
merge-back does; the copy's `origin/main` is now stale until fetched, so a
count taken without `git fetch origin` stays `2`, and the criterion's count
is `0`.

Interfaces: see status_fixture_02_03_1.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from status_fixture_02_03_1 import (  # noqa: E402
    SLUG,
    StatusServer,
    blocks_by_slug,
    commit,
    git,
    make_copy,
    make_layout,
    run_status,
    two_new_commits,
    write,
)


def test_unmerged_count_follows_the_source_after_fetch(tmp_path, monkeypatch, capsys):
    layout = make_layout(tmp_path, monkeypatch)
    runner = StatusServer(layout)
    copy = make_copy(layout, runner)
    two_new_commits(copy)

    write(layout.src / "CHANGELOG.md", "source-only change\n")
    commit(layout.src, "source change", "CHANGELOG.md")

    _, out, _ = run_status(layout, capsys, runner)
    block = blocks_by_slug(out).get(SLUG, {})
    assert block.get("unmerged") == "2", out
    assert block.get("tree") == "clean", out

    git(layout.src, "fetch", "-q", str(copy), SLUG)
    git(layout.src, "merge", "-q", "--no-ff", "--no-edit", "-m", "merge back", "FETCH_HEAD")

    _, out, _ = run_status(layout, capsys, runner)
    block = blocks_by_slug(out).get(SLUG, {})
    assert block.get("unmerged") == "0", "the count was not taken after git fetch origin\n" + out
