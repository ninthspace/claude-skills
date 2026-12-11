"""Story 02-01 S1: names.derive.

Criteria:
- `names.derive(description, source)`, given a description and a source record
  (source directory path, `APP_NAME`, `APP_URL`, the MySQL database names, Herd
  tld), returns the slug, copy directory `{parent}/{source dir}-{slug}`, site
  name (the copy directory name), branch, `APP_NAME` `{source APP_NAME} {slug}`,
  URL `{scheme}://{copy dir name}.{tld}` and one `{db}_{slug_underscored}` per
  distinct database, for every row of a table-driven test: spaces, punctuation,
  leading and trailing punctuation, capitals, repeated separators, digits,
  non-ASCII letters folded to ASCII (`Café export` -> `cafe-export`) and other
  non-ASCII dropped, and hyphenated database names.
- `names.derive` refuses a description that reduces to an empty slug, a copy
  directory name over 63 characters or not a valid host label (letters, digits
  and hyphens), and any derived database name whose length plus 8 exceeds 64,
  each with a reason; with control: the longest accepted name for each limit
  (63-character directory name, 56-character database name) is accepted.

Interface these tests fix (the story leaves them open):
- `names.Source(path=..., app_name=..., app_url=..., databases=..., tld=...)`
  is the source record: `path` a str, `databases` a list of str (may repeat).
- `derive` returns an object with attributes `slug`, `copy_dir` (str or Path),
  `site`, `branch`, `app_name`, `url` and `databases`, a dict mapping each
  distinct source database name to its derived name.
- A refusal raises `names.NameRefused`, whose `reason` attribute is a
  non-empty str.
"""

import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import names  # noqa: E402


def source(path="/Users/dev/Work/git/ankor", app_name="Ankor", app_url="https://ankor.test",
           databases=("ankor", "ankor_testing"), tld="test"):
    return names.Source(path=path, app_name=app_name, app_url=app_url,
                        databases=list(databases), tld=tld)


# (id, description, source overrides, expected slug)
SLUG_ROWS = [
    ("spaces", "Invoice export", {}, "invoice-export"),
    ("punctuation", "Fix: login, then logout!", {}, "fix-login-then-logout"),
    ("leading-trailing-punctuation", "--(Invoice export)!?", {}, "invoice-export"),
    ("leading-trailing-spaces", "   Invoice export   ", {}, "invoice-export"),
    ("capitals", "INVOICE Export", {}, "invoice-export"),
    ("repeated-separators", "invoice  --  export", {}, "invoice-export"),
    ("repeated-punctuation", "invoice!!! ...export", {}, "invoice-export"),
    ("digits", "Release 2026 Q4", {}, "release-2026-q4"),
    ("digits-only", "2026", {}, "2026"),
    ("folded-non-ascii", "Café export", {}, "cafe-export"),
    ("folded-non-ascii-several", "Crème brûlée naïve", {}, "creme-brulee-naive"),
    ("other-non-ascii-dropped", "Invoice ✓ export", {}, "invoice-export"),
    ("other-non-ascii-leading", "\U0001F680 launch", {}, "launch"),
    ("hyphenated-databases", "Invoice export",
     {"databases": ["shop-main", "shop-main-testing"]}, "invoice-export"),
    ("repeated-database", "Invoice export",
     {"databases": ["ankor", "ankor_testing", "ankor"]}, "invoice-export"),
    ("no-databases", "Invoice export", {"databases": []}, "invoice-export"),
    ("http-source", "Invoice export", {"app_url": "http://ankor.test"}, "invoice-export"),
    ("other-tld", "Invoice export",
     {"app_url": "https://ankor.localhost", "tld": "localhost"}, "invoice-export"),
    ("url-label-differs-from-dir", "Coupon fix",
     {"path": "/Users/dev/Work/git/ice-coupons", "app_name": "Ice Coupons",
      "app_url": "https://coupons.test", "databases": ["coupons"]}, "coupon-fix"),
]


