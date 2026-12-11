"""The `destroy` subcommand: guards (FR13, FR18) and removal (FR14).

`destroy {slug}`, run in the source, refuses and removes nothing unless every
guard passes; without `--confirm` it prints what it would remove and stops.

A database is dropped only when it is derived from the slug and the source
configuration, a `DB_DATABASE` value in the copy's own `.env*` or phpunit file
names it, and no `DB_DATABASE` value in the source's config names it.
Parallel-test databases `^{derived}_test_[0-9]+$` go with their base name.

When the copy's directory is missing, the copy's config cannot be read, so its
derived databases are reported as orphaned and none is dropped; any Herd parts
left for the site are removed. A copy that holds REMOVING, or nothing, is one
an earlier run had started deleting: its guards and databases were settled
then, so the next `--confirm` checks only where it is and for processes, and
finishes deleting it.
"""

import filecmp
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import config
import envfile
import herd_state
import mysql
import names
import phpunit_xml
import plan as plan_module

SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class Refused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Target:
    slug: str
    source_dir: str
    copy_dir: str
    site: str
    herd: herd_state.HerdState
    exists: bool = False
    # The copy holds REMOVING, or nothing: an earlier removal stopped part-way.
    finishing: bool = False
    # (client, database) for each database to drop, in order.
    drops: List[Tuple[mysql.Client, str]] = field(default_factory=list)
    orphans: List[str] = field(default_factory=list)
    reports: List[str] = field(default_factory=list)
    # PIDs running in the copy, stopped before anything is removed.
    stops: List[str] = field(default_factory=list)
    # PID -> command name, shown in the plan so the user knows what stops.
    commands: Dict[str, str] = field(default_factory=dict)


def _first_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[0] if lines else "no message"


def _git(runner, cwd: str, *args: str):
    return runner.run(["git", "--no-optional-locks"] + list(args), cwd=cwd)


def _read(path: str) -> Optional[str]:
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def named_databases(directory: str) -> List[str]:
    """Every `DB_DATABASE` value in `directory`'s `.env*` and phpunit files."""
    found: List[str] = []
    try:
        entries = sorted(os.listdir(directory))
    except OSError:
        return found
    for entry in entries:
        path = os.path.join(directory, entry)
        if entry.startswith(".env"):
            parse = envfile.parse
        elif entry in config.PHPUNIT_FILES:
            parse = phpunit_xml.parse
        else:
            continue
        if not os.path.isfile(path):
            continue
        text = _read(path)
        if text is None:
            continue
        try:
            setting = parse(text).get("DB_DATABASE")
        except ValueError:
            continue
        if setting is not None and setting.value and setting.value not in found:
            found.append(setting.value)
    return found


# The files `create` writes into the copy before `keep_clean` hides them from
# git. A create that stopped early leaves them showing; they are not the
# user's work, so they do not make the tree dirty.
CREATE_FILES = frozenset(config.FILES + ("solo.yml",))

# Written into the copy before its contents are deleted and removed last, so a
# removal that stopped part-way is finished by the next `destroy --confirm`.
REMOVING = ".herd-worktree-removing"


_SQLITE_HEADER = b"SQLite format 3\x00"


def _is_sqlite(path: str) -> bool:
    with open(path, "rb") as fh:
        return fh.read(len(_SQLITE_HEADER)) == _SQLITE_HEADER


def _copied_unchanged(path: str, copy_dir: str, source_dir: str) -> bool:
    """An untracked file `create` copied from the source: a `--copy` file
    byte-for-byte the source's, a symlink pointing where the source's does, or
    a SQLite database where the source holds one (`create` copies it by backup,
    which rewrites header bytes, and a finished copy excludes it from git)."""
    try:
        return _same_copy(os.path.join(copy_dir, path), os.path.join(source_dir, path))
    except OSError:
        return False  # unreadable: counted as a change, so destroy refuses


