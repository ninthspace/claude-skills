"""Shared helpers for the Story 02-03 S3 tests (destroy: ordered, idempotent,
symlink-safe removal). Not a test module.

Builds on Story 2's destroy fixture (destroy_fixture_02_03_2: `guard_layout`,
`base_copy`, `hand_copy`, `make_shop_layout`, `add_herd_parts`, `run_destroy`,
`dropped`, `herd_calls`), 02-02 S5's failure-report fixture
(report_fixture_02_02_5: `fail_at`, the two arrangements, the `created:`
parser) and 02-02 S5's NFR4 write check (boundary_02_02_5). Their
interfaces hold here unchanged; this module adds:

- `RemovalServer`, a `DestroyServer` with state:
  - `DROP DATABASE `x`` removes `x` from `layout.databases` and
    `CREATE DATABASE `x`` adds it, so a second `destroy` sees the databases
    the first one dropped as gone, and a failed `create` leaves on the server
    the databases its report lists.
  - `herd link NAME` (cwd the copy) makes the `Sites/NAME` link to the cwd,
    `herd secure NAME` the certificate `Certificates/NAME.test.crt` (and
    `.key`), and `herd isolate VERSION` the Nginx file
    `Nginx/{cwd's name}.test` holding `# ISOLATED_PHP_VERSION={VERSION}`, as
    Herd does, so a failed `create` leaves in the Herd fixture the Herd parts
    its report lists, and `HerdState` reads them.
  - `herd unlink NAME` removes `Sites/NAME`, as Herd does. `herd unsecure`
    and `herd unisolate` change no file: the NFR4 snapshot holds Herd's tree
    as outside the copy, so the fake leaves it alone, and these two are
    asserted on the log. (The `Sites/` link is the exception because the
    snapshot skips a link resolving to the copy while the copy exists, and a
    link left dangling once the copy is gone would read as a new entry.)
  - `present_at[i]` is whether the copy's directory existed when call `i` of
    the log was made, so the order of the log and of the deletion can be
    read together.
  - `interrupt_at_herd`: when set, the first `herd` call raises
    `Interrupted` (a BaseException, as a killed run) before it is made.
  - `side_effect`: when set, a callable run once, after the first `herd`
    call succeeds (the controls' forbidden change).

- `assert_nfr4` / `nfr4_violations`: boundary_02_02_5's check over the run,
  given the names the run may drop. `pgrep` calls are left out of the log
  given to it: `pgrep` lists processes and writes nothing, while Story 2's
  `write_calls` counts any program it does not know as a write and so would
  hold `pgrep` to cwd the copy. Everything else is checked as the module
  states.
"""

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
    TESTS_DIR / "02-02-epic-plan-and-create-4",
    TESTS_DIR / "02-02-epic-plan-and-create-5",
    TESTS_DIR / "02-03-epic-status-and-destroy-1",
    TESTS_DIR / "02-03-epic-status-and-destroy-2",
    HERE,
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from boundary_02_02_5 import take_snapshot, violations  # noqa: E402,F401
from create_fixture_02_02_2 import porcelain  # noqa: E402,F401
from destroy_fixture_02_03_2 import (  # noqa: E402,F401
    COPY_NAME,
    SLUG,
    DestroyServer,
    add_herd_parts,
    any_drop,
    base_copy,
    dropped,
    guard_layout,
    hand_copy,
    herd_calls,
    make_shop_layout,
    program,
    run_destroy,
    write,
)
from runner import Result  # noqa: E402

TLD = "test"

_DROP = re.compile(r"^\s*DROP\s+(?:DATABASE|SCHEMA)\s+(?:IF\s+EXISTS\s+)?`((?:[^`]|``)+)`\s*$", re.I)
_CREATE = re.compile(r"^\s*CREATE\s+(?:DATABASE|SCHEMA)\s+(?:IF\s+NOT\s+EXISTS\s+)?`((?:[^`]|``)+)`", re.I)


class Interrupted(BaseException):
    """Raised by RemovalServer to stop a run part-way, as a killed process would."""


class RemovalServer(DestroyServer):
    def __init__(self, layout, copy=None, interrupt_at_herd=False, side_effect=None):
        super().__init__(layout)
        self.copy = str(copy if copy is not None else layout.copy)
        self.interrupt_at_herd = interrupt_at_herd
        self.side_effect = side_effect
        self.present_at = {}

    def run(self, argv, cwd, env=None):
        argv = list(argv)
        name = program(argv)
        if name == "herd" and self.interrupt_at_herd:
            raise Interrupted(f"fixture: run interrupted before {argv!r}")
        index = len(self.calls)
        self.present_at[index] = os.path.isdir(self.copy)
        result = super().run(argv, cwd, env)
        if name == "herd" and result.returncode == 0:
            self._herd(argv, cwd)
            if self.side_effect is not None:
                effect, self.side_effect = self.side_effect, None
                effect()
        return result

    def _answer(self, sql, argv):
        handled = False
        for statement in sql.split(";"):
            match = _DROP.match(statement)
            if match:
                db = match.group(1).replace("``", "`")
                while db in self.layout.databases:
                    self.layout.databases.remove(db)
                handled = True
                continue
            match = _CREATE.match(statement)
            if match:
                db = match.group(1).replace("``", "`")
                if db not in self.layout.databases:
                    self.layout.databases.append(db)
                handled = True
        if handled:
            return Result(0, "", "")
        return super()._answer(sql, argv)

    def _herd(self, argv, cwd):
        sub = argv[1] if len(argv) > 1 else ""
        operands = [a for a in argv[2:] if not a.startswith("-")]
        herd = Path(self.layout.herd)
        here = os.path.basename(str(cwd).rstrip(os.sep))
        if sub == "link":
            name = operands[0] if operands else here
            link = herd / "Sites" / name
            if not os.path.lexists(str(link)):
                os.symlink(str(cwd), str(link))
        elif sub == "secure":
            name = operands[0] if operands else here
            add_herd_parts(self.layout, name, cwd, link=False, secure=True, isolate=False)
        elif sub == "isolate":
            version = operands[0] if operands else "8.4"
            write(
                herd / "Nginx" / f"{here}.{TLD}",
                f"# ISOLATED_PHP_VERSION={version}\nserver {{\n    listen 127.0.0.1:80;\n}}\n",
            )
        elif sub == "unlink":
            name = operands[0] if operands else here
            link = herd / "Sites" / name
            if os.path.islink(str(link)):
                os.unlink(str(link))


