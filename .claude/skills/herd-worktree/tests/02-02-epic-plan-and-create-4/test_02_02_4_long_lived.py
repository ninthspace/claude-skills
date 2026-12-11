"""Story 02-02 S4: `create` starts no long-lived process (FR9).

Criterion:
- `create` never runs a long-lived process: on a fixture whose `package.json`
  defines `dev` and whose `composer.json` defines a `dev` script, no issued
  command is `npm run dev`, `composer dev`, `queue:work`, `horizon`,
  `schedule:work`, `schedule:run` or `serve`; with control: a `create` that
  runs `npm run dev` after the build fails the check `[integration]`

The fixture is ankor's tracked `package.json` (`dev`: `vite`), its lockfile
(trimmed) and its `composer.json`, whose `dev` script starts `php artisan
serve`, `queue:listen`, `pail` and `npm run dev`.

The check counts an argv as long-lived when any element is `queue:work`,
`horizon`, `schedule:work`, `schedule:run` or `serve`, or when its words,
joined by spaces, hold `npm run dev` or `composer dev` (`composer run dev`,
`composer run-script dev` too), whether issued directly, through `herd`, or
inside one argument. Pipes are checked on both sides. The control runs the
same fixture with the forbidden command added after the last step
(`npm_build`); the other forbidden forms are controls of the check itself.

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
    STORAGE_LINK,
    append_step,
    create_module,
    exact_calls,
    long_lived_violations,
    make_layout,
    npm_args,
    run_create,
    use_ankor_composer,
    use_ankor_package,
)


def _layout(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    use_ankor_package(lay, lockfile=True)
    use_ankor_composer(lay)
    return lay


def test_fixture_defines_dev_scripts():
    import json

    from install_fixture_02_02_4 import fixture_bytes

    package = json.loads(fixture_bytes("02_02_4_ankor.package.json"))
    composer = json.loads(fixture_bytes("02_02_4_ankor.composer.json"))
    assert "dev" in package["scripts"]
    assert "build" in package["scripts"]
    assert "dev" in composer["scripts"]


def test_create_issues_no_long_lived_command(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert long_lived_violations(runner.calls) == []
    # Floor: the run did issue its install and build commands.
    assert npm_args(runner.calls) == [["ci"], ["run", "build"]]
    assert len(exact_calls(runner.calls, COMPOSER_INSTALL)) == 1
    assert len(exact_calls(runner.calls, STORAGE_LINK)) == 1


def test_control_a_create_that_runs_npm_run_dev_after_the_build_fails_the_check(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    append_step(monkeypatch, create_module(), "control_dev", ["npm", "run", "dev"])
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert long_lived_violations(runner.calls) == [["npm", "run", "dev"]]


@pytest.mark.parametrize(
    "argv",
    [
        ["npm", "run", "dev"],
        ["herd", "composer", "dev"],
        ["composer", "run", "dev"],
        ["herd", "php", "artisan", "queue:work"],
        ["herd", "php", "artisan", "horizon"],
        ["herd", "php", "artisan", "schedule:work"],
        ["herd", "php", "artisan", "schedule:run"],
        ["herd", "php", "artisan", "serve"],
        ["sh", "-c", "npm run dev"],
    ],
    ids=lambda argv: " ".join(argv),
)
def test_control_each_long_lived_form_fails_the_check(tmp_path, monkeypatch, capsys, argv):
    lay = _layout(tmp_path, monkeypatch)
    append_step(monkeypatch, create_module(), "control", argv)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert argv in long_lived_violations(runner.calls)
