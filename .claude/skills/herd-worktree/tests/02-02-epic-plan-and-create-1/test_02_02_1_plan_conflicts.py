"""Story 02-02 S1: `plan` reports each blocking conflict and returns non-zero.

Criterion: `plan` reports each blocking conflict and returns non-zero, one
fixture per conflict: each precondition failure; the copy directory exists; a
derived database exists; a derived name equals a source name (directory, site,
database) or branch `{slug}` exists in the source; `Sites/{copy dir}` exists;
the source has no Herd site (`source_site` is `None`); the `APP_URL` host's
TLD differs from Herd's `tld`; a required binary is missing; free space under
twice the database total; an `.nvmrc` with no installed match (FR21); and each
config conflict `[integration]`.

Also checked on every run (NFR2): no line of stdout or stderr contains the
fixture password or `DB_URL` value.

How each case is built: `plan` first runs on the clean fixture and must
return 0 (the control: the same fixture without the conflict passes); then
one change makes the conflict, committed when it touches a tracked file so the
source stays clean; `plan` must then return non-zero, and the lines it prints
that the clean run did not print must report the conflict:
- a precondition failure: each reason `preconditions.check` gives for that
  source appears in `plan`'s output;
- a config conflict: for each blocking conflict `config.conflicts` gives, a new
  line names its key and its file;
- any other: a new line holds one of the case's words (case-insensitive).
The wording of each report is otherwise left open.

A derived directory name can never equal the source directory's name (it is
`{source dir}-{slug}`), so the "derived name equals a source name" cases are
the site and the database.

Interfaces fixed here are those of test_02_02_1_plan.py (`main`, `system`
replaced by monkeypatch, the fixture MySQL server) and
test_02_02_1_preconditions.py (`preconditions.check` returns a list of
reasons).
"""

import importlib
import os
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from plan_fixture_02_02_1 import (  # noqa: E402
    COPY_NAME,
    FIXTURE_DB_URL,
    FIXTURE_PASSWORD,
    REQUIRED_BINARIES,
    SLUG,
    MysqlServer,
    build_layout,
    clone_total,
    commit,
    env_text,
    git,
    isolate_git,
    new_lines,
    phpunit_text,
    plan_argv,
    secrets_in,
    write,
    write_herd_config,
)
from fakes import FakeRunner  # noqa: E402


@pytest.fixture
def layout(tmp_path, monkeypatch):
    isolate_git(monkeypatch, tmp_path)
    lay = build_layout(tmp_path)
    system = importlib.import_module("system")

    def fake_which(name, *args, **kwargs):
        return f"/fixture/bin/{name}" if name in lay.available else None

    monkeypatch.setattr(system, "which", fake_which)
    monkeypatch.setattr(system, "disk_free", lambda path: lay.free)
    return lay


def run_plan(layout, capsys):
    herd_worktree = importlib.import_module("herd_worktree")
    capsys.readouterr()
    code = herd_worktree.main(plan_argv(layout), runner=MysqlServer(layout))
    captured = capsys.readouterr()
    for stream in (captured.out, captured.err):
        assert secrets_in(stream) == [], "a fixture secret appears in plan's output"
    assert isinstance(code, int)
    return code, captured.out + captured.err


def clean_run(layout, capsys):
    code, out = run_plan(layout, capsys)
    assert code == 0, "control: the clean fixture must pass\n" + out
    return out


def reported(added, words):
    return any(w.lower() in line.lower() for line in added for w in words)


# --- precondition failures ---------------------------------------------------


def _no_artisan(lay):
    git(lay.src, "rm", "-q", "artisan")
    commit(lay.src, "remove artisan")


def _write_into(path, text):
    def apply(lay):
        write(lay.src / path, text)

    return apply


def _append(path):
    def apply(lay):
        with open(lay.src / path, "a", encoding="utf-8") as fh:
            fh.write("NEW_KEY=1\n")

    return apply


PRECONDITIONS = {
    "no_artisan": _no_artisan,
    "no_env": lambda lay: (lay.src / ".env").unlink(),
    "no_git": lambda lay: shutil.rmtree(lay.src / ".git"),
    "detached_head": lambda lay: git(lay.src, "checkout", "-q", "--detach"),
    "modified_tracked_env_example": _append(".env.example"),
    "untracked_config_env_x": _write_into("config/.env.x", "x\n"),
    "untracked_root_file": _write_into("notes.txt", "x\n"),
}


@pytest.mark.parametrize("case", sorted(PRECONDITIONS))
def test_precondition_failure_blocks_plan(layout, capsys, case):
    clean = clean_run(layout, capsys)
    PRECONDITIONS[case](layout)
    preconditions = importlib.import_module("preconditions")
    reasons = list(preconditions.check(str(layout.src), FakeRunner()) or [])
    assert reasons, f"{case}: preconditions.check did not refuse the fixture"

    code, out = run_plan(layout, capsys)
    assert code != 0, out
    assert new_lines(clean, out), "plan printed nothing new for the conflict"
    for reason in reasons:
        assert reason in out, f"reason not reported: {reason!r}"


# --- other blocking conflicts ------------------------------------------------


def _copy_dir_exists(lay):
    write(lay.work / COPY_NAME / "keep.txt", "x\n")


def _derived_db_exists(lay):
    lay.databases.append("ankor_invoice_export")


def _derived_db_equals_source_db(lay):
    # phpunit.xml names `ankor_invoice_export`, which `ankor` derives to.
    write(lay.src / "phpunit.xml", phpunit_text(database="ankor_invoice_export"))
    commit(lay.src, "phpunit db", "phpunit.xml")


