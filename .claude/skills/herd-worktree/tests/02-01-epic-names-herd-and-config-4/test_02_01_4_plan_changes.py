"""Story 02-01 S4: config.plan_changes, the rewrites per file (FR5, FR1).

Criterion:
- `config.plan_changes(resolved, names)` returns, per file, the rewrites FR5
  lists: `APP_NAME`, `APP_URL`, `DB_DATABASE` only where the effective
  `DB_CONNECTION` is `mysql` or `sqlite` with an absolute in-source path,
  `SESSION_DOMAIN` only when it equals the source host, and `CACHE_PREFIX`,
  `REDIS_PREFIX`, `HORIZON_PREFIX`, `SESSION_COOKIE` with `_{slug_underscored}`
  inserted before a trailing `_` or appended when there is none
  (`ankor_cache_` -> `ankor_cache_invoice_export_`, `ankor` ->
  `ankor_invoice_export`); with control: `DB_PREFIX`, a route `*_PREFIX` key
  and `DB_DATABASE=:memory:` are not in the result.

Also from FR5's AC: a non-empty `DB_URL` is never rewritten.

Interface these tests fix (the story leaves them open):
- `names` is the `names.Derived` that `names.derive` returns for the source
  (its `app_name`, `url`, `copy_dir`, `slug_underscored`, and `databases`,
  which maps each source MySQL database name to its derived name). The source
  host is the host of the source's `APP_URL`, read from `resolved`; every
  fixture here gives every file the same `APP_URL` host, so which file it is
  read from is not fixed.
- The result maps a file name (as in `resolved.files`) to a dict from key to
  new value (str). A file with no rewrites may be absent or map to `{}`.
- A file's rewrites name only keys that file itself defines (so
  `envfile.rewrite` and `phpunit_xml.rewrite` can apply them).
- `APP_NAME` becomes `names.app_name`, `APP_URL` `names.url`, a MySQL
  `DB_DATABASE` `names.databases[db]`, an in-source SQLite path the same
  relative path under `names.copy_dir`, and `SESSION_DOMAIN` the host of
  `names.url`.
"""

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from source_fixture_02_01_4 import (  # noqa: E402
    FIXTURE_DB_URL,
    FIXTURE_PASSWORD,
    derived_for,
    env_text,
    fixture_text,
    phpunit_text,
    write_source,
)

import config  # noqa: E402


def plan(src, derived):
    return config.plan_changes(config.resolve(str(src)), derived)


def changes_for(planned, file_name):
    return dict(planned.get(file_name) or {})


def copy_host(derived):
    return urlsplit(derived.url).hostname


# --- the full set of rewrites, with the controls in the same file -----------------


def test_env_rewrites_exactly_the_listed_keys(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": env_text(
                "APP_NAME=Ankor",
                "APP_URL=http://ankor.test",
                "DB_CONNECTION=mysql",
                "DB_DATABASE=ankor",
                "DB_PASSWORD={}".format(FIXTURE_PASSWORD),
                "DB_PREFIX=ank_",
                "SESSION_DOMAIN=ankor.test",
                "CACHE_PREFIX=ankor_cache_",
                "REDIS_PREFIX=ankor",
                "HORIZON_PREFIX=ankor_horizon_",
                "SESSION_COOKIE=ankor_session",
                "ADMIN_ROUTE_PREFIX=admin",
                "ASSET_URL=http://ankor.test/assets",
            )
        },
    )
    derived = derived_for(src)
    assert derived.slug_underscored == "invoice_export"
    assert changes_for(plan(src, derived), ".env") == {
        "APP_NAME": derived.app_name,
        "APP_URL": derived.url,
        "DB_DATABASE": derived.databases["ankor"],
        "SESSION_DOMAIN": copy_host(derived),
        "CACHE_PREFIX": "ankor_cache_invoice_export_",
        "REDIS_PREFIX": "ankor_invoice_export",
        "HORIZON_PREFIX": "ankor_horizon_invoice_export_",
        "SESSION_COOKIE": "ankor_session_invoice_export",
    }


