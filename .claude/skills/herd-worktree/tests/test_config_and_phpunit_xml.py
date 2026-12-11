"""Lead-written tests for config and phpunit_xml beyond Story 02-01 S4's independent tests."""

import pytest

import config
import names
import phpunit_xml

COMMENTED = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    "<phpunit>\n"
    "    <php>\n"
    '        <env name="APP_ENV" value="testing"/>\n'
    '        <!-- <env name="DB_CONNECTION" value="sqlite"/> -->\n'
    "        <!--\n"
    '        <env name="DB_DATABASE" value=":memory:"/>\n'
    "        -->\n"
    "    </php>\n"
    "</phpunit>\n"
)


def test_commented_out_tags_set_nothing():
    assert set(phpunit_xml.parse(COMMENTED)) == {"APP_ENV"}


def test_commented_out_tags_are_not_rewritten():
    changes = {"DB_CONNECTION": "mysql", "DB_DATABASE": "x", "APP_ENV": "local"}
    expected = COMMENTED.replace('value="testing"', 'value="local"')
    assert phpunit_xml.rewrite(COMMENTED, changes) == expected


def test_commented_out_tags_do_not_resolve(tmp_path):
    (tmp_path / ".env").write_text("DB_CONNECTION=mysql\nDB_DATABASE=ankor\n")
    (tmp_path / "phpunit.xml").write_text(COMMENTED)
    settings = config.resolve(str(tmp_path)).files["phpunit.xml"]
    assert (settings["DB_CONNECTION"].value, settings["DB_CONNECTION"].origin) == ("mysql", ".env")
    assert (settings["DB_DATABASE"].value, settings["DB_DATABASE"].origin) == ("ankor", ".env")


def test_mysql_database_missing_from_the_derived_names_is_not_skipped(tmp_path):
    src = tmp_path / "ankor"
    src.mkdir()
    (src / ".env").write_text(
        "APP_URL=http://ankor.test\nDB_CONNECTION=mysql\nDB_DATABASE=ankor_other\n"
    )
    source = names.Source(
        path=str(src), app_name="Ankor", app_url="http://ankor.test", databases=["ankor"]
    )
    derived = names.derive("Invoice export", source)
    with pytest.raises(KeyError):
        config.plan_changes(config.resolve(str(src)), derived)


def _source(tmp_path, files):
    src = tmp_path / "ankor"
    src.mkdir()
    for name, text in files.items():
        (src / name).write_text(text)
    return src


def _blocking(src):
    return {(c.key, c.file) for c in config.conflicts(config.resolve(str(src))) if c.blocking}


PHPUNIT_MYSQL_NO_DATABASE = (
    "<phpunit>\n    <php>\n"
    '        <env name="DB_CONNECTION" value="mysql"/>\n'
    "    </php>\n</phpunit>\n"
)


def test_mysql_with_only_the_default_database_blocks(tmp_path):
    src = _source(
        tmp_path,
        {".env": "APP_URL=http://ankor.test\nDB_CONNECTION=mysql\n# DB_DATABASE=laravel\n"},
    )
    resolved = config.resolve(str(src))
    assert ("DB_DATABASE", ".env") in _blocking(src)
    assert resolved.mysql_databases() == []


def test_phpunit_mysql_with_only_the_default_database_blocks(tmp_path):
    src = _source(
        tmp_path,
        {
            ".env": "APP_URL=http://ankor.test\nDB_CONNECTION=sqlite\n",
            ".env.testing": "APP_URL=http://ankor.test\nDB_CONNECTION=sqlite\n",
            "phpunit.xml": PHPUNIT_MYSQL_NO_DATABASE,
        },
    )
    assert _blocking(src) == {("DB_DATABASE", "phpunit.xml")}


def test_mysql_database_named_in_the_file_does_not_block(tmp_path):
    """Control for the two tests above."""
    src = _source(
        tmp_path,
        {".env": "APP_URL=http://ankor.test\nDB_CONNECTION=mysql\nDB_DATABASE=ankor\n"},
    )
    assert _blocking(src) == set()
    assert config.resolve(str(src)).mysql_databases() == ["ankor"]


def test_database_without_a_connection_blocks(tmp_path):
    in_source = str(tmp_path / "ankor" / "database" / "app.sqlite")
    src = _source(tmp_path, {".env": "APP_URL=http://ankor.test\nDB_DATABASE=" + in_source + "\n"})
    assert ("DB_CONNECTION", ".env") in _blocking(src)


@pytest.mark.parametrize("domain", [".ankor.test", "app.ankor.test"])
def test_session_domain_left_unchanged_with_the_host_is_reported(tmp_path, domain):
    src = _source(
        tmp_path, {".env": "APP_URL=http://ankor.test\nSESSION_DOMAIN=" + domain + "\n"}
    )
    found = config.conflicts(config.resolve(str(src)))
    assert [(c.key, c.file, c.blocking) for c in found] == [("SESSION_DOMAIN", ".env", False)]


def test_phpunit_dist_xml_is_resolved_and_rewritten(tmp_path):
    src = _source(
        tmp_path,
        {
            ".env": "APP_URL=http://ankor.test\nDB_CONNECTION=mysql\nDB_DATABASE=ankor\n",
            "phpunit.dist.xml": (
                "<phpunit>\n    <php>\n"
                '        <env name="DB_DATABASE" value="ankor_testing"/>\n'
                "    </php>\n</phpunit>\n"
            ),
        },
    )
    resolved = config.resolve(str(src))
    assert "phpunit.dist.xml" in resolved.files
    assert "ankor_testing" in resolved.mysql_databases()
    source = names.Source(
        path=str(src), app_name="Ankor", app_url="http://ankor.test",
        databases=resolved.mysql_databases(),
    )
    derived = names.derive("Invoice export", source)
    planned = config.plan_changes(resolved, derived)
    assert planned["phpunit.dist.xml"] == {"DB_DATABASE": derived.databases["ankor_testing"]}


@pytest.mark.parametrize(
    "files, file_name",
    [
        ({".env": "APP_URL=http://ankor.test\nDB_CONNECTION=mysql\nDB_DATABASE=\n"}, ".env"),
        (
            {
                ".env": "APP_URL=http://ankor.test\nDB_CONNECTION=mysql\nDB_DATABASE=ankor\n",
                "phpunit.xml": '<phpunit>\n    <php>\n        <env name="DB_DATABASE" value=""/>\n    </php>\n</phpunit>\n',
            },
            "phpunit.xml",
        ),
    ],
    ids=["env", "phpunit"],
)
def test_empty_mysql_database_blocks(tmp_path, files, file_name):
    src = _source(tmp_path, files)
    assert ("DB_DATABASE", file_name) in _blocking(src)


def test_prefix_scan_reads_a_config_file_that_is_not_utf8(tmp_path):
    config_dir = tmp_path / "ankor" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "cache.php").write_bytes(
        b"<?php\n// caf\xe9\nreturn [\n    'prefix' => 'ankor_cache_',\n];\n"
    )
    found = config.hardcoded_prefixes(str(tmp_path / "ankor"))
    assert [(f.file, f.line, f.key) for f in found] == [("config/cache.php", 4, "prefix")]