def expected(slug, src):
    parent, dir_name = src.path.rsplit("/", 1)
    copy_name = f"{dir_name}-{slug}"
    scheme = src.app_url.split("://", 1)[0]
    underscored = slug.replace("-", "_")
    dbs = {}
    for db in src.databases:
        dbs.setdefault(db, f"{db}_{underscored}")
    return {
        "slug": slug,
        "copy_dir": f"{parent}/{copy_name}",
        "site": copy_name,
        "branch": slug,
        "app_name": f"{src.app_name} {slug}",
        "url": f"{scheme}://{copy_name}.{src.tld}",
        "databases": dbs,
    }


def actual(d):
    return {
        "slug": d.slug,
        "copy_dir": str(d.copy_dir),
        "site": d.site,
        "branch": d.branch,
        "app_name": d.app_name,
        "url": d.url,
        "databases": dict(d.databases),
    }


@pytest.mark.parametrize("description,overrides,slug", [r[1:] for r in SLUG_ROWS],
                         ids=[r[0] for r in SLUG_ROWS])
def test_derive_every_name(description, overrides, slug):
    src = source(**overrides)
    assert actual(names.derive(description, src)) == expected(slug, src)


def test_example_values_spelled_out():
    # The rule's worked example, written out literally rather than computed.
    d = names.derive("Invoice export", source())
    assert actual(d) == {
        "slug": "invoice-export",
        "copy_dir": "/Users/dev/Work/git/ankor-invoice-export",
        "site": "ankor-invoice-export",
        "branch": "invoice-export",
        "app_name": "Ankor invoice-export",
        "url": "https://ankor-invoice-export.test",
        "databases": {
            "ankor": "ankor_invoice_export",
            "ankor_testing": "ankor_testing_invoice_export",
        },
    }


def test_hyphenated_database_names_spelled_out():
    d = names.derive("Invoice export", source(databases=["shop-main"]))
    assert dict(d.databases) == {"shop-main": "shop-main_invoice_export"}


@pytest.mark.parametrize("slug_row", SLUG_ROWS, ids=[r[0] for r in SLUG_ROWS])
def test_slug_uses_only_lowercase_ascii_digits_and_single_hyphens(slug_row):
    _, description, overrides, _ = slug_row
    slug = names.derive(description, source(**overrides)).slug
    assert slug
    assert all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in slug)
    assert "--" not in slug
    assert not slug.startswith("-") and not slug.endswith("-")


# refusals


def refused(description, src):
    with pytest.raises(names.NameRefused) as exc:
        names.derive(description, src)
    reason = exc.value.reason
    assert isinstance(reason, str) and reason.strip()
    return reason


@pytest.mark.parametrize("description", ["", "   ", "!!!", "-- ... --", "日本", "\U0001F680"])
def test_refuses_empty_slug(description):
    refused(description, source())


# Source dir "app" plus "-" plus slug: a slug of n characters gives a copy
# directory name of 4 + n characters. No databases, so only this limit applies.
def test_control_63_character_copy_dir_name_accepted():
    d = names.derive("x" * 59, source(path="/Users/dev/Work/git/app", databases=[]))
    assert len(d.site) == 63
    assert d.site == "app-" + "x" * 59


def test_refuses_64_character_copy_dir_name():
    refused("x" * 60, source(path="/Users/dev/Work/git/app", databases=[]))


def test_refuses_long_copy_dir_name_from_long_source_dir():
    refused("fix", source(path="/Users/dev/Work/git/" + "a" * 60, databases=[]))


@pytest.mark.parametrize("dir_name", ["my_app", "my app", "my.app"])
def test_refuses_copy_dir_name_that_is_not_a_host_label(dir_name):
    refused("fix", source(path=f"/Users/dev/Work/git/{dir_name}", databases=[]))


def test_control_host_label_with_letters_digits_hyphens_accepted():
    d = names.derive("fix", source(path="/Users/dev/Work/git/my-app2", databases=[]))
    assert d.site == "my-app2-fix"


# Database "d" * n with slug "x" derives a name of n + 2 characters.
def test_control_56_character_database_name_accepted():
    d = names.derive("x", source(databases=["d" * 54]))
    assert dict(d.databases) == {"d" * 54: "d" * 54 + "_x"}
    assert len(d.databases["d" * 54]) == 56


def test_refuses_57_character_database_name():
    refused("x", source(databases=["d" * 55]))


def test_refuses_when_any_one_database_is_over_the_limit():
    refused("x", source(databases=["ankor", "d" * 55]))