def _same_copy(mine: str, theirs: str) -> bool:
    if os.path.islink(theirs) and not os.path.islink(mine):
        theirs = os.path.realpath(theirs)  # --copy follows links
    if os.path.islink(mine) or os.path.islink(theirs):
        return os.path.islink(mine) and os.path.islink(theirs) and os.readlink(mine) == os.readlink(theirs)
    if not (os.path.isfile(mine) and os.path.isfile(theirs)):
        return False
    if _is_sqlite(mine) and _is_sqlite(theirs):
        return True
    return filecmp.cmp(mine, theirs, shallow=False)


# The keys create rewrites, by file: a tracked create file changed only on
# lines naming them is create's rewrite, not the user's work.
_REWRITTEN = {name: config.REWRITE_KEYS for name in config.FILES}
_REWRITTEN["solo.yml"] = ("name:",)


def _only_rewritten(runner, copy_dir: str, path: str) -> bool:
    # Against HEAD, so a staged edit under an unstaged rewrite is seen too.
    diff = _git(runner, copy_dir, "diff", "-U0", "--no-color", "HEAD", "--", path)
    if diff.returncode != 0:
        return False
    keys = _REWRITTEN.get(path, ())
    changed = [
        line for line in diff.stdout.splitlines()
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]
    return bool(changed) and all(any(key in line for key in keys) for line in changed)


def _changes(porcelain_z: str, copy_dir: str, source_dir: str, runner=None) -> List[str]:
    """Paths `git status --porcelain -z -uall` reports, leaving out create's own
    files (an untracked CREATE_FILES file, or a tracked one changed only on the
    lines create rewrites) and untracked files that are unchanged copies of
    the source's."""
    entries = porcelain_z.split("\0")
    found: List[str] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            index += 1  # the rename's source path follows
            found.append(path)
            continue
        if path in CREATE_FILES and (
            code == "??" or (runner is not None and _only_rewritten(runner, copy_dir, path))
        ):
            continue
        if code == "??" and _copied_unchanged(path, copy_dir, source_dir):
            continue
        found.append(path)
    return found


def _check_place(target: Target) -> None:
    copy_dir, source = target.copy_dir, os.path.realpath(target.source_dir)
    if os.path.islink(copy_dir):
        raise Refused(f"{copy_dir} is a symlink, not a copy's directory")
    if os.path.realpath(copy_dir) == source:
        raise Refused(f"{copy_dir} resolves to the source")
    if not os.path.isdir(copy_dir):
        raise Refused(f"{copy_dir} is not a directory")


def _finishing(copy_dir: str) -> bool:
    return os.path.isfile(os.path.join(copy_dir, REMOVING)) or not os.listdir(copy_dir)


