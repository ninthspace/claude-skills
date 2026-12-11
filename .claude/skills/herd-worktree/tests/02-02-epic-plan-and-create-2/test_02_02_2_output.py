"""Story 02-02 S2: what a successful `create` prints.

Criterion:
- a successful `create` prints the copy's directory, URL, branch, cloned
  branch and databases, and returns 0 `[integration]`

The source is on branch `trunk-2026`, a name that appears nowhere else in the
fixture, so its presence shows the cloned branch was printed. The directory
is the absolute path of the copy (as `plan.gather` derives it, or its
realpath); the databases are the derived names. Where each value is printed
(stdout or stderr) and in what layout is left open. Every `create` run in
these tests also checks that no fixture password or `DB_URL` value is
printed (NFR2).

Interfaces: see create_fixture_02_02_2.
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import (  # noqa: E402
    COPY_NAME,
    COPY_URL,
    DERIVED_DATABASES,
    SLUG,
    checkout_branch,
    gather,
    make_layout,
    run_create,
)

SOURCE_BRANCH = "trunk-2026"


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


def test_success_prints_the_copy_and_returns_0(layout, capsys):
    checkout_branch(layout, SOURCE_BRANCH)
    copy_dir = gather(layout).derived.copy_dir
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out
    assert copy_dir in out or os.path.realpath(copy_dir) in out, "the copy's directory is not printed"
    assert COPY_URL in out, "the URL is not printed"
    # The slug also sits inside the copy's directory name and URL; the branch
    # must be printed apart from those.
    assert SLUG in out.replace(COPY_NAME, ""), "the branch is not printed"
    assert SOURCE_BRANCH in out, "the cloned branch is not printed"
    for derived in DERIVED_DATABASES.values():
        assert derived in out, f"the database {derived} is not printed"
