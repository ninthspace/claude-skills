"""Story 02-02 S5: what a `create` that fails after the clone reports (FR11).

Criterion:
- for every step in `create.STEPS` after `clone`, a test that replaces that
  step with one that raises (by `monkeypatch`) makes `create` return non-zero
  and print exactly the parts created before it — directory, each database,
  Herd link, certificate and isolation, each listed separately — and none
  after `[integration]`

The steps are read from `create.STEPS` at collection, so a step added later
is covered. Two arrangements: every part possible (unparked parent, https,
isolated, two databases), and fewer (parked, http, not isolated, one source
database missing from MySQL), so a report of what the source would need
rather than what was made fails. The exact comparison is the "none after"
check; the directory, present in every expected list, is its floor. FR11's
"each database create, each load" failures are covered inside the `mysql`
step as well. Every `create` run here passes the NFR4 write check
(boundary_02_02_5).

Interfaces (report format, injection): see report_fixture_02_02_5.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from boundary_02_02_5 import assert_within_copy, take_snapshot  # noqa: E402
from report_fixture_02_02_5 import (  # noqa: E402
    DERIVED_DATABASES,
    DIRECTORY,
    FailsCreateOf,
    FailsLoadOf,
    arrange_all_parts,
    arrange_fewer_parts,
    create_module,
    created_databases,
    expected_parts,
    fail_at,
    make_error,
    make_layout,
    reported_parts,
    run_create,
    steps_after_clone,
)

STEPS = steps_after_clone()

ARRANGEMENTS = {"all-parts": arrange_all_parts, "fewer-parts": arrange_fewer_parts}


def test_steps_after_clone_include_every_part_maker():
    # Floor for the parametrisation: the steps that make each part follow `clone`.
    for name in ("mysql", "herd_link", "herd_secure", "herd_isolate", "composer", "npm_build"):
        assert name in STEPS


def _run_failing(tmp_path, monkeypatch, capsys, arrangement, step, kind):
    lay = make_layout(tmp_path, monkeypatch)
    parts = ARRANGEMENTS[arrangement](lay)
    create = create_module()
    fail_at(monkeypatch, create, step, make_error(kind))
    expected = expected_parts(create, step, parts)
    before = take_snapshot(lay)
    code, out, runner = run_create(lay, capsys)
    assert_within_copy(lay, before, runner.calls)
    return lay, code, out, expected


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize(
    "arrangement,kind",
    [("all-parts", "StepFailed"), ("fewer-parts", "StepFailed"), ("all-parts", "OSError")],
    ids=["all-parts-StepFailed", "fewer-parts-StepFailed", "all-parts-OSError"],
)
def test_failure_at_each_step_reports_exactly_the_parts_made_before_it(
    tmp_path, monkeypatch, capsys, arrangement, kind, step
):
    lay, code, out, expected = _run_failing(tmp_path, monkeypatch, capsys, arrangement, step, kind)
    assert code != 0, out
    assert DIRECTORY in expected  # floor: every step here follows the clone
    assert lay.copy.is_dir(), "the copy's directory was not made before the failure"
    assert reported_parts(out, lay) == expected, out


def test_failed_create_of_a_database_is_not_reported(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    arrange_all_parts(lay)
    failing = DERIVED_DATABASES["ankor_testing"]
    runner = FailsCreateOf(lay, failing)
    before = take_snapshot(lay)
    code, out, runner = run_create(lay, capsys, runner=runner)
    assert_within_copy(lay, before, runner.calls)
    assert code != 0, out
    tried = created_databases(runner.calls)
    assert failing in tried, "the failing CREATE DATABASE was never issued"
    made = [db for db in tried if db != failing]
    assert reported_parts(out, lay) == sorted([DIRECTORY] + made), out


def test_failed_load_reports_the_database_it_created(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    arrange_all_parts(lay)
    runner = FailsLoadOf(lay, "ankor_testing")
    before = take_snapshot(lay)
    code, out, runner = run_create(lay, capsys, runner=runner)
    assert_within_copy(lay, before, runner.calls)
    assert code != 0, out
    made = created_databases(runner.calls)
    # Floor: the database whose load failed was created first, so it is listed.
    assert DERIVED_DATABASES["ankor_testing"] in made
    assert reported_parts(out, lay) == sorted([DIRECTORY] + made), out
