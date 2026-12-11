"""The copies of a source, and the `status` subcommand (FR12).

A copy is a sibling directory `{source dir name}-{slug}` that is a git clone
whose `origin`, after `os.path.realpath`, is the source. `status` prints one
block per copy:

    slug: {slug}
      path: {copy directory}
      url: {APP_URL in the copy's own .env}
      branch: {current branch}
      cloned from: {what {slug}@{upstream} resolves to}
      unmerged: {commits on {slug} not in {slug}@{upstream}, after git fetch --prune origin}
      tree: clean | dirty
      database {derived}: present | absent | unknown

A value git or the files cannot give is shown as `unknown`.
"""

import os
from dataclasses import dataclass
from typing import Dict, List, Optional

import config
import envfile
import mysql
import names
import plan as plan_module

UNKNOWN = "unknown"


@dataclass
class Copy:
    path: str
    slug: str


def _git(runner, cwd: str, *args: str) -> Optional[str]:
    """Stripped stdout of a git command in `cwd`, or None when it fails."""
    result = runner.run(["git", "--no-optional-locks"] + list(args), cwd=cwd)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def find(source_dir: str, runner) -> List[Copy]:
    """Every sibling `{source dir name}-*` clone whose origin is the source."""
    source = os.path.realpath(source_dir)
    parent, dir_name = os.path.split(os.path.abspath(source_dir).rstrip(os.sep))
    prefix = f"{dir_name}-"
    try:
        entries = sorted(os.listdir(parent))
    except OSError:
        return []
    found: List[Copy] = []
    for entry in entries:
        path = os.path.join(parent, entry)
        if not entry.startswith(prefix) or len(entry) == len(prefix):
            continue
        if os.path.islink(path) or not os.path.isdir(path):
            continue
        if not os.path.exists(os.path.join(path, ".git")):
            continue
        origin = _git(runner, path, "config", "--get", "remote.origin.url")
        if not origin or not os.path.isabs(origin):
            continue
        if os.path.realpath(origin) != source:
            continue
        found.append(Copy(path=path, slug=entry[len(prefix):]))
    return found


def _app_url(copy_dir: str) -> str:
    try:
        with open(os.path.join(copy_dir, ".env"), encoding="utf-8", newline="") as fh:
            entry = envfile.parse(fh.read()).get("APP_URL")
    except (OSError, UnicodeDecodeError):
        return UNKNOWN
    return entry.value if entry is not None else UNKNOWN


def _derived(slug: str, resolved: config.Resolved) -> Dict[str, str]:
    """Source database -> the name the slug derives from it."""
    suffix = names.underscored(slug)
    return {db: f"{db}_{suffix}" for db in resolved.mysql_databases()}


def _presence(source_dir: str, resolved: config.Resolved, runner) -> Dict[str, Optional[List[str]]]:
    """Source database -> its server's database list, or None when MySQL fails."""
    listed: Dict[str, Optional[List[str]]] = {}
    for connection in plan_module._connections(resolved):
        shown = mysql.query(runner, connection.client, "SHOW DATABASES", source_dir)
        databases = None
        if shown.returncode == 0:
            databases = [line.strip() for line in shown.stdout.splitlines() if line.strip()]
        for db in connection.databases:
            listed.setdefault(db, databases)
    return listed


def _print_copy(copy: Copy, derived: Dict[str, str], presence, runner) -> None:
    slug = copy.slug
    branch = _git(runner, copy.path, "rev-parse", "--abbrev-ref", "HEAD") or UNKNOWN
    upstream = _git(runner, copy.path, "rev-parse", "--abbrev-ref", f"{slug}@{{upstream}}")
    fetched = _git(runner, copy.path, "fetch", "-q", "--prune", "origin") is not None
    unmerged = None
    if upstream is not None and fetched:
        unmerged = _git(runner, copy.path, "rev-list", "--count", f"{slug}@{{upstream}}..{slug}")
    porcelain = _git(runner, copy.path, "status", "--porcelain")
    tree = UNKNOWN if porcelain is None else ("dirty" if porcelain else "clean")

    print(f"slug: {slug}")
    print(f"  path: {copy.path}")
    print(f"  url: {_app_url(copy.path)}")
    print(f"  branch: {branch}")
    print(f"  cloned from: {upstream or UNKNOWN}")
    print(f"  unmerged: {unmerged or UNKNOWN}")
    print(f"  tree: {tree}")
    for source_db, name in derived.items():
        databases = presence.get(source_db)
        if databases is None:
            state = UNKNOWN
        else:
            state = "present" if name in databases else "absent"
        print(f"  database {name}: {state}")


def run(args, runner) -> int:
    source_dir = os.path.abspath(args.source)
    found = find(source_dir, runner)
    if not found:
        print(f"no copies of {source_dir}")
        return 0
    resolved = config.resolve(source_dir)
    presence = _presence(source_dir, resolved, runner)
    for index, copy in enumerate(found):
        if index:
            print()
        _print_copy(copy, _derived(copy.slug, resolved), presence, runner)
    return 0