def _check_directory(target: Target, args, runner) -> None:
    copy_dir, source = target.copy_dir, os.path.realpath(target.source_dir)
    top = _git(runner, copy_dir, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(copy_dir):
        raise Refused(f"{copy_dir} is not a git repository")
    origin = _git(runner, copy_dir, "config", "--get", "remote.origin.url")
    url = origin.stdout.strip()
    if origin.returncode != 0 or not os.path.isabs(url) or os.path.realpath(url) != source:
        raise Refused(f"{copy_dir} is not a clone of the source: its origin is {url or 'not set'}")
    status = _git(runner, copy_dir, "status", "--porcelain", "-z", "--untracked-files=all")
    if status.returncode != 0:
        raise Refused(f"git status failed in {copy_dir}: {_first_line(status.stderr)}")
    changed = _changes(status.stdout, copy_dir, target.source_dir, runner)
    if changed:
        raise Refused(
            f"{copy_dir} has uncommitted changes ({', '.join(changed[:3])}); commit or remove them first"
        )
    if not args.discard:
        # --prune: a branch the source deleted must not still count as in the source.
        fetched = _git(runner, copy_dir, "fetch", "-q", "--prune", "origin")
        if fetched.returncode != 0:
            raise Refused(f"git fetch origin failed in {copy_dir}: {_first_line(fetched.stderr)}")
        slug = target.slug
        # A create that failed before its `branch` step leaves no slug branch;
        # the count of every ref below still finds any commit made since.
        has_branch = _git(runner, copy_dir, "rev-parse", "--verify", "-q", f"refs/heads/{slug}").returncode == 0
        if has_branch:
            count = _git(runner, copy_dir, "rev-list", "--count", f"{slug}@{{upstream}}..{slug}")
            if count.returncode != 0:
                raise Refused(
                    f"the commits on {slug} not in the branch it was cloned from cannot be counted: "
                    f"{_first_line(count.stderr)}; use --discard to remove it anyway"
                )
            if count.stdout.strip() != "0":
                raise Refused(
                    f"{slug} has {count.stdout.strip()} commits not merged into the branch it was cloned "
                    "from; merge them back, or use --discard to remove them"
                )
        stashes = _git(runner, copy_dir, "stash", "list")
        if stashes.returncode != 0 or stashes.stdout.strip():
            raise Refused(f"{copy_dir} has stashed changes; apply or drop them, or use --discard")
        # Work elsewhere in the copy: any ref (another branch, a tag, a
        # detached HEAD) holding commits no branch of the source has.
        # The source's own tags (cloned with it) hold nothing of the copy's.
        tags = _git(runner, copy_dir, "ls-remote", "--tags", "origin")
        source_tags = [line.split()[0] for line in tags.stdout.splitlines() if line.split()]
        elsewhere = _git(
            runner, copy_dir, "rev-list", "--count", "--ignore-missing", "--all", "HEAD", "--not", "--remotes=origin", *source_tags
        )
        if elsewhere.returncode != 0:
            raise Refused(
                f"the commits in {copy_dir} not on the source cannot be counted: "
                f"{_first_line(elsewhere.stderr)}; use --discard to remove it anyway"
            )
        if elsewhere.stdout.strip() != "0":
            n = elsewhere.stdout.strip()
            raise Refused(
                f"{copy_dir} has {n} commit{'' if n == '1' else 's'} on its branches, tags or HEAD "
                "that no branch of the source holds; merge them back, or use --discard to remove them"
            )
    _check_processes(target, runner)


def _check_processes(target: Target, runner) -> None:
    """Fill `stops` with the processes running in the copy. They belong to
    the copy (its shells, servers and watchers), so `--confirm` stops them;
    destroy refuses only when it cannot look, or when it runs in the copy."""
    copy_dir = target.copy_dir
    # pgrep compiles POSIX ERE, where `\s` is not whitespace; a literal space
    # and tab in brackets mean the same in ERE and in Python's re.
    pattern = re.escape(copy_dir) + "(/|[ \t]|$)"
    found = runner.run(["pgrep", "-f", pattern], cwd=target.source_dir)
    if found.returncode not in (0, 1):
        raise Refused(f"pgrep could not check for processes in {copy_dir}: {_first_line(found.stderr)}")
    pids = found.stdout.split() if found.returncode == 0 else []
    # A process started in the copy (`php artisan horizon`, `npm run dev`)
    # names no path; its working directory does.
    if os.path.isdir(copy_dir):
        for pid, command in _working_in(runner, copy_dir):
            target.commands[pid] = command
            if pid not in pids:
                pids.append(pid)
    own = _own_line(runner, copy_dir)
    if any(pid in own for pid in pids):
        raise Refused(f"destroy is running inside {copy_dir}; run it from the source")
    if pids:
        listed = runner.run(["ps", "-o", "pid=,comm=", "-p", ",".join(pids)], cwd=copy_dir)
        for line in listed.stdout.splitlines():
            fields = line.split(None, 1)
            if len(fields) == 2:
                target.commands[fields[0]] = os.path.basename(fields[1].strip())
    target.stops = pids


def _own_line(runner, cwd: str) -> set:
    """This process and its ancestors, which destroy must never stop."""
    line, pid = set(), os.getpid()
    while pid > 1 and str(pid) not in line:
        line.add(str(pid))
        out = runner.run(["ps", "-o", "ppid=", "-p", str(pid)], cwd=cwd).stdout.strip()
        pid = int(out) if out.isdigit() else 0
    return line


def _alive(runner, pids: List[str], cwd: str) -> List[str]:
    """The PIDs still running; a zombie (ended, waiting for its parent to
    read its status) holds no directory open, so it counts as gone."""
    listed = runner.run(["ps", "-o", "pid=,stat=", "-p", ",".join(pids)], cwd=cwd)
    running = set()
    for line in listed.stdout.splitlines():
        fields = line.split()
        if fields and not (len(fields) > 1 and fields[1].startswith("Z")):
            running.add(fields[0])
    return [pid for pid in pids if pid in running]


def _stop(runner, pids: List[str], cwd: str, wait: float = 5.0) -> List[str]:
    """SIGTERM, then SIGKILL what is left after `wait` seconds; returns the
    PIDs still running after both. Run with the copy as `cwd`: these are its
    processes."""
    runner.run(["kill", "-TERM", *pids], cwd=cwd)
    deadline = time.monotonic() + wait
    left = _alive(runner, pids, cwd)
    while left and time.monotonic() < deadline:
        time.sleep(0.1)
        left = _alive(runner, left, cwd)
    if left:
        runner.run(["kill", "-KILL", *left], cwd=cwd)
        time.sleep(0.2)
        left = _alive(runner, left, cwd)
    return left


def _working_in(runner, copy_dir: str) -> List[Tuple[str, str]]:
    """(PID, command) of processes whose working directory is in the copy,
    from lsof; lsof itself, run there, is left out."""
    real = os.path.realpath(copy_dir)
    listed = runner.run(["lsof", "-a", "-d", "cwd", "-F", "pcn"], cwd=copy_dir)
    found: List[Tuple[str, str]] = []
    pid, command = "", ""
    for line in listed.stdout.splitlines():
        tag, value = line[:1], line[1:]
        if tag == "p":
            pid, command = value, ""
        elif tag == "c":
            command = value
        elif tag == "n" and command != "lsof":
            if value == real or value.startswith(real + os.sep):
                if pid not in [p for p, _ in found]:
                    found.append((pid, command))
    return found


def _server(client: mysql.Client) -> tuple:
    """The server a client reaches: its options without the user (as create
    dedups the databases it clones)."""
    return tuple(o for o in client.options if not o.startswith("--user="))


def _plan_databases(target: Target, runner) -> None:
    """Fill `drops` (or `orphans`), refusing when a due database breaks a rule."""
    resolved = config.resolve(target.source_dir)
    suffix = names.underscored(target.slug)
    source_named = set(named_databases(target.source_dir)) | set(resolved.mysql_databases())
    readable = target.exists and not target.finishing
    copy_named = named_databases(target.copy_dir) if readable else []
    derived_names = []
    dropping = set()
    for connection in plan_module._connections(resolved):
        shown = mysql.query(runner, connection.client, "SHOW DATABASES", target.source_dir)
        if shown.returncode != 0:
            raise Refused(f"MySQL cannot be reached: {_first_line(shown.stderr)}")
        on_server = [line.strip() for line in shown.stdout.splitlines() if line.strip()]
        for source_db in connection.databases:
            derived = f"{source_db}_{suffix}"
            derived_names.append(derived)
            parallel = re.compile(re.escape(derived) + r"_test_[0-9]+")
            due = ([derived] if derived in on_server else []) + [
                db for db in on_server if parallel.fullmatch(db)
            ]
            if not due:
                continue
            if not readable:
                target.orphans.extend(due)
                continue
            if derived in source_named:
                raise Refused(f"{derived} is named in the source's configuration, so it is not dropped")
            if derived not in copy_named:
                raise Refused(
                    f"{derived} is not named by a DB_DATABASE in the copy's own configuration, "
                    "so it is not dropped"
                )
            for db in due:
                key = (_server(connection.client), db)
                if db not in source_named and key not in dropping:
                    dropping.add(key)
                    target.drops.append((connection.client, db))
    for name in copy_named:
        if name not in derived_names and name not in source_named:
            target.reports.append(
                f"{name} is named by the copy's configuration but not derived from {target.slug}; "
                "it is not dropped"
            )


def _herd_steps(target: Target) -> List[List[str]]:
    site, herd = target.site, target.herd
    steps = []
    if herd.isolated_version(site):
        steps.append(["herd", "unisolate"] if target.exists else ["herd", "unisolate", f"--site={site}"])
    if herd.is_secured(site):
        steps.append(["herd", "unsecure", site])
    if herd.is_linked(site):
        steps.append(["herd", "unlink", site])
    return steps


def _print_plan(target: Target, herd_steps: List[List[str]], confirm: bool) -> None:
    verb = "Removing" if confirm else "Would remove"
    print(f"{verb}:")
    if target.finishing:
        print(f"  directory: {target.copy_dir} (finishing a removal that stopped part-way)")
    elif target.exists:
        print(f"  directory: {target.copy_dir}")
    for pid in target.stops:
        name = target.commands.get(pid)
        label = f"pid {pid} ({name})" if name else f"pid {pid}"
        print(f"  process: {label}, running in the copy (stopped first)")
    for _, db in target.drops:
        print(f"  database: {db}")
    for argv in herd_steps:
        print(f"  herd: {' '.join(argv)}")
    gone = "configuration cannot be read" if target.finishing else "directory is gone"
    for db in target.orphans:
        print(f"  orphaned database {db}: the copy's {gone}, so it is not dropped")
    for line in target.reports:
        print(f"  note: {line}")


def _remove(copy_dir: str) -> None:
    """Delete the copy without following a symlink out of it. REMOVING is
    written first and deleted last, so a run that stops part-way leaves it."""
    marker = os.path.join(copy_dir, REMOVING)
    with open(marker, "w", encoding="utf-8"):
        pass
    for name in os.listdir(copy_dir):
        if name == REMOVING:
            continue
        path = os.path.join(copy_dir, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)
    os.unlink(marker)
    os.rmdir(copy_dir)


def run(args, runner) -> int:
    slug = args.slug
    if not SLUG.match(slug):
        print(f"destroy refused: {slug!r} is not a slug (lower-case letters, digits and single hyphens)")
        return 1
    source_dir = os.path.abspath(args.source)
    parent, dir_name = os.path.split(source_dir.rstrip(os.sep))
    site = f"{dir_name}-{slug}"
    try:
        herd = herd_state.load(args.herd_config_dir)
    except herd_state.HerdConfigMissing as exc:
        print(f"destroy refused: {exc.reason}")
        return 1
    target = Target(slug, source_dir, os.path.join(parent, site), site, herd)
    target.exists = os.path.lexists(target.copy_dir)
    try:
        if target.exists:
            _check_place(target)
            target.finishing = _finishing(target.copy_dir)
            if target.finishing:
                _check_processes(target, runner)
            else:
                _check_directory(target, args, runner)
        _plan_databases(target, runner)
    except Refused as exc:
        print(f"destroy refused: {exc.reason}")
        return 1
    except OSError as exc:
        print(f"destroy refused: {exc}")
        return 1

    herd_steps = _herd_steps(target)
    _print_plan(target, herd_steps, args.confirm)
    if not args.confirm:
        print("Nothing was removed. Run again with --confirm to remove these.")
        return 0

    if target.stops:
        left = _stop(runner, target.stops, target.copy_dir)
        if left:
            print(f"destroy stopped: pid {', '.join(left)} in {target.copy_dir} did not exit; nothing was removed")
            return 1
    for client, db in target.drops:
        dropped = mysql.query(runner, client, f"DROP DATABASE {mysql.identifier(db)}", source_dir)
        if dropped.returncode != 0:
            print(f"destroy stopped: dropping {db} failed: {_first_line(dropped.stderr)}")
            return 1
    cwd = target.copy_dir if target.exists else parent
    for argv in herd_steps:
        result = runner.run(argv, cwd=cwd)
        if result.returncode != 0:
            print(f"destroy stopped: `{' '.join(argv)}` failed: {_first_line(result.stderr)}")
            return 1
    if target.exists:
        try:
            _remove(target.copy_dir)
        except OSError as exc:
            print(
                f"destroy stopped: removing {target.copy_dir} failed: {exc}; "
                f"run destroy {slug} --confirm again to finish"
            )
            return 1
    print("Done.")
    return 0
