"""Story 02-01 S1: scripts/ imports only standard-library modules.

Criterion: `scripts/` imports only standard-library modules: a test walks every
`import` in `scripts/**/*.py` and fails on any module not in
`sys.stdlib_module_names` or the skill's own modules, with control: a fixture
file importing `requests` fails the same check.

The skill's own modules are the top-level names under `scripts/`: each `*.py`
stem and each package directory. Relative imports are the skill's own.
"""

import ast
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = SKILL_DIR / "scripts"


def own_modules(scripts_dir):
    own = set()
    for path in scripts_dir.iterdir():
        if path.suffix == ".py":
            own.add(path.stem)
        elif path.is_dir() and (path / "__init__.py").exists():
            own.add(path.name)
    return own


def foreign_imports(files, own):
    """Every (file, module) whose top-level module is neither stdlib nor own."""
    allowed = set(sys.stdlib_module_names) | own
    found = []
    for path in files:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                modules = [node.module]
            else:
                continue
            for module in modules:
                if module.split(".")[0] not in allowed:
                    found.append((str(path), module))
    return found


def script_files():
    return sorted(SCRIPTS_DIR.rglob("*.py"))


def test_scripts_import_only_stdlib_and_own_modules():
    files = script_files()
    stems = {p.stem for p in files}
    assert {"herd_worktree", "runner", "names"} <= stems
    assert foreign_imports(files, own_modules(SCRIPTS_DIR)) == []


def test_control_fixture_importing_requests_fails_the_check(tmp_path):
    fixture = tmp_path / "imports_requests.py"
    fixture.write_text("import os\n\n\ndef fetch():\n    import requests\n    return requests\n")
    assert foreign_imports([fixture], own_modules(SCRIPTS_DIR)) == [(str(fixture), "requests")]


def test_control_from_import_of_third_party_fails_the_check(tmp_path):
    fixture = tmp_path / "from_requests.py"
    fixture.write_text("from requests.adapters import HTTPAdapter\n")
    assert foreign_imports([fixture], own_modules(SCRIPTS_DIR)) == [
        (str(fixture), "requests.adapters")
    ]


def test_stdlib_and_own_imports_pass_the_check(tmp_path):
    fixture = tmp_path / "fine.py"
    fixture.write_text(
        "import os, sys\nimport os.path\nfrom collections import abc\n"
        "import sqlite3\nimport names\nfrom runner import Runner\nfrom . import names as n\n"
    )
    assert foreign_imports([fixture], {"names", "runner"}) == []
