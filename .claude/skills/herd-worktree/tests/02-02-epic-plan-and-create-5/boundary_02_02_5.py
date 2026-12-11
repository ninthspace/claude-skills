"""The NFR4 write-boundary check, shared by 02-02 S5 and 02-03 S3. Not a test module.

NFR4: the script writes only inside the copy's directory, plus the databases
it derives and Herd's own state through `herd` commands.

Interface:

    before = take_snapshot(layout)          # after arranging, before the run
    ... run `create` or `destroy` with a FakeRunner `runner` ...
    found = violations(layout, before, runner.calls)
    assert found == [], found               # or assert_within_copy(...)

`layout` needs `root` (the fixture's whole tree, tmp_path), `src` (the
source) and `copy` (the copy's directory, whether or not it exists yet).
The copy's parent is `os.path.dirname(layout.copy)`; the copy's site name is
its directory name. `derived_databases` defaults to the fixture's derived
names (plan_fixture_02_02_1).

What counts as a violation:

1. The file system. Every path under `layout.root` except the copy's
   directory and what is under it is compared before and after the run: an
   entry added or removed, a file whose bytes or mtime changed, a symlink
   whose target or mtime changed. So the copy's parent gains (or, for
   `destroy`, loses) only the copy's directory, and every file under the
   source keeps its contents and mtime. The source's `.git` is included:
   the read-only git commands `create` may run in the source (`git
   --no-optional-locks status`, `git ls-files`, `git rev-parse`) and a local
   `git clone` of it change no file there (checked on this machine), while a
   plain `git status` that refreshes `.git/index` is a write to the source
   and fails the check. Herd's fixture tree, nvm's and the rest of
   `layout.root` are outside the copy too, so a direct write to Herd's
   config (not through `herd`) fails it.

   One exemption (Story 5 criterion 2, amended 2026-12-11): the `-shm` file
   of a SQLite database the source app holds open, whose shared-memory read
   marks SQLite's reader updates when the database is read. A file `X-shm`
   whose bytes changed passes only when all of these hold: its mtime is
   unchanged; `X` is a file beginning with SQLite's header (the 16 bytes
   `SQLite format 3` and a NUL) both before and after; and `X-wal` is a
   file both before and after (an open WAL database). A `-shm` added, removed or with its mtime
   changed, a `-shm` beside anything else, and every other file, still fail.
2. The runner's log. A read-only call (git's read-only subcommands, `mysql`
   running only `SHOW DATABASES` / `SELECT`, as Story 2's `write_calls`
   classifies them) may run with any cwd, the source's included. Every other
   call must keep to the copy:
   - `herd …` (every subcommand: `link`, `secure`, `isolate`, `composer`,
     `php`, `unlink`, …, since Herd acts on its working directory): cwd is
     the copy itself. One exception, for `destroy` (02-03): once the copy's
     directory is gone (it does not exist when the check runs), an undo call
     (`herd unlink`, `herd unsecure`, `herd unisolate`) may run with cwd the
     copy's parent if it names the copy's site, as an operand or as
     `--site={site}` / `--site {site}`. Any other cwd, or no cwd, fails;
   - `mysql` with write statements: every such statement names, in
     backticks (FR7), only derived databases, and names at least one;
   - a pipe `mysqldump … | mysql …`: the consumer targets only derived
     databases (`--database=X`, `-D X`, `-DX` or a positional name);
   - `git clone`: its destination (last operand, against the call's cwd) is
     the copy or under it;
   - `cp`: cwd and destination (last operand) are the copy or under it;
   - anything else (`git` writes, `npm`, …): cwd is the copy or under it.
"""

