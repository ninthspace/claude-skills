"""Shared helpers for the Story 02-02 S1 tests. Not a test module.

What it builds, all under a test's tmp_path:

    work/ankor/                the source: a real git repository on branch main
      artisan, .gitignore      tracked
      .env.example             tracked, a byte copy of ankor's
      phpunit.xml              tracked, ankor's with DB_CONNECTION=mysql and
                               DB_DATABASE=ankor_testing
      config/cache.php         tracked, ankor's with its prefix set as a literal
      config/app.php           tracked
      package.json, .nvmrc     tracked (.nvmrc holds `24`)
      vendor/autoload.php      ignored by .gitignore
      .env                     untracked, not ignored: ankor's .env.example with
                               APP_NAME=Ankor, APP_URL=http://ankor.test and a
                               MySQL block (DB_HOST=localhost, DB_DATABASE=ankor,
                               DB_PASSWORD=the fixture password)
      .env.local               untracked, not ignored
    herd/                      Herd's valet config dir: config.json (tld `test`,
                               `work/` parked), Sites/, Certificates/, Nginx/
    nvm/versions/node/v24.22.2/bin/
    services/mysql/            the directory `SELECT @@datadir` answers

Git runs with the user's global and system config and global excludes file
shut out (the environment variables set by `isolate_git`), so a personal
`core.excludesFile` cannot hide `config/.env.x` from `git status`.

`MysqlServer` is a FakeRunner that answers the `mysql` client's
`SHOW DATABASES`, `SELECT @@datadir` and `information_schema` queries the way
the real client prints them (tab-separated rows, a header line unless
`-N`/`--skip-column-names` is given), for whatever query shape the code uses.
"""

import json
import os
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests", HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from fakes import FIXTURE_DB_URL, FIXTURE_PASSWORD, FakeRunner  # noqa: E402
from runner import Result  # noqa: E402

FIXTURES = HERE / "fixtures"

DESCRIPTION = "Invoice export"
SLUG = "invoice-export"
COPY_NAME = "ankor-invoice-export"
COPY_APP_NAME = "Ankor invoice-export"
COPY_URL = "http://ankor-invoice-export.test"
SOURCE_DATABASES = ("ankor", "ankor_testing")
DERIVED_DATABASES = {"ankor": "ankor_invoice_export", "ankor_testing": "ankor_testing_invoice_export"}

# The password inside FIXTURE_DB_URL, checked on its own as well.
DB_URL_PASSWORD = "fixture-url-pw-5521"
SECRETS = (FIXTURE_PASSWORD, FIXTURE_DB_URL, DB_URL_PASSWORD)

REQUIRED_BINARIES = ("herd", "git", "mysql", "mysqldump", "npm")

MiB = 1024 ** 2
GiB = 1024 ** 3
# Bytes each database occupies (data_length + index_length summed over its tables).
SIZES = {
    "ankor": 3 * GiB // 2,
    "ankor_testing": 40 * MiB,
    "ankor_invoice_export": 1 * MiB,
}
SERVER_DATABASES = [
    "information_schema",
    "mysql",
    "performance_schema",
    "sys",
    "ankor",
    "ankor_testing",
    "other_app",
]
FREE = 500 * GiB


def clone_total():
    """The bytes of the databases the clean fixture clones."""
    return sum(SIZES[db] for db in SOURCE_DATABASES)


# --- git ---------------------------------------------------------------------


def isolate_git(monkeypatch, tmp_path):
    """Shut out the user's git config, so the fixture behaves the same anywhere."""
    cfg = Path(tmp_path) / "git-isolated"
    (cfg / "xdg").mkdir(parents=True, exist_ok=True)
    (cfg / "global").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg / "xdg"))
    ceilings = sorted({str(tmp_path), os.path.realpath(str(tmp_path))})
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", os.pathsep.join(ceilings))
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
        monkeypatch.delenv(key, raising=False)
    for key in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(key, "Fixture")
    for key in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(key, "fixture@example.invalid")


def git(repo, *args):
    """Run git in `repo` through FakeRunner's pass-through; fail on a non-zero exit."""
    result = FakeRunner().run(["git"] + list(args), cwd=str(repo))
    assert result.returncode == 0, f"git {' '.join(args)} failed: {result.stderr}"
    return result.stdout


