"""`plan`: what `create` would do, and every reason it would refuse (FR3).

`gather` reads the source, Herd's files and MySQL and runs only read-only
commands: `git --no-optional-locks status`, `git rev-parse`, `git show-ref`,
`SHOW DATABASES`, `SELECT @@datadir` and `SELECT … FROM information_schema`.
`create` uses the same `gather`, so it refuses exactly when `plan` reports a
blocking conflict.
"""

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import config
import herd_state
import mysql
import names
import node
import preconditions
import system

ALWAYS_REQUIRED = ("herd", "git", "mysql", "mysqldump")


@dataclass
class Connection:
    """One MySQL server, as the files that name it reach it."""

    client: mysql.Client
    databases: List[str] = field(default_factory=list)
    server_databases: List[str] = field(default_factory=list)
    sizes: Dict[str, int] = field(default_factory=dict)
    datadir: Optional[str] = None
    free: Optional[int] = None


@dataclass
class Plan:
    source_dir: str
    blocking: List[str] = field(default_factory=list)
    reports: List[str] = field(default_factory=list)
    derived: Optional[names.Derived] = None
    herd: Optional[herd_state.HerdState] = None
    source_site: Optional[str] = None
    resolved: Optional[config.Resolved] = None
    changes: Dict[str, Dict[str, str]] = field(default_factory=dict)
    connections: List[Connection] = field(default_factory=list)
    node_version: Optional[str] = None

    @property
    def total_size(self) -> int:
        return sum(sum(c.sizes.get(db, 0) for db in c.databases) for c in self.connections)


def human(n_bytes: int) -> str:
    """Bytes in binary units with one decimal (`1.5 GiB`)."""
    value = float(n_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n_bytes} B"


def _connections(resolved: config.Resolved) -> List[Connection]:
    """The MySQL servers the source's files name, each with its databases."""
    found: Dict[Tuple, Connection] = {}
    for settings in resolved.files.values():
        if config._value(settings, "DB_CONNECTION") != "mysql":
            continue
        database = settings.get("DB_DATABASE")
        if database is None or database.origin == config.DEFAULT or not database.value:
            continue
        client = mysql.client({key: s.value for key, s in settings.items()})
        key = (tuple(client.options), tuple(sorted(client.env.items())))
        connection = found.setdefault(key, Connection(client))
        if database.value not in connection.databases:
            connection.databases.append(database.value)
    return list(found.values())


def _first_line(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[0] if lines else "no message"


def _read_server(plan: Plan, connection: Connection, runner) -> None:
    cwd = plan.source_dir
    shown = mysql.query(runner, connection.client, "SHOW DATABASES", cwd)
    if shown.returncode != 0:
        plan.blocking.append(f"MySQL cannot be queried: {_first_line(shown.stderr)}")
        return
    connection.server_databases = [line.strip() for line in shown.stdout.splitlines() if line.strip()]

    listed = ", ".join(mysql.quoted(db) for db in connection.databases)
    sizes = mysql.query(
        runner,
        connection.client,
        "SELECT table_schema, SUM(data_length + index_length) FROM information_schema.TABLES "
        f"WHERE table_schema IN ({listed}) GROUP BY table_schema",
        cwd,
    )
    if sizes.returncode != 0:
        plan.blocking.append(f"MySQL cannot report database sizes: {_first_line(sizes.stderr)}")
    else:
        for line in sizes.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) == 2 and parts[1].strip().isdigit():
                connection.sizes[parts[0].strip()] = int(parts[1])

    datadir = mysql.query(runner, connection.client, "SELECT @@datadir", cwd)
    if datadir.returncode != 0 or not datadir.stdout.strip():
        plan.blocking.append("MySQL does not report its data directory, so free space is unknown")
    else:
        connection.datadir = datadir.stdout.strip().splitlines()[0]
        try:
            connection.free = system.disk_free(connection.datadir)
        except OSError:
            plan.blocking.append(f"free space on MySQL's data directory {connection.datadir} cannot be read")


def _check_binaries(plan: Plan) -> None:
    required = list(ALWAYS_REQUIRED)
    if os.path.isfile(os.path.join(plan.source_dir, "package.json")):
        required.append("npm")
    for name in required:
        if not system.which(name):
            plan.blocking.append(f"the required program {name} is not on PATH")


def _check_node(plan: Plan, nvm_dir: str) -> None:
    nvmrc = os.path.join(plan.source_dir, ".nvmrc")
    try:
        with open(nvmrc, encoding="utf-8", errors="replace") as fh:
            value = fh.read().strip()
    except OSError:
        return
    plan.node_version = node.match(nvm_dir, value)
    if plan.node_version is None:
        plan.blocking.append(
            f".nvmrc asks for Node {value!r}, and no installed version under {nvm_dir} matches"
        )


