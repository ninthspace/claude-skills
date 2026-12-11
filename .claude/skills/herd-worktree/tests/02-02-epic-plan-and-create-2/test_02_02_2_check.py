"""Story 02-02 S2: `create` re-checks every blocking conflict at run time.

Criterion:
- `create` refuses and creates nothing when any blocking conflict holds at run
  time, even with no `plan` run first; with control: a target directory that
  already exists (with a file in it) is refused and left with its contents
  unchanged `[integration]`
- (from the step-order criterion) `check` covers every blocking conflict
  `plan` reports.

Each case makes one conflict hold in Story 1's clean fixture and runs
`create` with no `plan` before it. "Creates nothing" is read three ways: the
copy's parent gains no entry; every file under the source and Herd's config
keeps its contents and mtime; the runner's log holds no call that could write
(no `git clone`, no `cp`, no pipe, no `herd`/`npm` call, no `mysql`
statement other than `SHOW DATABASES` and `SELECT`). The clean fixture
returning 0 (test_clean_fixture_is_created) is the control for every case.

Interfaces: see create_fixture_02_02_2 (main(create_argv, runner=fake)).
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import (  # noqa: E402
    COPY_NAME,
    entries,
    gather,
    git,
    make_layout,
    run_create,
    snapshot,
    write,
    write_calls,
)
from plan_fixture_02_02_1 import write_herd_config  # noqa: E402


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


def _dirty_source(lay):
    write(lay.src / "config" / ".env.x", "X=1\n")


def _derived_database_exists(lay):
    lay.databases.append("ankor_invoice_export")


def _branch_exists(lay):
    git(lay.src, "branch", "invoice-export")


def _site_link_exists(lay):
    (lay.herd / "Sites" / COPY_NAME).symlink_to(lay.elsewhere)


def _binary_missing(lay):
    lay.available.discard("mysqldump")


def _db_url_set(lay):
    with open(lay.src / ".env", "a", encoding="utf-8") as fh:
        fh.write("DB_URL=mysql://root:fixture-url-pw-5521@127.0.0.1:3306/ankor\n")


def _too_little_disk(lay):
    lay.free = 1024


def _not_a_herd_site(lay):
    write_herd_config(lay, paths=[])


def _tld_differs(lay):
    text = (lay.src / ".env").read_text(encoding="utf-8")
    (lay.src / ".env").write_text(text.replace("APP_URL=http://ankor.test\n", "APP_URL=http://ankor.local\n"))


CONFLICTS = {
    "source_has_uncommitted_change": _dirty_source,
    "derived_database_exists": _derived_database_exists,
    "branch_exists_in_source": _branch_exists,
    "sites_link_exists": _site_link_exists,
    "required_binary_missing": _binary_missing,
    "db_url_set": _db_url_set,
    "free_space_under_twice_the_databases": _too_little_disk,
    "source_not_a_herd_site": _not_a_herd_site,
    "app_url_tld_differs_from_herd": _tld_differs,
}


def _assert_created_nothing(lay, before_parent, before_files, runner, code, out):
    assert code != 0, out
    assert entries(lay.work) == before_parent, "the copy's parent changed"
    assert snapshot(lay.src, lay.herd) == before_files, "a file under the source or Herd changed"
    assert write_calls(runner.calls) == []


def test_clean_fixture_is_created(layout, capsys):
    """Control: with no conflict, the same fixture is created and returns 0."""
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out
    assert layout.copy.is_dir()


@pytest.mark.parametrize("case", sorted(CONFLICTS))
def test_blocking_conflict_refuses_and_creates_nothing(layout, capsys, case):
    CONFLICTS[case](layout)
    before_parent = entries(layout.work)
    before_files = snapshot(layout.src, layout.herd)
    code, out, runner = run_create(layout, capsys)
    _assert_created_nothing(layout, before_parent, before_files, runner, code, out)
    assert not layout.copy.exists()


@pytest.mark.parametrize("case", sorted(CONFLICTS))
def test_refusal_reports_each_conflict_plan_reports(layout, capsys, case):
    CONFLICTS[case](layout)
    code, out, _ = run_create(layout, capsys)
    assert code != 0, out
    blocking = gather(layout).blocking
    assert blocking, f"the fixture case {case} raised no blocking conflict in plan"
    for reason in blocking:
        assert reason in out, f"create did not report {reason!r}"


def test_existing_target_directory_is_refused_and_left_unchanged(layout, capsys):
    """Control: the copy's directory exists, with a file in it."""
    layout.copy.mkdir()
    write(layout.copy / "keep.txt", "work in progress\n")
    before_parent = entries(layout.work)
    before_files = snapshot(layout.src, layout.herd)
    before_target = snapshot(layout.copy)
    code, out, runner = run_create(layout, capsys)
    _assert_created_nothing(layout, before_parent, before_files, runner, code, out)
    assert snapshot(layout.copy) == before_target, "the existing directory's contents changed"
    for reason in gather(layout).blocking:
        assert reason in out, f"create did not report {reason!r}"
