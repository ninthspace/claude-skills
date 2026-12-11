"""Story 02-01 S5: config.hardcoded_prefixes (FR17).

Criteria:
- `config.hardcoded_prefixes(source_dir)` reports `config/cache.php`
  `prefix`, `config/database.php` `redis.options.prefix`,
  `config/horizon.php` `prefix` and `config/session.php` `cookie` when the
  value is a literal string with no `env(` or `APP_NAME`, with file and line;
  a fixture copy of ankor's four config files (whose `horizon.php` and
  `session.php` values span several lines) reports nothing, and the same
  fixture with `config/cache.php` `prefix` changed to `'ankor_cache_'`
  reports exactly that line; a missing `config/horizon.php` reports nothing
  and raises no error.
- connection table prefixes (`'prefix' => ''` under `connections`) are never
  reported, with control: a scanner matching every `'prefix' =>` line reports
  ankor's five connection lines and fails the check.

Interface these tests fix (the story leaves it open):
- `config.hardcoded_prefixes(source_dir)` takes the source directory as a
  `str` and returns an iterable of findings, one per hardcoded value, each
  with `file` (the path relative to the source, `"config/cache.php"`; a `str`
  or a `Path`), `line` (the 1-based number of the line holding the key) and
  `key` (`"prefix"` for cache.php and horizon.php, `"redis.options.prefix"`
  for database.php, `"cookie"` for session.php).
"""

import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from source_fixture_02_01_5 import (  # noqa: E402
    CACHE_PREFIX_ENV,
    CACHE_PREFIX_LINE,
    CONNECTION_PREFIX_LINES,
    HORIZON_PREFIX_ENV,
    HORIZON_PREFIX_LINE,
    REDIS_PREFIX_ENV,
    REDIS_PREFIX_LINE,
    SESSION_COOKIE_ENV,
    SESSION_COOKIE_LINE,
    ankor_config,
    as_tuples,
    replaced,
    write_source,
)

import config  # noqa: E402

CACHE = "config/cache.php"
DATABASE = "config/database.php"
HORIZON = "config/horizon.php"
SESSION = "config/session.php"

CACHE_LITERAL = "    'prefix' => 'ankor_cache_',\n"
REDIS_LITERAL = "            'prefix' => 'ankor_database_',\n"
HORIZON_LITERAL = "    'prefix' => 'ankor_horizon:',\n"
SESSION_LITERAL = "    'cookie' => 'ankor_session',\n"


def scan(src):
    return list(config.hardcoded_prefixes(str(src)))


def connection_lines_reported(tuples):
    """The check the second criterion sets: connection prefix lines reported."""
    return {
        line
        for file, line, _key in tuples
        if file == DATABASE and line in CONNECTION_PREFIX_LINES
    }


