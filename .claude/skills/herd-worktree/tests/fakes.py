"""FakeRunner: the test double for scripts/runner.Runner.

It records every call, returns scripted results by argv prefix, and passes
`git` and `cp` through to the real binaries so integration tests work on real
repositories. It fails the test on a `git -C`, a call with no cwd, and any
argv holding the fixture database password or DB_URL value (NFR2).
"""

import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pytest

from runner import Result, Runner

FIXTURE_PASSWORD = "fixture-Secret-pw-7731"
FIXTURE_DB_URL = "mysql://root:fixture-url-pw-5521@127.0.0.1:3306/ankor"

PASS_THROUGH = ("git", "cp")

_state = threading.local()


def passing_through() -> bool:
    """True while FakeRunner is starting a real git or cp (read by conftest's guard)."""
    return getattr(_state, "active", False)


@contextmanager
def _real_process_allowed():
    previous = passing_through()
    _state.active = True
    try:
        yield
    finally:
        _state.active = previous


@dataclass
class Call:
    argv: List[str]
    cwd: Optional[str]
    env: Dict[str, str] = field(default_factory=dict)
    argv2: Optional[List[str]] = None  # set for a pipe: argv | argv2

    @property
    def is_pipe(self) -> bool:
        return self.argv2 is not None


class FakeRunner:
    def __init__(self, secrets: Tuple[str, ...] = (FIXTURE_PASSWORD, FIXTURE_DB_URL)):
        self.calls: List[Call] = []
        self._scripts: List[Tuple[List[str], Result]] = []
        self._secrets = tuple(s for s in secrets if s)
        self._real = Runner()

    def script(self, prefix: List[str], result: Result) -> None:
        """Return `result` for calls whose argv starts with `prefix` (longest wins).

        For a pipe, the prefix is matched against the producer's argv.
        """
        self._scripts.append((list(prefix), result))

    def _scripted(self, argv: List[str]) -> Optional[Result]:
        best = None
        for prefix, result in self._scripts:
            if argv[: len(prefix)] == prefix and (best is None or len(prefix) > len(best[0])):
                best = (prefix, result)
        return best[1] if best else None

    def _check(self, argv: List[str], cwd: Optional[str]) -> None:
        if cwd is None:
            pytest.fail(f"FakeRunner: call with no cwd: {argv!r}")
        if argv and argv[0] == "git" and "-C" in argv:
            pytest.fail(f"FakeRunner: git run with -C: {argv!r}")
        for arg in argv:
            for secret in self._secrets:
                if secret in str(arg):
                    pytest.fail("FakeRunner: a fixture secret appears in a command's arguments")

    def run(self, argv, cwd, env=None) -> Result:
        argv = list(argv)
        self.calls.append(Call(argv, cwd, dict(env or {})))
        self._check(argv, cwd)
        scripted = self._scripted(argv)
        if scripted is not None:
            return scripted
        if argv and argv[0] in PASS_THROUGH:
            with _real_process_allowed():
                return self._real.run(argv, cwd=cwd, env=env)
        return Result(0, "", "")

    def pipe(self, argv1, argv2, cwd, env=None) -> Result:
        argv1, argv2 = list(argv1), list(argv2)
        self.calls.append(Call(argv1, cwd, dict(env or {}), argv2=argv2))
        self._check(argv1, cwd)
        self._check(argv2, cwd)
        scripted = self._scripted(argv1)
        if scripted is not None:
            return scripted
        return Result(0, "", "")