def _branch_exists(lay):
    git(lay.src, "branch", SLUG)


def _site_equals_source_site(lay):
    # The source is served under a link named like the copy's site.
    (lay.herd / "Sites" / COPY_NAME).symlink_to(lay.src, target_is_directory=True)


def _sites_link_exists(lay):
    (lay.herd / "Sites" / COPY_NAME).symlink_to(lay.elsewhere, target_is_directory=True)


def _no_herd_site(lay):
    write_herd_config(lay, paths=[])


def _tld_differs(lay):
    write(lay.src / ".env", env_text(app_url="http://ankor.localhost"))


def _free_space_short(lay):
    lay.free = 2 * clone_total() - 1


def _nvmrc_unmatched(lay):
    write(lay.src / ".nvmrc", "22\n")
    commit(lay.src, "node 22", ".nvmrc")


def _binary_missing(name):
    def apply(lay):
        lay.available.discard(name)

    return apply


OTHERS = {
    "copy_dir_exists": (_copy_dir_exists, (COPY_NAME,)),
    "derived_db_exists": (_derived_db_exists, ("ankor_invoice_export",)),
    "derived_db_equals_source_db": (_derived_db_equals_source_db, ("ankor_invoice_export",)),
    "branch_exists_in_source": (_branch_exists, (SLUG,)),
    "derived_site_equals_source_site": (_site_equals_source_site, (COPY_NAME,)),
    "sites_link_exists": (_sites_link_exists, (COPY_NAME, "Sites")),
    "no_herd_site": (_no_herd_site, ("site",)),
    "app_url_tld_differs": (_tld_differs, ("tld", "localhost", "APP_URL")),
    "free_space_under_twice_total": (_free_space_short, ("free", "space", "disk")),
    "nvmrc_no_installed_match": (_nvmrc_unmatched, (".nvmrc", "node", "nvm")),
}
for _name in REQUIRED_BINARIES:
    OTHERS[f"binary_missing_{_name}"] = (_binary_missing(_name), (_name,))


@pytest.mark.parametrize("case", sorted(OTHERS))
def test_conflict_blocks_plan(layout, capsys, case):
    apply, words = OTHERS[case]
    clean = clean_run(layout, capsys)
    apply(layout)
    code, out = run_plan(layout, capsys)
    assert code != 0, out
    added = new_lines(clean, out)
    assert reported(added, words), f"no new line names the conflict ({words}):\n" + "\n".join(added)


def test_free_space_of_exactly_twice_the_total_passes(layout, capsys):
    # Boundary: "under twice the database total" blocks; exactly twice does not.
    layout.free = 2 * clone_total()
    code, out = run_plan(layout, capsys)
    assert code == 0, out
    layout.free = 2 * clone_total() - 1
    code, out = run_plan(layout, capsys)
    assert code != 0, out


# --- config conflicts (FR5) --------------------------------------------------

MYSQL_BLOCK = (
    "DB_CONNECTION=mysql\nDB_HOST=localhost\nDB_PORT=3306\nDB_DATABASE=ankor\n"
    f"DB_USERNAME=root\nDB_PASSWORD={FIXTURE_PASSWORD}\n"
)


def _env(**kwargs):
    def apply(lay):
        write(lay.src / ".env", env_text(**kwargs))

    return apply


def _sqlite_outside(lay):
    outside = lay.elsewhere / "database.sqlite"
    write(outside, "")
    write(
        lay.src / ".env",
        env_text(db_block=f"DB_CONNECTION=sqlite\nDB_DATABASE={outside}\n"),
    )


CONFIG_CONFLICTS = {
    "db_url_set": _env(extra=f"DB_URL={FIXTURE_DB_URL}\n"),
    "other_database_key": _env(extra="ANALYTICS_DATABASE=ankor_stats\n"),
    "rewrite_target_interpolates": _env(extra='CACHE_PREFIX="${APP_SLUG}_cache_"\n'),
    "rewrite_target_twice": _env(extra="APP_NAME=Ankor\n"),
    "rewrite_target_multiline": _env(extra='HORIZON_PREFIX="ankor_horizon:\nsecond line"\n'),
    "unsupported_connection": _env(db_block=MYSQL_BLOCK.replace("=mysql", "=pgsql")),
    "mysql_default_database": _env(db_block=MYSQL_BLOCK.replace("DB_DATABASE=ankor\n", "")),
    "sqlite_outside_source": _sqlite_outside,
}


@pytest.mark.parametrize("case", sorted(CONFIG_CONFLICTS))
def test_config_conflict_blocks_plan(layout, capsys, case):
    config = importlib.import_module("config")
    clean = clean_run(layout, capsys)
    CONFIG_CONFLICTS[case](layout)
    blocking = [c for c in config.conflicts(config.resolve(str(layout.src))) if c.blocking]
    assert blocking, f"{case}: the fixture holds no blocking config conflict"

    code, out = run_plan(layout, capsys)
    assert code != 0, out
    added = new_lines(clean, out)
    for conflict in blocking:
        assert any(
            conflict.key in line and os.path.basename(conflict.file) in line for line in added
        ), f"{conflict.file}: {conflict.key} not reported:\n" + "\n".join(added)


def test_db_url_value_never_printed(layout, capsys):
    clean_run(layout, capsys)
    CONFIG_CONFLICTS["db_url_set"](layout)
    code, out = run_plan(layout, capsys)
    assert code != 0
    assert FIXTURE_DB_URL not in out
    assert secrets_in(out) == []
