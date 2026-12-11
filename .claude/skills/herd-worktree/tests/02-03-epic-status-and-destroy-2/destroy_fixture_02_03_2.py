"""Shared helpers for the Story 02-03 S2 tests (destroy guards). Not a test module.

Layouts:

- `guard_layout`: 02-02's `create` fixture (create_fixture_02_02_2.make_layout):
  a real git source at tmp_path/work/ankor on `main`, untracked `.env`
  naming MySQL `ankor`, tracked `phpunit.xml` naming MySQL `ankor_testing`,
  every config holding the fixture password, a parked Herd parent. The copy
  for slug `invoice-export` is at work/ankor-invoice-export; it derives
  `ankor_invoice_export` and `ankor_testing_invoice_export` (FR1), and both
  are put on the fake server. The copy's Herd parts are present in the Herd
  fixture: the `Sites/ankor-invoice-export` link, the certificate
  `Certificates/ankor-invoice-export.test.crt`, and `Nginx/ankor-invoice-export.test`
  holding `# ISOLATED_PHP_VERSION=8.3`, so a destroy that ignores a guard
  would issue `herd` calls.
- `make_shop_layout`: the collision source of criterion 2 (c): work/shop with
  `.env` naming `shop` and tracked `phpunit.xml` naming `shop_old`.

Copies are either made by the real `create` (status_fixture_02_03_1.make_copy)
or built by `hand_copy`: `git clone` of the source (its `origin` the
source, or a given path), `git checkout -b {slug} --track origin/main`, an
untracked `.env` (and optionally `.env.testing`) listed in the copy's
`.git/info/exclude`, and the tracked `phpunit.xml` rewritten with
`skip-worktree` set, as `create` leaves a copy: `git status --porcelain` is
empty.

Interfaces every S2 test module fixes (the story leaves them open):

- `destroy` is entered as `herd_worktree.main(destroy_argv(layout, slug,
  *flags), runner=fake)`: `destroy`, the slug, `--source`,
  `--herd-config-dir`, `--nvm-dir`, then `--confirm` and/or
  `--discard`. It returns the exit code.
- A refusal returns a non-zero exit code and prints its reason on stdout or
  stderr. "Removes nothing" is checked as: every path under the fixture's
  root that existed before (outside `.git` directories, whose contents git
  itself may touch) still exists; no `mysql` call's arguments hold `DROP`;
  no `herd` call is logged.
- "Proceeds", in each control: with `--confirm`, `destroy` returns 0, issues
  a ``DROP DATABASE `{name}` `` (optionally `IF EXISTS`; the name
  backtick-quoted, FR7) as the `-e`/`--execute` text of a `mysql` call for
  each allowed name, and, when the copy's directory exists, the directory is
  gone afterwards. The script deletes the directory itself: the fake runs no
  `rm`, and conftest forbids a real one. Order, skips and symlink safety are
  Story 3's.
- A dry run (no `--confirm`) whose guards pass returns 0 and prints: the
  copy's directory as its absolute path; each database it would drop by its
  exact name; and each Herd part as the `herd` command that would remove it:
  `herd unisolate` (isolation), `herd unsecure {site}` (certificate),
  `herd unlink {site}` (link), `{site}` being the copy's directory name. A
  part the copy does not have is not printed as its command.
- Parallel-test databases are those `SHOW DATABASES` lists matching
  `^{derived}_test_[0-9]+$`.
- With the copy's directory missing, each derived database the server holds
  is reported on an output line holding the word `orphan` (any case) and the
  database's name. The exit code of that case is not fixed.
- A database the copy's config names that the slug does not derive is
  reported by its exact name in the output.
- The process check is one runner call `["pgrep", "-f", pattern]` (`pgrep`
  compared by basename), the pattern being the copy's absolute path escaped
  as a regular expression and followed by `(/|\\s|$)` (probed). `DestroyServer`
  answers it with `pgrep` exit 1 (no process) unless a test sets
  `server.pgrep` to exit 0 with a PID (a process found) or exit 2 with
  pgrep's compile error.
- MySQL is reached only through the runner (AD3) and answered by
  `DestroyServer` (status_fixture_02_03_1.StatusServer, which answers
  `SHOW DATABASES`, `SHOW DATABASES LIKE '…'` and `SELECT … FROM
  information_schema.SCHEMATA` from `layout.databases`; any statement other
  than SELECT or SHOW exits 0). It also answers `SELECT 1` and
  `SELECT VERSION()` / `SELECT @@version`. With `server.mysql_down` set,
  every `mysql` call exits 1 with the client's connection error, as when the
  server cannot be reached. `DROP` does not change `layout.databases`.
- NFR2: every `mysql` call carries the fixture password only as `MYSQL_PWD`
  in its extra environment (FakeRunner fails a call holding it in its
  arguments), and no fixture secret appears in destroy's output.
- `system.which` (patched by make_layout) also finds `pgrep`.
"""

