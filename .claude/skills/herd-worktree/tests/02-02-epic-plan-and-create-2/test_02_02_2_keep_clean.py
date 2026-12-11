"""Story 02-02 S2: `rewrite_config`, `keep_clean`, and the copy's untracked files.

Criteria:
- `rewrite_config` applies the rewrites `config.plan_changes` returns to
  `.env`, `.env.testing`, `phpunit.xml` and `phpunit.xml.dist`; whether each
  file is tracked or not; on a fixture whose tracked `phpunit.xml` and tracked
  `.env.testing` name MySQL databases and whose untracked `.env` is not
  git-ignored, `keep_clean` adds each copied untracked path to
  `.git/info/exclude` and runs `git update-index --skip-worktree` on each
  rewritten tracked file, so `git status --porcelain` in the copy is empty and
  `git commit -a --allow-empty -m x` records no rewritten file; with control:
  `create` with `keep_clean` removed from `STEPS` leaves
  `git status --porcelain` non-empty `[integration]`
- the copy's untracked files are exactly the copied ones:
  `git status --porcelain --ignored` in the copy, before `composer`, lists the
  copied `.env*`, `--copy` paths and SQLite files and nothing else, with a
  floor of `.env` present `[integration]`

The expected bytes of each rewritten file are the source file with
`plan.gather(...).changes` (which come from `config.plan_changes`) applied by
`envfile.rewrite` or `phpunit_xml.rewrite`. Skip-worktree is read back with
`git ls-files -v` (tag `S`); the exclude entries with `git check-ignore -v`,
on paths no `.gitignore` in the copy ignores (`.env`, `.env.local`, `notes/`).
"Before `composer`" is run by setting `create.STEPS` to the steps before
`composer`. The fixtures hold no SQLite file.

Interfaces: see create_fixture_02_02_2.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import (  # noqa: E402
    DERIVED_DATABASES,
    add_notes,
    add_storage,
    add_tracked_env_testing,
    create_module,
    expected_copy_text,
    gather,
    git,
    ignore_source,
    keep_steps,
    make_layout,
    porcelain,
    read_text,
    run_create,
    skip_worktree_files,
    steps_before,
    use_untracked_phpunit,
)

EXCLUDE = ".git/info/exclude"


@pytest.fixture
def layout(tmp_path, monkeypatch):
    return make_layout(tmp_path, monkeypatch)


@pytest.fixture
def tracked_layout(layout):
    """Tracked `phpunit.xml` and `.env.testing` naming MySQL; untracked `.env`, not ignored."""
    add_tracked_env_testing(layout)
    return layout


def _assert_rewritten(layout, changes, files):
    for file_name in files:
        assert changes.get(file_name), f"the fixture's {file_name} has no rewrite"
        source_text = read_text(layout.src / file_name)
        expected = expected_copy_text(file_name, source_text, changes[file_name])
        assert read_text(layout.copy / file_name) == expected, f"{file_name} was not rewritten as planned"


def test_fixture_names_mysql_databases_in_tracked_files(tracked_layout):
    """Floor for the fixture: both tracked files carry a database rewrite."""
    changes = gather(tracked_layout).changes
    assert changes[".env.testing"]["DB_DATABASE"] == DERIVED_DATABASES["ankor_testing"]
    assert changes["phpunit.xml"]["DB_DATABASE"] == DERIVED_DATABASES["ankor_testing"]
    assert changes[".env"]["DB_DATABASE"] == DERIVED_DATABASES["ankor"]
    assert ignore_source(tracked_layout.src, ".env") is None, "the source's .env is git-ignored"
    assert ".env.testing" in git(tracked_layout.src, "ls-files").split()
    assert "phpunit.xml" in git(tracked_layout.src, "ls-files").split()


def test_tracked_files_rewritten_and_copy_stays_clean(tracked_layout, capsys):
    layout = tracked_layout
    changes = gather(layout).changes
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out

    _assert_rewritten(layout, changes, (".env", ".env.testing", "phpunit.xml"))
    assert porcelain(layout.copy) == [], "git status --porcelain in the copy is not empty"
    assert skip_worktree_files(layout.copy) == [".env.testing", "phpunit.xml"]
    assert ignore_source(layout.copy, ".env") == EXCLUDE

    git(layout.copy, "commit", "-q", "-a", "--allow-empty", "--no-verify", "-m", "x")
    committed = [line for line in git(layout.copy, "show", "--name-only", "--format=", "HEAD").splitlines() if line]
    assert committed == [], f"git commit -a recorded {committed}"


def test_without_keep_clean_the_copy_is_dirty(tracked_layout, capsys, monkeypatch):
    """Control: the same fixture with `keep_clean` removed from STEPS."""
    layout = tracked_layout
    create = create_module()
    keep_steps(monkeypatch, create, lambda name: name != "keep_clean")
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out
    status = porcelain(layout.copy)
    assert status != []
    for line in (" M phpunit.xml", " M .env.testing", "?? .env"):
        assert line in status, f"{line!r} missing from {status}"


def test_untracked_config_files_rewritten_and_copy_stays_clean(layout, capsys):
    """Untracked `.env`, `.env.testing`, `phpunit.xml`; tracked `phpunit.xml.dist`."""
    use_untracked_phpunit(layout)
    changes = gather(layout).changes
    code, out, _ = run_create(layout, capsys)
    assert code == 0, out
    _assert_rewritten(layout, changes, (".env", ".env.testing", "phpunit.xml", "phpunit.xml.dist"))
    assert porcelain(layout.copy) == []
    assert skip_worktree_files(layout.copy) == ["phpunit.xml.dist"]
    for rel in (".env", ".env.testing"):
        assert ignore_source(layout.copy, rel) == EXCLUDE, f"{rel} is not in the copy's {EXCLUDE}"


def test_copy_paths_are_added_to_exclude(layout, capsys):
    add_notes(layout)
    code, out, _ = run_create(layout, capsys, copies=[".env.local", "notes"])
    assert code == 0, out
    for rel in (".env", ".env.local", "notes/todo.md", "notes/deep/idea.md"):
        assert ignore_source(layout.copy, rel) == EXCLUDE, f"{rel} is not excluded by {EXCLUDE}"
    assert porcelain(layout.copy) == []


def _under(path, copied):
    path = path.rstrip("/")
    return any(path == c or path.startswith(c + "/") for c in copied)


def test_untracked_files_are_exactly_the_copied_ones(layout, capsys, monkeypatch):
    add_storage(layout)
    add_notes(layout)
    create = create_module()
    steps_before(monkeypatch, create, "composer")
    copies = ["storage/app", "notes", ".env.local"]
    code, out, _ = run_create(layout, capsys, copies=copies)
    assert code == 0, out

    copied = [".env"] + copies
    status = porcelain(layout.copy, "--ignored")
    assert "!! .env" in status, f"floor: .env not listed in {status}"
    others = [line for line in status if not (line.startswith("!! ") and _under(line[3:], copied))]
    assert others == [], f"untracked or changed paths besides the copied ones: {others}"
    for path in copied:
        assert any(_under(line[3:], [path]) for line in status), f"{path} is not listed"
