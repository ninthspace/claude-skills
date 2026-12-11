"""Story 02-01 S1: runner.Runner, with real processes.

Criteria:
- `runner.Runner.run(argv, cwd, env)` and `runner.Runner.pipe(argv1, argv2, cwd,
  env)` return `Result(returncode, stdout, stderr)`; `pipe` connects the first
  process's stdout straight to the second's stdin and fails when either exits
  non-zero, shown with real `sh -c 'exit 1' | cat`, `true | sh -c 'exit 1'` and
  `head -c 10000000 /dev/zero | sh -c 'exit 1'` (the last under a 10-second
  timeout), with control: `true | cat` succeeds.
- `pipe` does not buffer the stream in Python: 200 MB from
  `head -c 200000000 /dev/zero` piped to `wc -c` completes with a `tracemalloc`
  peak under 10 MB, with control: a `pipe` that reads the producer's output into
  Python and writes it to the consumer exceeds the bound.

Interface these tests fix: `runner.Runner()` takes no arguments; `runner.Result`
has attributes `returncode`, `stdout` and `stderr`, with text (str) output;
`env` holds extra variables for the child; a failed pipe is a `Result` whose
`returncode` is non-zero (no exception); the pipe's `stdout` is the consumer's.
"""

import subprocess
import sys
import threading
import tracemalloc
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import runner  # noqa: E402

pytestmark = pytest.mark.real_processes

MEMORY_BOUND = 10 * 1024 * 1024
STREAM_BYTES = 200_000_000


def within_timeout(fn, seconds):
    """Run fn in a daemon thread; fail the test if it has not returned in time."""
    box = {}

    def target():
        try:
            box["result"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        pytest.fail(f"did not finish within {seconds} seconds")
    if "error" in box:
        raise box["error"]
    return box["result"]


def peak_memory(fn):
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        result = fn()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, peak


def buffering_pipe(argv1, argv2, cwd):
    """The control: a pipe that reads the producer's output into Python."""
    p1 = subprocess.Popen(argv1, cwd=cwd, stdout=subprocess.PIPE)
    data = p1.stdout.read()
    p1.stdout.close()
    p1.wait()
    p2 = subprocess.Popen(argv2, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    out, _ = p2.communicate(data)
    return out


def fields(result):
    return result.returncode, result.stdout, result.stderr


# run


def test_run_returns_result_with_output(tmp_path):
    r = runner.Runner().run(["sh", "-c", "echo out; echo err >&2"], cwd=str(tmp_path), env={})
    assert isinstance(r, runner.Result)
    assert fields(r) == (0, "out\n", "err\n")


def test_run_returns_nonzero_exit_code(tmp_path):
    r = runner.Runner().run(["sh", "-c", "exit 3"], cwd=str(tmp_path), env={})
    assert r.returncode == 3


def test_run_uses_cwd(tmp_path):
    r = runner.Runner().run(["pwd", "-P"], cwd=str(tmp_path), env={})
    assert r.returncode == 0
    assert r.stdout.strip() == str(tmp_path.resolve())


def test_run_passes_env_to_child(tmp_path):
    r = runner.Runner().run(
        ["sh", "-c", 'printf %s "$HW_02_01_1_VAR"'],
        cwd=str(tmp_path),
        env={"HW_02_01_1_VAR": "from-env"},
    )
    assert r.stdout == "from-env"


# pipe


def test_pipe_control_true_into_cat_succeeds(tmp_path):
    r = runner.Runner().pipe(["true"], ["cat"], cwd=str(tmp_path), env={})
    assert isinstance(r, runner.Result)
    assert r.returncode == 0


def test_pipe_connects_producer_stdout_to_consumer_stdin(tmp_path):
    r = runner.Runner().pipe(
        ["sh", "-c", "printf 'a\\nb\\nc\\n'"], ["wc", "-l"], cwd=str(tmp_path), env={}
    )
    assert r.returncode == 0
    assert int(r.stdout.strip()) == 3


def test_pipe_passes_env_to_both(tmp_path):
    r = runner.Runner().pipe(
        ["sh", "-c", 'printf %s "$HW_02_01_1_VAR"'],
        ["sh", "-c", 'cat; printf %s "-$HW_02_01_1_VAR"'],
        cwd=str(tmp_path),
        env={"HW_02_01_1_VAR": "x"},
    )
    assert r.returncode == 0
    assert r.stdout == "x-x"


def test_pipe_fails_when_producer_fails(tmp_path):
    r = runner.Runner().pipe(["sh", "-c", "exit 1"], ["cat"], cwd=str(tmp_path), env={})
    assert r.returncode != 0


def test_pipe_fails_when_consumer_fails(tmp_path):
    r = runner.Runner().pipe(["true"], ["sh", "-c", "exit 1"], cwd=str(tmp_path), env={})
    assert r.returncode != 0


def test_pipe_fails_when_consumer_exits_before_reading_large_output(tmp_path):
    r = within_timeout(
        lambda: runner.Runner().pipe(
            ["head", "-c", "10000000", "/dev/zero"],
            ["sh", "-c", "exit 1"],
            cwd=str(tmp_path),
            env={},
        ),
        10,
    )
    assert r.returncode != 0


# streaming


def test_pipe_streams_without_buffering_in_python(tmp_path):
    r, peak = peak_memory(
        lambda: runner.Runner().pipe(
            ["head", "-c", str(STREAM_BYTES), "/dev/zero"],
            ["wc", "-c"],
            cwd=str(tmp_path),
            env={},
        )
    )
    assert r.returncode == 0
    assert int(r.stdout.strip()) == STREAM_BYTES
    assert peak < MEMORY_BOUND, f"tracemalloc peak {peak} bytes"


def test_control_buffering_pipe_exceeds_bound(tmp_path):
    out, peak = peak_memory(
        lambda: buffering_pipe(
            ["head", "-c", str(STREAM_BYTES), "/dev/zero"], ["wc", "-c"], str(tmp_path)
        )
    )
    assert int(out.strip()) == STREAM_BYTES
    assert peak >= MEMORY_BOUND
