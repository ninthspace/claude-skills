"""Story 02-01 S1: the tests/conftest.py subprocess guard.

Criterion: `tests/conftest.py` fails any test whose code starts a real process
other than through `FakeRunner`'s `git`/`cp` pass-through, by patching
`subprocess.Popen`, unless the test is marked `@pytest.mark.real_processes`;
with control: a test that calls `subprocess.run(["herd", "--version"])` directly
fails.

How: a generated test file runs in a separate pytest process with the skill's
real `tests/conftest.py` loaded as a plugin (`-p conftest`, with `tests/` and
`scripts/` on PYTHONPATH), and each generated test's outcome is read from the
JUnit XML report. A stand-in `herd` that exits 0 is first on PATH, so the real
Herd is never started and a direct call succeeds when nothing guards it; the
same file run without the conftest shows that. This test starts a real process
itself, so it carries `real_processes`.
"""

import os
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
TESTS_DIR = SKILL_DIR / "tests"
SCRIPTS_DIR = SKILL_DIR / "scripts"

pytestmark = pytest.mark.real_processes

INNER_TESTS = textwrap.dedent(
    """
    import subprocess

    import pytest

    import fakes


    def test_direct_herd():
        subprocess.run(["herd", "--version"])


    def test_direct_git():
        subprocess.run(["git", "--version"])


    def test_direct_popen():
        subprocess.Popen(["true"]).wait()


    @pytest.mark.real_processes
    def test_marked_herd():
        assert subprocess.run(["herd", "--version"]).returncode == 0


    def test_fake_git_pass_through(tmp_path):
        r = fakes.FakeRunner().run(["git", "init", "-q"], cwd=str(tmp_path), env={})
        assert r.returncode == 0


    def test_fake_cp_pass_through(tmp_path):
        (tmp_path / "a").write_text("x")
        r = fakes.FakeRunner().run(["cp", "a", "b"], cwd=str(tmp_path), env={})
        assert r.returncode == 0
        assert (tmp_path / "b").read_text() == "x"


    def test_no_process():
        assert True
    """
)


def run_inner(tmp_path, with_conftest):
    work = tmp_path / ("guarded" if with_conftest else "unguarded")
    work.mkdir()
    bin_dir = work / "bin"
    bin_dir.mkdir()
    herd = bin_dir / "herd"
    herd.write_text("#!/bin/sh\nexit 0\n")
    herd.chmod(0o755)
    test_file = work / "test_inner_02_01_1_guard.py"
    test_file.write_text(INNER_TESTS)
    junit = work / "junit.xml"

    env = dict(os.environ)
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(TESTS_DIR), str(SCRIPTS_DIR)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q"]
    if with_conftest:
        argv += ["-p", "conftest"]
    argv += ["--junitxml", str(junit), str(test_file)]
    proc = subprocess.run(argv, cwd=str(work), env=env, capture_output=True, text=True, timeout=60)
    assert junit.exists(), proc.stdout + proc.stderr

    outcomes = {}
    for case in ET.parse(junit).getroot().iter("testcase"):
        tags = {child.tag for child in case}
        if tags & {"failure", "error"}:
            outcomes[case.get("name")] = "failed"
        elif "skipped" in tags:
            outcomes[case.get("name")] = "skipped"
        else:
            outcomes[case.get("name")] = "passed"
    return outcomes, proc.stdout + proc.stderr


def test_guard_fails_direct_process_starts_and_allows_the_rest(tmp_path):
    outcomes, output = run_inner(tmp_path, with_conftest=True)
    assert outcomes == {
        "test_direct_herd": "failed",
        "test_direct_git": "failed",
        "test_direct_popen": "failed",
        "test_marked_herd": "passed",
        "test_fake_git_pass_through": "passed",
        "test_fake_cp_pass_through": "passed",
        "test_no_process": "passed",
    }, output


def test_control_without_the_guard_direct_calls_pass(tmp_path):
    # The same file without tests/conftest.py: the direct calls succeed, so the
    # failures above come from the guard and not from the stand-in commands.
    outcomes, output = run_inner(tmp_path, with_conftest=False)
    assert outcomes["test_direct_herd"] == "passed", output
    assert outcomes["test_direct_git"] == "passed", output
    assert outcomes["test_direct_popen"] == "passed", output
