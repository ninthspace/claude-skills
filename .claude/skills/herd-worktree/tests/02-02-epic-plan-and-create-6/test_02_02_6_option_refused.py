"""Story 02-02 S6 criterion 1: the entry point refuses the Herd bin directory option.

Criterion:
- `main()` given `create --description "x" <the option> /x` exits with
  argparse's usage error (exit 2) and runs no command in `FakeRunner`, with
  control: the same arguments without the option parse and reach `create`
  `[unit]`

Spec FR10's AC also states that `herd_worktree.py` accepts the option on no
subcommand, so `plan`, `status` and `destroy` are held to the same refusal,
and `build_parser()` gives no subcommand the option's destination.

argparse's usage error is the probed one (the story's **Probed** line):
`error: unrecognized arguments: <the option> /x` and exit 2. The exit code is
read from `main`'s return value or from a SystemExit it lets through.

The control enters `main` the same way and records that `create.run` was
reached, with the run's description; a second control runs a real `create`
end to end on Story 2's fixture without the option.
"""

import importlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from fakes import FakeRunner  # noqa: E402
from option_fixture_02_02_6 import (  # noqa: E402
    DEST,
    OPTION,
    CreateServer,
    create_argv_without_option,
    exact_calls,
    COMPOSER_INSTALL,
    herd_worktree,
    make_layout,
    run_main,
)

BARE_CREATE = ["create", "--description", "x"]


def _record_create_entry(monkeypatch):
    """Replace `create.run` with one that records each entry and returns 0."""
    create = importlib.import_module("create")
    entered = []

    def fake_run(args, runner):
        entered.append(args)
        return 0

    monkeypatch.setattr(create, "run", fake_run)
    return entered


def test_create_with_the_option_is_a_usage_error_and_runs_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    entered = _record_create_entry(monkeypatch)
    runner = FakeRunner()
    code, out, err = run_main(BARE_CREATE + [OPTION, "/x"], capsys, runner)
    assert code == 2, out + err
    assert "usage:" in err
    assert "unrecognized arguments" in err
    assert OPTION in err
    assert runner.calls == []
    assert entered == []


def test_control_create_without_the_option_parses_and_reaches_create(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    entered = _record_create_entry(monkeypatch)
    runner = FakeRunner()
    code, out, err = run_main(BARE_CREATE, capsys, runner)
    assert code == 0, out + err
    assert "unrecognized arguments" not in err
    assert len(entered) == 1
    assert entered[0].description == "x"


def test_option_given_as_one_argument_is_also_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    entered = _record_create_entry(monkeypatch)
    runner = FakeRunner()
    code, out, err = run_main(BARE_CREATE + [OPTION + "=/x"], capsys, runner)
    assert code == 2, out + err
    assert "unrecognized arguments" in err
    assert runner.calls == []
    assert entered == []


def test_full_create_with_the_option_runs_no_command_and_makes_no_copy(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    runner = CreateServer(lay)
    argv = create_argv_without_option(lay) + [OPTION, str(tmp_path / "bin")]
    code, out, err = run_main(argv, capsys, runner)
    assert code == 2, out + err
    assert "unrecognized arguments" in err
    assert runner.calls == []
    assert not lay.copy.exists()


def test_control_full_create_without_the_option_runs_to_the_end(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    runner = CreateServer(lay)
    code, out, err = run_main(create_argv_without_option(lay), capsys, runner)
    assert code == 0, out + err
    assert lay.copy.is_dir()
    # Floor: create's commands were issued through the runner, the last steps included.
    assert any(c.argv[:2] == ["git", "clone"] for c in runner.calls)
    assert len(exact_calls(runner.calls, COMPOSER_INSTALL)) == 1


OTHER_SUBCOMMANDS = {
    "plan": ["plan", "--description", "x"],
    "status": ["status"],
    "destroy": ["destroy", "invoice-export"],
}


@pytest.mark.parametrize("name", sorted(OTHER_SUBCOMMANDS))
def test_no_subcommand_accepts_the_option(tmp_path, monkeypatch, capsys, name):
    monkeypatch.chdir(tmp_path)
    runner = FakeRunner()
    code, out, err = run_main(OTHER_SUBCOMMANDS[name] + [OPTION, "/x"], capsys, runner)
    assert code == 2, out + err
    assert "unrecognized arguments" in err
    assert runner.calls == []


@pytest.mark.parametrize("argv", [BARE_CREATE] + [OTHER_SUBCOMMANDS[k] for k in sorted(OTHER_SUBCOMMANDS)])
def test_parsed_arguments_hold_no_bin_directory_destination(tmp_path, monkeypatch, argv):
    monkeypatch.chdir(tmp_path)
    args = herd_worktree().build_parser().parse_args(argv)
    assert args.command == argv[0]
    assert not hasattr(args, DEST)
    # Floor: the other common options are still parsed.
    assert hasattr(args, "source")
    assert hasattr(args, "herd_config_dir")
    assert hasattr(args, "nvm_dir")
