"""Story 02-02 S4: the npm calls follow package.json and its lockfile (FR9).

Criterion:
- `npm ci` is issued when `package-lock.json` exists, `npm install` when only
  `package.json` does, `npm run build` only when `package.json` defines
  `build`, and no npm call without `package.json` `[integration]`

Fixtures are ankor's tracked `package.json` (scripts `build` and `dev`), the
same file without `build`, and ankor's `package-lock.json` trimmed to its
header and root package entry (`create` reads only whether it exists). Each
is committed in the source, so the source stays clean.

The npm calls are compared as the whole ordered list of their arguments, so a
lockfile run that also issues `npm install`, or a build issued twice, fails.
The install comes before the build, as the `npm_install` step comes before
`npm_build`. Each npm call runs in the copy (FR9: "in the copy").

Interfaces: see install_fixture_02_02_4.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from install_fixture_02_02_4 import (  # noqa: E402
    COMPOSER_INSTALL,
    exact_calls,
    fixture_bytes,
    in_copy,
    make_layout,
    npm_args,
    npm_calls,
    put_tracked,
    remove_tracked,
    run_create,
    use_ankor_package,
)

CASES = {
    "lockfile-and-build": (True, True, [["ci"], ["run", "build"]]),
    "no-lockfile-and-build": (False, True, [["install"], ["run", "build"]]),
    "lockfile-no-build": (True, False, [["ci"]]),
    "no-lockfile-no-build": (False, False, [["install"]]),
}


@pytest.mark.parametrize("case", list(CASES))
def test_npm_calls_follow_the_lockfile_and_build_script(tmp_path, monkeypatch, capsys, case):
    lockfile, build, expected = CASES[case]
    lay = make_layout(tmp_path, monkeypatch)
    use_ankor_package(lay, lockfile=lockfile, build=build)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert npm_args(runner.calls) == expected
    for call in npm_calls(runner.calls):
        assert in_copy(call, lay), f"{call.argv} ran in {call.cwd}, not the copy"


def test_no_package_json_issues_no_npm_call(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    remove_tracked(lay, "package.json")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert npm_calls(runner.calls) == []
    # Floor: the run reached the install steps.
    assert len(exact_calls(runner.calls, COMPOSER_INSTALL)) == 1


def test_lockfile_without_package_json_issues_no_npm_call(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    put_tracked(lay, "package-lock.json", fixture_bytes("02_02_4_ankor.package-lock.trimmed.json"))
    remove_tracked(lay, "package.json")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert npm_calls(runner.calls) == []
    # Floor: the run reached the install steps.
    assert len(exact_calls(runner.calls, COMPOSER_INSTALL)) == 1
