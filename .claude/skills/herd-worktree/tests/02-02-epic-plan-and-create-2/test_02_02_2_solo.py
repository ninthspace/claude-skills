"""Story 02-02 S2: the `solo` step.

Criterion:
- `solo` rewrites the top-level `name:` of a tracked or untracked `solo.yml`
  to the copy's directory name, the file otherwise byte-identical and
  `git status --porcelain` still empty; a `solo.yml` with no top-level
  `name:` is left unchanged and reported; with control: a nested `name:` under
  a process is unchanged `[integration]`

ankor has no `solo.yml`, so the fixtures (fixtures/02_02_2_solo.yml and
02_02_2_solo_no_name.yml) are written from FR22's description: a top-level
`name: ankor` and `processes`, some of whose entries carry their own indented
`name:` lines, one of them also `ankor`. The expected copy is the source's
bytes with only the unindented `name:` line replaced by
`name: {copy dir name}`. An untracked `solo.yml` is ignored in the source only
by the source's own `.git/info/exclude`, so the source passes its checks and
the copy's status shows it unless `create` excludes it. "Reported" is read
as `solo.yml` named in `create`'s output.

Interfaces: see create_fixture_02_02_2.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import (  # noqa: E402
    COPY_NAME,
    add_solo,
    make_layout,
    porcelain,
    run_create,
)


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


def _top_level_renamed(data, new_name):
    lines = data.decode("utf-8").splitlines(keepends=True)
    top = [i for i, line in enumerate(lines) if line.startswith("name:")]
    assert len(top) == 1, "the fixture must have one top-level name: line"
    lines[top[0]] = f"name: {new_name}\n"
    return "".join(lines).encode("utf-8")


def test_fixture_has_nested_names_equal_to_the_top_level_one():
    """Floor for the control: a nested `name: ankor` sits under a process."""
    data = (HERE / "fixtures" / "02_02_2_solo.yml").read_text(encoding="utf-8")
    assert "\nname: ankor\n" in data
    assert "    name: ankor\n" in data


@pytest.mark.parametrize("tracked", [True, False], ids=["tracked", "untracked"])
def test_top_level_name_becomes_the_copy_directory(layout, capsys, tracked):
    source = add_solo(layout, "02_02_2_solo.yml", tracked)
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out
    copied = (layout.copy / "solo.yml").read_bytes()
    assert copied == _top_level_renamed(source, COPY_NAME)
    assert b"    name: ankor\n" in copied, "a nested name: under a process changed"
    assert porcelain(layout.copy) == []


def test_solo_without_top_level_name_is_unchanged_and_reported(layout, capsys):
    source = add_solo(layout, "02_02_2_solo_no_name.yml", tracked=True)
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out
    assert (layout.copy / "solo.yml").read_bytes() == source
    assert "solo.yml" in out, "the solo.yml with no top-level name: was not reported"
    assert porcelain(layout.copy) == []