def every_prefix_line(src):
    """The control scanner: every `'prefix' =>` line in config/, as findings."""
    found = set()
    for path in sorted((Path(src) / "config").glob("*.php")):
        text = path.read_bytes().decode("utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if re.search(r"'prefix'\s*=>", line):
                found.add(("config/" + path.name, number, "prefix"))
    return found


# --- criterion 1: the ankor copy and its single-literal variant -------------


def test_ankor_config_reports_nothing(tmp_path):
    src = write_source(tmp_path, ankor_config())
    assert scan(src) == []


def test_ankor_config_with_literal_cache_prefix_reports_exactly_that_line(tmp_path):
    files = ankor_config()
    files["cache.php"] = replaced(files["cache.php"], CACHE_PREFIX_ENV, CACHE_LITERAL)
    src = write_source(tmp_path, files)

    findings = scan(src)

    assert len(findings) == 1
    assert as_tuples(findings) == {(CACHE, CACHE_PREFIX_LINE, "prefix")}


# --- criterion 1: each of the four keys, with file and line -----------------


@pytest.mark.parametrize(
    "file_name, old, new, expected",
    [
        ("cache.php", CACHE_PREFIX_ENV, CACHE_LITERAL, (CACHE, CACHE_PREFIX_LINE, "prefix")),
        (
            "database.php",
            REDIS_PREFIX_ENV,
            REDIS_LITERAL,
            (DATABASE, REDIS_PREFIX_LINE, "redis.options.prefix"),
        ),
        (
            "horizon.php",
            HORIZON_PREFIX_ENV,
            HORIZON_LITERAL,
            (HORIZON, HORIZON_PREFIX_LINE, "prefix"),
        ),
        (
            "session.php",
            SESSION_COOKIE_ENV,
            SESSION_LITERAL,
            (SESSION, SESSION_COOKIE_LINE, "cookie"),
        ),
    ],
    ids=["cache.prefix", "redis.options.prefix", "horizon.prefix", "session.cookie"],
)
def test_each_literal_key_is_reported_with_file_and_line(tmp_path, file_name, old, new, expected):
    files = ankor_config()
    files[file_name] = replaced(files[file_name], old, new)
    src = write_source(tmp_path, files)

    findings = scan(src)

    assert len(findings) == 1
    assert as_tuples(findings) == {expected}


def test_all_four_literal_keys_are_reported_and_nothing_else(tmp_path):
    files = ankor_config()
    files["cache.php"] = replaced(files["cache.php"], CACHE_PREFIX_ENV, CACHE_LITERAL)
    files["database.php"] = replaced(files["database.php"], REDIS_PREFIX_ENV, REDIS_LITERAL)
    files["horizon.php"] = replaced(files["horizon.php"], HORIZON_PREFIX_ENV, HORIZON_LITERAL)
    files["session.php"] = replaced(files["session.php"], SESSION_COOKIE_ENV, SESSION_LITERAL)
    src = write_source(tmp_path, files)

    findings = scan(src)

    assert len(findings) == 4
    assert as_tuples(findings) == {
        (CACHE, CACHE_PREFIX_LINE, "prefix"),
        (DATABASE, REDIS_PREFIX_LINE, "redis.options.prefix"),
        (HORIZON, HORIZON_PREFIX_LINE, "prefix"),
        (SESSION, SESSION_COOKIE_LINE, "cookie"),
    }


def test_double_quoted_literal_is_reported(tmp_path):
    files = ankor_config()
    files["cache.php"] = replaced(
        files["cache.php"], CACHE_PREFIX_ENV, '    \'prefix\' => "ankor_cache_",\n'
    )
    src = write_source(tmp_path, files)

    assert as_tuples(scan(src)) == {(CACHE, CACHE_PREFIX_LINE, "prefix")}


def test_literal_on_the_line_after_the_key_is_reported_at_the_key_line(tmp_path):
    files = ankor_config()
    files["session.php"] = replaced(
        files["session.php"], SESSION_COOKIE_ENV, "    'cookie' =>\n        'ankor_session',\n"
    )
    src = write_source(tmp_path, files)

    assert as_tuples(scan(src)) == {(SESSION, SESSION_COOKIE_LINE, "cookie")}


def test_env_call_with_a_literal_default_is_not_reported(tmp_path):
    files = ankor_config()
    files["cache.php"] = replaced(
        files["cache.php"],
        CACHE_PREFIX_ENV,
        "    'prefix' => env('CACHE_PREFIX', 'ankor_cache_'),\n",
    )
    src = write_source(tmp_path, files)

    assert scan(src) == []


# --- criterion 1: a missing config/horizon.php ------------------------------


def test_missing_horizon_reports_nothing_and_raises_no_error(tmp_path):
    files = ankor_config()
    del files["horizon.php"]
    src = write_source(tmp_path, files)

    assert scan(src) == []


def test_missing_horizon_still_reports_a_literal_elsewhere(tmp_path):
    files = ankor_config()
    del files["horizon.php"]
    files["cache.php"] = replaced(files["cache.php"], CACHE_PREFIX_ENV, CACHE_LITERAL)
    src = write_source(tmp_path, files)

    assert as_tuples(scan(src)) == {(CACHE, CACHE_PREFIX_LINE, "prefix")}


# --- criterion 2: connection table prefixes ---------------------------------


def test_connection_table_prefixes_are_never_reported(tmp_path):
    """With every scanned key literal, so the scan is reporting, none of
    ankor's five connection lines is among the findings."""
    files = ankor_config()
    files["cache.php"] = replaced(files["cache.php"], CACHE_PREFIX_ENV, CACHE_LITERAL)
    files["database.php"] = replaced(files["database.php"], REDIS_PREFIX_ENV, REDIS_LITERAL)
    files["horizon.php"] = replaced(files["horizon.php"], HORIZON_PREFIX_ENV, HORIZON_LITERAL)
    files["session.php"] = replaced(files["session.php"], SESSION_COOKIE_ENV, SESSION_LITERAL)
    src = write_source(tmp_path, files)

    findings = as_tuples(scan(src))

    # floor: the scan is reporting the redis prefix in the same file
    assert (DATABASE, REDIS_PREFIX_LINE, "redis.options.prefix") in findings
    assert connection_lines_reported(findings) == set()


def test_non_empty_connection_table_prefix_is_not_reported(tmp_path):
    files = ankor_config()
    lines = files["database.php"].splitlines(keepends=True)
    mysql_prefix = CONNECTION_PREFIX_LINES[1] - 1
    assert lines[mysql_prefix] == "            'prefix' => '',\n"
    lines[mysql_prefix] = "            'prefix' => 'ank_',\n"
    files["database.php"] = "".join(lines)
    src = write_source(tmp_path, files)

    assert scan(src) == []


def test_control_a_scanner_matching_every_prefix_line_fails_the_check(tmp_path):
    """Control: on the same ankor fixture, a scanner that matches every
    `'prefix' =>` line reports the five connection lines, so the check above
    fails for it."""
    src = write_source(tmp_path, ankor_config())

    naive = every_prefix_line(src)
    assert connection_lines_reported(naive) == set(CONNECTION_PREFIX_LINES)

    assert connection_lines_reported(as_tuples(scan(src))) == set()
