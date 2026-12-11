"""Shared helpers for the Story 02-02 S2 tests (`create`). Not a test module.

Builds on Story 1's clean fixture (plan_fixture_02_02_1.build_layout): a real
git source at tmp_path/work/ankor on branch `main`, with untracked `.env` (not
ignored) and `.env.local`, tracked `phpunit.xml` naming MySQL `ankor_testing`,
a parked Herd parent, nvm with v24.22.2, and git config shut out.

Interfaces every S2 test module fixes (the story leaves them open):

- `create` is entered as `herd_worktree.main(create_argv(layout, ...),
  runner=fake)`, which returns the exit code: `create`, `--description`,
  `--source`, `--herd-config-dir`, `--nvm-dir`, and one
  `--copy PATH` per extra path. stdout and stderr are captured by capsys.
- `create` is a module in scripts/ whose `STEPS` is the ordered list of
  `(name, function)` pairs the pipeline runs. The pipeline reads
  `create.STEPS` when `create` runs, so a test that sets the attribute to a
  shorter list (monkeypatch) runs only those steps. The functions' signature
  is left open; no test calls one.
- How the later steps (Stories 3 and 4) are kept from acting: every test runs
  `create` with `CreateServer`, a FakeRunner that passes only `git` and `cp`
  to the real binaries. `mysql` reads are answered from the fixture's server
  state; every other `mysql` statement, every `mysqldump | mysql` pipe and
  every `herd` and `npm` call is recorded and answered with exit 0 and no
  output, so nothing outside the copy is touched and `create` can return 0
  end to end. No fixture holds a SQLite database.
- Each copy is made with one `cp` call per path: `cp -c -R -p {source path}
  {copy path}` (the four leading arguments exactly so, the source path with or
  without a trailing `/`, both paths absolute or relative to the call's cwd),
  and the fallback is `cp -R -p {source path} {copy path}`. A `cp -c` failure
  is injected with `runner.script(["cp", "-c"], failure)`.
- The copied untracked paths are known from each test's own inputs: the source's
  untracked ones of `.env`, `.env.testing`, `phpunit.xml` and
  `phpunit.xml.dist`, each `--copy` path, and an untracked `solo.yml`. That a
  path is in the copy's `.git/info/exclude` is read through git itself:
  `git check-ignore -v {path}` in the copy names `.git/info/exclude` as the
  pattern's source, for paths no `.gitignore` of the copy ignores.
- The rewrites expected in each file are `plan.gather(...).changes` for the
  same source, applied with `envfile.rewrite` / `phpunit_xml.rewrite`.
"""

import importlib
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
STORY1_DIR = HERE.parent / "02-02-epic-plan-and-create-1"
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests", STORY1_DIR, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from plan_fixture_02_02_1 import (  # noqa: E402,F401
    COPY_NAME,
    COPY_URL,
    DERIVED_DATABASES,
    DESCRIPTION,
    FIXTURE_PASSWORD,
    SLUG,
    MysqlServer,
    _named,
    build_layout,
    commit,
    git,
    isolate_git,
    phpunit_text,
    secrets_in,
    snapshot,
    sql_of,
    write,
)
from runner import Result  # noqa: E402

FIXTURES = HERE / "fixtures"

STEP_NAMES = [
    "check",
    "clone",
    "branch",
    "copy_files",
    "rewrite_config",
    "keep_clean",
    "solo",
    "sqlite",
    "mysql",
    "herd_link",
    "herd_secure",
    "herd_isolate",
    "composer",
    "storage_link",
    "npm_install",
    "npm_build",
]


def fixture_bytes(name):
    return (FIXTURES / name).read_bytes()


# --- the fake MySQL server and runner ------------------------------------------


class CreateServer(MysqlServer):
    """MysqlServer that also lets the later steps' commands succeed.

    Reads (`SHOW`, `SELECT`) are answered from the layout's server state, a
    `SCHEMATA` character-set query with `utf8mb4` / `utf8mb4_unicode_ci`;
    any other statement exits 0 with no output. Pipes, `herd` and `npm`
    calls exit 0 (FakeRunner's default for programs it does not pass through).
    """

    def _answer(self, sql, argv):
        text = sql.strip().rstrip(";").strip()
        upper = text.upper()
        verb = upper.split(None, 1)[0] if upper else ""
        if verb not in ("SELECT", "SHOW"):
            return Result(0, "", "")
        if "SCHEMATA" in upper and (
            "DEFAULT_CHARACTER_SET_NAME" in upper or "DEFAULT_COLLATION_NAME" in upper
        ):
            select_list = upper.split("FROM", 1)[0]
            columns = sorted(
                (select_list.find(col), col)
                for col in ("SCHEMA_NAME", "DEFAULT_CHARACTER_SET_NAME", "DEFAULT_COLLATION_NAME")
                if col in select_list
            )
            value = {"DEFAULT_CHARACTER_SET_NAME": "utf8mb4", "DEFAULT_COLLATION_NAME": "utf8mb4_unicode_ci"}
            named = _named(text, self.layout.databases) or list(self.layout.databases)
            rows = ["\t".join(value.get(col, db) for _, col in columns) for db in named]
            return Result(0, "\n".join(rows) + "\n", "")
        return super()._answer(sql, argv)


