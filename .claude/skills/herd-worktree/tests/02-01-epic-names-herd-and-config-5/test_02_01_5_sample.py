"""Story 02-01 S5: the ankor config fixture holds what the story's Probed line
records, so the scan tests run against the real layout.

Checks the fixture, not the code: each scanned key occurs once in its file at
the probed line (the keys are the scan's identity: one finding per key), the
horizon and session values span four lines, and database.php holds exactly
five connection `'prefix' => ''` lines at the probed numbers.
"""

import re
import sys
from pathlib import Path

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
)


def _lines(text, pattern):
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if re.search(pattern, line)
    ]


def test_each_scanned_key_occurs_once_at_the_probed_line():
    files = ankor_config()
    for file_name, value, line in (
        ("cache.php", CACHE_PREFIX_ENV, CACHE_PREFIX_LINE),
        ("database.php", REDIS_PREFIX_ENV, REDIS_PREFIX_LINE),
        ("horizon.php", HORIZON_PREFIX_ENV, HORIZON_PREFIX_LINE),
        ("session.php", SESSION_COOKIE_ENV, SESSION_COOKIE_LINE),
    ):
        text = files[file_name]
        assert text.count(value) == 1, file_name
        first = text.splitlines()[line - 1] + "\n"
        assert value.startswith(first), file_name


def test_scanned_keys_are_unique_in_their_files():
    files = ankor_config()
    assert _lines(files["cache.php"], r"'prefix'\s*=>") == [CACHE_PREFIX_LINE]
    assert _lines(files["horizon.php"], r"'prefix'\s*=>") == [HORIZON_PREFIX_LINE]
    assert _lines(files["session.php"], r"'cookie'\s*=>") == [SESSION_COOKIE_LINE]


def test_horizon_and_session_values_span_four_lines():
    assert HORIZON_PREFIX_ENV.count("\n") == 4
    assert SESSION_COOKIE_ENV.count("\n") == 4


def test_database_holds_five_connection_prefixes_and_one_redis_prefix():
    text = ankor_config()["database.php"]
    assert _lines(text, r"'prefix'\s*=>\s*'',") == list(CONNECTION_PREFIX_LINES)
    assert _lines(text, r"'prefix'\s*=>") == list(CONNECTION_PREFIX_LINES) + [
        REDIS_PREFIX_LINE
    ]
