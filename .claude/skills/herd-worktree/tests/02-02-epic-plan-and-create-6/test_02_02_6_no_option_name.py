"""Story 02-02 S6 criterion 2: no file names the removed option.

Criterion:
- no module under .claude/skills/herd-worktree/scripts/ and no test or
  fixture under .claude/skills/herd-worktree/tests/ names the option's
  argparse destination or its command-line form, checked by a test that
  searches those files, with control: the same search over a file holding
  the command-line form fails `[unit]`

The two literals are built by concatenation (option_fixture_02_02_6), so this
folder never holds them. The search reads every file under the two
directories as bytes, fixtures of any kind included, and skips only
`__pycache__` directories, which hold compiled copies rather than modules,
tests or fixtures. The match is exact and case-sensitive.

Floor: the searched set holds the files the story names as passing the
option today, another script, a non-Python fixture, conftest.py and this
test module itself.
Control: the same search over a tmp_path tree holding a file with the
command-line form, and another with the destination, reports both; the same
tree without them reports nothing.
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from option_fixture_02_02_6 import DEST, NEEDLES, OPTION  # noqa: E402

SKILL_DIR = HERE.parents[1]
SCRIPTS = SKILL_DIR / "scripts"
TESTS = SKILL_DIR / "tests"


def searched_files(*roots):
    found = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(str(root)):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                found.append(Path(dirpath) / name)
    return sorted(found)


def naming_files(*roots):
    """(path relative to its root's parent, literal) for each file holding a literal."""
    hits = []
    for root in roots:
        for path in searched_files(root):
            data = path.read_bytes()
            for needle in NEEDLES:
                if needle.encode("utf-8") in data:
                    hits.append((str(path.relative_to(Path(root).parent)), needle))
    return hits


def test_no_script_test_or_fixture_names_the_option():
    assert naming_files(SCRIPTS, TESTS) == []


def test_floor_the_search_covers_the_files_that_passed_the_option():
    files = {p.resolve() for p in searched_files(SCRIPTS, TESTS)}
    for rel in (
        "scripts/herd_worktree.py",
        "scripts/create.py",
        "tests/02-02-epic-plan-and-create-2/create_fixture_02_02_2.py",
        "tests/02-02-epic-plan-and-create-4/install_fixture_02_02_4.py",
        "tests/02-02-epic-plan-and-create-4/test_02_02_4_composer.py",
        "tests/02-02-epic-plan-and-create-1/fixtures/02_02_1_ankor.env.example",
        "tests/conftest.py",
    ):
        assert (SKILL_DIR / rel).resolve() in files, rel
    assert Path(__file__).resolve() in files


def _tree(tmp_path, with_names):
    scripts = tmp_path / "scripts"
    tests = tmp_path / "tests" / "story"
    scripts.mkdir(parents=True)
    tests.mkdir(parents=True)
    (scripts / "cli.py").write_text(
        "parser.add_argument(%r)\n" % (OPTION if with_names else "--nvm-dir"), encoding="utf-8"
    )
    (tests / "layout_fixture.py").write_text(
        "layout.%s = root\n" % (DEST if with_names else "nvm_dir"), encoding="utf-8"
    )
    cache = tmp_path / "scripts" / "__pycache__"
    cache.mkdir()
    (cache / "cli.cpython-39.pyc").write_bytes(OPTION.encode("utf-8"))
    return tmp_path / "scripts", tmp_path / "tests"


def test_control_a_file_holding_the_option_fails_the_search(tmp_path):
    scripts, tests = _tree(tmp_path, with_names=True)
    hits = naming_files(scripts, tests)
    assert ("scripts/cli.py", OPTION) in hits
    assert (os.path.join("tests", "story", "layout_fixture.py"), DEST) in hits


def test_control_the_same_tree_without_the_names_passes(tmp_path):
    scripts, tests = _tree(tmp_path, with_names=False)
    assert naming_files(scripts, tests) == []
