"""Story 02-03 S3: deleting the copy never follows a symlink out of it (FR14).

Criterion:
- deleting the copy never follows a symlink out of it: a copy holding a
  symlink to a directory outside it (as a Composer path repository in
  `vendor/` makes) is deleted and the link's target and its files survive
  `[integration]`

The copy's ignored `vendor/` holds a link to a package directory outside the
copy, a link to a file outside it, and a link to the source's `config/`.
After `destroy --confirm` the copy is gone and every target, and every file
under it, is present with its bytes. The NFR4 check covers the same targets
(they lie under the fixture's root, outside the copy). Control: the same
check reports a target file deleted through the link.

Interfaces: see removal_fixture_02_03_3 and destroy_fixture_02_03_2.
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from removal_fixture_02_03_3 import (  # noqa: E402
    SLUG,
    RemovalServer,
    add_outside_links,
    assert_nfr4,
    base_copy,
    guard_layout,
    lost_or_changed,
    run_destroy,
    take_snapshot,
    tree_state,
)


def test_symlinked_targets_outside_the_copy_survive_its_deletion(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    targets = add_outside_links(layout, copy)
    kept = tree_state(targets)
    assert len([p for p, v in kept.items() if v != "dir"]) >= 5, "fixture: the targets hold files"
    server = RemovalServer(layout)
    before = take_snapshot(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert code == 0, f"destroy failed (exit {code})\n{out}"
    assert not os.path.lexists(str(copy)), f"destroy left the copy's directory\n{out}"
    lost = lost_or_changed(kept, tree_state(targets))
    assert lost == [], f"deleting the copy reached outside it: {lost!r}\n{out}"
    assert_nfr4(layout, before, server.calls, layout.derived)


def test_control_a_target_file_deleted_through_the_link_is_reported(tmp_path, monkeypatch):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    targets = add_outside_links(layout, copy)
    kept = tree_state(targets)

    os.remove(str(copy / "vendor" / "acme" / "pkg" / "src" / "Thing.php"))

    lost = lost_or_changed(kept, tree_state(targets))
    assert str(targets[0] / "src" / "Thing.php") in lost, lost