import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (
    HERE.parent / "02-02-epic-plan-and-create-1",
    HERE.parent / "02-02-epic-plan-and-create-2",
    HERE.parent / "02-02-epic-plan-and-create-3",
    HERE,
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from create_fixture_02_02_2 import write_calls  # noqa: E402
from plan_fixture_02_02_1 import DERIVED_DATABASES, sql_of  # noqa: E402
from clone_fixture_02_02_3 import mysql_targets  # noqa: E402

_READ_SQL = (
    re.compile(r"SHOW\s+DATABASES", re.I),
    re.compile(r"SELECT\b.*", re.I | re.S),
)
_BACKTICKED = re.compile(r"`((?:[^`]|``)+)`")


def _real(path):
    return os.path.realpath(str(path))


def _same(path, other):
    return _real(path) == _real(other)


def _inside(path, directory):
    path, directory = _real(path), _real(directory)
    return path == directory or path.startswith(directory + os.sep)


def take_snapshot(layout):
    """Every path under `layout.root` outside the copy: a file's bytes and mtime,
    a link's target and mtime, a directory's presence."""
    copy = os.path.join(str(layout.copy))
    copy_real = _real(copy)
    seen = {}
    for dirpath, dirnames, filenames in os.walk(str(layout.root)):
        kept = []
        for name in dirnames:
            path = os.path.join(dirpath, name)
            if path == copy or _real(path) == copy_real:
                continue
            kept.append(name)
        dirnames[:] = kept
        for name in kept + filenames:
            path = os.path.join(dirpath, name)
            if path == copy:
                continue
            st = os.lstat(path)
            if os.path.islink(path):
                seen[path] = ("link", os.readlink(path), st.st_mtime_ns)
            elif os.path.isdir(path):
                seen[path] = ("dir",)
            else:
                with open(path, "rb") as fh:
                    seen[path] = ("file", fh.read(), st.st_mtime_ns)
    return seen


_SQLITE_HEADER = b"SQLite format 3\x00"


def _is_sqlite(entry):
    return entry is not None and entry[0] == "file" and entry[1].startswith(_SQLITE_HEADER)


def _read_marks_only(path, old, new, before, after):
    """True when `path` is the `-shm` of an open SQLite WAL database and only its bytes changed."""
    if not path.endswith("-shm") or old[2] != new[2]:
        return False
    database = path[: -len("-shm")]
    wal = database + "-wal"
    return all(
        _is_sqlite(snap.get(database)) and (snap.get(wal) or ("",))[0] == "file"
        for snap in (before, after)
    )


def file_violations(layout, before):
    after = take_snapshot(layout)
    found = []
    for path in sorted(set(before) | set(after)):
        old, new = before.get(path), after.get(path)
        if old is None:
            found.append(f"added outside the copy: {path}")
        elif new is None:
            found.append(f"removed outside the copy: {path}")
        elif old[0] != new[0]:
            found.append(f"changed kind outside the copy: {path}")
        elif old[0] == "file" and old[1] != new[1]:
            if not _read_marks_only(path, old, new, before, after):
                found.append(f"contents changed outside the copy: {path}")
        elif old[0] == "link" and old[1] != new[1]:
            found.append(f"link target changed outside the copy: {path}")
        elif old[0] in ("file", "link") and old[2] != new[2]:
            found.append(f"mtime changed outside the copy: {path}")
    return found


def _program(argv):
    return os.path.basename(argv[0]) if argv else ""


def _git_sub(argv):
    rest = list(argv[1:])
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] == "-c" else rest[1:]
    return rest[0] if rest else ""


def _last_operand(argv):
    operands = [a for a in argv[1:] if not a.startswith("-")]
    return operands[-1] if operands else None


_HERD_UNDO = ("unlink", "unsecure", "unisolate")


def _herd_sub(argv):
    rest = [a for a in argv[1:] if not a.startswith("-")]
    return rest[0] if rest else ""


def _names_site(argv, site):
    args = list(argv[2:])
    for i, arg in enumerate(args):
        if arg == site or arg == f"--site={site}":
            return True
        if arg == "--site" and i + 1 < len(args) and args[i + 1] == site:
            return True
    return False


def _herd_violation(layout, call):
    copy = str(layout.copy)
    argv = list(call.argv)
    if call.cwd is not None and _same(call.cwd, copy):
        return None
    if (
        call.cwd is not None
        and not os.path.lexists(copy)
        and _same(call.cwd, os.path.dirname(copy))
        and _herd_sub(argv) in _HERD_UNDO
        and _names_site(argv, os.path.basename(copy))
    ):
        return None
    return f"herd call run outside the copy: {argv!r} (cwd {call.cwd})"


def _resolve(cwd, arg):
    return os.path.join(cwd or "/", arg)


def _write_statements(argv):
    sql = sql_of(argv) or ""
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    return [s for s in statements if not any(p.fullmatch(s) for p in _READ_SQL)]


def call_violations(layout, calls, derived_databases=None):
    derived = set(DERIVED_DATABASES.values() if derived_databases is None else derived_databases)
    copy = layout.copy
    found = []
    for call in calls:
        if not write_calls([call]):
            continue  # read-only: any cwd
        argv = list(call.argv)
        name = _program(argv)
        if call.is_pipe:
            targets = mysql_targets(call.argv2) if _program(call.argv2) == "mysql" else []
            if not targets or any(t not in derived for t in targets):
                found.append(f"pipe writes outside the derived databases: {argv!r} | {call.argv2!r}")
            continue
        if name == "herd":
            problem = _herd_violation(layout, call)
            if problem:
                found.append(problem)
            continue
        if name == "mysql":
            statements = _write_statements(argv)
            for statement in statements:
                names = [n.replace("``", "`") for n in _BACKTICKED.findall(statement)]
                if not names or any(n not in derived for n in names):
                    found.append(f"mysql writes outside the derived databases: {statement!r}")
            if not statements:
                found.append(f"mysql call with no statement: {argv!r}")
            continue
        if name == "git" and _git_sub(argv) == "clone":
            target = _last_operand(argv)
            if target is None or not _inside(_resolve(call.cwd, target), copy):
                found.append(f"git clone outside the copy: {argv!r} (cwd {call.cwd})")
            continue
        if call.cwd is None or not _inside(call.cwd, copy):
            found.append(f"write command run outside the copy: {argv!r} (cwd {call.cwd})")
            continue
        if name == "cp":
            target = _last_operand(argv)
            if target is None or not _inside(_resolve(call.cwd, target), copy):
                found.append(f"cp writes outside the copy: {argv!r}")
    return found


def violations(layout, before, calls=(), derived_databases=None):
    """Every NFR4 violation of a run: file-system changes outside the copy, then log entries."""
    return file_violations(layout, before) + call_violations(layout, calls, derived_databases)


def assert_within_copy(layout, before, calls=(), derived_databases=None):
    found = violations(layout, before, calls, derived_databases)
    assert found == [], "writes outside the copy (NFR4):\n" + "\n".join(found)
