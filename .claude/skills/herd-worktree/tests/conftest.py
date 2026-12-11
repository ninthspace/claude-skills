"""Test setup for herd-worktree.

Puts scripts/ and tests/ on sys.path, and guards every test against starting a
real process: while a test's setup, call or teardown runs, subprocess.Popen
fails the test unless FakeRunner is passing git or cp through, or the test is
marked `real_processes`.
"""

import subprocess
import sys
from pathlib import Path

import pytest

_TESTS = Path(__file__).resolve().parent
_SCRIPTS = _TESTS.parent / "scripts"
for _path in (_SCRIPTS, _TESTS):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import fakes  # noqa: E402

# --- NFR4 on every destroy test (02-03 S3 criterion 5) -----------------------------
#
# Every destroy test runs `destroy` through destroy_fixture_02_03_2.run_destroy,
# so wrapping it here holds each run to the shared write check (02-02 S5):
# nothing outside the copy's directory is deleted or changed, and only
# databases derived from the slug are dropped. pgrep is read-only; the shared
# check counts a program it does not know as a write, so it is left out.

for _dir in ("02-03-epic-status-and-destroy-2", "02-02-epic-plan-and-create-5"):
    if str(_TESTS / _dir) not in sys.path:
        sys.path.insert(0, str(_TESTS / _dir))

import os  # noqa: E402
import re  # noqa: E402

import boundary_02_02_5  # noqa: E402
import destroy_fixture_02_03_2  # noqa: E402
import names  # noqa: E402

# Controls that break the boundary on purpose, so the check must not fail them here.
NFR4_EXEMPT = (
    "test_02_03_3_write_boundary.py::test_control_destroy_that_deletes_a_source_file_fails_the_check",
)
_current = {"nodeid": ""}


def _derived_names(slug, calls):
    """Every backticked database name in the run's calls of the form
    `{name}_{slug}` or `{name}_{slug}_test_{n}`: the only ones NFR4 lets
    destroy drop. Which of them destroy may drop is Story 2's and 3's own tests'
    concern; this check holds it to the slug's names."""
    pattern = re.compile(r"[a-z0-9_]+_" + re.escape(names.underscored(slug)) + r"(_test_[0-9]+)?")
    found = set()
    for call in calls:
        for argv in [call.argv] + ([call.argv2] if call.is_pipe else []):
            for name in re.findall(r"`([^`]+)`", " ".join(argv)):
                if pattern.fullmatch(name):
                    found.add(name)
    return sorted(found)


class _Target:
    """The layout, with `copy` the directory `destroy {slug}` removes, which
    is not always `layout.copy` (a destroy of another slug)."""

    def __init__(self, layout, copy):
        self._layout = layout
        self.copy = copy

    def __getattr__(self, name):
        return getattr(self._layout, name)


def _link_to_copy(entry, copy_real):
    """The snapshot skips a link to the copy while the copy exists and lists it
    once the copy is gone. Herd's link is a Herd part, judged on the log
    (`herd unlink`), so it is no write outside the copy."""
    prefix = "added outside the copy: "
    if not entry.startswith(prefix):
        return False
    path = entry[len(prefix):]
    return os.path.islink(path) and os.path.realpath(path) == copy_real


def _nfr4_checked(run_destroy):
    def run_destroy_checked(layout, capsys, runner, slug, *flags):
        src = Path(str(layout.src))
        target = _Target(layout, src.parent / f"{src.name}-{slug}")
        copy_real = os.path.realpath(str(target.copy))
        before = boundary_02_02_5.take_snapshot(target)
        start = len(runner.calls)
        result = run_destroy(layout, capsys, runner, slug, *flags)
        if not _current["nodeid"].endswith(NFR4_EXEMPT):
            calls = [
                c for c in runner.calls[start:]
                if c.is_pipe or os.path.basename(c.argv[0]) != "pgrep"
            ]
            allowed = _derived_names(slug, calls)
            found = [
                v for v in boundary_02_02_5.violations(target, before, calls, allowed)
                if not _link_to_copy(v, copy_real)
            ]
            assert found == [], "destroy wrote outside the copy (NFR4):\n" + "\n".join(found)
        return result

    run_destroy_checked.nfr4_checked = True
    return run_destroy_checked


if not getattr(destroy_fixture_02_03_2.run_destroy, "nfr4_checked", False):
    destroy_fixture_02_03_2.run_destroy = _nfr4_checked(destroy_fixture_02_03_2.run_destroy)

_REAL_POPEN = subprocess.Popen


class _GuardedPopen(_REAL_POPEN):
    def __init__(self, args, *pargs, **kwargs):
        if not fakes.passing_through():
            pytest.fail(
                f"test started a real process {args!r}; use FakeRunner, "
                "or mark the test @pytest.mark.real_processes"
            )
        super().__init__(args, *pargs, **kwargs)


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "real_processes: the test may start real processes (runner tests only)"
    )


def _guarded(item):
    if item.get_closest_marker("real_processes") is not None:
        return None
    subprocess.Popen = _GuardedPopen
    return _REAL_POPEN


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item):
    saved = _guarded(item)
    try:
        yield
    finally:
        if saved is not None:
            subprocess.Popen = saved


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    _current["nodeid"] = item.nodeid
    saved = _guarded(item)
    try:
        yield
    finally:
        if saved is not None:
            subprocess.Popen = saved


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item):
    saved = _guarded(item)
    try:
        yield
    finally:
        if saved is not None:
            subprocess.Popen = saved
