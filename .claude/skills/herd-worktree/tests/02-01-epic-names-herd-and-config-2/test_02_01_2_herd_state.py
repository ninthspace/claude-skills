"""Story 02-01 S2: Herd discovery from files (herd_state.load and HerdState).

Criteria:
- `herd_state.load(herd_config_dir)` returns a `HerdState` whose `tld` comes
  from `config.json` and whose parked paths are the `paths` entries after
  `realpath` with trailing slashes removed and duplicates dropped; the fixture
  copies the real file's shape (trailing slashes, duplicates, the `Sites`
  directory as an entry) and is built in `tmp_path` so symlinks are not
  committed.
- `HerdState.is_parked(dir)` is true exactly when `realpath(dir)`'s parent
  equals a parked path, with control: a grandchild of a parked path is not
  parked.
- `HerdState.source_site(source_dir)` returns the name of the `Sites/` symlink
  that resolves (after `realpath`) to the source directory when one exists,
  else the source directory name when the source is parked, else `None`.
- `HerdState.is_linked(site)`, `is_secured(site)` (a
  `Certificates/{site}.{tld}.crt` file exists) and `isolated_version(site)`
  (from a `# ISOLATED_PHP_VERSION=8.3` line in `Nginx/{site}.{tld}`, `None`
  when the file or line is absent) answer for any site name, each with a
  present and an absent fixture.

Interface these tests fix (the story leaves them open):
- `herd_state.load` takes the Herd config dir as a str (and as a
  `pathlib.Path`, shown once).
- `HerdState.tld` is a str attribute.
- `HerdState.parked_paths` is an iterable of the parked paths, each a str or
  `os.PathLike`, compared here as `str`; each appears once; order is not fixed.
- The queries take str paths and site names. `is_parked`, `is_linked` and
  `is_secured` return a bool; `source_site` a str or `None`;
  `isolated_version` the version as written after `=` (a str such as "8.3")
  or `None`.
"""

import json
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests", HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import herd_state  # noqa: E402
from herd_fixture_02_01_2 import build_herd_tree  # noqa: E402


@pytest.fixture
def layout(tmp_path):
    return build_herd_tree(tmp_path)


@pytest.fixture
def state(layout):
    return herd_state.load(str(layout.herd))


def parked(state):
    return sorted(str(p) for p in state.parked_paths)


# --- load: tld and parked paths -------------------------------------------


def test_fixture_copies_the_real_config_shape(layout):
    # Guards the fixture itself: trailing slashes, a duplicate and the Sites
    # directory as an entry, as recorded in the story's Probed line.
    paths = json.loads((layout.herd / "config.json").read_text())["paths"]
    assert str(layout.sites) in paths
    assert any(p.endswith("/") for p in paths)
    assert len(paths) > len(set(paths))
    assert os.path.islink(layout.sites / "coupons")


def test_tld_comes_from_config_json(state):
    assert state.tld == "test"


def test_tld_is_read_not_assumed(tmp_path):
    layout = build_herd_tree(tmp_path, tld="local")
    assert herd_state.load(str(layout.herd)).tld == "local"


def test_parked_paths_are_realpaths_without_trailing_slashes_or_duplicates(state, layout):
    # Entries: Sites, work/git/, work/git, alias/git/ (alias -> work), work/git/
    # -> two distinct parked paths after realpath.
    assert parked(state) == layout.expected_parked


def test_parked_paths_have_no_trailing_slash(state):
    for p in parked(state):
        assert not p.endswith("/"), p


def test_parked_path_through_a_symlink_is_resolved(tmp_path):
    root = tmp_path
    layout = build_herd_tree(root, paths=[str(root / "alias" / "git") + "/"])
    state = herd_state.load(str(layout.herd))
    assert parked(state) == [os.path.realpath(layout.work_git)]


def test_load_accepts_a_path_object(layout):
    state = herd_state.load(layout.herd)
    assert state.tld == "test"
    assert parked(state) == layout.expected_parked


def test_empty_paths_gives_no_parked_paths(tmp_path):
    layout = build_herd_tree(tmp_path, paths=[])
    state = herd_state.load(str(layout.herd))
    assert parked(state) == []
    assert state.is_parked(str(layout.ankor)) is False


# --- is_parked -------------------------------------------------------------


def test_child_of_a_parked_path_is_parked(state, layout):
    assert state.is_parked(str(layout.ankor)) is True


def test_child_given_with_trailing_slash_is_parked(state, layout):
    assert state.is_parked(str(layout.ankor) + "/") is True