def test_db_prefix_and_route_prefix_are_not_rewritten(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": env_text(
                "APP_URL=http://ankor.test",
                "CACHE_PREFIX=ankor_cache_",
                "DB_PREFIX=ank_",
                "ADMIN_ROUTE_PREFIX=admin",
                "API_ROUTE_PREFIX=api_",
            )
        },
    )
    changes = changes_for(plan(src, derived_for(src)), ".env")
    # Control: a prefix key FR5 lists is rewritten in the same file.
    assert changes["CACHE_PREFIX"] == "ankor_cache_invoice_export_"
    assert "DB_PREFIX" not in changes
    assert "ADMIN_ROUTE_PREFIX" not in changes
    assert "API_ROUTE_PREFIX" not in changes


@pytest.mark.parametrize(
    "key, value, expected",
    [
        ("CACHE_PREFIX", "ankor_cache_", "ankor_cache_invoice_export_"),
        ("CACHE_PREFIX", "ankor", "ankor_invoice_export"),
        ("REDIS_PREFIX", "ankor_database_", "ankor_database_invoice_export_"),
        ("REDIS_PREFIX", "ankor", "ankor_invoice_export"),
        ("HORIZON_PREFIX", "ankor_horizon_", "ankor_horizon_invoice_export_"),
        ("HORIZON_PREFIX", "ankor_horizon", "ankor_horizon_invoice_export"),
        ("SESSION_COOKIE", "ankor_session_", "ankor_session_invoice_export_"),
        ("SESSION_COOKIE", "ankor_session", "ankor_session_invoice_export"),
    ],
)
def test_prefix_suffix_rule(tmp_path, key, value, expected):
    src = write_source(tmp_path, {".env": env_text("APP_URL=http://ankor.test", key + "=" + value)})
    assert changes_for(plan(src, derived_for(src)), ".env")[key] == expected


# --- DB_DATABASE ---------------------------------------------------------------------


def test_db_database_memory_is_not_rewritten(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": env_text(
                "APP_URL=http://ankor.test",
                "DB_CONNECTION=mysql",
                "DB_DATABASE=ankor",
            ),
            ".env.testing": env_text(
                "APP_URL=http://ankor.test",
                "DB_CONNECTION=sqlite",
                "DB_DATABASE=:memory:",
            ),
        },
    )
    derived = derived_for(src)
    planned = plan(src, derived)
    # Control: the MySQL database in the same source is rewritten.
    assert changes_for(planned, ".env")["DB_DATABASE"] == derived.databases["ankor"]
    testing = changes_for(planned, ".env.testing")
    assert "DB_DATABASE" not in testing
    assert testing["APP_URL"] == derived.url


def test_sqlite_absolute_path_inside_the_source_moves_into_the_copy(tmp_path):
    src = write_source(tmp_path, {})
    in_source = os.path.join(str(src), "database", "app.sqlite")
    (src / ".env").write_text(
        env_text("APP_URL=http://ankor.test", "DB_CONNECTION=sqlite", "DB_DATABASE=" + in_source)
    )
    derived = derived_for(src, databases=())
    expected = os.path.join(derived.copy_dir, "database", "app.sqlite")
    assert changes_for(plan(src, derived), ".env")["DB_DATABASE"] == expected


@pytest.mark.parametrize(
    "db_value",
    ["database/app.sqlite", "/var/tmp/02_01_4_elsewhere/app.sqlite", ":memory:"],
    ids=["relative", "outside-source", "memory"],
)
def test_sqlite_path_not_absolute_inside_the_source_is_not_rewritten(tmp_path, db_value):
    src = write_source(
        tmp_path,
        {".env": env_text("APP_URL=http://ankor.test", "DB_CONNECTION=sqlite", "DB_DATABASE=" + db_value)},
    )
    changes = changes_for(plan(src, derived_for(src, databases=())), ".env")
    assert "DB_DATABASE" not in changes
    assert "APP_URL" in changes


