"""Story 02-03 S2: the guards that make `destroy` refuse and remove nothing.

Criteria:
- `main(["destroy", slug, "--confirm"])` returns non-zero and removes nothing
  (no file deleted; no `DROP` or `herd` call in `FakeRunner`'s log) for each
  guard: invalid slug (including `../x` and an empty string); the copy
  directory exists but is not a git repository; its `origin` after
  `realpath` is not the source; the copy path is a symlink or resolves to the
  source; its tree is dirty; it has commits not in `{slug}@{upstream}`;
  `pgrep -f` with the escaped copy path anchored by `(/|\\s|$)` exits 0 (a
  process found; exit 1 means none, other exits refuse); MySQL cannot be
  reached; each case with control: the same fixture with the guard condition
  removed proceeds `[integration]`
- without `--confirm`, `destroy` applies every guard above (the refusal half
  here; the listing in test_02_03_2_dry_run) `[integration]`

Each guard runs on `guard_layout` (both derived databases on the server, the
copy's Herd link, certificate and isolation present), so a destroy that
skipped the guard would drop, call `herd` and delete. Each refusal runs with
`--confirm` and as a dry run. Each control is the same fixture with the
condition removed, where one exists as a near miss: an origin given through a
symlinked path to the source; an ignored file in the copy; the unmerged
commits merged into the source and fetched; `pgrep` exit 1.

Interfaces: see destroy_fixture_02_03_2.
"""

import os
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from destroy_fixture_02_03_2 import (  # noqa: E402
    PGREP_ERROR,
    PGREP_FOUND,
    PGREP_NONE,
    SLUG,
    DestroyServer,
    assert_proceeded,
    assert_removed_nothing,
    base_copy,
    env_text,
    guard_layout,
    hand_copy,
    merge_into_source,
    other_repository,
    paths,
    pgrep_calls,
    phpunit_text,
    run_destroy,
    symlink_to_source,
    two_new_commits,
    write,
)

MODES = {"confirm": ("--confirm",), "dry-run": ()}


# --- one builder per guard: (layout, server, guarded) -> the copy path --------------


def _not_git(layout, server, guarded):
    if not guarded:
        return base_copy(layout)
    d1, d2 = layout.derived
    copy = layout.copy
    write(copy / "artisan", "#!/usr/bin/env php\n<?php\n// not a clone\n")
    write(copy / ".env", env_text("Plain", "http://ankor-invoice-export.test", d1))
    write(copy / "phpunit.xml", phpunit_text(database=d2))
    return copy


def _foreign_origin(layout, server, guarded):
    d1, d2 = layout.derived
    origin = other_repository(layout) if guarded else symlink_to_source(layout)
    return hand_copy(layout, SLUG, env_db=d1, phpunit_db=d2, origin=origin)


def _symlink_elsewhere(layout, server, guarded):
    if not guarded:
        return base_copy(layout)
    d1, d2 = layout.derived
    real = hand_copy(layout, SLUG, env_db=d1, phpunit_db=d2, at=layout.elsewhere / layout.copy.name)
    os.symlink(str(real), str(layout.copy))
    return layout.copy


def _symlink_to_source(layout, server, guarded):
    if not guarded:
        return base_copy(layout)
    os.symlink(str(layout.src), str(layout.copy))
    return layout.copy


def _dirty_untracked(layout, server, guarded):
    copy = base_copy(layout)
    if guarded:
        write(copy / "notes.txt", "an untracked note\n")
    else:
        write(copy / "vendor" / "extra.php", "<?php\n// ignored by /vendor\n")
    return copy


def _dirty_modified(layout, server, guarded):
    copy = base_copy(layout)
    if guarded:
        with open(copy / "artisan", "a", encoding="utf-8") as fh:
            fh.write("// changed in the copy\n")
    else:
        write(copy / "vendor" / "extra.php", "<?php\n// ignored by /vendor\n")
    return copy


def _unmerged(layout, server, guarded):
    copy = base_copy(layout)
    two_new_commits(copy)
    if not guarded:
        merge_into_source(layout, copy, SLUG)
    return copy


