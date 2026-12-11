"""Story 02-02 S4: Composer and Artisan run through `herd` in the copy.

Criterion (as amended 2026-12-10: `herd composer` / `herd php`, which govern
over FR9's and FR10's versioned `{Herd bin}/php{NN}` text, deferred to the
spec by the story's Pivot line):
- Composer and Artisan are issued as `herd composer install --no-interaction`
  and `herd php artisan storage:link` with cwd the copy, after the
  `herd_isolate` step, for an isolated and for a non-isolated source alike;
  with control: no call's argv starts with `php`, `composer` or a path under
  Herd's bin directory `[integration]`

"After the `herd_isolate` step" is asserted two ways: with an isolated source,
both calls come after `herd isolate` in the log; and a `create` whose steps
stop before `composer` (Story 2's `create.STEPS`, so it runs through
`herd_isolate`) issues neither, while it does issue `herd isolate`.

The control check counts an argv as forbidden when its program's basename is
`php`, `php{NN}`, `php{N.N}` or `composer`, or when its program is a path
under a Herd bin directory (the fixed fake path `FAKE_HERD_BIN`, since the
script takes no option naming one: Story 6). The control runs the same fixture with one forbidden
command added after the last step.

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
    FAKE_HERD_BIN,
    STORAGE_LINK,
    append_step,
    call_index,
    create_module,
    exact_calls,
    herd_calls,
    in_copy,
    isolate_source,
    make_layout,
    php_or_composer_violations,
    run_create,
    steps_before,
)

SOURCES = [None, "8.5"]
SOURCE_IDS = ["not-isolated", "isolated-8.5"]


def _arrange(lay, isolated):
    if isolated:
        isolate_source(lay, isolated)


@pytest.mark.parametrize("isolated", SOURCES, ids=SOURCE_IDS)
def test_composer_install_runs_through_herd_in_the_copy(tmp_path, monkeypatch, capsys, isolated):
    lay = make_layout(tmp_path, monkeypatch)
    _arrange(lay, isolated)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    calls = exact_calls(runner.calls, COMPOSER_INSTALL)
    assert len(calls) == 1, [c.argv for c in runner.calls]
    assert in_copy(calls[0], lay), f"composer install ran in {calls[0].cwd}, not the copy"


@pytest.mark.parametrize("isolated", SOURCES, ids=SOURCE_IDS)
def test_storage_link_runs_through_herd_in_the_copy(tmp_path, monkeypatch, capsys, isolated):
    lay = make_layout(tmp_path, monkeypatch)
    _arrange(lay, isolated)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    calls = exact_calls(runner.calls, STORAGE_LINK)
    assert len(calls) == 1, [c.argv for c in runner.calls]
    assert in_copy(calls[0], lay), f"storage:link ran in {calls[0].cwd}, not the copy"


def test_composer_and_artisan_follow_herd_isolate(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    isolate_source(lay, "8.5")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    isolates = herd_calls(runner.calls, "isolate")
    assert len(isolates) == 1
    at = call_index(runner.calls, isolates[0])
    for argv in (COMPOSER_INSTALL, STORAGE_LINK):
        calls = exact_calls(runner.calls, argv)
        assert len(calls) == 1, argv
        assert call_index(runner.calls, calls[0]) > at, f"{argv} was issued before herd isolate"


@pytest.mark.parametrize("isolated", SOURCES, ids=SOURCE_IDS)
def test_steps_through_herd_isolate_issue_no_composer_or_artisan(tmp_path, monkeypatch, capsys, isolated):
    lay = make_layout(tmp_path, monkeypatch)
    _arrange(lay, isolated)
    create = create_module()
    steps_before(monkeypatch, create, "composer")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert exact_calls(runner.calls, COMPOSER_INSTALL) == []
    assert exact_calls(runner.calls, STORAGE_LINK) == []
    assert [c.argv for c in runner.calls if c.argv[:2] in (["herd", "composer"], ["herd", "php"])] == []
    if isolated:
        # Floor: the steps up to herd_isolate did run their Herd command.
        assert [c.argv for c in herd_calls(runner.calls, "isolate")] == [["herd", "isolate", isolated]]


@pytest.mark.parametrize("isolated", SOURCES, ids=SOURCE_IDS)
def test_no_call_starts_with_php_composer_or_a_path_under_the_fake_bin_directory(tmp_path, monkeypatch, capsys, isolated):
    lay = make_layout(tmp_path, monkeypatch)
    _arrange(lay, isolated)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert php_or_composer_violations(runner.calls, FAKE_HERD_BIN) == []
    # Floor: the run did issue Composer and Artisan.
    assert len(exact_calls(runner.calls, COMPOSER_INSTALL)) == 1
    assert len(exact_calls(runner.calls, STORAGE_LINK)) == 1


def _forbidden(lay):
    bin_dir = FAKE_HERD_BIN
    return {
        "php": ["php", "artisan", "storage:link"],
        "composer": ["composer", "install", "--no-interaction"],
        "versioned-php-under-herd-bin": [bin_dir + "/php85", bin_dir + "/composer", "install"],
        "php-under-herd-bin": [bin_dir + "/php", "artisan", "storage:link"],
        "composer-under-herd-bin": [bin_dir + "/composer", "install"],
    }


@pytest.mark.parametrize(
    "kind",
    ["php", "composer", "versioned-php-under-herd-bin", "php-under-herd-bin", "composer-under-herd-bin"],
)
def test_control_a_create_issuing_php_or_composer_directly_fails_the_check(tmp_path, monkeypatch, capsys, kind):
    lay = make_layout(tmp_path, monkeypatch)
    isolate_source(lay, "8.5")
    forbidden = _forbidden(lay)[kind]
    append_step(monkeypatch, create_module(), "control", forbidden)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert forbidden in php_or_composer_violations(runner.calls, FAKE_HERD_BIN)
