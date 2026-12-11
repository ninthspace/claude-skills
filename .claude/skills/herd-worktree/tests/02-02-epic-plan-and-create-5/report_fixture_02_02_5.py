"""Shared helpers for the Story 02-02 S5 tests (failure report). Not a test module.

Builds on Story 2's `create` fixture (create_fixture_02_02_2.make_layout,
`CreateServer`, `run_create`) and Story 4's Herd arrangements
(install_fixture_02_02_4: `unpark`, `set_app_url`, `isolate_source`).

Interfaces every S5 test module fixes (the story leaves them open):

- A failure is injected by replacing one named step of `create.STEPS` (a
  list of `(name, function)` pairs read when `create` runs) with a function
  that raises, at the same position (monkeypatch). It raises the code's
  `create.StepFailed(reason)` or an `OSError`.
- The failure report: after a failed `create`, each part it made before the
  failing step is printed on a line of its own whose text, stripped, is
  exactly `created: {part}`, where `{part}` is one of
    - the copy's directory, as an absolute path (the path `plan` derives, or
      its realpath);
    - a derived database name, one line per database;
    - `Herd link`, `certificate`, `isolation`.
  The parts' order, any other lines (the `create stopped at …` line, notes)
  and whether stdout or stderr carries them are left open. A part `create`
  did not make has no `created:` line, even when a note mentions its name.
- Which step makes which part: `clone` the directory; `mysql` each derived
  database whose `CREATE DATABASE` ran (a source database missing from MySQL
  is skipped, not made); `herd_link` the Herd link (copy's parent not
  parked); `herd_secure` the certificate (https source); `herd_isolate` the
  isolation (isolated source).
"""

import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (
    HERE.parent / "02-02-epic-plan-and-create-1",
    HERE.parent / "02-02-epic-plan-and-create-2",
    HERE.parent / "02-02-epic-plan-and-create-3",
    HERE.parent / "02-02-epic-plan-and-create-4",
    HERE,
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from create_fixture_02_02_2 import (  # noqa: E402,F401
    DERIVED_DATABASES,
    CreateServer,
    create_module,
    make_layout,
    run_create,
)
from install_fixture_02_02_4 import isolate_source, set_app_url, unpark  # noqa: E402
from clone_fixture_02_02_3 import creates  # noqa: E402
from runner import Result  # noqa: E402

REASON = "injected failure 02-02-5"

HERD_LINK = "Herd link"
CERTIFICATE = "certificate"
ISOLATION = "isolation"
DIRECTORY = "<directory>"  # stands for the copy's absolute path in expected lists

_CREATED = re.compile(r"^\s*created: (.*?)\s*$")


def arrange_all_parts(lay):
    """Unparked parent, https source, isolated at 8.5, both source databases on the server."""
    unpark(lay)
    set_app_url(lay, "https://ankor.test")
    isolate_source(lay, "8.5")
    return {
        "databases": [DERIVED_DATABASES["ankor"], DERIVED_DATABASES["ankor_testing"]],
        "herd": [HERD_LINK, CERTIFICATE, ISOLATION],
    }


def arrange_fewer_parts(lay):
    """Parked parent, http source, not isolated, `ankor_testing` missing from MySQL."""
    lay.databases.remove("ankor_testing")
    return {"databases": [DERIVED_DATABASES["ankor"]], "herd": []}


def step_names(create):
    return [entry[0] for entry in create.STEPS]


def steps_after_clone():
    names = step_names(create_module())
    return names[names.index("clone") + 1:]


def fail_at(monkeypatch, create, name, error):
    """Replace step `name` with one that raises `error`, keeping its place."""
    assert name in step_names(create), f"no step {name} in create.STEPS"

    def failing(ctx):
        raise error

    steps = [(n, failing if n == name else f) for n, f in list(create.STEPS)]
    monkeypatch.setattr(create, "STEPS", steps)


def make_error(kind):
    if kind == "StepFailed":
        return create_module().StepFailed(REASON)
    return OSError(5, REASON)


def expected_parts(create, failing, parts):
    """The parts the steps before `failing` make, for an arrangement's `parts`."""
    names = step_names(create)
    before = names[: names.index(failing)]
    made = []
    if "clone" in before:
        made.append(DIRECTORY)
    if "mysql" in before:
        made += parts["databases"]
    for step, part in (("herd_link", HERD_LINK), ("herd_secure", CERTIFICATE), ("herd_isolate", ISOLATION)):
        if step in before and part in parts["herd"]:
            made.append(part)
    return sorted(made)


def reported_parts(out, lay):
    """The `created:` parts of `out`, the copy's path shown as DIRECTORY, sorted."""
    found = []
    copy_real = os.path.realpath(str(lay.copy))
    for line in out.splitlines():
        match = _CREATED.match(line)
        if not match:
            continue
        part = match.group(1)
        if os.path.isabs(part) and os.path.realpath(part) == copy_real:
            part = DIRECTORY
        found.append(part)
    return sorted(found)


def created_databases(calls):
    """Derived names whose `CREATE DATABASE` ran, in the fake's log."""
    names = []
    for _, statement in creates(calls):
        match = re.match(r"^\s*CREATE\s+DATABASE\s+(?:IF\s+NOT\s+EXISTS\s+)?`((?:[^`]|``)+)`", statement, re.I)
        if match:
            names.append(match.group(1).replace("``", "`"))
    return names


class FailsCreateOf(CreateServer):
    """CreateServer on which `CREATE DATABASE` of one derived name fails."""

    def __init__(self, layout, derived):
        super().__init__(layout)
        self.derived = derived

    def _answer(self, sql, argv):
        if re.match(r"^\s*CREATE\s+DATABASE\b", sql, re.I) and f"`{self.derived}`" in sql:
            return Result(1, "", "ERROR 1044 (42000): Access denied for user 'root'@'localhost'\n")
        return super()._answer(sql, argv)


class FailsLoadOf(CreateServer):
    """CreateServer on which the dump of one source database exits 1 (the load exits 0)."""

    def __init__(self, layout, source_db):
        super().__init__(layout)
        self.source_db = source_db

    def pipe(self, argv1, argv2, cwd, env=None):
        result = super().pipe(argv1, argv2, cwd, env)
        positional = [a for a in argv1[1:] if not a.startswith("-")]
        if positional and positional[-1] == self.source_db:
            return Result(1, "", "mysqldump: Got error: 2013: Lost connection to MySQL server during query\n")
        return result