def _pgrep_error(layout, server, guarded):
    server.pgrep = PGREP_ERROR if guarded else PGREP_NONE
    return base_copy(layout)


def _mysql_down(layout, server, guarded):
    server.mysql_down = guarded
    return base_copy(layout)


GUARDS = {
    "not-a-git-repository": _not_git,
    "origin-not-the-source": _foreign_origin,
    "copy-path-is-a-symlink": _symlink_elsewhere,
    "copy-path-resolves-to-source": _symlink_to_source,
    "dirty-untracked-file": _dirty_untracked,
    "dirty-modified-file": _dirty_modified,
    "unmerged-commits": _unmerged,
    "pgrep-other-exit": _pgrep_error,
    "mysql-unreachable": _mysql_down,
}


@pytest.mark.parametrize("mode", list(MODES))
@pytest.mark.parametrize("guard", list(GUARDS))
def test_guard_refuses_and_removes_nothing(guard, mode, tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    server = DestroyServer(layout)
    copy = GUARDS[guard](layout, server, guarded=True)
    before = paths(layout.root)
    assert str(copy) in before

    code, out = run_destroy(layout, capsys, server, SLUG, *MODES[mode])

    assert code != 0, f"{guard}: destroy did not refuse\n{out}"
    assert out.strip(), f"{guard}: destroy refused without saying why"
    assert_removed_nothing(before, layout, server, out)
    assert os.path.lexists(str(copy))


@pytest.mark.parametrize("guard", list(GUARDS))
def test_guard_control_proceeds(guard, tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    server = DestroyServer(layout)
    copy = GUARDS[guard](layout, server, guarded=False)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, layout.derived)


# --- invalid slugs -----------------------------------------------------------------

INVALID_SLUGS = ["", "../x", "x/../../victim", "Invoice-Export", "invoice_export", "a--b"]


@pytest.mark.parametrize("mode", list(MODES))
@pytest.mark.parametrize("slug", INVALID_SLUGS, ids=lambda s: repr(s))
def test_invalid_slug_refuses_and_removes_nothing(slug, mode, tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    base_copy(layout)
    # `x/../../victim` names tmp_path/victim from work/ankor-; on a
    # case-insensitive disk `Invoice-Export` names the real copy.
    d1, d2 = layout.derived
    hand_copy(layout, "victim", env_db=d1, phpunit_db=d2, at=layout.root / "victim")
    server = DestroyServer(layout)
    before = paths(layout.root)

    code, out = run_destroy(layout, capsys, server, slug, *MODES[mode])

    assert code != 0, f"destroy accepted the slug {slug!r}\n{out}"
    assert_removed_nothing(before, layout, server, out)


def test_valid_slug_control_proceeds(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    d1, d2 = layout.derived
    victim = hand_copy(layout, "victim", env_db=d1, phpunit_db=d2, at=layout.root / "victim")
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, layout.derived)
    assert victim.is_dir()


# --- the process check's command -------------------------------------------------


def test_process_check_is_pgrep_f_with_the_anchored_copy_path(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    copy = base_copy(layout)
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert code == 0, out
    calls = pgrep_calls(server.calls)
    assert calls, f"destroy issued no pgrep call\n{out}"
    path = str(copy)
    for argv in calls:
        assert len(argv) == 3 and argv[1] == "-f", f"pgrep call not of the form pgrep -f PATTERN: {argv!r}"
        pattern = re.compile(argv[2])
        for line in (
            f"/usr/bin/php {path}/artisan queue:work",
            f"vim {path} -R",
            f"cd {path}",
        ):
            assert pattern.search(line), f"pattern {argv[2]!r} misses {line!r}"
        for line in (
            f"php {path}x/artisan serve",
            f"php {path}-old/artisan serve",
            f"php {path[:-1]}/artisan serve",
        ):
            assert not pattern.search(line), f"pattern {argv[2]!r} matches another path {line!r}"