def _check_names(plan: Plan, runner) -> None:
    derived, herd = plan.derived, plan.herd
    if os.path.lexists(derived.copy_dir):
        plan.blocking.append(f"the copy's directory {derived.copy_dir} already exists")
    if plan.source_site == derived.site:
        plan.blocking.append(f"the copy's site name {derived.site} is the source's site name")
    if herd.is_linked(derived.site):
        plan.blocking.append(f"Herd's Sites/{derived.site} already exists")
    branch = runner.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{derived.branch}"],
        cwd=plan.source_dir,
    )
    if branch.returncode == 0:
        plan.blocking.append(f"the source already has a branch {derived.branch}")

    host = urlsplit(plan.derived.url).hostname or ""
    app_url = _setting(plan, "APP_URL")
    source_host = urlsplit(app_url).hostname or ""
    source_tld = source_host.rsplit(".", 1)[-1] if "." in source_host else source_host
    if source_tld != herd.tld:
        plan.blocking.append(
            f"APP_URL's host {source_host or '(none)'} does not end in Herd's tld .{herd.tld}, "
            f"so the copy's URL {host} would not match how the source is served"
        )

    sources = {db for connection in plan.connections for db in connection.databases}
    for connection in plan.connections:
        for source_db in connection.databases:
            target = derived.databases[source_db]
            if target in connection.server_databases:
                plan.blocking.append(f"the derived database {target} already exists")
            if target in sources:
                plan.blocking.append(
                    f"the derived database {target} is also a database the source uses"
                )
            if connection.server_databases and source_db not in connection.server_databases:
                plan.reports.append(
                    f"the source's database {source_db} does not exist in MySQL, so there is no data to clone"
                )


def _setting(plan: Plan, key: str) -> str:
    settings = plan.resolved.files.get(".env", {})
    setting = settings.get(key)
    return setting.value if setting is not None and setting.origin != config.DEFAULT else ""


def gather(source_dir: str, description: str, herd_config_dir: str, nvm_dir: str, runner) -> Plan:
    """Everything `plan` prints and `create` needs, with every blocking conflict."""
    plan = Plan(source_dir=os.path.abspath(source_dir))
    plan.blocking.extend(preconditions.check(plan.source_dir, runner))
    _check_binaries(plan)

    try:
        plan.herd = herd_state.load(herd_config_dir)
    except herd_state.HerdConfigMissing as exc:
        plan.blocking.append(exc.reason)

    plan.resolved = config.resolve(plan.source_dir)
    for conflict in config.conflicts(plan.resolved):
        (plan.blocking if conflict.blocking else plan.reports).append(conflict.message)
    for found in config.hardcoded_prefixes(plan.source_dir):
        plan.reports.append(
            f"{found.file}:{found.line}: {found.key} is a literal string, "
            "so the copy would share it with the source"
        )
    _check_node(plan, nvm_dir)
    if plan.herd is None:
        return plan

    plan.source_site = plan.herd.source_site(plan.source_dir)
    if plan.source_site is None:
        plan.blocking.append(
            "the source is not a Herd site: no Sites/ link points to it and its parent is not parked"
        )

    plan.connections = _connections(plan.resolved)
    databases = [db for c in plan.connections for db in c.databases]
    source = names.Source(
        path=plan.source_dir,
        app_name=_setting(plan, "APP_NAME") or "Laravel",
        app_url=_setting(plan, "APP_URL") or "http://localhost",
        databases=databases,
        tld=plan.herd.tld,
    )
    try:
        plan.derived = names.derive(description, source)
    except names.NameRefused as exc:
        plan.blocking.append(exc.reason)
        return plan
    try:
        plan.changes = config.plan_changes(plan.resolved, plan.derived)
    except KeyError as exc:
        plan.blocking.append(f"no derived name for the database {exc.args[0]}")

    for connection in plan.connections:
        _read_server(plan, connection, runner)
    _check_names(plan, runner)

    frees = {c.datadir: c.free for c in plan.connections if c.free is not None}
    for datadir, free in frees.items():
        total = sum(
            sum(c.sizes.get(db, 0) for db in c.databases)
            for c in plan.connections
            if c.datadir == datadir
        )
        if free < 2 * total:
            plan.blocking.append(
                f"free space on MySQL's volume is {human(free)}, under twice the "
                f"{human(total)} of databases to clone"
            )
    return plan


def _print(plan: Plan) -> None:
    derived = plan.derived
    if derived is not None:
        print("The copy:")
        print(f"  slug and branch   {derived.slug}")
        print(f"  directory         {derived.copy_dir}")
        print(f"  Herd site         {derived.site}")
        print(f"  APP_NAME          {derived.app_name}")
        print(f"  URL               {derived.url}")
    if plan.changes:
        print("Rewrites:")
        for file_name, changes in plan.changes.items():
            if not changes:
                continue
            print(f"  {file_name}")
            for key, value in changes.items():
                print(f"    {key} = {value}")
    if plan.connections:
        print("Databases to clone:")
        for connection in plan.connections:
            for db in connection.databases:
                target = derived.databases.get(db, "?") if derived else "?"
                size = connection.sizes.get(db, 0)
                print(f"  {db} -> {target}  ({human(size)})")
            if connection.free is not None:
                print(f"  free space on MySQL's volume ({connection.datadir}): {human(connection.free)}")
    if plan.node_version:
        print(f"Node: {plan.node_version} (from .nvmrc)")
    if plan.reports:
        print("Reported, not blocking:")
        for report in plan.reports:
            print(f"  {report}")
    if plan.blocking:
        print("Blocking conflicts:")
        for reason in plan.blocking:
            print(f"  {reason}")
        print(f"create would refuse: {len(plan.blocking)} blocking conflict(s).")
    else:
        print("No blocking conflict: create can run.")


def run(args, runner) -> int:
    plan = gather(args.source, args.description, args.herd_config_dir, args.nvm_dir, runner)
    _print(plan)
    return 1 if plan.blocking else 0
