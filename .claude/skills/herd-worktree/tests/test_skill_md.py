"""02-04 S1: every `herd_worktree.py` command line in SKILL.md parses.

Each line of SKILL.md that runs the script has its placeholders replaced with
sample values and is passed to the script's own argument parser, which fails
the test on an unknown option or a missing argument.
"""

import contextlib
import io
import re
import shlex
from pathlib import Path

import pytest

import herd_worktree

SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"

SAMPLES = {
    "skill base directory": "/skills/herd-worktree",
    "description": "Invoice export",
    "slug": "invoice-export",
    "db": "ankor",
    "path": "storage/app",
    "source dir": "/work/ankor",
}

PLACEHOLDER = re.compile(r"\{([a-z ]+)\}")


def command_lines(text):
    """Each line that runs herd_worktree.py."""
    return [line.strip() for line in text.splitlines() if "herd_worktree.py" in line]


def substituted(line):
    def sample(match):
        name = match.group(1)
        assert name in SAMPLES, f"no sample value for placeholder {{{name}}} in: {line}"
        return SAMPLES[name]

    return PLACEHOLDER.sub(sample, line)


def parse_error(line):
    """None when the line's arguments parse; otherwise the parser's message.
    A line naming no subcommand is the bare script path and is not parsed."""
    words = shlex.split(substituted(line))
    script = next(i for i, word in enumerate(words) if word.endswith("herd_worktree.py"))
    argv = words[script + 1:]
    if not argv:
        return None
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stderr(stderr):
            herd_worktree.build_parser().parse_args(argv)
    except SystemExit as exc:
        if exc.code:
            return stderr.getvalue().strip() or f"exit {exc.code}"
    return None


def test_skill_md_has_a_line_for_each_subcommand():
    words = " ".join(command_lines(SKILL_MD.read_text(encoding="utf-8")))
    for sub in ("plan", "create", "status", "destroy"):
        assert f"herd_worktree.py {sub}" in words, f"SKILL.md runs no `{sub}`"


@pytest.mark.parametrize("line", command_lines(SKILL_MD.read_text(encoding="utf-8")))
def test_each_command_line_in_skill_md_parses(line):
    assert parse_error(line) is None, f"{line}\n{parse_error(line)}"


@pytest.mark.parametrize(
    "line",
    [
        '/usr/bin/python3 {skill base directory}/scripts/herd_worktree.py create --description "{description}" --copi {path}',
        "/usr/bin/python3 {skill base directory}/scripts/herd_worktree.py destroy --confirm",
    ],
)
def test_control_a_misspelt_option_or_missing_argument_fails(line):
    assert parse_error(line) is not None, line
