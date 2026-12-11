"""Story 02-03 S2: `--discard` lets `destroy` remove a copy with unmerged commits.

Criterion:
- with unmerged commits, `destroy {slug} --confirm` refuses and
  `destroy {slug} --discard --confirm` proceeds `[integration]`

One hand-built copy for `invoice-export` with two commits on its branch that
are not in `invoice-export@{upstream}`, on `guard_layout` (both derived
databases on the server, the copy's Herd parts present). The refusal runs
first and must remove nothing; the same copy is then destroyed with
`--discard --confirm`.

Interfaces: see destroy_fixture_02_03_2.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from destroy_fixture_02_03_2 import (  # noqa: E402
    SLUG,
    DestroyServer,
    assert_proceeded,
    assert_removed_nothing,
    base_copy,
    git,
    guard_layout,
    paths,
    run_destroy,
    two_new_commits,
)


def test_unmerged_copy_refuses_without_discard_and_goes_with_it(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    two_new_commits(copy)
    git(copy, "fetch", "-q", "origin")
    count = git(copy, "rev-list", "--count", f"{SLUG}@{{upstream}}..{SLUG}").strip()
    assert count == "2", "fixture: the copy must hold two unmerged commits"

    refused = DestroyServer(layout)
    before = paths(layout.root)
    code, out = run_destroy(layout, capsys, refused, SLUG, "--confirm")
    assert code != 0, f"destroy --confirm removed a copy with unmerged commits\n{out}"
    assert_removed_nothing(before, layout, refused, out)

    discarded = DestroyServer(layout)
    code, out = run_destroy(layout, capsys, discarded, SLUG, "--discard", "--confirm")
    assert_proceeded(code, out, discarded, copy, layout.derived)
