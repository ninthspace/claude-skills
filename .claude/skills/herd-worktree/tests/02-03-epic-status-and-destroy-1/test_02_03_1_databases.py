"""Story 02-03 S1: each derived database's presence.

Criterion:
- in one fixture with one derived database present and one absent in
  `SHOW DATABASES`, `status` shows each correctly, and shows both as
  `unknown` when `FakeRunner` makes `mysql` fail `[integration]`

One copy (`invoice-export`) made by the real `create`. Its derived databases
are `ankor_invoice_export` and `ankor_testing_invoice_export` (FR1: each
source database plus `_{slug_underscored}`). The server is given
`ankor_invoice_export` and, as a near miss that must not count as the other,
`ankor_testing_invoice_export_test_1`. The same fixture is then run with
every `mysql` call failing to connect; the copy is still listed (FR12:
`unknown` when MySQL cannot be reached).

Interfaces: see status_fixture_02_03_1.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from status_fixture_02_03_1 import (  # noqa: E402
    SLUG,
    StatusServer,
    blocks_by_slug,
    derived_databases,
    make_copy,
    make_layout,
    real,
    run_status,
)


def test_database_presence_and_unknown(tmp_path, monkeypatch, capsys):
    layout = make_layout(tmp_path, monkeypatch)
    runner = StatusServer(layout)
    copy = make_copy(layout, runner)
    present, absent = derived_databases(SLUG)
    assert (present, absent) == ("ankor_invoice_export", "ankor_testing_invoice_export")
    layout.databases += [present, absent + "_test_1"]

    _, out, err = run_status(layout, capsys, runner)
    block = blocks_by_slug(out).get(SLUG, {})
    databases = block.get("databases", {})
    assert databases.get(present) == "present", out + err
    assert databases.get(absent) == "absent", out + err

    runner.mysql_down = True
    _, out, err = run_status(layout, capsys, runner)
    blocks = blocks_by_slug(out)
    assert SLUG in blocks, "status did not list the copy when MySQL could not be reached\n" + out + err
    block = blocks[SLUG]
    assert real(block.get("path", "")) == real(copy)
    databases = block.get("databases", {})
    assert databases.get(present) == "unknown", out + err
    assert databases.get(absent) == "unknown", out + err