# --- preparing layouts ------------------------------------------------------------


def prepare(layout):
    """Make `pgrep` findable (Story 2's guard_layout does the same)."""
    layout.available.add("pgrep")
    return layout


def shop_layout(tmp_path, monkeypatch):
    """Story 2's `shop` source (`.env`: shop; phpunit.xml: shop_old), with `layout.copy` set for slug `x`."""
    layout = make_shop_layout(tmp_path, monkeypatch)
    layout.copy = layout.work / "shop-x"
    return layout


# --- NFR4 -------------------------------------------------------------------------


def nfr4_violations(layout, before, calls, allowed):
    checked = [c for c in calls if c.is_pipe or program(c.argv) != "pgrep"]
    return violations(layout, before, checked, list(allowed))


def assert_nfr4(layout, before, calls, allowed):
    found = nfr4_violations(layout, before, calls, allowed)
    assert found == [], "writes outside the copy (NFR4):\n" + "\n".join(found)


# --- reading the log --------------------------------------------------------------


def _same(a, b):
    return os.path.realpath(str(a)) == os.path.realpath(str(b))


def drop_indexes(calls):
    return [i for i, c in enumerate(calls) if not c.is_pipe and program(c.argv) == "mysql" and dropped([c])]


def herd_indexes(calls, sub):
    return [
        i
        for i, c in enumerate(calls)
        if not c.is_pipe and program(c.argv) == "herd" and len(c.argv) > 1 and c.argv[1] == sub
    ]


def names_site(argv, site):
    args = list(argv[2:])
    for i, arg in enumerate(args):
        if arg == site or arg == f"--site={site}":
            return True
        if arg == "--site" and i + 1 < len(args) and args[i + 1] == site:
            return True
    return False


def unisolate_indexes(calls, site, copy):
    """`herd unisolate` calls for the site: naming it, or with no site and cwd the copy."""
    found = []
    for i in herd_indexes(calls, "unisolate"):
        call = calls[i]
        named = any(a.startswith("--site") for a in call.argv[2:])
        if names_site(call.argv, site) or (not named and call.cwd is not None and _same(call.cwd, copy)):
            found.append(i)
    return found


def site_indexes(calls, sub, site):
    """`herd {sub} {site}` calls."""
    return [i for i in herd_indexes(calls, sub) if names_site(calls[i].argv, site)]


# --- symlinks out of the copy -------------------------------------------------------


def add_outside_links(layout, copy):
    """Links in the copy's (ignored) `vendor/` to places outside it.

    `vendor/acme/pkg` -> a package directory outside the copy, as a Composer
    path repository makes; `vendor/acme/settings.php` -> a file outside;
    `vendor/acme/source-config` -> the source's `config/` directory.
    Returns the link targets.
    """
    pkg = Path(layout.elsewhere) / "packages" / "acme-pkg"
    write(pkg / "composer.json", '{\n    "name": "acme/pkg"\n}\n')
    write(pkg / "src" / "Thing.php", "<?php\n\nnamespace Acme;\n\nclass Thing {}\n")
    write(pkg / "src" / "deep" / "More.php", "<?php\n// more\n")
    shared = Path(layout.elsewhere) / "shared" / "settings.php"
    write(shared, "<?php\nreturn ['shared' => true];\n")
    source_config = Path(layout.src) / "config"
    assert source_config.is_dir(), "fixture: the source has a config/ directory"

    vendor = Path(copy) / "vendor" / "acme"
    vendor.mkdir(parents=True, exist_ok=True)
    os.symlink(str(pkg), str(vendor / "pkg"), target_is_directory=True)
    os.symlink(str(shared), str(vendor / "settings.php"))
    os.symlink(str(source_config), str(vendor / "source-config"), target_is_directory=True)
    assert porcelain(copy) == [], "fixture: the copy with vendor links must stay clean"
    assert (vendor / "pkg" / "src" / "Thing.php").is_file(), "fixture: the package link resolves"
    return [pkg, shared, source_config]


def tree_state(paths):
    """Each file at or under `paths`: its bytes; each directory: present."""
    state = {}
    for path in paths:
        path = str(path)
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                state[path] = fh.read()
            continue
        if not os.path.isdir(path):
            continue
        state[path] = "dir"
        for dirpath, dirnames, filenames in os.walk(path):
            for name in dirnames:
                state[os.path.join(dirpath, name)] = "dir"
            for name in filenames:
                full = os.path.join(dirpath, name)
                with open(full, "rb") as fh:
                    state[full] = fh.read()
    return state


def lost_or_changed(before, after):
    return sorted(p for p in before if after.get(p) != before[p])
