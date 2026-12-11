"""Story 02-01 S4: config.resolve, the effective settings per file (FR5).

Criterion:
- `config.resolve(source_dir)` returns, for `.env`, `.env.testing` and
  `phpunit.xml`/`phpunit.xml.dist` (`phpunit.xml` governs when both exist;
  both are rewritten), the effective settings FR5 gives: `.env` alone;
  `.env.testing` alone; `phpunit.xml`, then `.env.testing` if it exists else
  `.env`, key by key; and Laravel's defaults for missing database keys
  (`127.0.0.1`, `3306`, `root`, empty password, database `laravel`, SQLite
  `database/database.sqlite`); shown on fixtures where `phpunit.xml` names a
  MySQL database with no host and `.env.testing` supplies it, and where
  `.env.testing` lacks `DB_HOST` and does not inherit it from `.env`.

Interface these tests fix (the story leaves them open):
- `config.resolve(source_dir)` takes the source directory as a str and
  returns an object whose `files` attribute maps each of the four file names
  that exists in the source (`".env"`, `".env.testing"`, `"phpunit.xml"`,
  `"phpunit.xml.dist"`) to that file's effective settings; a file that does
  not exist has no entry.
- A file's effective settings are a mapping (supports `in` and `[]`) from key
  to a setting with `.value` (str) and `.origin`: the file name the value came
  from (one of the four above), or `"default"` for a Laravel default.
- For `phpunit.xml`/`phpunit.xml.dist`, both `<env>` and `<server>` values
  count, with `name`/`value` in either order and either quote style.
- The SQLite default database is `database/database.sqlite`, given either as
  that relative path or as that path joined to the source directory.
"""

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from source_fixture_02_01_4 import (  # noqa: E402
    FIXTURE_PASSWORD,
    env_text,
    fixture_text,
    phpunit_text,
    write_source,
)

import config  # noqa: E402

ENV = env_text(
    "APP_NAME=Ankor",
    "APP_URL=http://ankor.test",
    "DB_CONNECTION=mysql",
    "DB_HOST=10.1.1.1",
    "DB_PORT=3307",
    "DB_DATABASE=ankor",
    "DB_USERNAME=ankor_user",
    "DB_PASSWORD={}".format(FIXTURE_PASSWORD),
    "ONLY_ENV=from-env",
)


def pair(resolved, file_name, key):
    setting = resolved.files[file_name][key]
    return (setting.value, setting.origin)


# --- which files are resolved ------------------------------------------------


def test_only_existing_files_are_resolved(tmp_path):
    src = write_source(tmp_path, {".env": ENV})
    resolved = config.resolve(str(src))
    assert set(resolved.files) == {".env"}


def test_all_four_files_are_resolved_when_present(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            ".env.testing": env_text("DB_CONNECTION=mysql", "DB_DATABASE=ankor_testing"),
            "phpunit.xml": phpunit_text('<env name="DB_DATABASE" value="ankor_phpunit"/>'),
            "phpunit.xml.dist": phpunit_text('<env name="DB_DATABASE" value="ankor_dist"/>'),
        },
    )
    resolved = config.resolve(str(src))
    assert set(resolved.files) == {".env", ".env.testing", "phpunit.xml", "phpunit.xml.dist"}


# --- .env alone ----------------------------------------------------------------


def test_env_is_the_file_alone(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            ".env.testing": env_text(
                "DB_CONNECTION=mysql",
                "DB_HOST=10.2.2.2",
                "DB_DATABASE=ankor_testing",
                "ONLY_TESTING=yes",
            ),
            "phpunit.xml": phpunit_text(
                '<env name="DB_DATABASE" value="ankor_phpunit"/>',
                '<env name="ONLY_PHPUNIT" value="yes"/>',
            ),
        },
    )
    resolved = config.resolve(str(src))
    env = resolved.files[".env"]
    assert pair(resolved, ".env", "DB_HOST") == ("10.1.1.1", ".env")
    assert pair(resolved, ".env", "DB_DATABASE") == ("ankor", ".env")
    assert pair(resolved, ".env", "ONLY_ENV") == ("from-env", ".env")
    assert "ONLY_TESTING" not in env
    assert "ONLY_PHPUNIT" not in env


# --- .env.testing alone ----------------------------------------------------------


