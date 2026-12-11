"""Shared helpers for the Story 02-03 S1 tests (`copies.find` and `status`). Not a test module.

Builds on 02-02's `create` fixture (create_fixture_02_02_2.make_layout): a real
git source at tmp_path/work/ankor on `main`, untracked `.env` naming MySQL
`ankor` (APP_URL http://ankor.test), tracked `phpunit.xml` naming MySQL
`ankor_testing`, a parked Herd parent, git config shut out. Copies are made
by the real `create` (`herd_worktree.main(["create", ...])`); git and cp run
for real, MySQL, Herd and npm are faked by `StatusServer`.

Interfaces every S1 test module fixes (the story leaves them open):

- `copies.find(source_dir, runner)` (scripts/copies.py) takes the source's
  path as a str and a Runner, and returns a sequence of objects, one per
  copy, each with the attributes `path` (the copy's directory: an absolute
  path, str or os.PathLike; compared after `os.path.realpath`) and `slug`
  (str: the copy's directory name with `{source dir name}-` removed). The
  order is not fixed.

- `status` is entered as `herd_worktree.main(status_argv(layout),
  runner=fake)`: `status`, `--source`, `--herd-config-dir`,
  `--nvm-dir`. It prints on stdout, for each copy, one block:

      slug: {slug}
        path: {absolute path of the copy's directory}
        url: {the APP_URL value in the copy's own .env}
        branch: {the copy's current branch}
        cloned from: {what `{slug}@{upstream}` resolves to, e.g. origin/main}
        unmerged: {git rev-list --count {slug}@{upstream}..{slug}, after git fetch origin}
        tree: clean | dirty
        database {derived name}: present | absent | unknown

  A block starts at its `slug:` line and runs to the next `slug:` line or
  the end. Each field line is `{label}: {value}`, one space after the colon,
  and may be indented by any whitespace; there is one `database` line per
  database derived from the slug and the source configuration. Lines of any
  other form (headings, blank lines) are ignored, as is anything before the
  first `slug:` line. The exit code is not fixed by these tests.

- MySQL is reached only through the runner (AD3). `StatusServer` answers
  `SHOW DATABASES` (the criterion's source of presence), also
  `SHOW DATABASES LIKE '…'` and a `SELECT … FROM information_schema.SCHEMATA`
  naming schemas in quotes, from `layout.databases`. With `mysql_down` set,
  every `mysql` call exits 1 with the client's connection error, as when the
  server cannot be reached.
"""

