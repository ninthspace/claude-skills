"""Story 02-01 S3: envfile.rewrite.

Criteria:
- `envfile.rewrite(text, changes)` changes only the lines of the keys in
  `changes`, keeping each one's quote style and trailing comment and
  double-quoting a new value that contains a space; every other byte of the
  file is identical, checked on every syntax fixture and on a copy of ankor's
  `.env.example`.
- `envfile.rewrite` refuses a key in `changes` that is defined twice, has a
  multi-line value, or holds `${`, naming the key and never printing its
  value, with control: the same key defined once with a plain value is
  rewritten.
- a key not in `changes` whose value contains the source host is left
  unchanged, with control: a rewriter that substitutes the host wherever it
  occurs fails the byte-identity check.

Interface these tests fix (the story leaves them open):
- `envfile.rewrite(text, changes)` takes the file's text (str) and a dict
  from key to new value (str), and returns the new text (str).
- A rewritten line keeps its `export ` prefix, its quote style, and the bytes
  from the end of the value to the end of the line (the whitespace before a
  trailing comment, the comment, the line ending).
- A refusal raises `envfile.RewriteRefused` (an Exception subclass) whose
  `key` attribute is the refused key; its message names the key and contains
  none of the key's value, and nothing is printed.
"""

import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import envfile  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"

SYNTAX_FIXTURES = [
    "02_01_3_unquoted.env",
    "02_01_3_single_quoted.env",
    "02_01_3_double_quoted.env",
    "02_01_3_export.env",
    "02_01_3_inline_comment.env",
    "02_01_3_hash_no_space.env",
    "02_01_3_duplicate.env",
    "02_01_3_multiline.env",
    "02_01_3_interpolation.env",
    "02_01_3_source_host.env",
    "02_01_3_ankor.env.example",
]


