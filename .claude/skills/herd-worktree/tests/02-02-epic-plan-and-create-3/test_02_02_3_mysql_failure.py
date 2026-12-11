"""Story 02-02 S3: a failed dump fails `create`.

Criterion:
- a dump that exits 1 while the load exits 0 makes `create` return non-zero,
  through `FakeRunner`'s scripted `pipe` `[integration]`

`CloneServer` scripts the `mysqldump | mysql` pipe to return what
`Runner.pipe` returns for a producer exiting 1 and a consumer exiting 0:
exit code 1 and the producer's stderr. One case fails every dump, one fails
only the dump of `ankor_testing` (so the first load succeeds). The same
fixture with no failure returns 0, so the non-zero exit comes from the dump.

Interfaces: see clone_fixture_02_02_3.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from clone_fixture_02_02_3 import (  # noqa: E402
    CloneServer,
    dump_database,
    loads,
    make_layout,
    run_create,
)


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


def test_same_fixture_without_a_failed_dump_returns_0(layout, capsys):
    runner = CloneServer(layout)
    code, out = run_create(layout, capsys, runner)
    assert code == 0, out
    assert sorted(dump_database(c.argv) for c in loads(runner.calls)) == ["ankor", "ankor_testing"]


@pytest.mark.parametrize(
    "fail_dumps",
    [CloneServer.ALL, ("ankor_testing",)],
    ids=["every_dump", "second_database_only"],
)
def test_failed_dump_makes_create_return_non_zero(layout, capsys, fail_dumps):
    runner = CloneServer(layout, fail_dumps=fail_dumps)
    code, out = run_create(layout, capsys, runner)
    assert loads(runner.calls), "no mysqldump | mysql pipe was issued"
    assert code != 0, f"create returned 0 after a failed dump:\n{out}"
