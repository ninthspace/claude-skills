"""`create`: make the copy, one named step after another (FR6, FR5, FR22).

`STEPS` is read when `create` runs, in order. Each step takes the run's
`Context` and raises `StepFailed` to stop the run. PHP and Composer run
through `herd php` and `herd composer` in the copy, so they use the PHP
version the copy is isolated at. `create` never starts a long-lived process
(a dev server, a queue worker, a scheduler).
"""

import os
import re
import shutil
import sqlite3
import urllib.parse
from dataclasses import dataclass, field
from typing import List, Optional

import config
import json
import node
import envfile
import mysql
import phpunit_xml
import plan as plan_module


class StepFailed(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Context:
    args: object
    runner: object
    plan: Optional[plan_module.Plan] = None
    source_branch: str = ""
    copies: List[str] = field(default_factory=list)  # --copy paths, relative to the source
    copied: List[str] = field(default_factory=list)  # untracked paths copied, relative
    tracked: set = field(default_factory=set)  # the source's tracked files
    rewritten_tracked: List[str] = field(default_factory=list)
    reports: List[str] = field(default_factory=list)
    missing_databases: List[str] = field(default_factory=list)  # source databases not on the server
    created: List[str] = field(default_factory=list)  # parts made so far, for the failure report (FR11)

    @property
    def source(self) -> str:
        return self.plan.source_dir

    @property
    def copy_dir(self) -> str:
        return self.plan.derived.copy_dir

    def git(self, *args: str, cwd: Optional[str] = None):
        return self.runner.run(["git"] + list(args), cwd=cwd or self.copy_dir)


def _first_line(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[0] if lines else "no message"


# --- check ---------------------------------------------------------------------


def _tracked_under(ctx: Context, paths: List[str]) -> set:
    """The tracked files at or under `paths`, so the listing is bounded by what is asked."""
    if not paths:
        return set()
    listed = ctx.runner.run(["git", "ls-files", "-z", "--"] + paths, cwd=ctx.source)
    if listed.returncode != 0:
        raise StepFailed(f"git ls-files failed in the source: {_first_line(listed.stderr)}")
    return {path for path in listed.stdout.split("\0") if path}


def _holds_tracked(tracked: set, rel: str) -> bool:
    return any(path.startswith(rel + "/") for path in tracked)


def _copy_path_problem(ctx: Context, path: str) -> Optional[str]:
    if os.path.isabs(path):
        return f"--copy {path} is absolute; give a path relative to the source"
    normal = os.path.normpath(path)
    if normal == "." or normal == ".." or normal.startswith(".." + os.sep):
        return f"--copy {path} is not inside the source"
    # APFS ignores case by default, so `.GIT` names the same repository.
    if normal.split(os.sep)[0].lower() == ".git":
        return f"--copy {path} is inside .git; the clone makes its own repository"
    full = os.path.join(ctx.source, normal)
    if not os.path.realpath(full).startswith(os.path.realpath(ctx.source) + os.sep):
        return f"--copy {path} resolves outside the source"
    if not os.path.lexists(full):
        return f"--copy {path} does not exist in the source"
    if normal in ctx.tracked:
        return f"--copy {path} is tracked by git, so the clone already has it"
    return None


def check(ctx: Context) -> None:
    """Every blocking conflict `plan` reports, and each bad `--copy` path."""
    args = ctx.args
    ctx.plan = plan_module.gather(
        args.source, args.description, args.herd_config_dir, args.nvm_dir, ctx.runner
    )
    problems = list(ctx.plan.blocking)
    if os.path.exists(os.path.join(ctx.source, ".git")):
        candidates = [os.path.normpath(p) for p in args.copy if not os.path.isabs(p)]
        safe = [p for p in candidates if p != ".." and not p.startswith(".." + os.sep)]
        ctx.tracked = _tracked_under(ctx, list(config.FILES) + ["solo.yml"] + safe)
        for path in args.copy:
            problem = _copy_path_problem(ctx, path)
            if problem:
                problems.append(problem)
            else:
                ctx.copies.append(os.path.normpath(path))
    known = {db for c in ctx.plan.connections for db in c.databases}
    for name in getattr(args, "schema_only", None) or []:
        if name not in known:
            listed = ", ".join(sorted(known)) or "none"
            problems.append(f"--schema-only {name} names no MySQL database of the source (they are: {listed})")
    if problems:
        print("create refused; nothing was made:")
        for problem in problems:
            print(f"  {problem}")
        raise StepFailed(f"{len(problems)} blocking conflict(s)")
    head = ctx.runner.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ctx.source)
    ctx.source_branch = head.stdout.strip()


# --- clone and branch ----------------------------------------------------------


def clone(ctx: Context) -> None:
    parent = os.path.dirname(ctx.copy_dir)
    result = ctx.runner.run(["git", "clone", ctx.source, ctx.copy_dir], cwd=parent)
    if result.returncode != 0:
        # The check step refused an existing directory, so anything here is the clone's.
        if os.path.lexists(ctx.copy_dir):
            shutil.rmtree(ctx.copy_dir, ignore_errors=True)
        raise StepFailed(f"git clone failed: {_first_line(result.stderr)}")
    ctx.created.append(ctx.copy_dir)


def branch(ctx: Context) -> None:
    slug = ctx.plan.derived.branch
    result = ctx.git("checkout", "-q", "-b", slug, "--track", f"origin/{ctx.source_branch}")
    if result.returncode != 0:
        raise StepFailed(f"git checkout -b {slug} failed: {_first_line(result.stderr)}")


# --- files ---------------------------------------------------------------------


def _cp(ctx: Context, rel: str, follow: bool = False) -> None:
    """Copy `rel` from the source to the same path in the copy.

    `follow` copies what a symlink points at (`-L`), so a later write in the
    copy can never reach the link's target outside it.
    """
    source = os.path.join(ctx.source, rel)
    target = os.path.join(ctx.copy_dir, rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if os.path.isdir(source) and not os.path.islink(source):
        # With a trailing slash, BSD cp copies the directory's contents into
        # the target, which may already exist (a tracked .gitignore in it).
        source = source.rstrip("/") + "/"
    extra = ["-L"] if follow else []
    result = ctx.runner.run(["cp", "-c", "-R", "-p"] + extra + [source, target], cwd=ctx.copy_dir)
    if result.returncode != 0:
        result = ctx.runner.run(["cp", "-R", "-p"] + extra + [source, target], cwd=ctx.copy_dir)
    if result.returncode != 0:
        raise StepFailed(f"copying {rel} failed: {_first_line(result.stderr)}")
    if rel not in ctx.copied:
        ctx.copied.append(rel)


def copy_files(ctx: Context) -> None:
    """The untracked config files, an untracked solo.yml, and each --copy path."""
    for name in config.FILES + ("solo.yml",):
        if name not in ctx.tracked and os.path.isfile(os.path.join(ctx.source, name)):
            _cp(ctx, name, follow=True)
    for rel in ctx.copies:
        _cp(ctx, rel, follow=True)


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except (OSError, ValueError) as exc:
        raise StepFailed(f"cannot read {os.path.basename(path)} in the copy: {exc}")


def _write(path: str, text: str) -> None:
    """Write a regular file; a symlink at `path` is replaced, never written through."""
    if os.path.islink(path):
        os.unlink(path)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def rewrite_config(ctx: Context) -> None:
    for file_name, changes in ctx.plan.changes.items():
        if not changes:
            continue
        path = os.path.join(ctx.copy_dir, file_name)
        text = _read(path)
        try:
            if file_name in config.ENV_FILES:
                new = envfile.rewrite(text, changes)
            else:
                new = phpunit_xml.rewrite(text, changes)
        except envfile.RewriteRefused as exc:
            raise StepFailed(f"{file_name}: {exc}")
        _write(path, new)
        if file_name in ctx.tracked:
            ctx.rewritten_tracked.append(file_name)


def _exclude_patterns(ctx: Context, rel: str) -> List[str]:
    """Patterns that hide the copied `rel` and nothing a developer adds later.

    A directory holding tracked files is not excluded whole, as that would
    hide new files in a tracked area; only its untracked files that no
    `.gitignore` already ignores are listed.
    """
    if not os.path.isdir(os.path.join(ctx.copy_dir, rel)):
        return ["/" + rel]
    if not _holds_tracked(ctx.tracked, rel):
        return ["/" + rel + "/"]
    listed = ctx.git("ls-files", "-z", "--others", "--exclude-standard", "--", rel)
    if listed.returncode != 0:
        raise StepFailed(f"git ls-files failed in the copy: {_first_line(listed.stderr)}")
    return ["/" + path for path in listed.stdout.split("\0") if path]


def _exclude(ctx: Context, paths: List[str]) -> None:
    if not paths:
        return
    exclude = os.path.join(ctx.copy_dir, ".git", "info", "exclude")
    os.makedirs(os.path.dirname(exclude), exist_ok=True)
    existing = _read(exclude) if os.path.isfile(exclude) else ""
    lines = []
    for rel in paths:
        for pattern in _exclude_patterns(ctx, rel):
            if pattern not in existing.splitlines() and pattern not in lines:
                lines.append(pattern)
    if lines:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        with open(exclude, "a", encoding="utf-8") as fh:
            fh.write(prefix + "# herd-worktree: copied from the source\n" + "\n".join(lines) + "\n")


def _skip_worktree(ctx: Context, paths: List[str]) -> None:
    if not paths:
        return
    result = ctx.git("update-index", "--skip-worktree", "--", *paths)
    if result.returncode != 0:
        raise StepFailed(f"git update-index --skip-worktree failed: {_first_line(result.stderr)}")


def keep_clean(ctx: Context) -> None:
    """Copied untracked paths go in .git/info/exclude; rewritten tracked files get skip-worktree."""
    _exclude(ctx, ctx.copied)
    _skip_worktree(ctx, ctx.rewritten_tracked)


_TOP_LEVEL_NAME = re.compile(r"^name:[^\r\n]*", re.MULTILINE)


def solo(ctx: Context) -> None:
    """The top-level `name:` of solo.yml becomes the copy's directory name (FR22)."""
    path = os.path.join(ctx.copy_dir, "solo.yml")
    if not os.path.isfile(path):
        return
    text = _read(path)
    match = _TOP_LEVEL_NAME.search(text)
    if match is None:
        ctx.reports.append("solo.yml has no top-level name:, so it was left unchanged")
        return
    name = os.path.basename(ctx.copy_dir)
    _write(path, text[: match.start()] + f"name: {name}" + text[match.end():])
    if "solo.yml" in ctx.tracked:
        _skip_worktree(ctx, ["solo.yml"])


# --- databases -----------------------------------------------------------------

DUMP_OPTIONS = [
    "--single-transaction",
    "--routines",
    "--triggers",
    "--no-tablespaces",
    "--column-statistics=0",
    "--set-gtid-purged=OFF",
]


def _sqlite_files(ctx: Context) -> List[str]:
    """Each SQLite file the config files name, relative to the source, once."""
    found: List[str] = []
    source = os.path.realpath(ctx.source)
    for settings in ctx.plan.resolved.files.values():
        connection = settings.get("DB_CONNECTION")
        if connection is None or connection.value != "sqlite":
            continue
        database = settings.get("DB_DATABASE")
        value = (database.value if database is not None else "") or config.SQLITE_DEFAULT
        if value == ":memory:":
            continue
        path = os.path.realpath(os.path.join(source, value))
        if not path.startswith(source + os.sep):
            continue  # `plan` blocks a SQLite file outside the source
        rel = os.path.relpath(path, source)
        if os.path.isfile(path) and rel not in found:
            found.append(rel)
    return found


def _is_wal_file(path: str) -> bool:
    """Whether a SQLite file's header marks it WAL mode (bytes 18 and 19 are 2)."""
    try:
        with open(path, "rb") as fh:
            header = fh.read(20)
    except OSError:
        return False
    return len(header) == 20 and header[18] == 2 and header[19] == 2


def _sqlite_backup(source_path: str, target_path: str) -> None:
    """Copy one SQLite database with the backup API, writing nothing beside the source.

    A read-only open creates `-wal` and `-shm` for a WAL database no process
    has open. Such a file, with no `-wal`, is the whole database, so it is
    opened `immutable`, which creates nothing. Every other file is opened
    `mode=ro`, which takes SQLite's shared lock so a concurrent write cannot
    be copied half-applied: a rollback-mode file creates nothing beside it,
    and a WAL file with a `-wal` already has its sidecar files.
    """
    closed_wal = _is_wal_file(source_path) and not os.path.exists(source_path + "-wal")
    uri = "file:" + urllib.parse.quote(source_path) + ("?mode=ro&immutable=1" if closed_wal else "?mode=ro")
    source = sqlite3.connect(uri, uri=True)
    try:
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def sqlite_step(ctx: Context) -> None:
    """Copy each untracked SQLite file in the source with the backup API (FR7)."""
    files = _sqlite_files(ctx)
    tracked = _tracked_under(ctx, files)
    copied = []
    for rel in files:
        if rel in tracked:
            continue  # the clone already holds it
        target = os.path.join(ctx.copy_dir, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        try:
            _sqlite_backup(os.path.join(ctx.source, rel), target)
        except sqlite3.Error as exc:
            raise StepFailed(f"copying the SQLite database {rel} failed: {exc}")
        copied.append(rel)
    ctx.copied.extend(copied)
    _exclude(ctx, copied)


def _charset(ctx: Context, client: mysql.Client, database: str):
    sql = (
        "SELECT SCHEMA_NAME, DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME "
        f"FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = {mysql.quoted(database)}"
    )
    result = mysql.query(ctx.runner, client, sql, ctx.copy_dir)
    if result.returncode != 0:
        raise StepFailed(f"reading {database}'s character set failed: {_first_line(result.stderr)}")
    rows = [line.split("\t") for line in result.stdout.splitlines() if line.strip()]
    rows = [row for row in rows if len(row) == 3 and row[0] == database]
    if not rows:
        return None
    charset, collation = rows[0][1], rows[0][2]
    if not (re.fullmatch(r"\w+", charset) and re.fullmatch(r"\w+", collation)):
        raise StepFailed(f"{database}'s character set {charset!r} / {collation!r} is not a plain name")
    return charset, collation


def _server(client: mysql.Client) -> tuple:
    """The server a client reaches: its options without the user."""
    return tuple(o for o in client.options if not o.startswith("--user="))


def _distinct_databases(ctx: Context):
    """(client, database) once per database on each server, in the files' order."""
    seen = set()
    for connection in ctx.plan.connections:
        for database in connection.databases:
            key = (_server(connection.client), database)
            if key not in seen:
                seen.add(key)
                yield connection.client, database


def mysql_step(ctx: Context) -> None:
    """Create each derived database with the source's character set, then load it (FR7)."""
    schema_only = set(getattr(ctx.args, "schema_only", None) or [])
    for client, database in _distinct_databases(ctx):
        derived = ctx.plan.derived.databases[database]
        charset = _charset(ctx, client, database)
        if charset is None:
            ctx.missing_databases.append(database)
            ctx.reports.append(f"the source database {database} does not exist, so {derived} was not made")
            continue
        create_sql = (
            f"CREATE DATABASE {mysql.identifier(derived)} "
            f"CHARACTER SET {charset[0]} COLLATE {charset[1]}"
        )
        result = mysql.query(ctx.runner, client, create_sql, ctx.copy_dir)
        if result.returncode != 0:
            raise StepFailed(f"creating {derived} failed: {_first_line(result.stderr)}")
        ctx.created.append(derived)
        dump = ["mysqldump"] + client.options + DUMP_OPTIONS
        if database in schema_only:
            dump.append("--no-data")
        load = ["mysql"] + client.options + [f"--database={derived}"]
        result = ctx.runner.pipe(dump + [database], load, cwd=ctx.copy_dir, env=dict(client.env))
        if result.returncode != 0:
            raise StepFailed(
                f"copying {database} into {derived} failed: {_first_line(result.stderr)}; "
                f"{derived} exists and may be incomplete"
            )


# --- Herd, install and build --------------------------------------------------


def _run_in_copy(ctx: Context, argv: List[str], env: Optional[dict] = None) -> None:
    result = ctx.runner.run(argv, cwd=ctx.copy_dir, env=env)
    if result.returncode != 0:
        raise StepFailed(f"`{' '.join(argv)}` failed: {_first_line(result.stderr or result.stdout)}")


def _copy_name(ctx: Context) -> str:
    return os.path.basename(ctx.copy_dir)


def herd_link(ctx: Context) -> None:
    """A copy in a parked directory is served already; elsewhere it is linked (FR8)."""
    if not ctx.plan.herd.is_parked(ctx.copy_dir):
        _run_in_copy(ctx, ["herd", "link", _copy_name(ctx)])
        ctx.created.append("Herd link")


def herd_secure(ctx: Context) -> None:
    app_url = plan_module._setting(ctx.plan, "APP_URL") or ""
    if app_url.lower().startswith("https://"):
        _run_in_copy(ctx, ["herd", "secure", _copy_name(ctx)])
        ctx.created.append("certificate")


def herd_isolate(ctx: Context) -> None:
    version = ctx.plan.herd.isolated_version(ctx.plan.source_site) if ctx.plan.source_site else None
    if version:
        _run_in_copy(ctx, ["herd", "isolate", version])
        ctx.created.append("isolation")


def composer(ctx: Context) -> None:
    _run_in_copy(ctx, ["herd", "composer", "install", "--no-interaction"])


def storage_link(ctx: Context) -> None:
    _run_in_copy(ctx, ["herd", "php", "artisan", "storage:link"])


def _npm_env(ctx: Context) -> Optional[dict]:
    """With a source `.nvmrc`, the matched Node's bin directory goes first on PATH (FR21)."""
    if not ctx.plan.node_version:
        return None
    bin_dir = node.bin_dir(ctx.args.nvm_dir, ctx.plan.node_version)
    return {"PATH": bin_dir + os.pathsep + os.environ.get("PATH", "")}


def _package(ctx: Context) -> Optional[dict]:
    path = os.path.join(ctx.copy_dir, "package.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise StepFailed(f"package.json cannot be read: {exc}")
    return data if isinstance(data, dict) else {}


def npm_install(ctx: Context) -> None:
    if _package(ctx) is None:
        return
    lockfile = os.path.isfile(os.path.join(ctx.copy_dir, "package-lock.json"))
    _run_in_copy(ctx, ["npm", "ci" if lockfile else "install"], env=_npm_env(ctx))


def npm_build(ctx: Context) -> None:
    package = _package(ctx)
    scripts = package.get("scripts") if package else None
    if isinstance(scripts, dict) and "build" in scripts:
        _run_in_copy(ctx, ["npm", "run", "build"], env=_npm_env(ctx))


STEPS = [
    ("check", check),
    ("clone", clone),
    ("branch", branch),
    ("copy_files", copy_files),
    ("rewrite_config", rewrite_config),
    ("keep_clean", keep_clean),
    ("solo", solo),
    ("sqlite", sqlite_step),
    ("mysql", mysql_step),
    ("herd_link", herd_link),
    ("herd_secure", herd_secure),
    ("herd_isolate", herd_isolate),
    ("composer", composer),
    ("storage_link", storage_link),
    ("npm_install", npm_install),
    ("npm_build", npm_build),
]


def _print_success(ctx: Context) -> None:
    derived = ctx.plan.derived
    print("Created the copy:")
    print(f"  directory      {derived.copy_dir}")
    print(f"  URL            {derived.url}")
    print(f"  branch         {derived.branch}")
    print(f"  cloned branch  {ctx.source_branch} (tracked as origin/{ctx.source_branch})")
    databases = [
        (db, derived.databases[db])
        for _, db in _distinct_databases(ctx)
        if db not in ctx.missing_databases
    ]
    if databases:
        print("  databases")
        for source_db, target in databases:
            print(f"    {target} (from {source_db})")
    for report in ctx.reports:
        print(f"  note: {report}")


def _print_failure(ctx: Context, name: str, reason: str) -> None:
    """The failing step, then each part made before it, one per line (FR11)."""
    print(f"create stopped at {name}: {reason}")
    if ctx.created:
        print("These parts were made before it stopped; `destroy` removes them:")
        for part in ctx.created:
            print(f"  created: {part}")


def run(args, runner) -> int:
    ctx = Context(args=args, runner=runner)
    for name, step in list(STEPS):
        try:
            step(ctx)
        except StepFailed as exc:
            _print_failure(ctx, name, exc.reason)
            return 1
        except OSError as exc:
            _print_failure(ctx, name, str(exc))
            return 1
    _print_success(ctx)
    return 0