class LeavesPartialClone(CreateServer):
    """`git clone` writes part of the copy, then fails, as an interrupted clone does."""

    def run(self, argv, cwd, env=None):
        argv = list(argv)
        if argv[:2] == ["git", "clone"]:
            from fakes import Call

            self.calls.append(Call(argv, cwd, dict(env or {})))
            operands = [a for a in argv[2:] if not a.startswith("-")]
            target = Path(os.path.join(cwd, operands[-1]))
            (target / ".git").mkdir(parents=True, exist_ok=True)
            (target / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
            (target / "artisan").write_text("partial\n")
            return Result(128, "", "fatal: early EOF\nfatal: fetch-pack: invalid index-pack output\n")
        return super().run(argv, cwd, env)


# --- layout --------------------------------------------------------------------


def make_layout(tmp_path, monkeypatch):
    """Story 1's clean fixture, with `system.which` and `system.disk_free` replaced."""
    isolate_git(monkeypatch, tmp_path)
    lay = build_layout(tmp_path)
    system = importlib.import_module("system")

    def fake_which(name, *args, **kwargs):
        return f"/fixture/bin/{name}" if name in lay.available else None

    def fake_disk_free(path):
        return lay.free

    monkeypatch.setattr(system, "which", fake_which)
    monkeypatch.setattr(system, "disk_free", fake_disk_free)
    lay.copy = lay.work / COPY_NAME
    return lay


def add_source_exclude(layout, pattern):
    """A personal ignore in the source's own `.git/info/exclude` (not cloned)."""
    exclude = layout.src / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with open(exclude, "a", encoding="utf-8") as fh:
        fh.write(pattern + "\n")


def add_storage(layout):
    """ankor's tracked `storage/app` `.gitignore` files, plus ignored files in it."""
    src = layout.src
    for rel, name in (
        ("storage/app/.gitignore", "02_02_2_ankor.storage-app.gitignore"),
        ("storage/app/private/.gitignore", "02_02_2_ankor.storage-app-private.gitignore"),
        ("storage/app/public/.gitignore", "02_02_2_ankor.storage-app-public.gitignore"),
    ):
        path = src / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fixture_bytes(name))
    commit(src, "storage", "storage/app/.gitignore", "storage/app/private/.gitignore", "storage/app/public/.gitignore")
    write(src / "storage/app/file.txt", "an uploaded file\n")
    write(src / "storage/app/sub/nested.txt", "nested upload\n")
    write(src / "storage/app/private/doc.pdf", "%PDF-1.4 fixture\n")
    return ["storage/app/file.txt", "storage/app/sub/nested.txt", "storage/app/private/doc.pdf"]


def add_notes(layout):
    """An untracked directory the source ignores only in its own info/exclude."""
    add_source_exclude(layout, "/notes/")
    write(layout.src / "notes" / "todo.md", "- invoice export\n")
    write(layout.src / "notes" / "deep" / "idea.md", "- later\n")


def env_testing_text():
    return (
        "APP_NAME=Ankor\n"
        "APP_ENV=testing\n"
        "APP_URL=http://ankor.test\n"
        "\n"
        "DB_CONNECTION=mysql\n"
        "DB_HOST=127.0.0.1\n"
        "DB_PORT=3306\n"
        "DB_DATABASE=ankor_testing\n"
        "DB_USERNAME=root\n"
        f"DB_PASSWORD={FIXTURE_PASSWORD}\n"
    )


def add_tracked_env_testing(layout):
    write(layout.src / ".env.testing", env_testing_text())
    commit(layout.src, "env.testing", ".env.testing")


def use_untracked_phpunit(layout):
    """Tracked `phpunit.xml.dist`; untracked, git-ignored `phpunit.xml`; untracked `.env.testing`."""
    src = layout.src
    git(src, "mv", "phpunit.xml", "phpunit.xml.dist")
    with open(src / ".gitignore", "a", encoding="utf-8") as fh:
        fh.write("/phpunit.xml\n")
    commit(src, "dist", ".gitignore", "phpunit.xml.dist")
    write(src / "phpunit.xml", phpunit_text())
    write(src / ".env.testing", env_testing_text())


def add_solo(layout, fixture_name, tracked):
    data = fixture_bytes(fixture_name)
    (layout.src / "solo.yml").write_bytes(data)
    if tracked:
        commit(layout.src, "solo", "solo.yml")
    else:
        add_source_exclude(layout, "/solo.yml")
    return data


def checkout_branch(layout, name):
    git(layout.src, "checkout", "-q", "-b", name)


# --- running create ------------------------------------------------------------


def create_argv(layout, copies=()):
    argv = [
        "create",
        "--description",
        DESCRIPTION,
        "--source",
        str(layout.src),
        "--herd-config-dir",
        str(layout.herd),
        "--nvm-dir",
        str(layout.nvm),
    ]
    for path in copies:
        argv += ["--copy", str(path)]
    return argv