def test_phpunit_mysql_database_is_rewritten_in_phpunit_xml(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": env_text("APP_NAME=Ankor", "APP_URL=http://ankor.test", "DB_CONNECTION=mysql", "DB_DATABASE=ankor"),
            "phpunit.xml": fixture_text("02_01_4_phpunit_mysql.xml"),
        },
    )
    derived = derived_for(src, databases=("ankor", "ankor_testing"))
    planned = plan(src, derived)
    assert changes_for(planned, "phpunit.xml") == {
        "DB_DATABASE": derived.databases["ankor_testing"],
        "APP_URL": derived.url,
        "APP_NAME": derived.app_name,
        "CACHE_PREFIX": "ankor_cache_invoice_export_",
    }
    assert changes_for(planned, ".env")["DB_DATABASE"] == derived.databases["ankor"]


def test_both_phpunit_files_are_rewritten(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": env_text("APP_URL=http://ankor.test", "DB_CONNECTION=mysql", "DB_DATABASE=ankor"),
            "phpunit.xml": phpunit_text('<env name="DB_DATABASE" value="ankor_phpunit"/>'),
            "phpunit.xml.dist": phpunit_text('<env name="DB_DATABASE" value="ankor_dist"/>'),
        },
    )
    derived = derived_for(src, databases=("ankor", "ankor_phpunit", "ankor_dist"))
    planned = plan(src, derived)
    assert changes_for(planned, "phpunit.xml")["DB_DATABASE"] == derived.databases["ankor_phpunit"]
    assert changes_for(planned, "phpunit.xml.dist")["DB_DATABASE"] == derived.databases["ankor_dist"]


def test_non_empty_db_url_is_not_rewritten(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": env_text(
                "APP_URL=http://ankor.test",
                "DB_CONNECTION=mysql",
                "DB_DATABASE=ankor",
                "DB_URL={}".format(FIXTURE_DB_URL),
            )
        },
    )
    changes = changes_for(plan(src, derived_for(src)), ".env")
    assert "DB_URL" not in changes
    assert all(FIXTURE_DB_URL not in value for value in changes.values())


# --- SESSION_DOMAIN ------------------------------------------------------------------


def test_session_domain_equal_to_the_source_host_is_rewritten(tmp_path):
    src = write_source(
        tmp_path, {".env": env_text("APP_URL=https://ankor.test", "SESSION_DOMAIN=ankor.test")}
    )
    derived = derived_for(src, app_url="https://ankor.test")
    assert changes_for(plan(src, derived), ".env")["SESSION_DOMAIN"] == "ankor-invoice-export.test"


@pytest.mark.parametrize("domain", [".ankor.test", "null", "", "example.com"])
def test_session_domain_not_equal_to_the_source_host_is_not_rewritten(tmp_path, domain):
    src = write_source(
        tmp_path, {".env": env_text("APP_URL=http://ankor.test", "SESSION_DOMAIN=" + domain)}
    )
    changes = changes_for(plan(src, derived_for(src)), ".env")
    assert "SESSION_DOMAIN" not in changes
    assert changes["APP_URL"] == "http://ankor-invoice-export.test"


# --- ankor's real files ----------------------------------------------------------------


def test_ankor_phpunit_xml_gets_no_changes(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": fixture_text("02_01_4_ankor.env.example"),
            "phpunit.xml": fixture_text("02_01_4_ankor.phpunit.xml"),
        },
    )
    derived = derived_for(src, databases=(), app_name="Laravel", app_url="http://localhost")
    planned = plan(src, derived)
    assert changes_for(planned, "phpunit.xml") == {}
    assert changes_for(planned, ".env") == {
        "APP_NAME": derived.app_name,
        "APP_URL": derived.url,
        "CACHE_PREFIX": "ankor_cache_invoice_export_",
    }
