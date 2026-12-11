"""Story 02-01 S4: config.conflicts (FR5, NFR2).

Criterion:
- `config.conflicts(resolved)` returns a blocking conflict for each case FR5
  lists -- non-empty `DB_URL`, another non-empty key ending `_DATABASE`, `${`
  in a rewrite target, a duplicate or multi-line rewrite target,
  `DB_CONNECTION` other than `mysql`/`sqlite`/empty, a SQLite file outside the
  source -- and a non-blocking report for other keys whose value contains the
  source host or equals a source database name, and other `*_PREFIX` keys;
  each names key and file, and no conflict's text contains the fixture's
  `DB_URL` value or password; with control: ankor's `.env.example` raises no
  blocking conflict.

Interface these tests fix (the story leaves them open):
- `config.conflicts(resolved)` takes what `config.resolve` returns and
  returns an iterable of conflicts, each with `key` (str), `file` (the file
  name as in `resolved.files`, such as `".env"` or `"phpunit.xml"`),
  `blocking` (bool) and `message` (str); the message contains the key and the
  file name.
- The source host is the host of the source's `APP_URL`; the source database
  names are the effective MySQL `DB_DATABASE` values. Every fixture here gives
  every file the same `APP_URL` host.
- A conflict met through key-by-key fallback (a `phpunit.xml` resolving a key
  from `.env`) may also be reported for the file that falls back; these tests
  ask only that it is reported for the file that defines the key.
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from source_fixture_02_01_4 import (  # noqa: E402
    FIXTURE_DB_URL,
    FIXTURE_PASSWORD,
    SECRETS,
    env_text,
    fixture_text,
    phpunit_text,
    write_source,
)

import config  # noqa: E402

BASE = (
    "APP_NAME=Ankor",
    "APP_URL=http://ankor.test",
    "DB_CONNECTION=mysql",
    "DB_DATABASE=ankor",
    "DB_PASSWORD={}".format(FIXTURE_PASSWORD),
)


def conflicts_for(tmp_path, files):
    src = write_source(tmp_path, files)
    return list(config.conflicts(config.resolve(str(src))))


def blocking(found):
    return {(c.key, c.file) for c in found if c.blocking}


def reported(found):
    return {(c.key, c.file) for c in found if not c.blocking}


def assert_names_key_and_file(found):
    for c in found:
        assert c.key in c.message, c.message
        assert c.file in c.message, c.message


def assert_no_secret(found):
    for c in found:
        for text in (c.message, c.key, c.file):
            for secret in SECRETS:
                assert secret not in text, "a conflict's text holds a fixture secret"


# --- control: the base fixture blocks nothing ----------------------------------------


def test_base_fixture_has_no_blocking_conflict(tmp_path):
    found = conflicts_for(tmp_path, {".env": env_text(*BASE)})
    assert blocking(found) == set()


def test_ankor_env_example_raises_no_blocking_conflict(tmp_path):
    found = conflicts_for(
        tmp_path,
        {
            ".env": fixture_text("02_01_4_ankor.env.example"),
            "phpunit.xml": fixture_text("02_01_4_ankor.phpunit.xml"),
        },
    )
    assert blocking(found) == set()
    assert_names_key_and_file(found)


def test_ankor_env_example_with_a_db_url_blocks(tmp_path):
    """Control for the test above: the same file with a forbidden key set fails it."""
    text = fixture_text("02_01_4_ankor.env.example") + "DB_URL={}\n".format(FIXTURE_DB_URL)
    found = conflicts_for(tmp_path, {".env": text})
    assert ("DB_URL", ".env") in blocking(found)


# --- blocking cases --------------------------------------------------------------------


def test_non_empty_db_url_blocks(tmp_path):
    found = conflicts_for(tmp_path, {".env": env_text(*BASE, "DB_URL=" + FIXTURE_DB_URL)})
    assert ("DB_URL", ".env") in blocking(found)
    assert_names_key_and_file(found)
    assert_no_secret(found)


def test_empty_db_url_does_not_block(tmp_path):
    found = conflicts_for(tmp_path, {".env": env_text(*BASE, "DB_URL=")})
    assert blocking(found) == set()


def test_other_non_empty_database_key_blocks(tmp_path):
    found = conflicts_for(tmp_path, {".env": env_text(*BASE, "AUDIT_DATABASE=ankor_audit")})
    assert ("AUDIT_DATABASE", ".env") in blocking(found)
    assert ("DB_DATABASE", ".env") not in blocking(found)
    assert_names_key_and_file(found)


def test_other_empty_database_key_does_not_block(tmp_path):
    found = conflicts_for(tmp_path, {".env": env_text(*BASE, "AUDIT_DATABASE=")})
    assert blocking(found) == set()


def test_interpolation_in_a_rewrite_target_blocks(tmp_path):
    found = conflicts_for(
        tmp_path, {".env": env_text(*BASE, 'CACHE_PREFIX="${APP_NAME}_cache_"')}
    )
    assert ("CACHE_PREFIX", ".env") in blocking(found)
    assert_names_key_and_file(found)


def test_interpolation_outside_the_rewrite_targets_does_not_block(tmp_path):
    found = conflicts_for(
        tmp_path, {".env": env_text(*BASE, 'MAIL_FROM_NAME="${APP_NAME}"', "CACHE_PREFIX=ankor_cache_")}
    )
    assert blocking(found) == set()


def test_duplicate_rewrite_target_blocks(tmp_path):
    found = conflicts_for(tmp_path, {".env": env_text(*BASE, "APP_URL=http://ankor.test")})
    assert ("APP_URL", ".env") in blocking(found)
    assert_names_key_and_file(found)


def test_multi_line_rewrite_target_blocks(tmp_path):
    text = env_text(
        'APP_NAME="Ankor',
        'second line"',
        "APP_URL=http://ankor.test",
        "DB_CONNECTION=mysql",
        "DB_DATABASE=ankor",
    )
    found = conflicts_for(tmp_path, {".env": text})
    assert ("APP_NAME", ".env") in blocking(found)
    assert_names_key_and_file(found)


@pytest.mark.parametrize("connection", ["pgsql", "sqlsrv", "mariadb"])
def test_other_db_connection_blocks(tmp_path, connection):
    text = env_text("APP_URL=http://ankor.test", "DB_CONNECTION=" + connection, "DB_DATABASE=ankor")
    found = conflicts_for(tmp_path, {".env": text})
    assert ("DB_CONNECTION", ".env") in blocking(found)
    assert_names_key_and_file(found)


@pytest.mark.parametrize("connection", ["mysql", "sqlite", ""])
def test_mysql_sqlite_or_empty_db_connection_does_not_block(tmp_path, connection):
    text = env_text("APP_URL=http://ankor.test", "DB_CONNECTION=" + connection)
    found = conflicts_for(tmp_path, {".env": text})
    assert not any(key == "DB_CONNECTION" for key, _ in blocking(found))


def test_effective_db_connection_in_phpunit_xml_blocks_for_phpunit_xml(tmp_path):
    found = conflicts_for(
        tmp_path,
        {
            ".env": env_text(*BASE),
            "phpunit.xml": phpunit_text('<env name="DB_CONNECTION" value="pgsql"/>'),
        },
    )
    assert ("DB_CONNECTION", "phpunit.xml") in blocking(found)
    assert ("DB_CONNECTION", ".env") not in blocking(found)
    assert_names_key_and_file(found)


def test_sqlite_file_outside_the_source_blocks(tmp_path):
    text = env_text(
        "APP_URL=http://ankor.test",
        "DB_CONNECTION=sqlite",
        "DB_DATABASE=/var/tmp/02_01_4_elsewhere/app.sqlite",
    )
    found = conflicts_for(tmp_path, {".env": text})
    assert ("DB_DATABASE", ".env") in blocking(found)
    assert_names_key_and_file(found)


@pytest.mark.parametrize("where", ["in-source", "memory", "relative"])
def test_sqlite_file_inside_the_source_does_not_block(tmp_path, where):
    src = write_source(tmp_path, {})
    value = {
        "in-source": os.path.join(str(src), "database", "app.sqlite"),
        "memory": ":memory:",
        "relative": "database/database.sqlite",
    }[where]
    (src / ".env").write_text(
        env_text("APP_URL=http://ankor.test", "DB_CONNECTION=sqlite", "DB_DATABASE=" + value)
    )
    found = list(config.conflicts(config.resolve(str(src))))
    assert blocking(found) == set()


def test_every_blocking_case_in_one_file_is_reported(tmp_path):
    """Floor: each case is a member of the blocking set, not just a non-empty set."""
    text = env_text(
        'APP_NAME="Ankor',
        'second line"',
        "APP_URL=http://ankor.test",
        "APP_URL=http://ankor.test",
        "DB_CONNECTION=sqlite",
        "DB_DATABASE=/var/tmp/02_01_4_elsewhere/app.sqlite",
        "DB_PASSWORD={}".format(FIXTURE_PASSWORD),
        "DB_URL={}".format(FIXTURE_DB_URL),
        "AUDIT_DATABASE=ankor_audit",
        'CACHE_PREFIX="${APP_NAME}_cache_"',
    )
    found = conflicts_for(tmp_path, {".env": text})
    assert {
        ("APP_NAME", ".env"),
        ("APP_URL", ".env"),
        ("DB_DATABASE", ".env"),
        ("DB_URL", ".env"),
        ("AUDIT_DATABASE", ".env"),
        ("CACHE_PREFIX", ".env"),
    } <= blocking(found)
    assert_names_key_and_file(found)
    assert_no_secret(found)


# --- non-blocking reports ------------------------------------------------------------------

REPORT_FIXTURE = env_text(
    *BASE,
    "SESSION_DOMAIN=ankor.test",
    "CACHE_PREFIX=ankor_cache_",
    "ASSET_URL=http://ankor.test/assets",
    'BACKUP_URL="mysql://root:{}@ankor.test/ankor"'.format(FIXTURE_PASSWORD),
    "TENANT_DB=ankor",
    "LOG_CHANNEL_NAME=ankor_logs",
    "DB_PREFIX=ank_",
    "ADMIN_ROUTE_PREFIX=admin",
)


def test_other_keys_are_reported_without_blocking(tmp_path):
    found = conflicts_for(tmp_path, {".env": REPORT_FIXTURE})
    assert blocking(found) == set()
    assert {
        ("ASSET_URL", ".env"),  # contains the source host
        ("BACKUP_URL", ".env"),  # contains the source host
        ("TENANT_DB", ".env"),  # equals a source database name
        ("DB_PREFIX", ".env"),  # another *_PREFIX key
        ("ADMIN_ROUTE_PREFIX", ".env"),  # another *_PREFIX key
    } <= reported(found)
    assert_names_key_and_file(found)


def test_rewrite_targets_and_unrelated_keys_are_not_reported(tmp_path):
    found = conflicts_for(tmp_path, {".env": REPORT_FIXTURE})
    keys = {c.key for c in found}
    for key in ("APP_URL", "SESSION_DOMAIN", "CACHE_PREFIX", "DB_DATABASE"):
        assert key not in keys, key
    # Contains a database name but does not equal it, and holds no host.
    assert "LOG_CHANNEL_NAME" not in keys


def test_report_in_phpunit_xml_names_that_file(tmp_path):
    found = conflicts_for(
        tmp_path,
        {
            ".env": env_text(*BASE),
            "phpunit.xml": phpunit_text('<env name="ASSET_URL" value="http://ankor.test/assets"/>'),
        },
    )
    assert ("ASSET_URL", "phpunit.xml") in reported(found)
    assert_names_key_and_file(found)


# --- NFR2: no secret in a conflict's text, nothing printed ---------------------------------


def test_no_conflict_text_holds_the_db_url_or_password(tmp_path, capsys):
    text = REPORT_FIXTURE + env_text(
        "DB_URL={}".format(FIXTURE_DB_URL),
        "AUDIT_DATABASE=ankor_audit",
    )
    found = conflicts_for(tmp_path, {".env": text})
    assert ("DB_URL", ".env") in blocking(found)
    assert ("BACKUP_URL", ".env") in reported(found)
    assert_no_secret(found)
    out, err = capsys.readouterr()
    for secret in SECRETS:
        assert secret not in out and secret not in err
