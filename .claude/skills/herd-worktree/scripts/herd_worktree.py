"""herd-worktree: working copies of a Laravel app served by Laravel Herd.

Subcommands: plan, create, status, destroy. Run with /usr/bin/python3
(Python 3.9 or later, standard library only).
"""

import argparse
import os
import sys
from typing import List, Optional

HERD_CONFIG_DIR = "~/Library/Application Support/Herd/config/valet"
HERD_NVM_DIR = "~/Library/Application Support/Herd/config/nvm"


def _common_options() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--source",
        default=os.getcwd(),
        help="the Laravel app to copy (default: the working directory)",
    )
    common.add_argument(
        "--herd-config-dir",
        default=os.path.expanduser(HERD_CONFIG_DIR),
        help=f"Herd's valet config directory (default: {HERD_CONFIG_DIR})",
    )
    common.add_argument(
        "--nvm-dir",
        default=os.environ.get("NVM_DIR") or os.path.expanduser(HERD_NVM_DIR),
        help=f"nvm's directory (default: $NVM_DIR, else {HERD_NVM_DIR})",
    )
    return common


def build_parser() -> argparse.ArgumentParser:
    common = _common_options()
    parser = argparse.ArgumentParser(
        prog="herd_worktree.py",
        description="Make, list and remove working copies of a Laravel app on Herd.",
    )
    sub = parser.add_subparsers(dest="command", metavar="{plan,create,status,destroy}")
    sub.required = True

    plan = sub.add_parser(
        "plan", parents=[common], help="show what create would do, changing nothing"
    )
    plan.add_argument("--description", required=True, help="one line describing the work")

    create = sub.add_parser("create", parents=[common], help="make the copy")
    create.add_argument("--description", required=True, help="one line describing the work")
    create.add_argument(
        "--copy",
        action="append",
        default=[],
        metavar="PATH",
        help="an extra untracked file or directory to copy, relative to the source (repeatable)",
    )
    create.add_argument(
        "--schema-only",
        action="append",
        default=[],
        metavar="DB",
        help="clone this database's schema without its data (repeatable)",
    )

    sub.add_parser("status", parents=[common], help="list the copies of the source")

    destroy = sub.add_parser("destroy", parents=[common], help="remove a copy")
    destroy.add_argument("slug", help="the copy's slug")
    destroy.add_argument(
        "--confirm", action="store_true", help="remove; without it, only list what would go"
    )
    destroy.add_argument(
        "--discard", action="store_true", help="remove even with commits not merged back"
    )
    return parser


def _plan(args, runner) -> int:
    import plan

    return plan.run(args, runner)


def _create(args, runner) -> int:
    import create

    return create.run(args, runner)


def _status(args, runner) -> int:
    import copies

    return copies.run(args, runner)


def _destroy(args, runner) -> int:
    import destroy

    return destroy.run(args, runner)


COMMANDS = {
    "plan": _plan,
    "create": _create,
    "status": _status,
    "destroy": _destroy,
}


def main(argv: Optional[List[str]] = None, runner=None) -> int:
    """Run one subcommand and return its exit code."""
    parser = build_parser()
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1
    if runner is None:
        from runner import Runner

        runner = Runner()
    return COMMANDS[args.command](args, runner)


if __name__ == "__main__":
    sys.exit(main())