import importlib
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS_DIR = HERE.parent
for _p in (
    TESTS_DIR.parent / "scripts",
    TESTS_DIR,
    TESTS_DIR / "02-02-epic-plan-and-create-1",
    TESTS_DIR / "02-02-epic-plan-and-create-2",
    TESTS_DIR / "02-02-epic-plan-and-create-3",
    HERE,
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from clone_fixture_02_02_3 import CloneServer  # noqa: E402
from create_fixture_02_02_2 import (  # noqa: E402,F401
    COPY_NAME,
    DESCRIPTION,
    SLUG,
    commit,
    create_argv,
    git,
    make_layout,
    porcelain,
    write,
)
from fakes import FakeRunner  # noqa: E402
from plan_fixture_02_02_1 import skips_column_names  # noqa: E402
from runner import Result  # noqa: E402

# The second copy's description and the names it derives (FR1).
TAX_DESCRIPTION = "Tax report"
TAX_SLUG = "tax-report"
TAX_COPY_NAME = "ankor-tax-report"
TAX_URL = "http://ankor-tax-report.test"

# The source's two MySQL databases (.env: ankor; phpunit.xml: ankor_testing).
SOURCE_DATABASES = ("ankor", "ankor_testing")


def derived_databases(slug):
    """`{db}_{slug_underscored}` for each source database (FR1)."""
    suffix = slug.replace("-", "_")
    return [f"{db}_{suffix}" for db in SOURCE_DATABASES]


CONNECT_ERROR = "ERROR 2003 (HY000): Can't connect to MySQL server on '127.0.0.1:3306' (61)\n"


class StatusServer(CloneServer):
    """CloneServer that also answers presence queries, and can be made unreachable."""

    def __init__(self, layout):
        super().__init__(layout)
        self.mysql_down = False

    def run(self, argv, cwd, env=None):
        argv = list(argv)
        if self.mysql_down and argv and os.path.basename(argv[0]) in ("mysql", "mysqldump"):
            FakeRunner.run(self, argv, cwd, env)  # logged and checked as any call
            return Result(1, "", CONNECT_ERROR)
        return super().run(argv, cwd, env)

    def pipe(self, argv1, argv2, cwd, env=None):
        if self.mysql_down:
            FakeRunner.pipe(self, argv1, argv2, cwd, env)
            return Result(1, "", CONNECT_ERROR)
        return super().pipe(argv1, argv2, cwd, env)

    def _answer(self, sql, argv):
        text = sql.strip().rstrip(";").strip()
        upper = text.upper()
        header = not skips_column_names(argv)
        like = re.fullmatch(r"SHOW\s+DATABASES\s+LIKE\s+'((?:[^'\\]|\\.|'')*)'", text, re.I)
        if like:
            pattern = _like_regex(like.group(1))
            rows = [db for db in self.layout.databases if pattern.fullmatch(db)]
            return _rows("Database", rows, header)
        if (
            upper.startswith("SELECT")
            and "SCHEMATA" in upper
            and "DEFAULT_CHARACTER_SET_NAME" not in upper
            and "DEFAULT_COLLATION_NAME" not in upper
        ):
            named = [n.replace("''", "'") for n in re.findall(r"'((?:[^'\\]|\\.|'')*)'", text)]
            named += re.findall(r'"([^"]*)"', text)
            if named:
                rows = [db for db in self.layout.databases if db in named]
            else:
                rows = list(self.layout.databases)
            return _rows("SCHEMA_NAME", rows, header)
        return super()._answer(sql, argv)


def _like_regex(pattern):
    out = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\" and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        if ch == "%":
            out.append(".*")
        elif ch == "_":
            out.append(".")
        else:
            out.append(re.escape(ch))
        i += 1
    return re.compile("".join(out), re.S)


def _rows(head, rows, header):
    lines = ([head] if header else []) + list(rows)
    return Result(0, "".join(line + "\n" for line in lines), "")


# --- making copies ---------------------------------------------------------------


def make_copy(layout, runner, description=DESCRIPTION):
    """Run the real `create` for `description`; return the copy's directory."""
    herd_worktree = importlib.import_module("herd_worktree")
    argv = create_argv(layout)
    argv[argv.index("--description") + 1] = description
    code = herd_worktree.main(argv, runner=runner)
    assert code == 0, f"fixture: create {description!r} failed with exit {code}"
    slug = re.sub(r"[^a-z0-9]+", "-", description.lower()).strip("-")
    copy = layout.work / f"{layout.src.name}-{slug}"
    assert copy.is_dir(), f"fixture: create did not make {copy}"
    assert porcelain(copy) == [], "fixture: a fresh copy must start with a clean tree"
    return copy


def add_unrelated_clone(layout, name="ankor-other"):
    """A sibling `{source dir}-other` cloned from a different repository."""
    other = layout.elsewhere / "other-app"
    if not (other / ".git").exists():
        write(other / "README.md", "another app\n")
        git(other, "init", "-q", "-b", "main")
        commit(other, "other", "README.md")
    git(layout.work, "clone", "-q", str(other), name)
    return layout.work / name


def add_plain_sibling(layout, name="ankor-notes"):
    """A sibling `{source dir}-notes` directory that is not a git repository."""
    write(layout.work / name / "todo.md", "- notes beside the app\n")
    return layout.work / name


def add_symlinked_clone(layout, name="ankor-linked"):
    """A clone of the source whose `origin` is a symlink to the source."""
    links = layout.root / "links"
    links.mkdir(exist_ok=True)
    link = links / "ankor"
    os.symlink(str(layout.src), str(link))
    git(layout.work, "clone", "-q", str(link), name)
    clone = layout.work / name
    url = git(clone, "config", "--get", "remote.origin.url").strip()
    assert url == str(link), f"fixture: origin should be the symlinked path, got {url!r}"
    assert os.path.realpath(url) == os.path.realpath(str(layout.src))
    return clone


def two_new_commits(copy):
    write(copy / "export" / "one.txt", "first change\n")
    commit(copy, "first change", "export/one.txt")
    write(copy / "export" / "two.txt", "second change\n")
    commit(copy, "second change", "export/two.txt")


def set_copy_app_url(copy, url):
    """Change APP_URL in the copy's own `.env` to `url`."""
    path = copy / ".env"
    text = path.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("APP_URL=")]
    assert len(lines) == 1, "fixture: the copy's .env must hold one APP_URL line"
    path.write_text(text.replace(lines[0], f"APP_URL={url}"), encoding="utf-8")


# --- running status and reading its output -----------------------------------------


def status_argv(layout):
    return [
        "status",
        "--source",
        str(layout.src),
        "--herd-config-dir",
        str(layout.herd),
        "--nvm-dir",
        str(layout.nvm),
    ]


def run_status(layout, capsys, runner):
    """Run `status`; return (exit code, stdout, stderr)."""
    herd_worktree = importlib.import_module("herd_worktree")
    capsys.readouterr()
    code = herd_worktree.main(status_argv(layout), runner=runner)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


_SLUG = re.compile(r"slug: (\S+)")
_FIELD = re.compile(r"(path|url|branch|cloned from|unmerged|tree): (.*)")
_DATABASE = re.compile(r"database (\S+): (present|absent|unknown)")


def parse_status(out):
    """The blocks of `status` output: a list of (slug, fields) in printed order.

    `fields` maps each label to its value (stripped), and `databases` to a dict
    of derived name -> present/absent/unknown. A label printed twice in one
    block is kept as a list, so a test comparing it to one value fails.
    """
    blocks = []
    current = None
    for raw in out.splitlines():
        line = raw.strip()
        match = _SLUG.fullmatch(line)
        if match:
            current = {"databases": {}}
            blocks.append((match.group(1), current))
            continue
        if current is None:
            continue
        match = _FIELD.fullmatch(line)
        if match:
            label, value = match.group(1), match.group(2).strip()
            if label in current:
                previous = current[label]
                current[label] = (previous if isinstance(previous, list) else [previous]) + [value]
            else:
                current[label] = value
            continue
        match = _DATABASE.fullmatch(line)
        if match:
            current["databases"][match.group(1)] = match.group(2)
    return blocks


def blocks_by_slug(out):
    blocks = parse_status(out)
    slugs = [slug for slug, _ in blocks]
    assert len(slugs) == len(set(slugs)), f"status printed a copy twice: {slugs!r}\n{out}"
    return dict(blocks)


def real(path):
    return os.path.realpath(os.fspath(path))


def found_pairs(result):
    """(real path, slug) for each copy `copies.find` returned."""
    return sorted((real(copy.path), copy.slug) for copy in result)

