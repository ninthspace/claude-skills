"""Story 02-03 S3: each part already absent is skipped, and a second run
finishes a partial one (FR14).

Criterion:
- each part already absent is skipped: a second `destroy --confirm` after a
  run interrupted after the database step (directory still present,
  databases gone) issues no `DROP`, finishes the Herd steps, and the
  directory is gone afterwards `[integration]`

The interruption is RemovalServer's: the first run is stopped (a
BaseException, as a killed process) just before its first `herd` call, once
its DROPs have run and the fake server no longer lists the dropped names.
The second run, on a fresh log, must issue no DROP, the three Herd undo
calls, and delete the directory. Herd parts already absent are skipped the
same way: with one of the link, certificate and isolation missing, or all
three, its `herd` command is not issued and the others are. Every run passes
the NFR4 check.

Interfaces: see removal_fixture_02_03_3 and destroy_fixture_02_03_2.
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
    Interrupted,
    RemovalServer,
    add_herd_parts,
    any_drop,
    assert_nfr4,
    base_copy,
    dropped,
    guard_layout,
    herd_calls,
    run_destroy,
    site_indexes,
    take_snapshot,
    unisolate_indexes,
)

PARALLEL = ["ankor_invoice_export_test_3"]


def test_second_run_after_interruption_after_the_database_step_finishes(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)  # isolated, secured and linked
    copy = base_copy(layout)
    layout.databases += PARALLEL
    allowed = list(layout.derived) + PARALLEL

    first = RemovalServer(layout, interrupt_at_herd=True)
    before = take_snapshot(layout)
    with pytest.raises(Interrupted):
        run_destroy(layout, capsys, first, SLUG, "--confirm")
    out = capsys.readouterr().out
    assert_nfr4(layout, before, first.calls, allowed)
    # The state the criterion starts from: directory present, databases gone.
    assert sorted(dropped(first.calls)) == sorted(allowed), f"fixture: the first run did not drop them\n{out}"
    assert copy.is_dir(), "fixture: the interrupted run removed the directory"
    assert [db for db in allowed if db in layout.databases] == []

    second = RemovalServer(layout)
    before = take_snapshot(layout)
    code, out = run_destroy(layout, capsys, second, SLUG, "--confirm")

    assert_nfr4(layout, before, second.calls, allowed)
    assert code == 0, f"the second run failed (exit {code})\n{out}"
    assert any_drop(second.calls) == [], f"the second run issued a DROP\n{out}"
    issued = herd_calls(second.calls)
    assert unisolate_indexes(second.calls, COPY_NAME, copy), f"no herd unisolate: {issued!r}\n{out}"
    assert site_indexes(second.calls, "unsecure", COPY_NAME), f"no herd unsecure {COPY_NAME}: {issued!r}\n{out}"
    assert site_indexes(second.calls, "unlink", COPY_NAME), f"no herd unlink {COPY_NAME}: {issued!r}\n{out}"
    assert not os.path.lexists(str(copy)), f"the second run left the copy's directory\n{out}"


@pytest.mark.parametrize(
    "link,secure,isolate",
    [(False, True, True), (True, False, True), (True, True, False), (False, False, False)],
    ids=["no-link", "no-certificate", "no-isolation", "no-herd-parts"],
)
def test_absent_herd_part_is_skipped(tmp_path, monkeypatch, capsys, link, secure, isolate):
    layout = guard_layout(tmp_path, monkeypatch, herd_parts=False)
    copy = base_copy(layout)
    add_herd_parts(layout, COPY_NAME, copy, link=link, secure=secure, isolate=isolate)
    server = RemovalServer(layout)
    before = take_snapshot(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_nfr4(layout, before, server.calls, layout.derived)
    assert code == 0, f"destroy failed (exit {code})\n{out}"
    calls = server.calls
    issued = herd_calls(calls)
    unisolated = bool(unisolate_indexes(calls, COPY_NAME, copy))
    assert unisolated == isolate, f"herd unisolate issued: {unisolated}, isolated: {isolate}: {issued!r}\n{out}"
    if not isolate:
        assert not any(len(a) > 1 and a[1] == "unisolate" for a in issued), f"{issued!r}\n{out}"
    unsecured = any(len(a) > 1 and a[1] == "unsecure" for a in issued)
    assert unsecured == secure, f"herd unsecure issued: {unsecured}, secured: {secure}: {issued!r}\n{out}"
    if secure:
        assert site_indexes(calls, "unsecure", COPY_NAME), f"{issued!r}\n{out}"
    unlinked = any(len(a) > 1 and a[1] == "unlink" for a in issued)
    assert unlinked == link, f"herd unlink issued: {unlinked}, linked: {link}: {issued!r}\n{out}"
    if link:
        assert site_indexes(calls, "unlink", COPY_NAME), f"{issued!r}\n{out}"
    assert sorted(dropped(calls)) == sorted(layout.derived), f"drops: {dropped(calls)!r}\n{out}"
    assert not os.path.lexists(str(copy)), f"destroy left the copy's directory\n{out}"
