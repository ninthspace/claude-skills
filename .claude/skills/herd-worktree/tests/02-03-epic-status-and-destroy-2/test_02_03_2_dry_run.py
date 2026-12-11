"""Story 02-03 S2: the dry run, and `destroy` on a copy `create` made.

Criteria:
- without `--confirm`, `destroy` applies every guard above and prints the
  directory, every database (including parallel-test databases from
  `SHOW DATABASES`) and each Herd part it would remove; the log holds no
  `DROP`, `herd` or delete `[integration]` (the guards' dry-run refusals are
  in test_02_03_2_guards)
- the control of the guards criterion on a real copy: a fresh copy made by
  `create`, every guard condition absent, proceeds with `--confirm`
  `[integration]`

Two copies are made by the real `create` (git and cp real; MySQL, Herd and
npm faked). After `create`, the server is given both derived databases,
parallel-test databases for each, and two near misses FR14 does not drop
(`{derived}_backup`, `{derived}_test_x`); the Herd fixture is given the
copy's link, certificate and isolation. A hand-built copy with only a
certificate checks that a Herd part the copy lacks is not listed.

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
    add_herd_parts,
    assert_proceeded,
    assert_removed_nothing,
    base_copy,
    guard_layout,
    make_copy,
    paths,
    run_destroy,
    shows_name,
    shows_path,
)

UNISOLATE = "herd unisolate"
UNSECURE = f"herd unsecure {COPY_NAME}"
UNLINK = f"herd unlink {COPY_NAME}"


def created_copy(tmp_path, monkeypatch):
    """A copy made by `create`, then its databases and Herd parts put in place."""
    layout = guard_layout(tmp_path, monkeypatch, herd_parts=False)
    layout.databases = [db for db in layout.databases if db not in layout.derived]
    copy = make_copy(layout, DestroyServer(layout))
    layout.databases += list(layout.derived)
    add_herd_parts(layout, COPY_NAME, copy)
    return layout, copy


def test_dry_run_lists_directory_databases_and_herd_parts(tmp_path, monkeypatch, capsys):
    layout, copy = created_copy(tmp_path, monkeypatch)
    d1, d2 = layout.derived
    parallel = [f"{d1}_test_1", f"{d1}_test_12", f"{d2}_test_3"]
    near_misses = [f"{d1}_backup", f"{d1}_test_x"]
    layout.databases += parallel + near_misses
    server = DestroyServer(layout)
    before = paths(layout.root)

    code, out = run_destroy(layout, capsys, server, SLUG)

    assert code == 0, f"the dry run refused a copy every guard passes\n{out}"
    assert shows_path(copy, out), f"the dry run does not show the directory {copy}\n{out}"
    for name in [d1, d2] + parallel:
        assert shows_name(name, out), f"the dry run does not list {name}\n{out}"
    for name in near_misses:
        assert not shows_name(name, out), f"the dry run lists {name}, which destroy does not drop\n{out}"
    for command in (UNISOLATE, UNSECURE, UNLINK):
        assert command in out, f"the dry run does not show `{command}`\n{out}"
    assert_removed_nothing(before, layout, server, out)
    assert copy.is_dir()


def test_dry_run_lists_only_the_herd_parts_the_copy_has(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch, herd_parts=False)
    add_herd_parts(layout, COPY_NAME, layout.copy, link=False, secure=True, isolate=False)
    copy = base_copy(layout)
    server = DestroyServer(layout)
    before = paths(layout.root)

    code, out = run_destroy(layout, capsys, server, SLUG)

    assert code == 0, out
    assert UNSECURE in out, f"the dry run does not show `{UNSECURE}`\n{out}"
    assert UNISOLATE not in out, f"the dry run shows `{UNISOLATE}` for a copy that is not isolated\n{out}"
    assert UNLINK not in out, f"the dry run shows `{UNLINK}` for a copy with no Sites link\n{out}"
    assert_removed_nothing(before, layout, server, out)
    assert copy.is_dir()


def test_created_copy_proceeds_with_confirm(tmp_path, monkeypatch, capsys):
    layout, copy = created_copy(tmp_path, monkeypatch)
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, layout.derived)
