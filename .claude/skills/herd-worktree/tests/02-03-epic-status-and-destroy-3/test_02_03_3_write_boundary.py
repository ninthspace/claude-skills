"""Story 02-03 S3: the NFR4 write check over `destroy`.

Criterion:
- the NFR4 write check (02-02 S5) applied to every `destroy` test passes:
  nothing outside the copy's directory is deleted or changed, with control:
  a `destroy` that deletes a file in the source fails it `[integration]`

Every `destroy` run in this story's tests is checked with
removal_fixture_02_03_3.assert_nfr4 (boundary_02_02_5's check; `pgrep`
left out of the log as the fixture states). Here: a full removal passes it,
and the control runs the same fixture with RemovalServer's `side_effect`
deleting the source's `artisan` during the run (after the first `herd`
call), which the check must report.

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
    base_copy,
    guard_layout,
    nfr4_violations,
    run_destroy,
    take_snapshot,
)


def _fixture(tmp_path, monkeypatch):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    return layout, copy


def test_destroy_changes_nothing_outside_the_copy(tmp_path, monkeypatch, capsys):
    layout, copy = _fixture(tmp_path, monkeypatch)
    server = RemovalServer(layout)
    before = take_snapshot(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert code == 0, f"destroy failed (exit {code})\n{out}"
    assert not os.path.lexists(str(copy)), out
    found = nfr4_violations(layout, before, server.calls, layout.derived)
    assert found == [], "writes outside the copy (NFR4):\n" + "\n".join(found)


def test_control_destroy_that_deletes_a_source_file_fails_the_check(tmp_path, monkeypatch, capsys):
    layout, copy = _fixture(tmp_path, monkeypatch)
    victim = layout.src / "artisan"
    assert victim.is_file()
    server = RemovalServer(layout, side_effect=lambda: os.remove(str(victim)))
    before = take_snapshot(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert not victim.exists(), f"fixture: the control's deletion did not run\n{out}"
    found = nfr4_violations(layout, before, server.calls, layout.derived)
    assert any(str(victim) in v and "removed" in v for v in found), found