def test_copy_directory_that_does_not_exist_yet_is_parked(state, layout):
    # FR2: whether the copy's parent is parked, asked before the copy exists.
    assert state.is_parked(str(layout.work_git / "ankor-invoice-export")) is True


def test_child_reached_through_a_symlinked_parent_is_parked(state, layout):
    assert state.is_parked(str(layout.alias / "git" / "ankor")) is True


def test_control_grandchild_of_a_parked_path_is_not_parked(state, layout):
    assert state.is_parked(str(layout.ankor / "sub")) is False


def test_parked_path_itself_is_not_parked(state, layout):
    # Its parent (work/) is not a parked path.
    assert state.is_parked(str(layout.work_git)) is False


def test_directory_outside_every_parked_path_is_not_parked(state, layout):
    assert state.is_parked(str(layout.ice)) is False
    assert state.is_parked(str(layout.plain)) is False


def test_link_in_parked_sites_dir_is_judged_by_its_target(state, layout):
    # Sites is a parked path, but realpath(Sites/coupons) is apps/ice-coupons,
    # whose parent apps/ is not parked.
    assert state.is_parked(str(layout.sites / "coupons")) is False


# --- source_site -----------------------------------------------------------


def test_linked_source_gives_the_link_name(state, layout):
    assert state.source_site(str(layout.ice)) == "coupons"


def test_link_whose_target_goes_through_a_symlink_matches_after_realpath(state, layout):
    # Sites/viaalias -> apps-alias/other-app, and apps-alias -> apps.
    assert state.source_site(str(layout.other)) == "viaalias"


def test_source_given_through_a_symlink_matches_its_link(state, layout):
    assert state.source_site(str(layout.apps_alias / "ice-coupons")) == "coupons"


def test_parked_source_without_a_link_gives_its_directory_name(state, layout):
    assert state.source_site(str(layout.ankor)) == "ankor"


def test_parked_source_given_with_trailing_slash_gives_its_directory_name(state, layout):
    assert state.source_site(str(layout.ankor) + "/") == "ankor"


def test_linked_and_parked_source_gives_the_link_name(state, layout):
    assert state.source_site(str(layout.both)) == "both-link"


def test_unlinked_unparked_source_gives_none(state, layout):
    # Sites/plain-app links to elsewhere2/plain-app, not to this directory.
    assert state.source_site(str(layout.plain)) is None


def test_link_to_another_directory_of_the_same_name_still_matches_its_own_target(state, layout):
    assert state.source_site(str(layout.plain2)) == "plain-app"


# --- is_linked, is_secured, isolated_version --------------------------------


def test_is_linked_present(state):
    assert state.is_linked("coupons") is True
    assert state.is_linked("both-link") is True


def test_is_linked_absent(state):
    # ankor is served because its parent is parked, not because it is linked.
    assert state.is_linked("ankor") is False
    assert state.is_linked("nowhere") is False


def test_is_secured_present(state):
    assert state.is_secured("ankor") is True


def test_is_secured_absent(state):
    # coupons has a .key but no .crt; nowhere has nothing.
    assert state.is_secured("coupons") is False
    assert state.is_secured("nowhere") is False


def test_is_secured_uses_the_configured_tld(tmp_path):
    layout = build_herd_tree(tmp_path, tld="local")
    (layout.certs / "coupons.test.crt").write_text("fixture\n")
    state = herd_state.load(str(layout.herd))
    assert state.is_secured("ankor") is True  # ankor.local.crt
    assert state.is_secured("coupons") is False  # only coupons.test.crt


def test_isolated_version_on_first_line(state):
    assert state.isolated_version("ankor") == "8.5"


def test_isolated_version_on_a_later_line(state):
    assert state.isolated_version("coupons") == "8.3"


def test_isolated_version_none_when_line_absent(state):
    assert state.isolated_version("both-link") is None


def test_isolated_version_none_when_file_absent(state):
    assert state.isolated_version("plain-app") is None
    assert state.isolated_version("nowhere") is None


def test_isolated_version_uses_the_configured_tld(tmp_path):
    layout = build_herd_tree(tmp_path, tld="local")
    (layout.nginx / "both-link.test").write_text("# ISOLATED_PHP_VERSION=8.2\n")
    state = herd_state.load(str(layout.herd))
    assert state.isolated_version("ankor") == "8.5"  # Nginx/ankor.local
    assert state.isolated_version("both-link") is None  # only both-link.test has the line