def test_env_testing_lacking_db_host_does_not_inherit_it_from_env(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            ".env.testing": env_text(
                "APP_URL=http://ankor.test",
                "DB_CONNECTION=mysql",
                "DB_DATABASE=ankor_testing",
            ),
        },
    )
    resolved = config.resolve(str(src))
    testing = resolved.files[".env.testing"]
    assert pair(resolved, ".env.testing", "DB_DATABASE") == ("ankor_testing", ".env.testing")
    # Not .env's 10.1.1.1, 3307, ankor_user or password: Laravel's defaults.
    assert pair(resolved, ".env.testing", "DB_HOST") == ("127.0.0.1", "default")
    assert pair(resolved, ".env.testing", "DB_PORT") == ("3306", "default")
    assert pair(resolved, ".env.testing", "DB_USERNAME") == ("root", "default")
    assert pair(resolved, ".env.testing", "DB_PASSWORD") == ("", "default")
    assert "ONLY_ENV" not in testing


# --- phpunit.xml, then .env.testing else .env, key by key -----------------------------


def test_phpunit_names_mysql_database_and_env_testing_supplies_the_host(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            ".env.testing": env_text(
                "DB_CONNECTION=sqlite",
                "DB_HOST=10.2.2.2",
                "DB_DATABASE=ankor_testing",
                "DB_USERNAME=tester",
            ),
            "phpunit.xml": phpunit_text(
                "<env name='DB_CONNECTION' value='mysql'/>",
                '<env value="ankor_phpunit" name="DB_DATABASE"/>',
            ),
        },
    )
    resolved = config.resolve(str(src))
    phpunit = resolved.files["phpunit.xml"]
    assert pair(resolved, "phpunit.xml", "DB_CONNECTION") == ("mysql", "phpunit.xml")
    assert pair(resolved, "phpunit.xml", "DB_DATABASE") == ("ankor_phpunit", "phpunit.xml")
    assert pair(resolved, "phpunit.xml", "DB_HOST") == ("10.2.2.2", ".env.testing")
    assert pair(resolved, "phpunit.xml", "DB_USERNAME") == ("tester", ".env.testing")
    # .env.testing exists, so .env is not read: its 3307 and ONLY_ENV are absent.
    assert pair(resolved, "phpunit.xml", "DB_PORT") == ("3306", "default")
    assert "ONLY_ENV" not in phpunit


def test_phpunit_falls_back_to_env_when_there_is_no_env_testing(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            "phpunit.xml": phpunit_text('<env name="DB_DATABASE" value="ankor_phpunit"/>'),
        },
    )
    resolved = config.resolve(str(src))
    assert pair(resolved, "phpunit.xml", "DB_DATABASE") == ("ankor_phpunit", "phpunit.xml")
    assert pair(resolved, "phpunit.xml", "DB_CONNECTION") == ("mysql", ".env")
    assert pair(resolved, "phpunit.xml", "DB_HOST") == ("10.1.1.1", ".env")
    assert pair(resolved, "phpunit.xml", "DB_PORT") == ("3307", ".env")
    assert pair(resolved, "phpunit.xml", "ONLY_ENV") == ("from-env", ".env")


def test_phpunit_server_tags_count(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            "phpunit.xml": phpunit_text('<server name="DB_HOST" value="10.3.3.3"/>'),
        },
    )
    resolved = config.resolve(str(src))
    assert pair(resolved, "phpunit.xml", "DB_HOST") == ("10.3.3.3", "phpunit.xml")


def test_phpunit_xml_governs_over_dist_and_both_are_resolved(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            "phpunit.xml": phpunit_text('<env name="DB_DATABASE" value="ankor_phpunit"/>'),
            "phpunit.xml.dist": phpunit_text(
                '<env name="DB_DATABASE" value="ankor_dist"/>',
                '<env name="DIST_ONLY" value="yes"/>',
            ),
        },
    )
    resolved = config.resolve(str(src))
    phpunit = resolved.files["phpunit.xml"]
    assert pair(resolved, "phpunit.xml", "DB_DATABASE") == ("ankor_phpunit", "phpunit.xml")
    assert "DIST_ONLY" not in phpunit
    assert all(phpunit[key].origin != "phpunit.xml.dist" for key in phpunit)
    # The .dist is still resolved, from its own values.
    assert pair(resolved, "phpunit.xml.dist", "DB_DATABASE") == ("ankor_dist", "phpunit.xml.dist")


