"""Runner: a command that cannot start, or prints bytes that are not UTF-8,
still gives a Result, not an exception."""

import pytest

import runner

pytestmark = pytest.mark.real_processes


def test_run_missing_binary_returns_failed_result(tmp_path):
    r = runner.Runner().run(["herd-worktree-no-such-binary"], cwd=str(tmp_path), env={})
    assert r.returncode == 127
    assert "herd-worktree-no-such-binary" in r.stderr


def test_pipe_missing_consumer_returns_failed_result(tmp_path):
    r = runner.Runner().pipe(["true"], ["herd-worktree-no-such-binary"], cwd=str(tmp_path), env={})
    assert r.returncode == 127


def test_run_missing_cwd_returns_failed_result(tmp_path):
    r = runner.Runner().run(["true"], cwd=str(tmp_path / "absent"), env={})
    assert r.returncode == 127


def test_run_non_utf8_output_returns_result(tmp_path):
    r = runner.Runner().run(["sh", "-c", "printf '\\377ok'"], cwd=str(tmp_path), env={})
    assert r.returncode == 0
    assert r.stdout == "\ufffdok"
