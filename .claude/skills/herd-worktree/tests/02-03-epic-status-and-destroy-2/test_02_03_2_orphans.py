"""Story 02-03 S2: `destroy` when the copy's directory is gone.

Criterion:
- when the copy's directory is missing and derived databases exist,
  `destroy` reports those databases as orphaned and drops none (rule 2 cannot
  be checked), and removes any remaining Herd parts `[integration]`

`guard_layout` with no work/ankor-invoice-export directory: both derived
databases on the server, and the site's Herd link (now dangling),
certificate and isolation still in the Herd fixture. Control for "drops
none": the same fixture with the copy's directory present drops them.

Interfaces: see destroy_fixture_02_03_2.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from destroy_fixture_02_03_2 import (  # noqa: E402
    COPY_NAME,
    SLUG,
    DestroyServer,
    any_drop,
    assert_proceeded,
    base_copy,
    guard_layout,
    herd_calls,
    run_destroy,
    shows_name,
)


def test_missing_directory_reports_orphans_drops_none_and_removes_herd_parts(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    assert not layout.copy.exists()
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert any_drop(server.calls) == [], f"destroy dropped a database of a missing copy\n{out}"
    orphan_lines = [line for line in out.splitlines() if "orphan" in line.lower()]
    for name in layout.derived:
        assert any(shows_name(name, line) for line in orphan_lines), (
            f"{name} is not reported as orphaned\n{out}"
        )
    issued = herd_calls(server.calls)
    assert any(len(argv) > 1 and argv[1] == "unisolate" for argv in issued), f"no herd unisolate: {issued!r}\n{out}"
    assert any(len(argv) > 2 and argv[1] == "unsecure" and COPY_NAME in argv[2:] for argv in issued), (
        f"no herd unsecure {COPY_NAME}: {issued!r}\n{out}"
    )
    assert any(len(argv) > 2 and argv[1] == "unlink" and COPY_NAME in argv[2:] for argv in issued), (
        f"no herd unlink {COPY_NAME}: {issued!r}\n{out}"
    )


def test_control_directory_present_drops_the_databases(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, layout.derived)