def fixture_text(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def with_lines(text, replacements):
    """`text` with each 1-based line number in `replacements` replaced by the
    given line (which carries its own line ending); every other byte kept."""
    lines = text.splitlines(keepends=True)
    for number, line in replacements.items():
        lines[number - 1] = line
    return "".join(lines)


def identical_except(original, result, replacements):
    """The byte-identity check: True when `result` is `original` with only the
    given lines replaced."""
    return result.encode("utf-8") == with_lines(original, replacements).encode("utf-8")


# --- rewriting keeps the rest of the file byte-identical -------------------

# (fixture, changes, {line number: expected line})
REWRITE_ROWS = [
    ("unquoted-plain", "02_01_3_unquoted.env", {"A": "new"}, {4: "A=new\n"}),
    ("unquoted-space-gets-double-quotes", "02_01_3_unquoted.env",
     {"A": "new value"}, {4: 'A="new value"\n'}),
    ("single-quoted-kept", "02_01_3_single_quoted.env",
     {"B": "new value"}, {2: "B='new value'\n"}),
    ("double-quoted-kept", "02_01_3_double_quoted.env", {"C": "new"}, {2: 'C="new"\n'}),
    ("double-quoted-with-comment", "02_01_3_double_quoted.env",
     {"F": "three more words"}, {3: 'F="three more words" # tail\n'}),
    ("export-unquoted", "02_01_3_export.env",
     {"E": "new"}, {1: "export E=new\n"}),
    ("export-unquoted-space", "02_01_3_export.env",
     {"E": "new value"}, {1: 'export E="new value"\n'}),
    ("export-double-quoted", "02_01_3_export.env",
     {"OTHER": "x"}, {3: 'export OTHER="x"\n'}),
    ("inline-comment-kept", "02_01_3_inline_comment.env",
     {"A": "new"}, {2: "A=new # comment\n"}),
    ("inline-comment-kept-space", "02_01_3_inline_comment.env",
     {"A": "two words"}, {2: 'A="two words" # comment\n'}),
    ("hash-no-space-comment-kept", "02_01_3_hash_no_space.env",
     {"D": "new"}, {2: "D=new#b\n"}),
    ("hash-no-space-url-comment-kept", "02_01_3_hash_no_space.env",
     {"U": "https://x.test"}, {3: "U=https://x.test#frag?x\n"}),
    ("hash-after-quote-comment-kept", "02_01_3_hash_no_space.env",
     {"Q": "new"}, {4: 'Q="new"#c\n'}),
    ("two-keys-at-once", "02_01_3_double_quoted.env",
     {"C": "c2", "OTHER": "o2"}, {2: 'C="c2"\n', 4: 'OTHER="o2"\n'}),
    ("other-key-beside-a-duplicate", "02_01_3_duplicate.env",
     {"OTHER": "changed"}, {3: "OTHER=changed\n"}),
    ("other-key-after-a-multiline-value", "02_01_3_multiline.env",
     {"OTHER": "changed"}, {4: "OTHER=changed\n"}),
    ("other-key-beside-interpolation", "02_01_3_interpolation.env",
     {"OTHER": "changed"}, {3: "OTHER=changed\n"}),
    ("last-line-without-final-newline", "02_01_3_source_host.env",
     {"OTHER": "changed"}, {7: "OTHER=changed"}),
]


@pytest.mark.parametrize("fixture,changes,expected", [r[1:] for r in REWRITE_ROWS],
                         ids=[r[0] for r in REWRITE_ROWS])
def test_rewrite_changes_only_the_named_keys(fixture, changes, expected):
    original = fixture_text(fixture)
    result = envfile.rewrite(original, changes)
    assert result == with_lines(original, expected)
    assert identical_except(original, result, expected)


@pytest.mark.parametrize("fixture", SYNTAX_FIXTURES)
def test_rewrite_with_no_changes_is_byte_identical(fixture):
    original = fixture_text(fixture)
    assert envfile.rewrite(original, {}).encode("utf-8") == original.encode("utf-8")


def test_rewrite_ankor_env_example():
    original = fixture_text("02_01_3_ankor.env.example")
    changes = {
        "APP_NAME": "Laravel invoice-export",
        "APP_URL": "http://ankor-invoice-export.test",
        "CACHE_PREFIX": "ankor_cache_invoice_export_",
    }
    expected = {
        1: 'APP_NAME="Laravel invoice-export"\n',
        5: "APP_URL=http://ankor-invoice-export.test\n",
        41: "CACHE_PREFIX=ankor_cache_invoice_export_\n",
    }
    result = envfile.rewrite(original, changes)
    assert result == with_lines(original, expected)
    assert identical_except(original, result, expected)


def test_rewritten_values_read_back_through_parse():
    original = fixture_text("02_01_3_inline_comment.env")
    result = envfile.parse(envfile.rewrite(original, {"A": "two words"}))
    assert result["A"].value == "two words"
    assert result["A"].quote == "double"
    assert result["A"].comment == "# comment"


# --- refusals ---------------------------------------------------------------

DUPLICATE_VALUES = ("first-dup-value", "second-dup-value")
MULTILINE_VALUES = ("line-one-secret", "line-two-secret")
INTERPOLATED_VALUES = ("${APP_SLUG}_cache_", "APP_SLUG")

# (id, fixture, key, strings of the value that must not be shown)
REFUSAL_ROWS = [
    ("defined-twice", "02_01_3_duplicate.env", "CACHE_PREFIX", DUPLICATE_VALUES),
    ("multi-line", "02_01_3_multiline.env", "CERT", MULTILINE_VALUES),
    ("holds-interpolation", "02_01_3_interpolation.env", "CACHE_PREFIX", INTERPOLATED_VALUES),
]


@pytest.mark.parametrize("fixture,key,secrets", [r[1:] for r in REFUSAL_ROWS],
                         ids=[r[0] for r in REFUSAL_ROWS])
def test_rewrite_refuses_naming_the_key_without_its_value(fixture, key, secrets, capsys):
    original = fixture_text(fixture)
    with pytest.raises(envfile.RewriteRefused) as caught:
        envfile.rewrite(original, {key: "new-value"})
    refusal = caught.value
    assert isinstance(refusal, Exception)
    assert refusal.key == key
    shown = [str(refusal), repr(refusal)] + [str(arg) for arg in refusal.args]
    assert key in str(refusal)
    printed = capsys.readouterr()
    for secret in secrets:
        for text in shown:
            assert secret not in text
        assert secret not in printed.out
        assert secret not in printed.err


def test_rewrite_refuses_when_one_of_several_keys_is_refused():
    original = fixture_text("02_01_3_duplicate.env")
    with pytest.raises(envfile.RewriteRefused) as caught:
        envfile.rewrite(original, {"OTHER": "changed", "CACHE_PREFIX": "new-value"})
    assert caught.value.key == "CACHE_PREFIX"


# Controls: the same fixture, with the refused key defined once with a plain
# value, is rewritten.
CONTROL_ROWS = [
    ("defined-once", "02_01_3_duplicate.env",
     "CACHE_PREFIX=second-dup-value\n", "",
     "CACHE_PREFIX", {2: "CACHE_PREFIX=new-value\n"}),
    ("single-line", "02_01_3_multiline.env",
     'CERT="line-one-secret\nline-two-secret"\n', 'CERT="line-one-secret"\n',
     "CERT", {2: 'CERT="new-value"\n'}),
    ("no-interpolation", "02_01_3_interpolation.env",
     'CACHE_PREFIX="${APP_SLUG}_cache_"\n', 'CACHE_PREFIX="ankor_cache_"\n',
     "CACHE_PREFIX", {2: 'CACHE_PREFIX="new-value"\n'}),
]


@pytest.mark.parametrize("fixture,remove,insert,key,expected",
                         [r[1:] for r in CONTROL_ROWS], ids=[r[0] for r in CONTROL_ROWS])
def test_control_same_key_defined_once_with_plain_value_is_rewritten(
        fixture, remove, insert, key, expected):
    original = fixture_text(fixture)
    assert remove in original
    plain = original.replace(remove, insert)
    result = envfile.rewrite(plain, {key: "new-value"})
    assert result == with_lines(plain, expected)


# --- the source host elsewhere is left alone --------------------------------

SOURCE_HOST = "ankor.test"
COPY_HOST = "ankor-invoice-export.test"
HOST_CHANGES = {"APP_URL": f"https://{COPY_HOST}"}
HOST_EXPECTED = {2: f"APP_URL=https://{COPY_HOST}\n"}


def test_key_not_in_changes_holding_the_source_host_is_unchanged():
    original = fixture_text("02_01_3_source_host.env")
    # Floor: the fixture holds the host in keys not in `changes`.
    for line in ("SANCTUM_STATEFUL_DOMAINS=ankor.test,localhost:3000\n",
                 'ASSET_URL="https://ankor.test/assets" # served by herd\n'):
        assert line in original
    result = envfile.rewrite(original, HOST_CHANGES)
    assert identical_except(original, result, HOST_EXPECTED)
    parsed = envfile.parse(result)
    assert parsed["SANCTUM_STATEFUL_DOMAINS"].value == "ankor.test,localhost:3000"
    assert parsed["ASSET_URL"].value == "https://ankor.test/assets"


def test_control_rewriter_substituting_the_host_everywhere_fails_the_check():
    original = fixture_text("02_01_3_source_host.env")

    def substitute_everywhere(text, changes):
        return text.replace(SOURCE_HOST, COPY_HOST)

    result = substitute_everywhere(original, HOST_CHANGES)
    # It does make the wanted change, and the check still fails it.
    assert result.splitlines(keepends=True)[1] == HOST_EXPECTED[2]
    assert not identical_except(original, result, HOST_EXPECTED)
