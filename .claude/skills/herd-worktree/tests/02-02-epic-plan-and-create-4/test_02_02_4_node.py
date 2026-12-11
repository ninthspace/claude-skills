"""Story 02-02 S4: npm runs with the `.nvmrc` Node first on PATH (FR21).

Criterion:
- with a source `.nvmrc`, every npm call carries
  `{nvm dir}/versions/node/{version}/bin` first on `PATH` in its env,
  `{version}` being the highest installed version (compared numerically)
  matching the value after resolving aliases through `{nvm dir}/alias/{value}`
  files (up to five levels; `lts/*` reads `alias/lts/*`); over a fixture
  holding `v24.3.0` and `v24.22.2`, the values `24`, `v24.22.2` and `lts/*`
  (→ `24.22.2`) each resolve to `v24.22.2`; with no `.nvmrc` the env carries
  no `PATH` change `[integration]`

The nvm fixture holds v22.23.4, v24.3.0, v24.22.2 and v25.1.0: `v24.3.0`
sorts after `v24.22.2` as a string, so a string comparison picks the wrong
one, and v25.1.0 is higher but does not match `24`. The `lts/*` alias tree
is Herd's real form (probed): `alias/lts/*` holds `lts/krypton`, and
`alias/lts/krypton` holds `v24.22.2`. A five-level chain (`.nvmrc` names
`chain1`, whose file names `chain2`, … `chain5`, which holds `24`) is the
"up to five levels" bound reached and not passed; what happens past five is
left unasserted.

The source runs with ankor's `package.json` and lockfile, so `create` issues
two npm calls (`npm ci`, `npm run build`), and each is checked.

Interfaces: see install_fixture_02_02_4.
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from install_fixture_02_02_4 import (  # noqa: E402
    add_lts_aliases,
    add_node_versions,
    first_on_path,
    make_layout,
    node_bin,
    npm_args,
    npm_calls,
    put_tracked,
    remove_tracked,
    run_create,
    use_ankor_package,
)

VERSIONS = ("v22.23.4", "v24.3.0", "v24.22.2", "v25.1.0")


def _layout(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    add_node_versions(lay, *VERSIONS)
    add_lts_aliases(lay)
    use_ankor_package(lay, lockfile=True)
    return lay


def _assert_every_npm_call_has_first_on_path(runner, expected):
    calls = npm_calls(runner.calls)
    # Floor: both npm calls were issued.
    assert npm_args(runner.calls) == [["ci"], ["run", "build"]]
    for call in calls:
        assert first_on_path(call) == expected, (
            f"{call.argv}: PATH starts with {first_on_path(call)!r}, not {expected!r}"
        )


@pytest.mark.parametrize("value", ["24", "v24.22.2", "lts/*"])
def test_nvmrc_value_puts_the_highest_matching_version_first_on_path(tmp_path, monkeypatch, capsys, value):
    lay = _layout(tmp_path, monkeypatch)
    put_tracked(lay, ".nvmrc", (value + "\n").encode("utf-8"))
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    _assert_every_npm_call_has_first_on_path(runner, node_bin(lay, "v24.22.2"))


def test_nvmrc_naming_an_older_patch_selects_it(tmp_path, monkeypatch, capsys):
    """`v24.3.0` matches only itself, so the selection follows the value, not the newest version."""
    lay = _layout(tmp_path, monkeypatch)
    put_tracked(lay, ".nvmrc", b"v24.3.0\n")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    _assert_every_npm_call_has_first_on_path(runner, node_bin(lay, "v24.3.0"))


def test_alias_chain_of_five_levels_is_resolved(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    alias = lay.nvm / "alias"
    for n in range(1, 5):
        (alias / f"chain{n}").write_bytes(f"chain{n + 1}\n".encode("utf-8"))
    (alias / "chain5").write_bytes(b"24\n")
    put_tracked(lay, ".nvmrc", b"chain1\n")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    _assert_every_npm_call_has_first_on_path(runner, node_bin(lay, "v24.22.2"))


def test_no_nvmrc_leaves_path_unchanged(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    remove_tracked(lay, ".nvmrc")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    calls = npm_calls(runner.calls)
    # Floor: both npm calls were issued.
    assert npm_args(runner.calls) == [["ci"], ["run", "build"]]
    own = os.environ.get("PATH")
    for call in calls:
        assert "PATH" not in call.env or call.env["PATH"] == own, (
            f"{call.argv} changed PATH to {call.env['PATH']!r}"
        )
