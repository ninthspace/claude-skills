"""Shared helpers for the Story 02-02 S4 tests (Herd, Node and install). Not a test module.

Builds on Story 2's `create` fixture (create_fixture_02_02_2.make_layout):
a real git source at tmp_path/work/ankor on `main`, untracked `.env`
(APP_URL=http://ankor.test, MySQL `ankor`), tracked `phpunit.xml`, tracked
`package.json` (with a `build` script) and `.nvmrc` (`24`), no
`package-lock.json`, `work/` parked in Herd's `config.json` (tld `test`), and nvm holding `v24.22.2`.
`create` is run end to end with Story 2's `CreateServer`, which passes `git`
and `cp` to the real binaries and answers every `mysql`, `herd`, `npm` and
pipe call with exit 0, recording each call's argv, cwd and extra env.

Interfaces every S4 test module fixes (the story leaves them open):

- The `herd` program appears in argv as the bare name `herd` (argv[0] ==
  "herd"), found on `PATH` as `plan` checks it; it is never a path, so it is
  never a path under Herd's bin directory (the epic's amendment: `herd` is
  checked on `PATH`, and the PHP binary and Composer are not looked up as
  files).
- `herd link` and `herd secure` take the copy's directory name as their one
  argument: `herd link ankor-invoice-export`, `herd secure
  ankor-invoice-export`. `herd isolate` takes the source's bare version as
  Herd's Nginx file states it (`herd isolate 8.5`). The cwd of `herd link`
  and `herd isolate` is the copy; the cwd of `herd secure` is left open.
- Composer and Artisan are the exact argvs `["herd", "composer", "install",
  "--no-interaction"]` and `["herd", "php", "artisan", "storage:link"]`.
- An npm call is a call whose program (argv[0]'s basename) is `npm`; argv[0]
  may be the bare name or a path. Its arguments are `ci`, `install`, or
  `run build`. Each npm call's cwd is the copy (FR9: "in the copy").
- `PATH` for npm calls comes from the call's extra env (the `env` argument
  of `Runner.run`, which the real runner lays over the process environment):
  with a source `.nvmrc`, `env["PATH"]` split on `os.pathsep` has the
  selected version's `{nvm dir}/versions/node/{version}/bin` first; what
  follows it is left open. Without `.nvmrc`, the call's env holds no `PATH`,
  or holds one equal to the process's own `PATH`.
- Paths are compared after `os.path.realpath`.
- A source is isolated when Herd's `Nginx/ankor.test` (the source's site
  file) carries `# ISOLATED_PHP_VERSION={version}` in Herd's real form
  (probed: `# ISOLATED_PHP_VERSION=8.5` for ankor).
- A source's parent is unparked when Herd's `config.json` lists no parked
  path; the source is then a Herd site through `Sites/ankor` linking to it.
- nvm aliases are files under `{nvm dir}/alias/`, in Herd's real form
  (probed): `alias/lts/*` holds `lts/krypton\\n`, `alias/lts/krypton` holds
  `v24.22.2\\n`.
- A test that adds a step to `create` appends a `(name, function)` pair to
  `create.STEPS` (Story 2's fixed interface); the function issues its command
  through the run's `Context` (`ctx.runner.run(argv, cwd=ctx.copy_dir)`).
"""