def run_create(layout, capsys, runner=None, copies=()):
    herd_worktree = importlib.import_module("herd_worktree")
    runner = runner if runner is not None else CreateServer(layout)
    capsys.readouterr()
    code = herd_worktree.main(create_argv(layout, copies), runner=runner)
    captured = capsys.readouterr()
    for stream in (captured.out, captured.err):
        assert secrets_in(stream) == [], "a fixture secret appears in create's output"
    return code, captured.out + captured.err, runner


def create_module():
    return importlib.import_module("create")


def step_names(create):
    return [entry[0] for entry in create.STEPS]


def keep_steps(monkeypatch, create, wanted):
    """Run only the steps of `create.STEPS` for which `wanted(name)` is true."""
    monkeypatch.setattr(create, "STEPS", [entry for entry in list(create.STEPS) if wanted(entry[0])])


def steps_before(monkeypatch, create, name):
    names = step_names(create)
    stop = names.index(name)
    monkeypatch.setattr(create, "STEPS", list(create.STEPS)[:stop])


def gather(layout):
    """`plan.gather` on the layout with a fresh fake (read-only)."""
    plan = importlib.import_module("plan")
    return plan.gather(str(layout.src), DESCRIPTION, str(layout.herd), str(layout.nvm), CreateServer(layout))


def expected_copy_text(file_name, source_text, changes):
    if file_name.startswith(".env"):
        envfile = importlib.import_module("envfile")
        return envfile.rewrite(source_text, changes)
    phpunit_xml = importlib.import_module("phpunit_xml")
    return phpunit_xml.rewrite(source_text, changes)


def read_text(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


# --- git in the copy -------------------------------------------------------------


def lines(text):
    return [line for line in text.splitlines() if line.strip()]


def porcelain(repo, *extra):
    return lines(git(repo, "status", "--porcelain", *extra))


def tracked_files(repo):
    return sorted(lines(git(repo, "ls-files")))


def skip_worktree_files(repo):
    return sorted(line[2:] for line in lines(git(repo, "ls-files", "-v")) if line.startswith("S "))


def ignore_source(repo, path):
    """The file `git check-ignore -v` names as ignoring `path`, else None."""
    from fakes import FakeRunner

    result = FakeRunner().run(["git", "check-ignore", "-v", path], cwd=str(repo))
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return result.stdout.split(":", 1)[0]


# --- the log -----------------------------------------------------------------------


def program(call):
    return os.path.basename(call.argv[0]) if call.argv else ""


def resolve_arg(call, arg):
    return os.path.realpath(os.path.join(call.cwd, arg.rstrip("/") or "/"))


def real(path):
    return os.path.realpath(str(path))


def git_calls(calls, sub):
    return [c for c in calls if program(c) == "git" and len(c.argv) > 1 and c.argv[1] == sub]


def cp_calls(calls):
    return [c for c in calls if program(c) == "cp" and not c.is_pipe]


def cp_operands(call):
    """(source, target) of a `cp` call, resolved against its cwd."""
    operands = [a for a in call.argv[1:] if not a.startswith("-")]
    assert len(operands) == 2, f"cp call without exactly two paths: {call.argv!r}"
    return resolve_arg(call, operands[0]), resolve_arg(call, operands[1])


def cp_c_calls_for(calls, source_path):
    return [
        c for c in cp_calls(calls) if c.argv[1:4] == ["-c", "-R", "-p"] and cp_operands(c)[0] == real(source_path)
    ]


def cp_fallback_calls_for(calls, source_path):
    return [
        c
        for c in cp_calls(calls)
        if c.argv[1:3] == ["-R", "-p"] and "-c" not in c.argv and cp_operands(c)[0] == real(source_path)
    ]


_READ_GIT = {
    "status",
    "rev-parse",
    "show-ref",
    "ls-files",
    "check-ignore",
    "symbolic-ref",
    "log",
    "diff",
    "cat-file",
    "for-each-ref",
    "ls-tree",
    "show",
}
_READ_SQL = (
    re.compile(r"SHOW\s+DATABASES", re.I),
    re.compile(r"SELECT\b.*", re.I | re.S),
)


def write_calls(calls):
    """Each logged call that could create or change something.

    Reads allowed: git's read-only subcommands (`git branch --show-current`
    too), and `mysql` running only `SHOW DATABASES` or `SELECT` statements.
    """
    bad = []
    for call in calls:
        argv = list(call.argv)
        if call.is_pipe:
            bad.append(f"pipe {argv!r} | {call.argv2!r}")
            continue
        name = program(call)
        if name == "git":
            rest = argv[1:]
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if rest[0] == "-c" else rest[1:]
            sub = rest[0] if rest else ""
            if sub in _READ_GIT or rest[:2] == ["branch", "--show-current"]:
                continue
            bad.append(f"git {argv!r}")
        elif name == "mysql":
            sql = sql_of(argv) or ""
            statements = [s.strip() for s in sql.split(";") if s.strip()]
            if not statements or not all(any(p.fullmatch(s) for p in _READ_SQL) for s in statements):
                bad.append(f"mysql {argv!r}")
        else:
            bad.append(f"other {argv!r}")
    return bad


def entries(directory):
    return sorted(os.listdir(str(directory)))
