"""Story 02-02 S1: `system.which` and `system.disk_free` are the only lookups.

Criterion: `system.which(name)` and `system.disk_free(path)` are the only
places the script calls `shutil.which` and `shutil.disk_usage`, so tests
replace them; `herd`, `git`, `mysql`, `mysqldump` and `npm` are checked with
`system.which`; PHP and Composer are not checked as files, since the copy runs
them through `herd php` and `herd composer` `[unit]`.

Interface these tests fix (the story leaves it open):
- `scripts/system.py` defines `which(name)`, returning what `shutil.which`
  returns (a path, or None when the program is not found), and
  `disk_free(path)`, returning the free bytes (`int`) `shutil.disk_usage`
  gives for `path`.
- The rest of the script calls them as `system.which(...)` and
  `system.disk_free(...)` (module attributes), so a test's
  `monkeypatch.setattr(system, "which", ...)` reaches every call.

The binaries `plan` checks, and that PHP and Composer are not checked, are
tested through `plan` in test_02_02_1_plan.py and test_02_02_1_plan_conflicts.py.
"""

import collections
import importlib
import re
import shutil
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = SKILL_DIR / "scripts"

_CALLS = (
    re.compile(r"\bshutil\s*\.\s*(which|disk_usage)\b"),
    re.compile(r"\bfrom\s+shutil\s+import\b[^\n]*\b(which|disk_usage)\b"),
)


def shutil_lookups(text):
    """Each `shutil.which`/`shutil.disk_usage` use in a module's text."""
    return [m.group(0) for pattern in _CALLS for m in pattern.finditer(text)]


def test_only_system_calls_shutil_which_and_disk_usage():
    files = sorted(SCRIPTS_DIR.rglob("*.py"))
    assert (SCRIPTS_DIR / "system.py") in files, "scripts/system.py does not exist"
    offenders = {}
    for path in files:
        if path.name == "system.py":
            continue
        found = shutil_lookups(path.read_text(encoding="utf-8"))
        if found:
            offenders[str(path.relative_to(SKILL_DIR))] = found
    assert offenders == {}


def test_scan_control_flags_a_direct_call():
    # Control: a module that calls shutil.which itself fails the scan.
    assert shutil_lookups("import shutil\npath = shutil.which('mysql')\n")
    assert shutil_lookups("from shutil import disk_usage\n")
    assert shutil_lookups("x = shutil.disk_usage('/')\n")


def test_which_returns_shutil_which_result(monkeypatch):
    system = importlib.import_module("system")
    asked = []

    def fake_which(name, *args, **kwargs):
        asked.append(name)
        return "/fixture/bin/" + name if name == "mysqldump" else None

    monkeypatch.setattr(shutil, "which", fake_which)
    assert system.which("mysqldump") == "/fixture/bin/mysqldump"
    assert system.which("npm") is None
    assert asked == ["mysqldump", "npm"]


def test_disk_free_returns_free_bytes_of_the_path(monkeypatch, tmp_path):
    system = importlib.import_module("system")
    usage = collections.namedtuple("usage", "total used free")
    asked = []

    def fake_disk_usage(path):
        asked.append(str(path))
        return usage(1000 * 1024 ** 3, 600 * 1024 ** 3, 400 * 1024 ** 3)

    monkeypatch.setattr(shutil, "disk_usage", fake_disk_usage)
    assert system.disk_free(str(tmp_path)) == 400 * 1024 ** 3
    assert asked == [str(tmp_path)]
