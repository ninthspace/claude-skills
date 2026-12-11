"""Story 02-03 S2: which databases `destroy` may drop.

Criteria:
- a database is dropped only when all three rules hold — derived from the
  slug and the source configuration; equal to a `DB_DATABASE` value in the
  copy's own `.env*` or `phpunit.xml`; named nowhere in the source
  configuration — and `destroy` refuses as a whole otherwise, one case per
  rule: (a) a copy whose `.env` does not name one of its derived databases
  refuses; (b) a derived name that the source `.env.testing` also names
  refuses; (c) with source databases `shop` and `shop_old` and copy `x`
  existing (its `.env` naming `shop_x` and `shop_old_x`), `destroy old-x`
  with no `old-x` directory drops nothing although it derives `shop_old_x`;
  with control: an existing copy `old-x` whose `.env` names its derived
  `shop_old_x` and `shop_old_old_x`, and no copy `x`, drops both
  `[integration]`
- the parallel-test databases `^{derived}_test_[0-9]+$` are dropped under the
  allowance of their base database, and a database the copy's config names
  that the slug no longer derives is reported and not dropped `[integration]`

A copy's config holds one `DB_DATABASE` per file, so a copy "naming" two
databases names one in its `.env` and the other in its `phpunit.xml` (rule 2
reads both), as `create` writes them.

(b): the source gains an untracked `.env.testing` naming
`ankor_testing_invoice_export`, which is both a source database and the name
slug `invoice-export` derives from `ankor_testing`. The source's databases
are then `ankor`, `ankor_testing_invoice_export` and `ankor_testing`; the
copy names all three derived names (`.env`, `phpunit.xml`, `.env.testing`),
so only rule 3 fails. Its control removes the source `.env.testing`.

Interfaces: see destroy_fixture_02_03_2.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from destroy_fixture_02_03_2 import (  # noqa: E402
    SLUG,
    DestroyServer,
    assert_proceeded,
    assert_removed_nothing,
    any_drop,
    dropped,
    env_testing_naming,
    guard_layout,
    hand_copy,
    make_shop_layout,
    paths,
    run_destroy,
    shows_name,
    write,
)

# --- rule 2: the copy's own config names the database ------------------------------


def test_a_copy_not_naming_a_derived_database_refuses(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    d1, d2 = layout.derived
    copy = hand_copy(layout, SLUG, env_db=None, phpunit_db=d2)
    server = DestroyServer(layout)
    before = paths(layout.root)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert code != 0, f"destroy went ahead though the copy's .env names no {d1}\n{out}"
    assert_removed_nothing(before, layout, server, out)
    assert copy.is_dir()


def test_a_control_copy_naming_every_derived_database_proceeds(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    d1, d2 = layout.derived
    copy = hand_copy(layout, SLUG, env_db=d1, phpunit_db=d2)
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, [d1, d2])


# --- rule 3: named nowhere in the source configuration -------------------------------

D3 = "ankor_testing_invoice_export_invoice_export"


def _rule3_fixture(tmp_path, monkeypatch):
    layout = guard_layout(tmp_path, monkeypatch)
    d1, d2 = layout.derived
    write(layout.src / ".env.testing", env_testing_naming(d2))
    layout.databases.append(D3)
    copy = hand_copy(layout, SLUG, env_db=d1, phpunit_db=d2, env_testing_db=D3)
    return layout, copy


def test_b_a_derived_name_the_source_env_testing_names_refuses(tmp_path, monkeypatch, capsys):
    layout, copy = _rule3_fixture(tmp_path, monkeypatch)
    server = DestroyServer(layout)
    before = paths(layout.root)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert code != 0, f"destroy went ahead though the source .env.testing names {layout.derived[1]}\n{out}"
    assert_removed_nothing(before, layout, server, out)
    assert copy.is_dir()


def test_b_control_without_the_source_env_testing_proceeds(tmp_path, monkeypatch, capsys):
    layout, copy = _rule3_fixture(tmp_path, monkeypatch)
    (layout.src / ".env.testing").unlink()
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, layout.derived)


# --- rule 1 with colliding slugs: shop / shop_old ---------------------------------------


def test_c_old_x_with_no_directory_drops_nothing_of_copy_x(tmp_path, monkeypatch, capsys):
    layout = make_shop_layout(tmp_path, monkeypatch)
    copy_x = hand_copy(layout, "x", env_db="shop_x", phpunit_db="shop_old_x")
    layout.databases += ["shop_x", "shop_old_x"]
    assert not (layout.work / "shop-old-x").exists()
    server = DestroyServer(layout)
    before = {p for p in paths(layout.root) if p.startswith(str(copy_x))}

    code, out = run_destroy(layout, capsys, server, "old-x", "--confirm")

    assert any_drop(server.calls) == [], f"destroy old-x dropped copy x's database\n{out}"
    assert copy_x.is_dir()
    assert before - paths(layout.root) == set(), f"destroy old-x deleted files of copy x\n{out}"


def test_c_control_existing_old_x_drops_both_its_databases(tmp_path, monkeypatch, capsys):
    layout = make_shop_layout(tmp_path, monkeypatch)
    copy = hand_copy(layout, "old-x", env_db="shop_old_x", phpunit_db="shop_old_old_x")
    layout.databases += ["shop_old_x", "shop_old_old_x"]
    assert not (layout.work / "shop-x").exists()
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, "old-x", "--confirm")

    assert_proceeded(code, out, server, copy, ["shop_old_x", "shop_old_old_x"])
    assert "shop" not in dropped(server.calls) and "shop_old" not in dropped(server.calls)


# --- parallel-test databases, and names the slug no longer derives ----------------------

LEGACY = "ankor_legacy_invoice_export"


def test_parallel_test_databases_dropped_and_underived_name_reported(tmp_path, monkeypatch, capsys):
    layout = guard_layout(tmp_path, monkeypatch)
    d1, d2 = layout.derived
    parallel = [f"{d1}_test_1", f"{d1}_test_15", f"{d2}_test_3"]
    layout.databases += parallel + [LEGACY]
    # The copy's .env.testing names a database an earlier source config derived.
    copy = hand_copy(layout, SLUG, env_db=d1, phpunit_db=d2, env_testing_db=LEGACY)
    server = DestroyServer(layout)

    code, out = run_destroy(layout, capsys, server, SLUG, "--confirm")

    assert_proceeded(code, out, server, copy, [d1, d2] + parallel)
    assert LEGACY not in dropped(server.calls), f"{LEGACY} is not derived from the slug but was dropped\n{out}"
    assert shows_name(LEGACY, out), f"{LEGACY}, named by the copy but not derived, is not reported\n{out}"