import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORY2_DIR = HERE.parent / "02-02-epic-plan-and-create-2"
STORY1_DIR = HERE.parent / "02-02-epic-plan-and-create-1"
for _p in (STORY1_DIR, STORY2_DIR, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from create_fixture_02_02_2 import (  # noqa: E402,F401
    COPY_NAME,
    CreateServer,
    commit,
    create_module,
    git,
    make_layout,
    real,
    run_create,
    steps_before,
    write,
)
from plan_fixture_02_02_1 import env_text, write_herd_config  # noqa: E402,F401

FIXTURES = HERE / "fixtures"

NGINX_BODY = """server {
    listen 127.0.0.1:80;
    server_name ankor.test www.ankor.test *.ankor.test;
    root /;
    charset utf-8;
    client_max_body_size 512M;
}
"""

COMPOSER_INSTALL = ["herd", "composer", "install", "--no-interaction"]
STORAGE_LINK = ["herd", "php", "artisan", "storage:link"]


def fixture_bytes(name):
    return (FIXTURES / name).read_bytes()


# --- the source and Herd ---------------------------------------------------------


def put_tracked(layout, rel, data):
    """Write `rel` in the source and commit it, so the source stays clean."""
    path = layout.src / rel
    if path.is_file() and path.read_bytes() == data:
        return  # already tracked with these bytes; nothing to commit
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    commit(layout.src, f"fixture {rel}", rel)


def remove_tracked(layout, rel):
    git(layout.src, "rm", "-q", "--", rel)
    commit(layout.src, f"remove {rel}")


def use_ankor_package(layout, lockfile, build=True):
    """ankor's tracked package.json (with `dev`), with or without its lockfile."""
    name = "02_02_4_ankor.package.json" if build else "02_02_4_ankor.package.no-build.json"
    put_tracked(layout, "package.json", fixture_bytes(name))
    if lockfile:
        put_tracked(layout, "package-lock.json", fixture_bytes("02_02_4_ankor.package-lock.trimmed.json"))


def use_ankor_composer(layout):
    put_tracked(layout, "composer.json", fixture_bytes("02_02_4_ankor.composer.json"))


def isolate_source(layout, version):
    """Herd's Nginx file for the source's site, isolated at `version`."""
    write(layout.herd / "Nginx" / "ankor.test", f"# ISOLATED_PHP_VERSION={version}\n" + NGINX_BODY)


def unisolated_nginx(layout):
    """Herd's Nginx file for the source's site, with no isolation line."""
    write(layout.herd / "Nginx" / "ankor.test", NGINX_BODY)


def unpark(layout):
    """No parked path; the source is a Herd site through `Sites/ankor`."""
    write_herd_config(layout, paths=[])
    (layout.herd / "Sites" / "ankor").symlink_to(layout.src, target_is_directory=True)


def set_app_url(layout, url):
    (layout.src / ".env").write_bytes(env_text(app_url=url).encode("utf-8"))


# --- nvm -------------------------------------------------------------------------


def add_node_versions(layout, *versions):
    for version in versions:
        (layout.nvm / "versions" / "node" / version / "bin").mkdir(parents=True, exist_ok=True)


def add_lts_aliases(layout):
    alias = layout.nvm / "alias" / "lts"
    alias.mkdir(parents=True, exist_ok=True)
    (alias / "*").write_bytes(fixture_bytes("02_02_4_nvm.alias.lts-star"))
    (alias / "krypton").write_bytes(fixture_bytes("02_02_4_nvm.alias.lts-krypton"))


def node_bin(layout, version):
    return real(layout.nvm / "versions" / "node" / version / "bin")


# --- the log ---------------------------------------------------------------------


def argvs(call):
    """The argv lists of one logged call (both sides of a pipe)."""
    return [call.argv] + ([call.argv2] if call.is_pipe else [])


def herd_calls(calls, sub):
    return [c for c in calls if c.argv[:2] == ["herd", sub]]


def exact_calls(calls, argv):
    return [c for c in calls if c.argv == argv]


def call_index(calls, call):
    return next(i for i, c in enumerate(calls) if c is call)


def is_npm(argv):
    return bool(argv) and os.path.basename(argv[0]) == "npm"


def npm_calls(calls):
    return [c for c in calls if is_npm(c.argv)]


def npm_args(calls):
    return [c.argv[1:] for c in npm_calls(calls)]


def in_copy(call, layout):
    return call.cwd is not None and real(call.cwd) == real(layout.copy)


def first_on_path(call):
    path = call.env.get("PATH")
    if path is None:
        return None
    first = path.split(os.pathsep)[0]
    return real(first) if first else first


_PHP = re.compile(r"php(\d+(\.\d+)?)?")


FAKE_HERD_BIN = "/fake/Herd/bin"


def php_or_composer_violations(calls, bin_dir=FAKE_HERD_BIN):
    """Each argv that starts with `php`, `composer`, or a path under `bin_dir`, a Herd bin directory."""
    bin_dir = real(bin_dir)
    bad = []
    for call in calls:
        for argv in argvs(call):
            if not argv:
                continue
            first = argv[0]
            name = os.path.basename(first)
            if _PHP.fullmatch(name) or name == "composer":
                bad.append(argv)
                continue
            if os.sep in first:
                where = os.path.join(call.cwd or "/", first)
                if real(where).startswith(bin_dir + os.sep):
                    bad.append(argv)
    return bad


_LONG_LIVED_TOKENS = {"queue:work", "horizon", "schedule:work", "schedule:run", "serve"}
_LONG_LIVED_TEXT = (
    re.compile(r"(^|[\s/])npm\s+run\s+dev(\s|$)"),
    re.compile(r"(^|[\s/])composer\s+((run|run-script)\s+)?dev(\s|$)"),
    re.compile(r"(^|\s)(queue:work|horizon|schedule:work|schedule:run|serve)(\s|$)"),
)


def long_lived_violations(calls):
    """Each argv that is `npm run dev`, `composer dev`, `queue:work`, `horizon`,
    `schedule:work`, `schedule:run` or `serve`, whether issued directly, through
    `herd`, or inside one argument (as a shell's `-c` string would carry it)."""
    bad = []
    for call in calls:
        for argv in argvs(call):
            text = " ".join(argv)
            if any(token in _LONG_LIVED_TOKENS for token in argv) or any(
                p.search(text) for p in _LONG_LIVED_TEXT
            ):
                bad.append(argv)
    return bad


def append_step(monkeypatch, create, name, argv):
    """A `create` that also issues `argv` in the copy, after its last step."""

    def extra(ctx):
        ctx.runner.run(list(argv), cwd=ctx.copy_dir)

    monkeypatch.setattr(create, "STEPS", list(create.STEPS) + [(name, extra)])
