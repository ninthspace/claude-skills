"""The one seam through which the script starts external commands.

Every command goes through `Runner.run` or `Runner.pipe`, so tests can replace
the runner with a fake that records each call (tests/fakes.py).
"""

import os
import subprocess
import tempfile
from typing import Dict, List, NamedTuple, Optional


class Result(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


def _child_env(env: Optional[Dict[str, str]]) -> Dict[str, str]:
    merged = dict(os.environ)
    if env:
        merged.update(env)
    return merged


def _exit_code(returncode: int) -> int:
    # A process killed by a signal has a negative return code; report it the
    # way a shell does, so it is never mistaken for success.
    return 128 - returncode if returncode < 0 else returncode


def _not_started(argv: List[str], exc: OSError) -> Result:
    # A command that cannot start (missing binary, missing cwd) is a failed
    # call, reported like a shell's "command not found".
    return Result(127, "", f"could not start {argv[0] if argv else ''}: {exc}\n")


class Runner:
    def run(self, argv: List[str], cwd: str, env: Optional[Dict[str, str]] = None) -> Result:
        """Run one command in `cwd`; `env` holds extra variables for the child."""
        try:
            proc = subprocess.run(
                list(argv),
                cwd=cwd,
                env=_child_env(env),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as exc:
            return _not_started(argv, exc)
        return Result(_exit_code(proc.returncode), proc.stdout, proc.stderr)

    def pipe(
        self,
        argv1: List[str],
        argv2: List[str],
        cwd: str,
        env: Optional[Dict[str, str]] = None,
    ) -> Result:
        """Run `argv1 | argv2`, streaming between the two processes.

        The producer's stdout goes straight to the consumer's stdin, so the
        stream never passes through Python. The result fails when either
        process exits non-zero; its stdout is the consumer's.
        """
        child_env = _child_env(env)
        try:
            return self._pipe(list(argv1), list(argv2), cwd, child_env)
        except OSError as exc:
            return _not_started(list(argv1), exc)

    def _pipe(self, argv1, argv2, cwd, child_env) -> Result:
        with tempfile.TemporaryFile() as producer_err:
            producer = subprocess.Popen(
                list(argv1),
                cwd=cwd,
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=producer_err,
            )
            try:
                consumer = subprocess.Popen(
                    list(argv2),
                    cwd=cwd,
                    env=child_env,
                    stdin=producer.stdout,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            except BaseException:
                producer.kill()
                producer.wait()
                raise
            finally:
                # Only the consumer holds the read end now, so the producer gets
                # SIGPIPE when the consumer exits early instead of blocking.
                producer.stdout.close()
            out, err = consumer.communicate()
            producer.wait()
            producer_err.seek(0)
            perr = producer_err.read().decode("utf-8", "replace")

        code2 = _exit_code(consumer.returncode)
        code1 = _exit_code(producer.returncode)
        code = code2 if code2 != 0 else code1
        return Result(
            code,
            out.decode("utf-8", "replace"),
            perr + err.decode("utf-8", "replace"),
        )