def test_phpunit_xml_dist_alone(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": ENV,
            "phpunit.xml.dist": phpunit_text('<env name="DB_DATABASE" value="ankor_dist"/>'),
        },
    )
    resolved = config.resolve(str(src))
    assert set(resolved.files) == {".env", "phpunit.xml.dist"}
    assert pair(resolved, "phpunit.xml.dist", "DB_DATABASE") == ("ankor_dist", "phpunit.xml.dist")
    assert pair(resolved, "phpunit.xml.dist", "DB_HOST") == ("10.1.1.1", ".env")


# --- Laravel's defaults ------------------------------------------------------------


def test_mysql_defaults_for_missing_database_keys(tmp_path):
    src = write_source(tmp_path, {".env": env_text("APP_NAME=Ankor", "DB_CONNECTION=mysql")})
    resolved = config.resolve(str(src))
    assert pair(resolved, ".env", "DB_HOST") == ("127.0.0.1", "default")
    assert pair(resolved, ".env", "DB_PORT") == ("3306", "default")
    assert pair(resolved, ".env", "DB_USERNAME") == ("root", "default")
    assert pair(resolved, ".env", "DB_PASSWORD") == ("", "default")
    assert pair(resolved, ".env", "DB_DATABASE") == ("laravel", "default")


def test_set_database_keys_are_not_replaced_by_defaults(tmp_path):
    src = write_source(tmp_path, {".env": ENV})
    resolved = config.resolve(str(src))
    assert pair(resolved, ".env", "DB_HOST") == ("10.1.1.1", ".env")
    assert pair(resolved, ".env", "DB_PORT") == ("3307", ".env")
    assert pair(resolved, ".env", "DB_USERNAME") == ("ankor_user", ".env")
    assert pair(resolved, ".env", "DB_PASSWORD") == (FIXTURE_PASSWORD, ".env")


def _is_default_sqlite_path(value, src):
    return value in (
        "database/database.sqlite",
        os.path.join(str(src), "database", "database.sqlite"),
    )


def test_sqlite_default_database_file(tmp_path):
    src = write_source(tmp_path, {".env": env_text("DB_CONNECTION=sqlite")})
    resolved = config.resolve(str(src))
    value, origin = pair(resolved, ".env", "DB_DATABASE")
    assert origin == "default"
    assert _is_default_sqlite_path(value, src), value


def test_ankor_env_example_resolves_to_sqlite_with_the_default_file(tmp_path):
    src = write_source(tmp_path, {".env": fixture_text("02_01_4_ankor.env.example")})
    resolved = config.resolve(str(src))
    assert pair(resolved, ".env", "DB_CONNECTION") == ("sqlite", ".env")
    assert pair(resolved, ".env", "CACHE_PREFIX") == ("ankor_cache_", ".env")
    value, origin = pair(resolved, ".env", "DB_DATABASE")
    assert origin == "default"
    assert _is_default_sqlite_path(value, src), value


def test_ankor_phpunit_xml_resolves_to_sqlite_memory(tmp_path):
    src = write_source(
        tmp_path,
        {
            ".env": fixture_text("02_01_4_ankor.env.example"),
            "phpunit.xml": fixture_text("02_01_4_ankor.phpunit.xml"),
        },
    )
    resolved = config.resolve(str(src))
    assert pair(resolved, "phpunit.xml", "DB_CONNECTION") == ("sqlite", "phpunit.xml")
    assert pair(resolved, "phpunit.xml", "DB_DATABASE") == (":memory:", "phpunit.xml")
    assert pair(resolved, "phpunit.xml", "CACHE_STORE") == ("array", "phpunit.xml")
    assert pair(resolved, "phpunit.xml", "APP_URL") == ("http://localhost", ".env")


@pytest.mark.parametrize("file_name", [".env", ".env.testing"])
def test_resolution_follows_env_syntax(tmp_path, file_name):
    """Values are read as Story 3's parser reads them: quotes and comments removed."""
    files = {".env": ENV} if file_name != ".env" else {}
    files[file_name] = env_text(
        "export DB_CONNECTION=mysql",
        "DB_DATABASE='ankor_quoted' # a comment",
        'APP_NAME="Ankor Two"',
    )
    src = write_source(tmp_path, files)
    resolved = config.resolve(str(src))
    assert pair(resolved, file_name, "DB_CONNECTION") == ("mysql", file_name)
    assert pair(resolved, file_name, "DB_DATABASE") == ("ankor_quoted", file_name)
    assert pair(resolved, file_name, "APP_NAME") == ("Ankor Two", file_name)
