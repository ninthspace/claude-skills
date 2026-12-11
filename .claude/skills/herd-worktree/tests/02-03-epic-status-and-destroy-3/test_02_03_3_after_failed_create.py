"""Story 02-03 S3: `destroy` removes what a failed `create` left (FR11, FR14).

Criterion:
- after a failure injected (02-02 S5's step replacement) at each step of
  `create.STEPS` after `clone`, `destroy {slug} --confirm` removes every part
  the failure report listed and returns 0 `[integration]`

For each step after `clone` (read from `create.STEPS` at collection) and
each of 02-02 S5's two arrangements (every part possible: unparked, https,
isolated, two databases; fewer: parked, http, not isolated, `ankor_testing`
missing from MySQL), the real `create` runs on RemovalServer with that step
replaced by one raising `create.StepFailed`, so the parts it lists are left
on the fake server and in the Herd fixture. Its `created:` lines are read
(and checked against 02-02 S5's expected parts, so the parser is known to
have read them). Then `destroy invoice-export --confirm`, on a fresh log,
must return 0 and remove each listed part:

- the directory: gone afterwards;
- each database: dropped (``DROP DATABASE `name` ``) and no longer on the
  fake server;
- `Herd link`: `herd unlink {site}` issued, and the `Sites/` link gone;
- `certificate`: `herd unsecure {site}` issued;
- `isolation`: `herd unisolate` issued for the site.

Every `destroy` run passes the NFR4 check (snapshot taken after `create`).
Runs added: one `create` and one `destroy` per step and arrangement.

Interfaces: see removal_fixture_02_03_3, report_fixture_02_02_5 and
destroy_fixture_02_03_2.
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from removal_fixture_02_03_3 import (  # noqa: E402
    COPY_NAME,
    SLUG,
    RemovalServer,
    assert_nfr4,
    dropped,
    herd_calls,
    prepare,
    run_destroy,
    site_indexes,
    take_snapshot,
    unisolate_indexes,
)
from report_fixture_02_02_5 import (  # noqa: E402
    CERTIFICATE,
    DERIVED_DATABASES,
    DIRECTORY,
    HERD_LINK,
    ISOLATION,
    arrange_all_parts,
    arrange_fewer_parts,
    create_module,
    expected_parts,
    fail_at,
    make_error,
    make_layout,
    reported_parts,
    run_create,
    steps_after_clone,
)

STEPS = steps_after_clone()
ARRANGEMENTS = {"all-parts": arrange_all_parts, "fewer-parts": arrange_fewer_parts}
DERIVED = sorted(DERIVED_DATABASES.values())


def test_steps_after_clone_include_every_part_maker():
    # Floor for the parametrisation.
    for name in ("branch", "copy_files", "rewrite_config", "keep_clean", "mysql", "herd_link", "herd_secure", "herd_isolate", "composer"):
        assert name in STEPS


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("arrangement", sorted(ARRANGEMENTS))
def test_destroy_removes_every_part_the_failure_report_listed(tmp_path, monkeypatch, capsys, arrangement, step):
    layout = prepare(make_layout(tmp_path, monkeypatch))
    parts = ARRANGEMENTS[arrangement](layout)
    create = create_module()
    fail_at(monkeypatch, create, step, make_error("StepFailed"))
    code, created_out, _ = run_create(layout, capsys, runner=RemovalServer(layout))
    assert code != 0, f"fixture: create did not fail\n{created_out}"
    listed = reported_parts(created_out, layout)
    assert listed == expected_parts(create, step, parts), f"fixture: unexpected report\n{created_out}"
    assert DIRECTORY in listed
    copy = layout.copy
    assert copy.is_dir(), "fixture: the failed create left no directory"
    databases = [p for p in listed if p in DERIVED]
    sites = layout.herd / "Sites" / COPY_NAME
    for db in databases:
        assert db in layout.databases, f"fixture: {db} is not on the fake server"
    if HERD_LINK in listed:
        assert os.path.islink(str(sites)), "fixture: the Herd link is not in the Herd fixture"

    server = RemovalServer(layout)
    before = take_snapshot(layout)
    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_nfr4(layout, before, server.calls, DERIVED)
    assert code == 0, f"destroy after a failure at {step} returned {code}\n{created_out}\n{out}"
    assert not os.path.lexists(str(copy)), f"destroy left the copy's directory\n{out}"
    got = dropped(server.calls)
    for db in databases:
        assert db in got, f"{db} was listed but not dropped\n{out}"
        assert db not in layout.databases, f"{db} is still on the server\n{out}"
    issued = herd_calls(server.calls)
    if HERD_LINK in listed:
        assert site_indexes(server.calls, "unlink", COPY_NAME), f"no herd unlink {COPY_NAME}: {issued!r}\n{out}"
        assert not os.path.lexists(str(sites)), f"the Herd link is still there\n{out}"
    if CERTIFICATE in listed:
        assert site_indexes(server.calls, "unsecure", COPY_NAME), f"no herd unsecure {COPY_NAME}: {issued!r}\n{out}"
    if ISOLATION in listed:
        assert unisolate_indexes(server.calls, COPY_NAME, copy), f"no herd unisolate: {issued!r}\n{out}"