def commit(repo, message, *paths):
    if paths:
        git(repo, "add", "--", *paths)
    git(repo, "commit", "-q", "--no-verify", "-m", message)


# --- source files ------------------------------------------------------------


def fixture_text(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def replaced(text, old, new):
    assert text.count(old) == 1, f"fixture text {old!r} must occur exactly once"
    return text.replace(old, new)


def env_text(app_url="http://ankor.test", db_block=None, extra=""):
    """The source's `.env`: ankor's `.env.example` with a MySQL block."""
    if db_block is None:
        db_block = (
            "DB_CONNECTION=mysql\n"
            "DB_HOST=localhost\n"
            "DB_PORT=3306\n"
            "DB_DATABASE=ankor\n"
            "DB_USERNAME=root\n"
            f"DB_PASSWORD={FIXTURE_PASSWORD}\n"
        )
    text = fixture_text("02_02_1_ankor.env.example")
    text = replaced(text, "APP_NAME=Laravel\n", "APP_NAME=Ankor\n")
    text = replaced(text, "APP_URL=http://localhost\n", f"APP_URL={app_url}\n")
    text = replaced(
        text,
        "DB_CONNECTION=sqlite\n"
        "# DB_HOST=127.0.0.1\n"
        "# DB_PORT=3306\n"
        "# DB_DATABASE=laravel\n"
        "# DB_USERNAME=root\n"
        "# DB_PASSWORD=\n",
        db_block,
    )
    # Two keys `plan` reports without blocking: one holds the source host, one
    # is a `_PREFIX` key no rewrite touches.
    text += "\nVITE_DEV_SERVER_URL=http://ankor.test:5173\nADMIN_ROUTE_PREFIX=admin\n"
    return text + extra


def phpunit_text(database="ankor_testing", connection="mysql"):
    text = fixture_text("02_02_1_ankor.phpunit.xml")
    text = replaced(
        text,
        '<env name="DB_CONNECTION" value="sqlite"/>',
        f'<env name="DB_CONNECTION" value="{connection}"/>',
    )
    return replaced(
        text,
        '<env name="DB_DATABASE" value=":memory:"/>',
        f'<env name="DB_DATABASE" value="{database}"/>',
    )


CACHE_PREFIX_ENV = (
    "'prefix' => env('CACHE_PREFIX', Str::slug(env('APP_NAME', 'laravel'), '_').'_cache_'),"
)
CACHE_PREFIX_LITERAL = "'prefix' => 'ankor_cache_',"


def cache_php_literal():
    """ankor's config/cache.php with its prefix set as a literal string (FR17)."""
    return replaced(fixture_text("02_02_1_ankor.cache.php"), CACHE_PREFIX_ENV, CACHE_PREFIX_LITERAL)


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


TRACKED = {
    "artisan": "#!/usr/bin/env php\n<?php\n// fixture artisan\n",
    ".gitignore": "/vendor\n/node_modules\n",
    "config/app.php": "<?php\n\nreturn [\n    'name' => env('APP_NAME', 'Laravel'),\n];\n",
    "package.json": '{\n    "private": true,\n    "scripts": {\n        "build": "vite build"\n    }\n}\n',
    ".nvmrc": "24\n",
}


def write_herd_config(layout, paths=None):
    """Herd's config.json: tld `test`, `work/` parked unless `paths` is given."""
    if paths is None:
        paths = [str(layout.work)]
    config = {"tld": "test", "paths": paths, "loopback": "127.0.0.1"}
    write(layout.herd / "config.json", json.dumps(config, indent=4) + "\n")


def build_layout(tmp_path):
    """The clean fixture: a source `plan` passes, with Herd, nvm and MySQL state."""
    root = Path(tmp_path)
    work = root / "work"
    src = work / "ankor"
    src.mkdir(parents=True)
    layout = SimpleNamespace(
        root=root,
        work=work,
        src=src,
        herd=root / "herd",
        nvm=root / "nvm",
        datadir=root / "services" / "mysql",
        elsewhere=root / "elsewhere",
        databases=list(SERVER_DATABASES),
        sizes=dict(SIZES),
        free=FREE,
        available=set(REQUIRED_BINARIES),
    )

    for name, text in TRACKED.items():
        write(src / name, text)
    write(src / ".env.example", fixture_text("02_02_1_ankor.env.example"))
    write(src / "phpunit.xml", phpunit_text())
    write(src / "config" / "cache.php", cache_php_literal())
    write(src / "vendor" / "autoload.php", "<?php\n")

    git(src, "init", "-q", "-b", "main")
    commit(src, "fixture", *(list(TRACKED) + [".env.example", "phpunit.xml", "config/cache.php"]))

    write(src / ".env", env_text())
    write(src / ".env.local", "APP_DEBUG=true\n")

    for sub in ("Sites", "Certificates", "Nginx"):
        (layout.herd / sub).mkdir(parents=True)
    write_herd_config(layout)
    (layout.nvm / "versions" / "node" / "v24.22.2" / "bin").mkdir(parents=True)
    layout.datadir.mkdir(parents=True)
    layout.elsewhere.mkdir()
    return layout


def plan_argv(layout):
    return [
        "plan",
        "--description",
        DESCRIPTION,
        "--source",
        str(layout.src),
        "--herd-config-dir",
        str(layout.herd),
        "--nvm-dir",
        str(layout.nvm),
    ]


def env_settings(src, file_name=".env"):
    """A file's effective settings from config.resolve, as plain str values."""
    import config

    return {key: setting.value for key, setting in config.resolve(str(src)).files[file_name].items()}


# --- the fake MySQL server ---------------------------------------------------

_SQL_VERBS = ("SELECT", "SHOW", "CREATE", "DROP", "INSERT", "UPDATE", "DELETE", "ALTER", "USE", "SET")


def sql_of(argv):
    """The SQL text a `mysql` argv carries (`-e`, `--execute`), else None."""
    args = list(argv[1:])
    for i, arg in enumerate(args):
        if arg in ("-e", "--execute") or re.fullmatch(r"-[A-Za-z]*e", arg):
            return args[i + 1] if i + 1 < len(args) else None
        if arg.startswith("--execute="):
            return arg[len("--execute="):]
        if re.match(r"-e\S", arg) and not arg.startswith("--"):
            return arg[2:]
    for arg in args:
        if arg.strip().upper().startswith(_SQL_VERBS):
            return arg
    return None


def skips_column_names(argv):
    for arg in argv[1:]:
        if arg in ("-N", "--skip-column-names", "--column-names=0", "--column-names=false"):
            return True
        if re.fullmatch(r"-[BNrstv]+", arg) and "N" in arg:
            return True
    return False


def _named(sql, candidates):
    found = []
    for db in candidates:
        if any(q + db + q in sql for q in ("'", '"', "`")):
            found.append(db)
    return found


class MysqlServer(FakeRunner):
    """FakeRunner whose `mysql` calls are answered from the layout's server state."""

    def __init__(self, layout):
        super().__init__()
        self.layout = layout

    def run(self, argv, cwd, env=None):
        result = super().run(argv, cwd, env)
        argv = list(argv)
        if argv and os.path.basename(argv[0]) == "mysql":
            sql = sql_of(argv)
            if sql is not None:
                return self._answer(sql, argv)
        return result

    def _answer(self, sql, argv):
        header = not skips_column_names(argv)
        text = sql.strip().rstrip(";").strip()
        upper = text.upper()
        sizes = dict(self.layout.sizes)
        if re.fullmatch(r"SHOW\s+DATABASES", upper):
            head, rows = "Database", list(self.layout.databases)
        elif "@@DATADIR" in upper:
            head, rows = "@@datadir", [str(self.layout.datadir) + "/"]
        elif "INFORMATION_SCHEMA" in upper and "SCHEMATA" in upper:
            named = _named(text, self.layout.databases)
            head, rows = "SCHEMA_NAME", named if named else list(self.layout.databases)
        elif "INFORMATION_SCHEMA" in upper and "TABLES" in upper:
            named = _named(text, list(sizes)) or list(sizes)
            select_list = upper.split("FROM", 1)[0]
            if "TABLE_SCHEMA" in select_list:
                schema_first = "SUM(" not in select_list or select_list.find(
                    "TABLE_SCHEMA"
                ) < select_list.find("SUM(")
                if schema_first:
                    head = "TABLE_SCHEMA\tsize"
                    rows = [f"{db}\t{sizes[db]}" for db in named]
                else:
                    head = "size\tTABLE_SCHEMA"
                    rows = [f"{sizes[db]}\t{db}" for db in named]
            else:
                head, rows = "size", [str(sum(sizes[db] for db in named))]
        else:
            return Result(1, "", "ERROR 1064 (42000): the fixture server does not answer this\n")
        lines = ([head] if header else []) + rows
        return Result(0, "\n".join(lines) + "\n", "")


# --- checks ------------------------------------------------------------------

_ALLOWED_SQL = (
    re.compile(r"SHOW\s+DATABASES", re.I),
    re.compile(r"SELECT\s+@@datadir", re.I),
    re.compile(r"SELECT\b.*\bFROM\s+`?information_schema`?\s*\..*", re.I | re.S),
)


def read_only_violations(calls):
    """Each logged call that is not one of `plan`'s read-only commands.

    Allowed: `git --no-optional-locks status`, `git rev-parse`, `git show-ref`,
    and `mysql` running only `SHOW DATABASES`, `SELECT @@datadir` or
    `SELECT … FROM information_schema.…`.
    """
    bad = []
    for call in calls:
        argv = list(call.argv)
        if call.is_pipe:
            bad.append(f"pipe {argv!r} | {call.argv2!r}")
            continue
        program = os.path.basename(argv[0]) if argv else ""
        if program == "git":
            rest = argv[1:]
            no_locks = False
            while rest and rest[0].startswith("-"):
                if rest[0] == "--no-optional-locks":
                    no_locks = True
                    rest = rest[1:]
                elif rest[0] == "-c" and len(rest) > 1:
                    rest = rest[2:]
                else:
                    break
            sub = rest[0] if rest else ""
            if sub == "status" and no_locks:
                continue
            if sub in ("rev-parse", "show-ref"):
                continue
            bad.append(f"git {argv!r}")
        elif program == "mysql":
            sql = sql_of(argv)
            statements = [s.strip() for s in (sql or "").split(";") if s.strip()]
            if not statements or not all(
                any(p.fullmatch(s) for p in _ALLOWED_SQL) for s in statements
            ):
                bad.append(f"mysql {argv!r}")
        else:
            bad.append(f"other {argv!r}")
    return bad


def mysql_calls(calls):
    return [c for c in calls if c.argv and os.path.basename(c.argv[0]) == "mysql"]


def mysql_sql(calls):
    return [(sql_of(c.argv) or "") for c in mysql_calls(calls)]


def snapshot(*roots):
    """Every path under `roots`: a file's bytes and mtime, a link's target, a dir."""
    seen = {}
    for root in roots:
        root = str(root)
        for dirpath, dirnames, filenames in os.walk(root):
            for name in dirnames + filenames:
                path = os.path.join(dirpath, name)
                st = os.lstat(path)
                if os.path.islink(path):
                    seen[path] = ("link", os.readlink(path), st.st_mtime_ns)
                elif os.path.isdir(path):
                    seen[path] = ("dir",)
                else:
                    with open(path, "rb") as fh:
                        seen[path] = ("file", fh.read(), st.st_mtime_ns)
    return seen


def secrets_in(text):
    return [s for s in SECRETS if s in text]


def new_lines(before, after):
    """Lines of `after` that are not lines of `before`."""
    old = set(before.splitlines())
    return [line for line in after.splitlines() if line not in old]


_QUANTITY = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(bytes?|[KMGT]i?B|[KMGT]|B)?(?![A-Za-z])", re.I
)
_POWER = {"": 0, "B": 0, "BYTE": 0, "BYTES": 0, "K": 1, "M": 2, "G": 3, "T": 4}


def quantities(text):
    """Every byte count `text` may be stating, in raw bytes, SI or binary units."""
    found = []
    for number, unit in _QUANTITY.findall(text):
        try:
            value = float(number.replace(",", ""))
        except ValueError:
            continue
        unit = (unit or "").upper()
        power = _POWER.get(unit, _POWER.get(unit[:1], 0))
        found.append(value * 1000 ** power)
        found.append(value * 1024 ** power)
    return found


def shows_quantity(text, n_bytes, tolerance=0.06):
    return any(abs(q - n_bytes) <= tolerance * n_bytes for q in quantities(text))


def is_subsequence(needle, haystack):
    it = iter(haystack)
    return all(any(x == y for y in it) for x in needle)


def remove(path):
    path = Path(path)
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()
