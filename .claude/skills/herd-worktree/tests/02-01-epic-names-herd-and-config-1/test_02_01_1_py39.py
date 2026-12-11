"""Story 02-01 S1: the script runs on macOS's system Python 3.9.

Criterion: the script runs on Python 3.9: a test, skipped when
`/usr/bin/python3` is absent, runs `/usr/bin/python3 -m py_compile` on every
module under `scripts/` and `/usr/bin/python3 scripts/herd_worktree.py --help`,
and both exit 0.

Bytecode goes to a temporary PYTHONPYCACHEPREFIX so nothing is written under
scripts/. These tests start real processes, so they carry `real_processes`.
"""

import os
import subprocess
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = SKILL_DIR / "scripts"
SYSTEM_PYTHON = "/usr/bin/python3"

pytestmark = [
    pytest.mark.real_processes,
    pytest.mark.skipif(not os.path.exists(SYSTEM_PYTHON), reason="/usr/bin/python3 is absent"),
]


def system_python(args, tmp_path):
    env = dict(os.environ)
    env["PYTHONPYCACHEPREFIX"] = str(tmp_path / "pycache")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    return subprocess.run(
        [SYSTEM_PYTHON] + args,
        cwd=str(SKILL_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_every_script_module_compiles_on_system_python(tmp_path):
    modules = sorted(str(p) for p in SCRIPTS_DIR.rglob("*.py"))
    assert any(m.endswith("herd_worktree.py") for m in modules)
    proc = system_python(["-m", "py_compile"] + modules, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_help_exits_zero_on_system_python(tmp_path):
    proc = system_python(["scripts/herd_worktree.py", "--help"], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
