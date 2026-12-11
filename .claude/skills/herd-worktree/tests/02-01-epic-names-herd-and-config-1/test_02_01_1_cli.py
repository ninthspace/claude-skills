"""Story 02-01 S1: the CLI contract fixed by argparse in herd_worktree.py.

Criterion: the CLI contract is fixed by `argparse` in `herd_worktree.py` and
tested by parsing: `plan --description TEXT`,
`create --description TEXT [--copy PATH]... [--schema-only DB]...`, `status`,
`destroy SLUG [--confirm] [--discard]`; every subcommand also accepts
`--source DIR` (default the working directory), `--herd-config-dir`
and `--nvm-dir` with their defaults; `main(argv, runner=None) -> int` returns the
exit code and never calls `sys.exit` itself; an unknown option is rejected for
every subcommand.

Interface these tests fix (the story leaves them open):
- `herd_worktree.build_parser()` returns the `argparse.ArgumentParser`.
- The chosen subcommand is in `Namespace.command`; the other options use
  argparse's default dests: `description`, `copy`, `schema_only`, `slug`,
  `confirm`, `discard`, `source`, `herd_config_dir`, `nvm_dir`.
- The common options are given after the subcommand name.
"""

import inspect
import os
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import herd_worktree  # noqa: E402

HERD_VALET = "~/Library/Application Support/Herd/config/valet"
HERD_NVM = "~/Library/Application Support/Herd/config/nvm"

# Each subcommand with the arguments it requires.
SUBCOMMANDS = {
    "plan": ["plan", "--description", "Invoice export"],
    "create": ["create", "--description", "Invoice export"],
    "status": ["status"],
    "destroy": ["destroy", "invoice-export"],
}


def parse(argv):
    return herd_worktree.build_parser().parse_args(argv)


def same_path(a, b):
    return os.path.expanduser(str(a)) == os.path.expanduser(str(b))


def test_parser_is_argparse():
    import argparse

    assert isinstance(herd_worktree.build_parser(), argparse.ArgumentParser)


def test_plan_takes_description():
    ns = parse(["plan", "--description", "Invoice export"])
    assert ns.command == "plan"
    assert ns.description == "Invoice export"


def test_plan_requires_description():
    with pytest.raises(SystemExit) as exc:
        parse(["plan"])
    assert exc.value.code != 0


def test_create_takes_description_and_repeated_copy_and_schema_only():
    ns = parse(
        [
            "create",
            "--description",
            "Invoice export",
            "--copy",
            "storage/app",
            "--copy",
            "auth.json",
            "--schema-only",
            "ankor_big",
            "--schema-only",
            "ankor-logs",
        ]
    )
    assert ns.command == "create"
    assert ns.description == "Invoice export"
    assert list(ns.copy) == ["storage/app", "auth.json"]
    assert list(ns.schema_only) == ["ankor_big", "ankor-logs"]


def test_create_copy_and_schema_only_are_optional():
    ns = parse(["create", "--description", "Invoice export"])
    assert list(ns.copy or []) == []
    assert list(ns.schema_only or []) == []


def test_create_requires_description():
    with pytest.raises(SystemExit) as exc:
        parse(["create"])
    assert exc.value.code != 0


def test_status_takes_no_arguments():
    ns = parse(["status"])
    assert ns.command == "status"


def test_destroy_takes_slug_and_flags_default_off():
    ns = parse(["destroy", "invoice-export"])
    assert ns.command == "destroy"
    assert ns.slug == "invoice-export"
    assert not ns.confirm
    assert not ns.discard


def test_destroy_confirm_and_discard():
    ns = parse(["destroy", "invoice-export", "--confirm", "--discard"])
    assert ns.slug == "invoice-export"
    assert ns.confirm is True
    assert ns.discard is True


def test_destroy_requires_slug():
    with pytest.raises(SystemExit) as exc:
        parse(["destroy"])
    assert exc.value.code != 0


@pytest.mark.parametrize("name", sorted(SUBCOMMANDS))
def test_every_subcommand_accepts_common_options(name):
    ns = parse(
        SUBCOMMANDS[name]
        + [
            "--source",
            "/work/src/ankor",
            "--herd-config-dir",
            "/fixture/valet",
            "--nvm-dir",
            "/fixture/nvm",
        ]
    )
    assert ns.command == name
    assert same_path(ns.source, "/work/src/ankor")
    assert same_path(ns.herd_config_dir, "/fixture/valet")
    assert same_path(ns.nvm_dir, "/fixture/nvm")


@pytest.mark.parametrize("name", sorted(SUBCOMMANDS))
def test_common_option_defaults(name, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NVM_DIR", "/fixture/nvm-from-env")
    ns = parse(SUBCOMMANDS[name])
    assert os.path.realpath(os.path.expanduser(str(ns.source))) == os.path.realpath(
        str(tmp_path)
    )
    assert same_path(ns.herd_config_dir, HERD_VALET)
    assert same_path(ns.nvm_dir, "/fixture/nvm-from-env")


@pytest.mark.parametrize("name", sorted(SUBCOMMANDS))
def test_nvm_dir_defaults_to_herd_nvm_without_env(name, monkeypatch):
    monkeypatch.delenv("NVM_DIR", raising=False)
    ns = parse(SUBCOMMANDS[name])
    assert same_path(ns.nvm_dir, HERD_NVM)


@pytest.mark.parametrize("name", sorted(SUBCOMMANDS))
def test_unknown_option_rejected(name):
    with pytest.raises(SystemExit) as exc:
        parse(SUBCOMMANDS[name] + ["--no-such-option"])
    assert exc.value.code != 0


# Options the contract gives one subcommand are unknown to the others.
@pytest.mark.parametrize(
    "argv",
    [
        ["plan", "--description", "x", "--copy", "auth.json"],
        ["plan", "--description", "x", "--confirm"],
        ["status", "--description", "x"],
        ["status", "--schema-only", "db"],
        ["create", "--description", "x", "--discard"],
        ["destroy", "x", "--description", "y"],
        ["destroy", "x", "--copy", "auth.json"],
    ],
)
def test_other_subcommands_options_rejected(argv):
    with pytest.raises(SystemExit) as exc:
        parse(argv)
    assert exc.value.code != 0


def test_main_signature():
    sig = inspect.signature(herd_worktree.main)
    params = list(sig.parameters)
    assert params[:2] == ["argv", "runner"]
    assert sig.parameters["runner"].default is None


@pytest.mark.parametrize("name", sorted(SUBCOMMANDS))
def test_main_returns_nonzero_for_unknown_option_without_exiting(name, capsys):
    import fakes

    fake = fakes.FakeRunner()
    try:
        code = herd_worktree.main(SUBCOMMANDS[name] + ["--no-such-option"], runner=fake)
    except SystemExit as exc:  # pragma: no cover - the failure being tested
        pytest.fail(f"main raised SystemExit({exc.code}) instead of returning")
    assert isinstance(code, int)
    assert code != 0
    assert fake.calls == []


def test_main_help_returns_zero_without_exiting(capsys):
    try:
        code = herd_worktree.main(["--help"])
    except SystemExit as exc:  # pragma: no cover - the failure being tested
        pytest.fail(f"main raised SystemExit({exc.code}) instead of returning")
    assert code == 0
    out = capsys.readouterr().out
    for name in SUBCOMMANDS:
        assert name in out
