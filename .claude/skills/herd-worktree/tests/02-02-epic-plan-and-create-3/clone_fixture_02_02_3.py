"""Shared helpers for the Story 02-02 S3 tests (clone databases). Not a test module.

Builds on Story 2's `create` fixture (create_fixture_02_02_2.make_layout):
a real git source at tmp_path/work/ankor on `main`, untracked `.env` naming
MySQL `ankor` (DB_HOST=localhost, the fixture password), tracked
`phpunit.xml` naming MySQL `ankor_testing`, a parked Herd parent.

Interfaces every S3 test module fixes (the story leaves them open):

- `create` is entered as `herd_worktree.main(create_argv(layout) + extra,
  runner=fake)`; `--schema-only DB` (repeatable, the source database's name)
  is passed on that command line.
- MySQL is reached only through the runner (AD3). `CloneServer` is Story 2's
  `CreateServer` with a character set and collation per source database: a
  `mysql` statement is recognised as the character-set lookup when it is a
  SELECT reading `information_schema.SCHEMATA` and naming
  `DEFAULT_CHARACTER_SET_NAME` or `DEFAULT_COLLATION_NAME`; it is answered the
  way Herd's mysql 8.4.13 prints it under `--batch --skip-column-names`
  (probed): one tab-separated row per named schema that exists, the columns
  in the select list's order, no row for a schema that does not exist. It
  may name one database or several.
- Every SQL statement is the `-e`/`--execute` text of a `mysql` call, split
  on `;`. A `CREATE DATABASE` is recognised as
  ``CREATE DATABASE [IF NOT EXISTS] `{name}` …``.
- A load is a `Runner.pipe` call whose producer is `mysqldump` and whose
  consumer is `mysql` (programs compared by basename). The database a
  `mysqldump` dumps is its one positional argument; the database a `mysql`
  call targets is `--database=X`, `-D X`, `-DX`, or its one positional
  argument (option values of `-e`/`--execute`/`-D` are not positional).
  `mysql.client` gives every option as one `--name=value` element.
- A dump failure is scripted in the fake: the pipe returns what
  `Runner.pipe` returns when the producer exits 1 and the consumer exits 0
  (exit code 1, the producer's stderr).
- SQLite: the source file is found from each config file's effective
  `DB_DATABASE` when its effective `DB_CONNECTION` is `sqlite`: an absolute
  path is taken as is, a relative one relative to the source directory, and
  an unset one is Laravel's default `database/database.sqlite`. A file is
  "inside the source" when its real path is under the source's real path,
  and "untracked" when `git ls-files` in the source does not list it (an
  ignored file is untracked). Untracked SQLite files sit under a pattern the
  source ignores (ankor's real `database/.gitignore`, `*.sqlite*`, or the
  source's own `.git/info/exclude`), so the source stays clean for `create`'s
  preconditions. The copy is made in-process with
  `sqlite3.Connection.backup()`; the step reaches `sqlite3.connect` through
  the `sqlite3` module at call time, so a test that replaces
  `sqlite3.connect` sees every connection the step opens.
"""

