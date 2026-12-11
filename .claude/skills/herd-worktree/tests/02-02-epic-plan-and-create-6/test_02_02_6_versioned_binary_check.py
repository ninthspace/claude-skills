"""Story 02-02 S6 criterion 3: the no-versioned-binary check stands on a fixed path.

Criterion:
- the check that no Composer or Artisan call uses a versioned `php{NN}`, a
  plain `php` or `composer`, or a binary under a Herd bin directory still
  fails for each of those calls, built from a fixed fake path instead of the
  option, with control: a `create` whose calls are all `herd composer`/`herd
  php` passes it `[unit]`

The check is Story 4's `php_or_composer_violations` (install_fixture_02_02_4),
given FAKE_HERD_BIN (`/fake/Herd/bin`), a path no fixture creates. Every run
here is a real `create` on Story 2's fixture, entered through `main` without
the Herd bin directory option; a forbidden call is added as a step after the
last one (Story 4's `append_step`), so it reaches the check through the same
runner log as `create`'s own calls.

Spec FR10: "for an isolated and a non-isolated source every Composer and
Artisan command starts `herd composer` or `herd php`", so the control runs
both sources.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from option_fixture_02_02_6 import (  # noqa: E402
    COMPOSER_INSTALL,
    FAKE_HERD_BIN,
    STORAGE_LINK,
    CreateServer,
    append_step,
    argvs,
    create_argv_without_option,
    create_module,
    exact_calls,
    isolate_source,
    make_layout,
    run_main,
    violations,
)

FORBIDDEN = {
    "plain-php": ["php", "artisan", "storage:link"],
    "plain-composer": ["composer", "install", "--no-interaction"],
    "versioned-php85": ["php85", "artisan", "storage:link"],
    "versioned-php85-under-bin": [FAKE_HERD_BIN + "/php85", "artisan", "storage:link"],
    "versioned-php85-running-composer-under-bin": [
        FAKE_HERD_BIN + "/php85",
        FAKE_HERD_BIN + "/composer",
        "install",
    ],
    "php-under-bin": [FAKE_HERD_BIN + "/php", "artisan", "storage:link"],
    "composer-under-bin": [FAKE_HERD_BIN + "/composer", "install", "--no-interaction"],
    "herd-under-bin": [FAKE_HERD_BIN + "/herd", "composer", "install", "--no-interaction"],
}


def _create(tmp_path, monkeypatch, capsys, isolated, extra=None):
    lay = make_layout(tmp_path, monkeypatch)
    if isolated:
        isolate_source(lay, isolated)
    if extra is not None:
        append_step(monkeypatch, create_module(), "control_02_02_6", extra)
    runner = CreateServer(lay)
    code, out, err = run_main(create_argv_without_option(lay), capsys, runner)
    assert code == 0, out + err
    return runner


@pytest.mark.parametrize("kind", sorted(FORBIDDEN))
def test_each_forbidden_call_fails_the_check_on_the_fixed_path(tmp_path, monkeypatch, capsys, kind):
    forbidden = FORBIDDEN[kind]
    runner = _create(tmp_path, monkeypatch, capsys, "8.5", extra=forbidden)
    assert forbidden in [a for c in runner.calls for a in argvs(c)], "the added call was not issued"
    assert violations(runner.calls) == [forbidden]


@pytest.mark.parametrize("isolated", [None, "8.5"], ids=["not-isolated", "isolated-8.5"])
def test_control_create_with_only_herd_composer_and_herd_php_passes(tmp_path, monkeypatch, capsys, isolated):
    runner = _create(tmp_path, monkeypatch, capsys, isolated)
    assert violations(runner.calls) == []
    # Floor: the run did issue Composer and Artisan, through herd.
    assert len(exact_calls(runner.calls, COMPOSER_INSTALL)) == 1
    assert len(exact_calls(runner.calls, STORAGE_LINK)) == 1
    for call in runner.calls:
        for argv in argvs(call):
            if "artisan" in argv or "composer" in argv:
                assert argv[:2] in (["herd", "php"], ["herd", "composer"]), argv
