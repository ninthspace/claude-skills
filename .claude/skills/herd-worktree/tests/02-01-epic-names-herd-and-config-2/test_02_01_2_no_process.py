"""Story 02-01 S2: loading and querying Herd state starts no process.

Criterion: loading and querying Herd state starts no process: the conftest
guard (S1) fails the test otherwise, with control: a `load` that calls
`subprocess.run(["herd", ...])` fails.

How:
- In this suite, `exercise_everything` loads the fixture with the real
  `herd_state` and calls every query while S1's conftest guard is active, so a
  `subprocess` start fails the test. A second test also replaces the `os`
  process-starting functions (`os.system`, `os.popen`, `os.posix_spawn`,
  `os.fork`, `os.exec*`, `os.spawn*`) with spies that record and refuse, since
  those do not pass through `subprocess.Popen`.
- The control runs the same `exercise_everything` on a stand-in module whose
  `load` calls `subprocess.run(["herd", "status"])`, in a separate pytest
  process with the skill's real `tests/conftest.py` loaded as a plugin
  (`-p conftest`), as S1's guard test does; outcomes come from the JUnit XML
  report. A stand-in `herd` that exits 0 is first on PATH, so the real Herd is
  never started even if the guard were missing. Expected: the spawning
  stand-in fails with the guard's message; the same stand-in without the
  `herd` call passes; and the spawning stand-in passes when the conftest is
  not loaded, so the failure comes from the guard. That test starts a real
  process (the inner pytest), so it alone carries `real_processes`.
- The spies' own control runs in this process: a stand-in `load` calling
  `os.system("herd status")` is caught by the spy (which replaces
  `os.system`, so nothing runs).
"""

import os
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
TESTS_DIR = SKILL_DIR / "tests"
SCRIPTS_DIR = SKILL_DIR / "scripts"
for _p in (SCRIPTS_DIR, TESTS_DIR, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import herd_state  # noqa: E402
from herd_fixture_02_01_2 import build_herd_tree, exercise_everything  # noqa: E402

OS_PROCESS_FUNCTIONS = (
    "system", "popen", "posix_spawn", "posix_spawnp", "fork", "forkpty",
    "execv", "execve", "execl", "execle", "execlp", "execlpe", "execvp", "execvpe",
    "spawnv", "spawnve", "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnvp", "spawnvpe",
)


class ProcessStarted(Exception):
    pass


@pytest.fixture
def os_spies(monkeypatch):
    started = []

    def make_spy(name):
        def spy(*args, **kwargs):
            started.append((name, args))
            raise ProcessStarted(f"os.{name}{args!r}")
        return spy

    for name in OS_PROCESS_FUNCTIONS:
        if hasattr(os, name):
            monkeypatch.setattr(os, name, make_spy(name))
    return started


class _StubState:
    tld = "test"
    parked_paths = ()

    def is_parked(self, d):
        return False

    def source_site(self, d):
        return None

    def is_linked(self, site):
        return False

    def is_secured(self, site):
        return False

    def isolated_version(self, site):
        return None


def test_load_and_every_query_start_no_subprocess(tmp_path):
    # S1's conftest guard fails this test if anything starts subprocess.Popen.
    exercise_everything(herd_state, build_herd_tree(tmp_path))


def test_load_and_every_query_start_no_process_through_os(tmp_path, os_spies):
    layout = build_herd_tree(tmp_path)
    exercise_everything(herd_state, layout)
    assert os_spies == []


def test_control_os_system_herd_is_caught_by_the_spies(tmp_path, os_spies):
    def load(herd_config_dir):
        # os.system is the os_spies spy here: it records and raises, nothing runs.
        os.system("herd status")
        return _StubState()

    with pytest.raises(ProcessStarted):
        exercise_everything(SimpleNamespace(load=load), build_herd_tree(tmp_path))
    assert [name for name, _ in os_spies] == ["system"]


INNER_TESTS = textwrap.dedent(
    """
    import subprocess
    from types import SimpleNamespace

    from herd_fixture_02_01_2 import build_herd_tree, exercise_everything


    class StubState:
        tld = "test"
        parked_paths = ()

        def is_parked(self, d):
            return False

        def source_site(self, d):
            return None

        def is_linked(self, site):
            return False

        def is_secured(self, site):
            return False

        def isolated_version(self, site):
            return None


    def spawning_load(herd_config_dir):
        subprocess.run(["herd", "status"], capture_output=True)
        return StubState()


    def quiet_load(herd_config_dir):
        return StubState()


    def test_spawning_load(tmp_path):
        exercise_everything(SimpleNamespace(load=spawning_load), build_herd_tree(tmp_path))


    def test_quiet_load(tmp_path):
        exercise_everything(SimpleNamespace(load=quiet_load), build_herd_tree(tmp_path))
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
    test_file = work / "test_inner_02_01_2_no_process.py"
    test_file.write_text(INNER_TESTS)
    junit = work / "junit.xml"

    env = dict(os.environ)
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(TESTS_DIR), str(SCRIPTS_DIR), str(HERE)]
        + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q"]
    if with_conftest:
        argv += ["-p", "conftest"]
    argv += ["--junitxml", str(junit), str(test_file)]
    proc = subprocess.run(argv, cwd=str(work), env=env, capture_output=True, text=True, timeout=60)
    assert junit.exists(), proc.stdout + proc.stderr

    outcomes = {}
    messages = {}
    for case in ET.parse(junit).getroot().iter("testcase"):
        failed = [child for child in case if child.tag in ("failure", "error")]
        if failed:
            outcomes[case.get("name")] = "failed"
            messages[case.get("name")] = " ".join(
                (child.get("message") or "") + " " + (child.text or "") for child in failed
            )
        elif any(child.tag == "skipped" for child in case):
            outcomes[case.get("name")] = "skipped"
        else:
            outcomes[case.get("name")] = "passed"
    return outcomes, messages, proc.stdout + proc.stderr


@pytest.mark.real_processes
def test_control_a_load_that_runs_herd_fails_under_the_guard(tmp_path):
    outcomes, messages, output = run_inner(tmp_path, with_conftest=True)
    assert outcomes == {"test_spawning_load": "failed", "test_quiet_load": "passed"}, output
    assert "started a real process" in messages["test_spawning_load"], output
    assert "herd" in messages["test_spawning_load"], output

    # Without the guard the same spawning load passes (the stand-in herd
    # exits 0), so the failure above is the guard's.
    outcomes, _, output = run_inner(tmp_path, with_conftest=False)
    assert outcomes == {"test_spawning_load": "passed", "test_quiet_load": "passed"}, output