import importlib
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
TESTS_DIR = HERE.parent
for _p in (
    TESTS_DIR.parent / "scripts",
    TESTS_DIR,
    TESTS_DIR / "02-02-epic-plan-and-create-1",
    TESTS_DIR / "02-02-epic-plan-and-create-2",
    TESTS_DIR / "02-02-epic-plan-and-create-3",
    TESTS_DIR / "02-03-epic-status-and-destroy-1",
    HERE,
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from create_fixture_02_02_2 import env_testing_text, make_layout, porcelain  # noqa: E402
from plan_fixture_02_02_1 import (  # noqa: E402
    FREE,
    REQUIRED_BINARIES,
    SERVER_DATABASES,
    TRACKED,
    FIXTURE_PASSWORD,
    commit,
    git,
    isolate_git,
    phpunit_text,
    secrets_in,
    skips_column_names,
    sql_of,
    write,
    write_herd_config,
)
from runner import Result  # noqa: E402
from status_fixture_02_03_1 import (  # noqa: E402,F401
    COPY_NAME,
    SLUG,
    StatusServer,
    derived_databases,
    make_copy,
    two_new_commits,
)

PGREP_NONE = Result(1, "", "")
PGREP_FOUND = Result(0, "4242\n", "")
PGREP_ERROR = Result(2, "", "pgrep: Cannot compile regular expression `x(': parentheses not balanced\n")

ISOLATED_VERSION = "8.3"


# --- the fake server ---------------------------------------------------------


class DestroyServer(StatusServer):
    """StatusServer that answers `pgrep` and the simple reachability SELECTs."""

    def __init__(self, layout):
        super().__init__(layout)
        self.pgrep = PGREP_NONE

    def run(self, argv, cwd, env=None):
        argv = list(argv)
        result = super().run(argv, cwd, env)
        if argv and os.path.basename(argv[0]) == "pgrep":
            return self.pgrep
        return result

    def _answer(self, sql, argv):
        text = re.sub(r"\s+", " ", sql.strip().rstrip(";").strip()).upper()
        header = not skips_column_names(argv)
        if text == "SELECT 1":
            return Result(0, ("1\n" if header else "") + "1\n", "")
        if text in ("SELECT VERSION()", "SELECT @@VERSION"):
            return Result(0, ("VERSION()\n" if header else "") + "8.4.13\n", "")
        return super()._answer(sql, argv)


# --- layouts -----------------------------------------------------------------


def guard_layout(tmp_path, monkeypatch, herd_parts=True):
    """The ankor source, both derived databases on the server, the copy's Herd parts."""
    layout = make_layout(tmp_path, monkeypatch)
    layout.available.add("pgrep")
    layout.derived = derived_databases(SLUG)
    layout.databases += list(layout.derived)
    if herd_parts:
        add_herd_parts(layout, COPY_NAME, layout.copy)
    return layout


def make_shop_layout(tmp_path, monkeypatch):
    """Source `shop`: `.env` names `shop`, tracked `phpunit.xml` names `shop_old`."""
    isolate_git(monkeypatch, tmp_path)
    root = Path(tmp_path)
    work = root / "work"
    src = work / "shop"
    src.mkdir(parents=True)
    layout = SimpleNamespace(
        root=root,
        work=work,
        src=src,
        herd=root / "herd",
        nvm=root / "nvm",
        datadir=root / "services" / "mysql",
        elsewhere=root / "elsewhere",
        databases=list(SERVER_DATABASES) + ["shop", "shop_old"],
        sizes={},
        free=FREE,
        available=set(REQUIRED_BINARIES) | {"pgrep"},
    )
    for name, text in TRACKED.items():
        write(src / name, text)
    write(src / "phpunit.xml", phpunit_text(database="shop_old"))
    git(src, "init", "-q", "-b", "main")
    commit(src, "fixture", *(list(TRACKED) + ["phpunit.xml"]))
    write(src / ".env", env_text("Shop", "http://shop.test", "shop"))

    for sub in ("Sites", "Certificates", "Nginx"):
        (layout.herd / sub).mkdir(parents=True)
    write_herd_config(layout)
    (layout.nvm / "versions" / "node" / "v24.22.2" / "bin").mkdir(parents=True)
    layout.datadir.mkdir(parents=True)
    layout.elsewhere.mkdir()

    system = importlib.import_module("system")
    monkeypatch.setattr(
        system, "which", lambda name, *a, **k: f"/fixture/bin/{name}" if name in layout.available else None
    )
    monkeypatch.setattr(system, "disk_free", lambda path: layout.free)
    return layout


def add_herd_parts(layout, site, target, link=True, secure=True, isolate=True):
    """The site's Herd parts in the Herd fixture: Sites link, certificate, isolation."""
    if link:
        os.symlink(str(target), str(layout.herd / "Sites" / site))
    if secure:
        write(layout.herd / "Certificates" / f"{site}.test.crt", "-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n")
        write(layout.herd / "Certificates" / f"{site}.test.key", "-----BEGIN PRIVATE KEY-----\nfixture\n-----END PRIVATE KEY-----\n")
    if isolate:
        write(
            layout.herd / "Nginx" / f"{site}.test",
            f"# ISOLATED_PHP_VERSION={ISOLATED_VERSION}\nserver {{\n    listen 127.0.0.1:80;\n}}\n",
        )


# --- copies --------------------------------------------------------------------


def env_text(app_name, app_url, database):
    """A `.env` with a MySQL block; `database` None leaves DB_DATABASE out."""
    db_line = f"DB_DATABASE={database}\n" if database is not None else ""
    return (
        f'APP_NAME="{app_name}"\n'
        f"APP_URL={app_url}\n"
        "\n"
        "DB_CONNECTION=mysql\n"
        "DB_HOST=localhost\n"
        "DB_PORT=3306\n"
        f"{db_line}"
        "DB_USERNAME=root\n"
        f"DB_PASSWORD={FIXTURE_PASSWORD}\n"
    )


def env_testing_naming(database):
    text = env_testing_text()
    assert text.count("DB_DATABASE=ankor_testing\n") == 1
    return text.replace("DB_DATABASE=ankor_testing\n", f"DB_DATABASE={database}\n")


def hand_copy(layout, slug, env_db, phpunit_db, env_testing_db=None, origin=None, at=None):
    """A clone of the source for `slug`, configured as `create` leaves it.

    `env_db` is the copy's `.env` DB_DATABASE (None: no such line);
    `phpunit_db` its `phpunit.xml` DB_DATABASE; `env_testing_db`, when set,
    adds an untracked `.env.testing` naming it. `origin` is the path cloned
    (default the source); `at` the copy's directory (default
    work/{source dir}-{slug}).
    """
    path = Path(at) if at is not None else layout.work / f"{layout.src.name}-{slug}"
    path.parent.mkdir(parents=True, exist_ok=True)
    git(path.parent, "clone", "-q", str(origin if origin is not None else layout.src), path.name)
    git(path, "checkout", "-q", "-b", slug, "--track", "origin/main")
    write(path / ".env", env_text(f"Copy {slug}", f"http://{path.name}.test", env_db))
    excluded = ["/.env"]
    if env_testing_db is not None:
        write(path / ".env.testing", env_testing_naming(env_testing_db))
        excluded.append("/.env.testing")
    with open(path / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
        fh.write("".join(p + "\n" for p in excluded))
    write(path / "phpunit.xml", phpunit_text(database=phpunit_db))
    git(path, "update-index", "--skip-worktree", "--", "phpunit.xml")
    assert porcelain(path) == [], "fixture: a hand-built copy must start clean"
    return path


def base_copy(layout):
    """The copy for SLUG at layout.copy, naming both derived databases."""
    d1, d2 = layout.derived
    return hand_copy(layout, SLUG, env_db=d1, phpunit_db=d2)


def other_repository(layout):
    """A different repository with the source's tracked files (its own history)."""
    other = layout.elsewhere / "other-app"
    for name, text in TRACKED.items():
        write(other / name, text)
    write(other / "phpunit.xml", phpunit_text())
    git(other, "init", "-q", "-b", "main")
    commit(other, "another app", *(list(TRACKED) + ["phpunit.xml"]))
    return other


def symlink_to_source(layout):
    links = layout.root / "links"
    links.mkdir(exist_ok=True)
    link = links / layout.src.name
    os.symlink(str(layout.src), str(link))
    return link


def merge_into_source(layout, copy, slug):
    """Merge `slug` from the copy into the source's main, then fetch it in the copy."""
    git(layout.src, "fetch", "-q", str(copy), slug)
    git(layout.src, "merge", "-q", "--no-ff", "--no-edit", "FETCH_HEAD")
    git(copy, "fetch", "-q", "origin")
    count = git(copy, "rev-list", "--count", f"{slug}@{{upstream}}..{slug}").strip()
    assert count == "0", f"fixture: the merged copy still has {count} unmerged commits"


# --- running destroy -----------------------------------------------------------


def destroy_argv(layout, slug, *flags):
    return [
        "destroy",
        slug,
        "--source",
        str(layout.src),
        "--herd-config-dir",
        str(layout.herd),
        "--nvm-dir",
        str(layout.nvm),
    ] + list(flags)


def run_destroy(layout, capsys, runner, slug, *flags):
    """Run `destroy`; return (exit code, stdout + stderr). Checks NFR2 on the way."""
    herd_worktree = importlib.import_module("herd_worktree")
    capsys.readouterr()
    code = herd_worktree.main(destroy_argv(layout, slug, *flags), runner=runner)
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert secrets_in(out) == [], "a fixture secret appears in destroy's output"
    password_only_in_env(runner.calls)
    return code, out


# --- reading the log -----------------------------------------------------------


def program(argv):
    return os.path.basename(argv[0]) if argv else ""


def _argvs(call):
    return [call.argv] + ([call.argv2] if call.is_pipe else [])


def mysql_argvs(calls):
    return [(argv, call) for call in calls for argv in _argvs(call) if program(argv) == "mysql"]


def password_only_in_env(calls):
    for argv, call in mysql_argvs(calls):
        assert call.env.get("MYSQL_PWD") == FIXTURE_PASSWORD, (
            f"a mysql call does not carry the password as MYSQL_PWD: {argv!r}"
        )


_ANY_DROP = re.compile(r"\bDROP\b", re.I)
_DROP_DATABASE = re.compile(
    r"^\s*DROP\s+(?:DATABASE|SCHEMA)\s+(?:IF\s+EXISTS\s+)?`((?:[^`]|``)+)`\s*$", re.I
)


def any_drop(calls):
    """Every `mysql` argument that holds DROP."""
    return [arg for argv, _ in mysql_argvs(calls) for arg in argv if _ANY_DROP.search(str(arg))]


def dropped(calls):
    """Names of the databases a ``DROP DATABASE `name` `` statement dropped."""
    names = []
    for call in calls:
        if call.is_pipe or program(call.argv) != "mysql":
            continue
        for statement in (sql_of(call.argv) or "").split(";"):
            match = _DROP_DATABASE.match(statement)
            if match:
                names.append(match.group(1).replace("``", "`"))
    return names


def herd_calls(calls):
    return [argv for call in calls for argv in _argvs(call) if program(argv) == "herd"]


def pgrep_calls(calls):
    return [call.argv for call in calls if not call.is_pipe and program(call.argv) == "pgrep"]


# --- the file system -------------------------------------------------------------


def paths(root):
    """Every path under `root`, not descending into `.git` directories or symlinks."""
    found = set()
    for dirpath, dirnames, filenames in os.walk(str(root)):
        for name in dirnames + filenames:
            found.add(os.path.join(dirpath, name))
        dirnames[:] = [d for d in dirnames if d != ".git"]
    return found


def assert_removed_nothing(before, layout, runner, out):
    missing = sorted(before - paths(layout.root))
    assert missing == [], f"destroy deleted {missing[:5]!r}\n{out}"
    assert any_drop(runner.calls) == [], f"destroy issued a DROP\n{out}"
    assert herd_calls(runner.calls) == [], f"destroy issued herd calls {herd_calls(runner.calls)!r}\n{out}"


def assert_proceeded(code, out, runner, copy, allowed):
    assert code == 0, f"destroy did not proceed (exit {code})\n{out}"
    missing = sorted(set(allowed) - set(dropped(runner.calls)))
    assert missing == [], f"destroy did not drop {missing!r}\n{out}"
    assert not os.path.lexists(str(copy)), f"destroy left the copy's directory {copy}\n{out}"


def shows_name(name, out):
    """True when `out` holds `name` as a whole name (not inside a longer one)."""
    return re.search(r"(?<![A-Za-z0-9_$])" + re.escape(name) + r"(?![A-Za-z0-9_$])", out) is not None


def shows_path(path, out):
    return str(path) in out or os.path.realpath(str(path)) in out