import importlib
import os
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORY2_DIR = HERE.parent / "02-02-epic-plan-and-create-2"
for _p in (STORY2_DIR, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from create_fixture_02_02_2 import (  # noqa: E402,F401
    DERIVED_DATABASES,
    FIXTURE_PASSWORD,
    CreateServer,
    _named,
    add_source_exclude,
    commit,
    create_argv,
    env_testing_text,
    git,
    make_layout,
    phpunit_text,
    secrets_in,
    sql_of,
    write,
)
from plan_fixture_02_02_1 import env_settings, env_text, replaced  # noqa: E402,F401
from runner import Result  # noqa: E402

FIXTURES = HERE / "fixtures"

DEFAULT_CHARSET = ("utf8mb4", "utf8mb4_unicode_ci")

# ankor's .env.example database block, kept as is for a SQLite source.
ANKOR_SQLITE_BLOCK = (
    "DB_CONNECTION=sqlite\n"
    "# DB_HOST=127.0.0.1\n"
    "# DB_PORT=3306\n"
    "# DB_DATABASE=laravel\n"
    "# DB_USERNAME=root\n"
    "# DB_PASSWORD=\n"
)

DUMP_OPTIONS = (
    "--single-transaction",
    "--routines",
    "--triggers",
    "--no-tablespaces",
    "--column-statistics=0",
    "--set-gtid-purged=OFF",
)

DUMP_ERROR = "mysqldump: Got error: 2013: Lost connection to MySQL server during query when dumping table `invoices` at row: 1200\n"


# --- the fake server -----------------------------------------------------------


class CloneServer(CreateServer):
    """CreateServer with a character set and collation per database, and dump failures.

    `charsets` maps a source database to (character set, collation);
    `fail_dumps` holds the databases whose dump exits 1 (the load exits 0),
    or `ALL` for every dump.
    """

    ALL = object()

    def __init__(self, layout, charsets=None, fail_dumps=()):
        super().__init__(layout)
        self.charsets = dict(charsets or {})
        self.fail_dumps = fail_dumps

    def _answer(self, sql, argv):
        text = sql.strip().rstrip(";").strip()
        upper = text.upper()
        if (
            upper.startswith("SELECT")
            and "SCHEMATA" in upper
            and ("DEFAULT_CHARACTER_SET_NAME" in upper or "DEFAULT_COLLATION_NAME" in upper)
        ):
            select_list = upper.split("FROM", 1)[0]
            columns = sorted(
                (select_list.find(col), col)
                for col in ("SCHEMA_NAME", "DEFAULT_CHARACTER_SET_NAME", "DEFAULT_COLLATION_NAME")
                if col in select_list
            )
            named = _named(text, self.layout.databases) or list(self.layout.databases)
            rows = []
            for db in named:
                charset, collation = self.charsets.get(db, DEFAULT_CHARSET)
                value = {
                    "SCHEMA_NAME": db,
                    "DEFAULT_CHARACTER_SET_NAME": charset,
                    "DEFAULT_COLLATION_NAME": collation,
                }
                rows.append("\t".join(value[col] for _, col in columns))
            return Result(0, "".join(row + "\n" for row in rows), "")
        return super()._answer(sql, argv)

    def pipe(self, argv1, argv2, cwd, env=None):
        result = super().pipe(argv1, argv2, cwd, env)
        if program(argv1) == "mysqldump":
            dumped = dump_database(argv1)
            if self.fail_dumps is CloneServer.ALL or dumped in self.fail_dumps:
                return Result(1, "", DUMP_ERROR)
        return result


# --- running create ------------------------------------------------------------


def run_create(layout, capsys, runner, extra=()):
    herd_worktree = importlib.import_module("herd_worktree")
    capsys.readouterr()
    code = herd_worktree.main(create_argv(layout) + list(extra), runner=runner)
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert secrets_in(out) == [], "a fixture secret appears in create's output"
    return code, out


# --- reading the log -----------------------------------------------------------


def program(argv):
    return os.path.basename(argv[0]) if argv else ""


_VALUE_OPTIONS = ("-e", "--execute", "-D", "--database")


def positionals(argv):
    """The arguments of a client argv that are neither options nor option values."""
    found = []
    args = list(argv[1:])
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in _VALUE_OPTIONS:
            i += 2
            continue
        if arg.startswith("-"):
            i += 1
            continue
        found.append(arg)
        i += 1
    return found


def mysql_targets(argv):
    """The databases a `mysql` argv selects: `--database=X`, `-D X`, `-DX`, or positional."""
    found = []
    args = list(argv[1:])
    for i, arg in enumerate(args):
        if arg.startswith("--database="):
            found.append(arg[len("--database="):])
        elif arg in ("-D", "--database") and i + 1 < len(args):
            found.append(args[i + 1])
        elif re.fullmatch(r"-D\S+", arg):
            found.append(arg[2:])
    return found + positionals(argv)


def dump_database(argv):
    found = positionals(argv)
    return found[0] if len(found) == 1 else None


def loads(calls):
    """Each pipe whose producer is `mysqldump` and whose consumer is `mysql`."""
    return [
        c
        for c in calls
        if c.is_pipe and program(c.argv) == "mysqldump" and program(c.argv2) == "mysql"
    ]


def mysql_runs(calls):
    return [c for c in calls if not c.is_pipe and program(c.argv) == "mysql"]


def statements(call):
    sql = sql_of(call.argv) or ""
    return [s.strip() for s in sql.split(";") if s.strip()]


def all_statements(calls):
    """(call index, statement) for every SQL statement a `mysql` call ran."""
    found = []
    for index, call in enumerate(calls):
        if not call.is_pipe and program(call.argv) == "mysql":
            for statement in statements(call):
                found.append((index, statement))
    return found


def create_database_re(name):
    return re.compile(
        r"^\s*CREATE\s+DATABASE\s+(?:IF\s+NOT\s+EXISTS\s+)?`" + re.escape(name) + r"`(?:\s|$)",
        re.I,
    )


def creates(calls):
    """(call index, statement) for each CREATE DATABASE statement."""
    return [(i, s) for i, s in all_statements(calls) if re.match(r"^\s*CREATE\s+DATABASE\b", s, re.I)]


def charset_lookups(calls, db):
    """Call indexes of SELECTs on information_schema.SCHEMATA naming `db` with its charset columns."""
    found = []
    for index, statement in all_statements(calls):
        upper = statement.upper()
        if (
            upper.startswith("SELECT")
            and re.search(r"INFORMATION_SCHEMA`?\s*\.\s*`?SCHEMATA\b", upper)
            and "DEFAULT_CHARACTER_SET_NAME" in upper
            and "DEFAULT_COLLATION_NAME" in upper
            and db in _named(statement, [db])
        ):
            found.append(index)
    return found


def names_charset(statement, charset, collation):
    q = r"[`'\"]?"
    cs = re.search(
        r"(?:DEFAULT\s+)?(?:CHARACTER\s+SET|CHARSET)\s*=?\s*" + q + re.escape(charset) + q + r"(?!\w)",
        statement,
        re.I,
    )
    col = re.search(
        r"(?:DEFAULT\s+)?COLLATE\s*=?\s*" + q + re.escape(collation) + q + r"(?!\w)",
        statement,
        re.I,
    )
    return bool(cs) and bool(col)


# --- source fixtures -----------------------------------------------------------


def commit_phpunit(layout, text):
    write(layout.src / "phpunit.xml", text)
    commit(layout.src, "phpunit", "phpunit.xml")


def write_env(layout, db_block):
    write(layout.src / ".env", env_text(db_block=db_block))


def mysql_block(database, host="localhost"):
    return (
        "DB_CONNECTION=mysql\n"
        f"DB_HOST={host}\n"
        "DB_PORT=3306\n"
        f"DB_DATABASE={database}\n"
        "DB_USERNAME=root\n"
        f"DB_PASSWORD={FIXTURE_PASSWORD}\n"
    )


def add_database_gitignore(layout):
    """ankor's real `database/.gitignore` (`*.sqlite*`), tracked."""
    path = layout.src / "database" / ".gitignore"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((FIXTURES / "02_02_3_ankor.database.gitignore").read_bytes())
    commit(layout.src, "database", "database/.gitignore")


def sqlite_source(layout, db_block):
    """A SQLite source: `.env` with `db_block`, ankor's real phpunit.xml (`:memory:`)."""
    commit_phpunit(layout, phpunit_text(database=":memory:", connection="sqlite"))
    add_database_gitignore(layout)
    write_env(layout, db_block)


ROWS = [(i, f"invoice {i:03d}") for i in range(1, 51)]


def fill(path, rows=ROWS, wal=False):
    """Create a SQLite database at `path` with table `t` holding `rows`.

    With `wal`, the connection is left open in WAL mode with automatic
    checkpoints off, so the committed rows sit in the `-wal` file; the open
    connection is returned and the caller closes it. Otherwise it is closed.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    if wal:
        mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        assert mode.lower() == "wal"
        conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, label TEXT NOT NULL)")
    conn.executemany("INSERT INTO t (id, label) VALUES (?, ?)", rows)
    conn.commit()
    if wal:
        return conn
    conn.close()
    return None


def rows_in(path):
    """The rows of table `t` in the database file at `path`, or None when it has no such table."""
    conn = sqlite3.connect(str(path))
    try:
        return conn.execute("SELECT id, label FROM t ORDER BY id").fetchall()
    except sqlite3.DatabaseError:
        return None
    finally:
        conn.close()


def real(path):
    return os.path.realpath(str(path))


class BackupSpy:
    """Records each `Connection.backup()` as (source file, target file), by real path.

    Installed by replacing `sqlite3.connect` with one that gives every
    connection a recording `Connection` subclass as its factory.
    """

    def __init__(self, monkeypatch):
        self.backups = []
        spy = self
        real_connect = sqlite3.connect

        class SpyConnection(sqlite3.Connection):
            def backup(self, target, *args, **kwargs):
                spy.backups.append((_main_file(self), _main_file(target)))
                return super().backup(target, *args, **kwargs)

        def connect(*args, **kwargs):
            kwargs.setdefault("factory", SpyConnection)
            return real_connect(*args, **kwargs)

        monkeypatch.setattr(sqlite3, "connect", connect)


def _main_file(conn):
    for _, name, path in conn.execute("PRAGMA database_list").fetchall():
        if name == "main":
            return real(path) if path else ""
    return ""


def tree_names(root):
    found = []
    for _, dirnames, filenames in os.walk(str(root)):
        found.extend(dirnames + filenames)
    return found
