"""Story 02-03 S3: what `destroy --confirm` removes, and in what order (FR14).

Criterion:
- `destroy {slug} --confirm` issues, in order: `DROP DATABASE` for each
  allowed name; `herd unisolate` when `HerdState.isolated_version(site)` is
  set; `herd unsecure {site}` when `is_secured(site)`; `herd unlink {site}`
  when `is_linked(site)`; then deletes the directory — asserted on
  `FakeRunner`'s log and the file system; with control: `{derived}_backup`,
  `{derived}_test_x`, `shopYx_test_1` for derived `shop_x`, and every source
  database are not dropped `[integration]`

The order is read from the log, with whether the copy's directory existed
at each call (RemovalServer.present_at): every DROP comes before every
`herd` call, the three `herd` calls come in the stated order, the directory
exists at each of them, and it is gone afterwards. The control is the shop
source with slug `x` (derived `shop_x`, `shop_old_x`): the drops are exactly
the derived and parallel-test names, so a drop of `shop_x_backup`,
`shop_x_test_x`, `shopYx_test_1` (which a LIKE pattern `shop_x_test_%`
matches), `shop` or `shop_old` fails it, and a missing derived or
parallel-test name fails it too (the floor). Every run passes the NFR4 check.

Interfaces: see removal_fixture_02_03_3 and destroy_fixture_02_03_2.
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from removal_fixture_02_03_3 import (  # noqa: E402
    COPY_NAME,
    SLUG,
    RemovalServer,
    add_herd_parts,
    assert_nfr4,
    base_copy,
    drop_indexes,
    dropped,
    guard_layout,
    hand_copy,
    herd_calls,
    run_destroy,
    shop_layout,
    site_indexes,
    take_snapshot,
    unisolate_indexes,
)

ANKOR_PARALLEL = [
    "ankor_invoice_export_test_1",
    "ankor_invoice_export_test_15",
    "ankor_testing_invoice_export_test_2",
]


def test_destroy_drops_then_unisolates_unsecures_unlinks_then_deletes(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)  # isolated, secured and linked
    copy = base_copy(layout)
    layout.databases += ANKOR_PARALLEL
    allowed = list(layout.derived) + ANKOR_PARALLEL
    server = RemovalServer(layout)
    before = take_snapshot(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_nfr4(layout, before, server.calls, allowed)
    assert code == 0, f"destroy failed (exit {code})\n{out}"
    calls = server.calls
    drops = drop_indexes(calls)
    unisolate = unisolate_indexes(calls, COPY_NAME, copy)
    unsecure = site_indexes(calls, "unsecure", COPY_NAME)
    unlink = site_indexes(calls, "unlink", COPY_NAME)
    assert sorted(dropped(calls)) == sorted(allowed), f"drops: {dropped(calls)!r}\n{out}"
    assert unisolate, f"no herd unisolate for {COPY_NAME}: {herd_calls(calls)!r}\n{out}"
    assert unsecure, f"no herd unsecure {COPY_NAME}: {herd_calls(calls)!r}\n{out}"
    assert unlink, f"no herd unlink {COPY_NAME}: {herd_calls(calls)!r}\n{out}"

    herd_all = [i for i, c in enumerate(calls) if not c.is_pipe and os.path.basename(c.argv[0]) == "herd"]
    assert max(drops) < min(herd_all), f"a herd call came before a DROP: {herd_calls(calls)!r}\n{out}"
    assert max(unisolate) < min(unsecure), f"unsecure came before unisolate\n{out}"
    assert max(unsecure) < min(unlink), f"unlink came before unsecure\n{out}"

    for i in drops + herd_all:
        assert server.present_at[i], f"the directory was gone before {calls[i].argv!r}\n{out}"
    assert not os.path.lexists(str(copy)), f"destroy left the copy's directory\n{out}"


def test_drops_only_the_derived_and_parallel_test_names(tmp_path, monkeypatch, capsys):
    layout = shop_layout(tmp_path, monkeypatch)
    copy = hand_copy(layout, "x", env_db="shop_x", phpunit_db="shop_old_x")
    assert copy == layout.copy
    add_herd_parts(layout, "shop-x", copy)
    allowed = ["shop_x", "shop_x_test_1", "shop_x_test_23", "shop_old_x", "shop_old_x_test_4"]
    never = ["shop_x_backup", "shop_x_test_x", "shopYx_test_1", "shop", "shop_old"]
    for db in allowed + never:
        if db not in layout.databases:
            layout.databases.append(db)
    server = RemovalServer(layout)
    before = take_snapshot(layout)

    code, out = run_destroy(layout, capsys, server, "x", "--confirm")

    assert_nfr4(layout, before, server.calls, allowed)
    assert code == 0, f"destroy failed (exit {code})\n{out}"
    got = dropped(server.calls)
    for db in never:
        assert db not in got, f"{db} was dropped\n{out}"
    assert sorted(got) == sorted(allowed), f"drops: {got!r}\n{out}"
    assert not os.path.lexists(str(copy)), f"destroy left the copy's directory\n{out}"
