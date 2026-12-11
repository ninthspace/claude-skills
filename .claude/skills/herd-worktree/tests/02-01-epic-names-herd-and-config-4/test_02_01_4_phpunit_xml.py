"""Story 02-01 S4: phpunit_xml.rewrite (FR5).

Criterion:
- `phpunit_xml.rewrite(text, changes)` changes only the `value` attribute of
  matching `<env>` and `<server>` tags, with attributes in either order and
  either quote style, and keeps every other byte identical, on a fixture with
  a MySQL `DB_DATABASE` and `value` before `name`; ankor's real `phpunit.xml`
  with the changes `plan_changes` returns for it is byte-identical (zero
  changes).

Interface these tests fix (the story leaves them open):
- `phpunit_xml.rewrite(text, changes)` takes the file's text (str) and a dict
  from the `name` attribute's value to the new `value` (str), and returns the
  new text (str). The new values here hold no character XML would escape.
- A changed value keeps the quote character its attribute had.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from source_fixture_02_01_4 import (  # noqa: E402
    derived_for,
    fixture_text,
    write_source,
)

import config  # noqa: E402
import phpunit_xml  # noqa: E402

MYSQL_FIXTURE = "02_01_4_phpunit_mysql.xml"


def replace_line(text, old_line, new_line):
    """`text` with the one line equal to `old_line` (no line ending) replaced."""
    lines = text.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == old_line]
    assert len(matches) == 1, "fixture line not found once: " + old_line
    i = matches[0]
    ending = lines[i][len(old_line):]
    lines[i] = new_line + ending
    return "".join(lines)


def same_bytes(a, b):
    return a.encode("utf-8") == b.encode("utf-8")


@pytest.fixture
def mysql_xml():
    return fixture_text(MYSQL_FIXTURE)


def test_no_changes_is_byte_identical(mysql_xml):
    assert same_bytes(phpunit_xml.rewrite(mysql_xml, {}), mysql_xml)


def test_value_before_name_mysql_db_database(mysql_xml):
    result = phpunit_xml.rewrite(mysql_xml, {"DB_DATABASE": "ankor_testing_invoice_export"})
    expected = replace_line(
        mysql_xml,
        '        <env value="ankor_testing" name="DB_DATABASE"/>',
        '        <env value="ankor_testing_invoice_export" name="DB_DATABASE"/>',
    )
    assert same_bytes(result, expected)


def test_ini_tag_with_the_same_name_is_not_changed(mysql_xml):
    """Control: the fixture has `<ini name="DB_DATABASE" value="ankor_testing"/>`;
    a rewriter matching any tag with that name changes it and fails."""
    result = phpunit_xml.rewrite(mysql_xml, {"DB_DATABASE": "ankor_testing_invoice_export"})
    assert '        <ini name="DB_DATABASE" value="ankor_testing"/>\n' in result
    assert '<env value="ankor_testing_invoice_export" name="DB_DATABASE"/>' in result


def test_single_quotes_and_extra_attributes_are_kept(mysql_xml):
    result = phpunit_xml.rewrite(
        mysql_xml, {"APP_URL": "http://ankor-invoice-export.test", "DB_CONNECTION": "mysql"}
    )
    expected = replace_line(
        mysql_xml,
        "        <env name=\"APP_URL\" value='http://ankor.test' force=\"true\"/>",
        "        <env name=\"APP_URL\" value='http://ankor-invoice-export.test' force=\"true\"/>",
    )
    assert same_bytes(result, expected)


def test_single_quoted_name_and_value(mysql_xml):
    result = phpunit_xml.rewrite(mysql_xml, {"DB_CONNECTION": "sqlite"})
    expected = replace_line(
        mysql_xml,
        "        <env name='DB_CONNECTION' value='mysql'/>",
        "        <env name='DB_CONNECTION' value='sqlite'/>",
    )
    assert same_bytes(result, expected)


def test_server_tag_value_before_name(mysql_xml):
    result = phpunit_xml.rewrite(mysql_xml, {"APP_NAME": "Ankor invoice-export"})
    expected = replace_line(
        mysql_xml,
        '        <server value="Ankor" name="APP_NAME" />',
        '        <server value="Ankor invoice-export" name="APP_NAME" />',
    )
    assert same_bytes(result, expected)


def test_several_changes_at_once_keep_every_other_byte(mysql_xml):
    result = phpunit_xml.rewrite(
        mysql_xml,
        {
            "DB_DATABASE": "ankor_testing_invoice_export",
            "APP_URL": "http://ankor-invoice-export.test",
            "APP_NAME": "Ankor invoice-export",
            "CACHE_PREFIX": "ankor_cache_invoice_export_",
        },
    )
    expected = mysql_xml
    for old, new in [
        (
            '        <env value="ankor_testing" name="DB_DATABASE"/>',
            '        <env value="ankor_testing_invoice_export" name="DB_DATABASE"/>',
        ),
        (
            "        <env name=\"APP_URL\" value='http://ankor.test' force=\"true\"/>",
            "        <env name=\"APP_URL\" value='http://ankor-invoice-export.test' force=\"true\"/>",
        ),
        (
            '        <server value="Ankor" name="APP_NAME" />',
            '        <server value="Ankor invoice-export" name="APP_NAME" />',
        ),
        (
            '        <env name="CACHE_PREFIX"    value="ankor_cache_"/>',
            '        <env name="CACHE_PREFIX"    value="ankor_cache_invoice_export_"/>',
        ),
    ]:
        expected = replace_line(expected, old, new)
    assert same_bytes(result, expected)


def test_plan_changes_applied_to_the_mysql_fixture(tmp_path, mysql_xml):
    """The changes `plan_changes` returns for the fixture, applied by the
    rewriter, change only those values; DB_PREFIX and the route prefix stay."""
    src = write_source(
        tmp_path,
        {
            ".env": "APP_NAME=Ankor\nAPP_URL=http://ankor.test\nDB_CONNECTION=mysql\nDB_DATABASE=ankor\n",
            "phpunit.xml": mysql_xml,
        },
    )
    derived = derived_for(src, databases=("ankor", "ankor_testing"))
    changes = config.plan_changes(config.resolve(str(src)), derived).get("phpunit.xml") or {}
    result = phpunit_xml.rewrite(mysql_xml, dict(changes))
    expected = mysql_xml
    for old, new in [
        (
            '        <env value="ankor_testing" name="DB_DATABASE"/>',
            '        <env value="{}" name="DB_DATABASE"/>'.format(derived.databases["ankor_testing"]),
        ),
        (
            "        <env name=\"APP_URL\" value='http://ankor.test' force=\"true\"/>",
            "        <env name=\"APP_URL\" value='{}' force=\"true\"/>".format(derived.url),
        ),
        (
            '        <server value="Ankor" name="APP_NAME" />',
            '        <server value="{}" name="APP_NAME" />'.format(derived.app_name),
        ),
        (
            '        <env name="CACHE_PREFIX"    value="ankor_cache_"/>',
            '        <env name="CACHE_PREFIX"    value="ankor_cache_invoice_export_"/>',
        ),
    ]:
        expected = replace_line(expected, old, new)
    assert same_bytes(result, expected)


def test_ankor_phpunit_xml_with_its_planned_changes_is_byte_identical(tmp_path):
    ankor_xml = fixture_text("02_01_4_ankor.phpunit.xml")
    src = write_source(
        tmp_path,
        {".env": fixture_text("02_01_4_ankor.env.example"), "phpunit.xml": ankor_xml},
    )
    derived = derived_for(src, databases=(), app_name="Laravel", app_url="http://localhost")
    changes = config.plan_changes(config.resolve(str(src)), derived).get("phpunit.xml") or {}
    assert dict(changes) == {}
    assert same_bytes(phpunit_xml.rewrite(ankor_xml, dict(changes)), ankor_xml)


def test_ankor_phpunit_xml_rewrites_only_the_named_value():
    """Control for the zero-change check: a real change to ankor's file does
    show, on exactly its own line."""
    ankor_xml = fixture_text("02_01_4_ankor.phpunit.xml")
    result = phpunit_xml.rewrite(ankor_xml, {"DB_DATABASE": "ankor_other"})
    expected = replace_line(
        ankor_xml,
        '        <env name="DB_DATABASE" value=":memory:"/>',
        '        <env name="DB_DATABASE" value="ankor_other"/>',
    )
    assert same_bytes(result, expected)
