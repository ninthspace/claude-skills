"""Story 02-01 S3: envfile.parse.

Criterion:
- `envfile.parse(text)` returns each key's value, quote style, trailing comment
  and line number for unquoted, single-quoted and double-quoted values,
  `export KEY=...` lines, an inline ` # comment` after the value, `#` inside a
  quoted value (part of the value), and `a#b` with no space before `#` (`a`,
  with `#b` as the comment, as phpdotenv reads it), and marks keys defined
  twice or with a multi-line quoted value, in one fixture per case.

Expected values are those the story's probe of phpdotenv v5.7.0 recorded.

Interface these tests fix (the story leaves them open):
- `envfile.parse(text)` takes the file's text (str) and returns a mapping
  (a dict) from each key defined in the file to one entry. A key defined
  twice appears once. Comment lines and blank lines define no key. A key
  after `export ` is the name without `export `.
- Each entry has the attributes:
  - `value`: the parsed value as phpdotenv reads it, quotes removed, a
    multi-line value with its newline;
  - `quote`: "none", "single" or "double";
  - `comment`: the trailing comment from its `#` to the end of the line
    (`"# comment"`, `"#b"`), excluding the whitespace before `#`; None when
    the line has none;
  - `line`: the 1-based line number on which the key's definition starts;
  - `duplicate`: True when the key is defined more than once in the text;
  - `multiline`: True when the key's quoted value spans more than one line.
- The value and line of a duplicate key are left open.
"""

import re
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import envfile  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture_text(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def parsed(name):
    return envfile.parse(fixture_text(name))


def check(entry, value, quote, comment, line):
    assert entry.value == value
    assert entry.quote == quote
    assert entry.comment == comment
    assert entry.line == line
    assert entry.duplicate is False
    assert entry.multiline is False


def test_unquoted_value():
    result = parsed("02_01_3_unquoted.env")
    assert set(result) == {"APP_ENV", "A", "OTHER"}
    check(result["APP_ENV"], "local", "none", None, 2)
    check(result["A"], "plain", "none", None, 4)
    check(result["OTHER"], "keep-me", "none", None, 5)


def test_single_quoted_value_keeps_hash_inside_quotes():
    result = parsed("02_01_3_single_quoted.env")
    assert set(result) == {"APP_ENV", "B", "OTHER"}
    check(result["B"], "single # not comment", "single", None, 2)
    check(result["OTHER"], "keep", "single", None, 3)


def test_double_quoted_value_keeps_hash_inside_quotes():
    result = parsed("02_01_3_double_quoted.env")
    assert set(result) == {"APP_ENV", "C", "F", "OTHER"}
    check(result["C"], "double # x", "double", None, 2)
    check(result["OTHER"], "keep", "double", None, 4)


def test_double_quoted_value_with_trailing_comment():
    result = parsed("02_01_3_double_quoted.env")
    check(result["F"], "two words", "double", "# tail", 3)


def test_export_lines():
    result = parsed("02_01_3_export.env")
    assert set(result) == {"E", "APP_ENV", "OTHER"}
    check(result["E"], "exported", "none", None, 1)
    check(result["APP_ENV"], "local", "none", None, 2)
    check(result["OTHER"], "keep me", "double", None, 3)


def test_inline_comment_after_whitespace():
    result = parsed("02_01_3_inline_comment.env")
    assert set(result) == {"APP_ENV", "A", "OTHER"}
    check(result["A"], "plain", "none", "# comment", 2)
    check(result["OTHER"], "keep", "none", "# me too", 3)


def test_hash_with_no_space_before_it_starts_a_comment():
    result = parsed("02_01_3_hash_no_space.env")
    assert set(result) == {"APP_ENV", "D", "U", "Q"}
    check(result["D"], "a", "none", "#b", 2)
    check(result["U"], "url", "none", "#frag?x", 3)


def test_hash_after_closing_quote_starts_a_comment():
    result = parsed("02_01_3_hash_no_space.env")
    check(result["Q"], "q#", "double", "#c", 4)


def test_key_defined_twice_is_marked():
    result = parsed("02_01_3_duplicate.env")
    assert set(result) == {"APP_ENV", "CACHE_PREFIX", "OTHER"}
    assert result["CACHE_PREFIX"].duplicate is True
    check(result["APP_ENV"], "local", "none", None, 1)
    check(result["OTHER"], "keep", "none", None, 3)


def test_multiline_double_quoted_value_is_marked():
    result = parsed("02_01_3_multiline.env")
    assert set(result) == {"APP_ENV", "CERT", "OTHER"}
    cert = result["CERT"]
    assert cert.value == "line-one-secret\nline-two-secret"
    assert cert.quote == "double"
    assert cert.line == 2
    assert cert.multiline is True
    assert cert.duplicate is False
    check(result["APP_ENV"], "local", "none", None, 1)
    # The line after a two-line value is line 4.
    check(result["OTHER"], "keep", "none", None, 4)


def test_ankor_env_example():
    text = fixture_text("02_01_3_ankor.env.example")
    result = envfile.parse(text)

    # Every `KEY=` line defines its key; commented-out keys define nothing.
    defined = {}
    for number, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"([A-Z0-9_]+)=", line)
        if match:
            defined[match.group(1)] = number
    assert len(defined) > 50
    assert set(result) == set(defined)
    for key, number in defined.items():
        assert result[key].line == number, key
        assert result[key].duplicate is False, key
        assert result[key].multiline is False, key
    for commented in ("DB_HOST", "DB_PORT", "DB_DATABASE", "DB_USERNAME", "DB_PASSWORD",
                      "APP_MAINTENANCE_STORE"):
        assert commented not in result

    check(result["APP_NAME"], "Laravel", "none", None, 1)
    check(result["APP_KEY"], "", "none", None, 3)
    check(result["APP_URL"], "http://localhost", "none", None, 5)
    check(result["CACHE_PREFIX"], "ankor_cache_", "none", None, 41)
    check(result["MAIL_FROM_ADDRESS"], "hello@example.com", "double", None, 56)


@pytest.mark.parametrize("name", [
    "02_01_3_unquoted.env",
    "02_01_3_single_quoted.env",
    "02_01_3_double_quoted.env",
    "02_01_3_export.env",
    "02_01_3_inline_comment.env",
    "02_01_3_hash_no_space.env",
    "02_01_3_multiline.env",
    "02_01_3_ankor.env.example",
])
def test_no_key_is_marked_duplicate_in_a_file_that_defines_each_once(name):
    result = parsed(name)
    assert result
    assert [key for key, entry in result.items() if entry.duplicate] == []
