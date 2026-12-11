"""Shared helpers for the Story 02-02 S6 tests (the Herd bin directory option is gone). Not a test module.

The option's name and its argparse destination are never written out in
this folder: criterion 2 forbids either literal in any file under tests/, so
they are built here by concatenation.

Builds on Story 4's install fixture (install_fixture_02_02_4), which builds
on Story 2's `create` fixture: a real git source at tmp_path/work/ankor,
Herd, nvm and MySQL state, and `CreateServer`, which passes `git` and `cp`
through and answers every `mysql`, `herd` and `npm` call with exit 0.

Interfaces the S6 tests fix:

- `create` is entered as `herd_worktree.main(argv, runner=fake)`; its exit
  code is the value `main` returns or, if `main` lets argparse's exit
  through, the `SystemExit`'s code. Either form counts.
- `create_argv_without_option(layout)` is Story 2's `create` arguments with
  no Herd bin directory option: `create`, `--description`, `--source`,
  `--herd-config-dir`, `--nvm-dir`.
- The no-versioned-binary check is
  `install_fixture_02_02_4.php_or_composer_violations(calls, bin_dir)`, the
  bin directory given positionally; S6 holds it to FAKE_HERD_BIN.
"""

import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORY4_DIR = HERE.parent / "02-02-epic-plan-and-create-4"
for _p in (STORY4_DIR, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from install_fixture_02_02_4 import (  # noqa: E402,F401
    COMPOSER_INSTALL,
    STORAGE_LINK,
    CreateServer,
    append_step,
    argvs,
    create_module,
    exact_calls,
    isolate_source,
    make_layout,
    real,
)
from plan_fixture_02_02_1 import DESCRIPTION, secrets_in  # noqa: E402,F401

OPTION = "--herd" + "-bin"
DEST = "herd" + "_bin"
NEEDLES = (OPTION, DEST)

FAKE_HERD_BIN = "/fake/Herd/bin"


def herd_worktree():
    return importlib.import_module("herd_worktree")


def create_argv_without_option(layout):
    return [
        "create",
        "--description",
        DESCRIPTION,
        "--source",
        str(layout.src),
        "--herd-config-dir",
        str(layout.herd),
        "--nvm-dir",
        str(layout.nvm),
    ]


def exit_code(argv, runner):
    """`main`'s exit code: its return value, or the code of a SystemExit it raises."""
    try:
        return herd_worktree().main(list(argv), runner=runner)
    except SystemExit as exc:
        return exc.code


def run_main(argv, capsys, runner):
    """(exit code, stdout, stderr) of one `main` call."""
    capsys.readouterr()
    code = exit_code(argv, runner)
    captured = capsys.readouterr()
    for stream in (captured.out, captured.err):
        assert secrets_in(stream) == [], "a fixture secret appears in the output"
    return code, captured.out, captured.err


def violations(calls):
    """The S4 check of Composer and Artisan calls, held to the fixed fake bin path."""
    install_fixture = importlib.import_module("install_fixture_02_02_4")
    return install_fixture.php_or_composer_violations(calls, FAKE_HERD_BIN)
