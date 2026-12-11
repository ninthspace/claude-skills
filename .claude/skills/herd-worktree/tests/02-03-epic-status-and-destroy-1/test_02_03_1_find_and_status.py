"""Story 02-03 S1: `copies.find` and the fields `status` shows for each copy.

Criteria:
- `copies.find(source_dir, runner)` returns every sibling `{source dir}-*`
  directory that is a git clone whose `origin`, after `os.path.realpath`, is
  the source; in a real temporary source with two copies made by `create` and
  one sibling `{source dir}-other` cloned from a different repository, it
  returns exactly the two, with control: a copy whose `origin` was given
  through a symlinked path is still returned `[integration]`
- `main(["status"])` shows for each copy the slug, path, the `APP_URL` from
  the copy's own `.env`, branch, the cloned branch (`{slug}@{upstream}`), the
  unmerged-commit count from `git fetch origin` then `git rev-list --count
  {slug}@{upstream}..{slug}` in the copy, and the dirty flag; a fresh copy
  shows `0` and clean, and a copy with two new commits and an untracked file
  shows `2` and dirty `[integration]`

One layout serves the first two tests (two real `create` runs): copy
`invoice-export` made while the source is on `main`, its `.env` APP_URL then
changed by hand (so a URL derived from the slug instead of read from the
copy's `.env` fails); the source then moved to a new branch `develop` and
copy `tax-report` made from it, given two commits and an untracked file.
Beside them: `ankor-other` (a clone of another repository) and `ankor-notes`
(a plain directory). `status` runs while the source is on `develop`, so a
cloned branch taken from the source's current branch fails for
`invoice-export`.

Interfaces: see status_fixture_02_03_1.
"""

import importlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from status_fixture_02_03_1 import (  # noqa: E402
    SLUG,
    TAX_DESCRIPTION,
    TAX_SLUG,
    TAX_URL,
    StatusServer,
    add_plain_sibling,
    add_symlinked_clone,
    add_unrelated_clone,
    blocks_by_slug,
    found_pairs,
    git,
    make_copy,
    make_layout,
    real,
    run_status,
    set_copy_app_url,
    two_new_commits,
    write,
)

EDITED_URL = "https://invoice-preview.example.test"


@pytest.fixture(scope="module")
def two_copies(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    try:
        layout = make_layout(tmp_path_factory.mktemp("two-copies"), mp)
        runner = StatusServer(layout)

        layout.fresh = make_copy(layout, runner)
        set_copy_app_url(layout.fresh, EDITED_URL)

        git(layout.src, "checkout", "-q", "-b", "develop")
        layout.worked = make_copy(layout, runner, TAX_DESCRIPTION)
        two_new_commits(layout.worked)
        write(layout.worked / "scratch.txt", "not added\n")

        layout.other = add_unrelated_clone(layout)
        layout.notes = add_plain_sibling(layout)
        layout.runner = runner
        yield layout
    finally:
        mp.undo()


def test_find_returns_exactly_the_two_copies(two_copies):
    copies = importlib.import_module("copies")
    layout = two_copies

    found = found_pairs(copies.find(str(layout.src), layout.runner))

    assert found == sorted([(real(layout.fresh), SLUG), (real(layout.worked), TAX_SLUG)])
    paths = [path for path, _ in found]
    assert real(layout.other) not in paths, "a clone of another repository was returned"
    assert real(layout.notes) not in paths, "a directory that is not a git clone was returned"


def test_find_returns_a_copy_whose_origin_is_a_symlink_to_the_source(tmp_path, monkeypatch):
    # Control: the same sibling rules, with the copy's origin given through a
    # symlinked path; compared after realpath, it is still the source.
    copies = importlib.import_module("copies")
    layout = make_layout(tmp_path, monkeypatch)
    linked = add_symlinked_clone(layout)
    other = add_unrelated_clone(layout)

    found = found_pairs(copies.find(str(layout.src), StatusServer(layout)))

    assert found == [(real(linked), "linked")]
    assert real(other) not in [path for path, _ in found]


def test_status_shows_each_copys_fields(two_copies, capsys):
    layout = two_copies

    _, out, err = run_status(layout, capsys, layout.runner)
    blocks = blocks_by_slug(out)

    assert sorted(blocks) == sorted([SLUG, TAX_SLUG]), f"status listed {sorted(blocks)!r}\n{out}{err}"

    fresh = blocks[SLUG]
    assert real(fresh.get("path", "")) == real(layout.fresh), out
    assert fresh.get("url") == EDITED_URL, "the URL is not the APP_URL in the copy's own .env"
    assert fresh.get("branch") == SLUG
    assert fresh.get("cloned from") == "origin/main"
    assert fresh.get("unmerged") == "0"
    assert fresh.get("tree") == "clean"

    worked = blocks[TAX_SLUG]
    assert real(worked.get("path", "")) == real(layout.worked), out
    assert worked.get("url") == TAX_URL
    assert worked.get("branch") == TAX_SLUG
    assert worked.get("cloned from") == "origin/develop"
    assert worked.get("unmerged") == "2"
    assert worked.get("tree") == "dirty"
