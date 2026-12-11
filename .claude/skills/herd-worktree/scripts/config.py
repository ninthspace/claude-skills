"""A Laravel source's settings as each config file sees them, and what a copy changes (FR5).

`resolve` reads `.env`, `.env.testing`, `phpunit.xml` and `phpunit.xml.dist`
the way Laravel loads them; `plan_changes` gives the rewrites per file;
`conflicts` gives what blocks a copy and what is only reported. No conflict's
text holds a setting's value, so passwords and DB_URL never reach the output.
"""

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import urlsplit

import envfile
import phpunit_xml

ENV_FILES = (".env", ".env.testing")
# PHPUnit reads the first of these that exists; each one present is rewritten.
PHPUNIT_FILES = ("phpunit.xml", "phpunit.dist.xml", "phpunit.xml.dist")
FILES = ENV_FILES + PHPUNIT_FILES

PREFIX_KEYS = ("CACHE_PREFIX", "REDIS_PREFIX", "HORIZON_PREFIX", "SESSION_COOKIE")
REWRITE_KEYS = ("APP_NAME", "APP_URL", "DB_DATABASE", "SESSION_DOMAIN") + PREFIX_KEYS

DEFAULT = "default"
# Laravel's config/database.php defaults for the keys a copy reads.
MYSQL_DEFAULTS = {
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3306",
    "DB_USERNAME": "root",
    "DB_PASSWORD": "",
}
SQLITE_DEFAULT = os.path.join("database", "database.sqlite")
SUPPORTED_CONNECTIONS = ("mysql", "sqlite", "")


@dataclass
class Setting:
    value: str
    origin: str  # the file the value came from, or "default"


@dataclass
class Resolved:
    source_dir: str
    files: Dict[str, Dict[str, Setting]] = field(default_factory=dict)
    # What each file itself defines, with its parse marks (duplicate, multi-line, raw text).
    defined: Dict[str, Dict[str, object]] = field(default_factory=dict)

    def defines(self, file_name: str, key: str) -> bool:
        return key in self.defined.get(file_name, {})

    def source_host(self) -> Optional[str]:
        for file_name in FILES:
            setting = self.files.get(file_name, {}).get("APP_URL")
            if setting is not None and setting.origin != DEFAULT:
                return urlsplit(setting.value).hostname
        return None

    def mysql_databases(self) -> List[str]:
        """Each distinct database a file's effective MySQL settings name.

        A database only Laravel's default names is left out: no file line
        exists to point the copy elsewhere, and `conflicts` blocks it.
        """
        found: List[str] = []
        for settings in self.files.values():
            database = settings.get("DB_DATABASE")
            if _value(settings, "DB_CONNECTION") == "mysql" and database is not None:
                db = database.value
                if db and database.origin != DEFAULT and db not in found:
                    found.append(db)
        return found


@dataclass
class Conflict:
    key: str
    file: str
    blocking: bool
    message: str


def _value(settings: Dict[str, Setting], key: str) -> str:
    setting = settings.get(key)
    return setting.value if setting is not None else ""


def _read(path: str, errors: str = "strict") -> Optional[str]:
    try:
        with open(path, encoding="utf-8", errors=errors, newline="") as fh:
            return fh.read()
    except OSError:
        return None


def _with_defaults(settings: Dict[str, Setting], source_dir: str) -> Dict[str, Setting]:
    for key, value in MYSQL_DEFAULTS.items():
        settings.setdefault(key, Setting(value, DEFAULT))
    connection = _value(settings, "DB_CONNECTION")
    if connection == "mysql":
        settings.setdefault("DB_DATABASE", Setting("laravel", DEFAULT))
    elif connection == "sqlite":
        settings.setdefault(
            "DB_DATABASE", Setting(os.path.join(source_dir, SQLITE_DEFAULT), DEFAULT)
        )
    return settings


def resolve(source_dir: str) -> Resolved:
    """The effective settings of each config file the source has.

    `.env` and `.env.testing` each stand alone (Laravel loads `.env.testing`
    instead of `.env`, not on top of it). A phpunit file's own `<env>` and
    `<server>` values come first, then `.env.testing` if it exists, else
    `.env`, key by key. Missing database keys take Laravel's defaults.
    """
    resolved = Resolved(source_dir=source_dir)
    own: Dict[str, Dict[str, Setting]] = {}
    for file_name in FILES:
        text = _read(os.path.join(source_dir, file_name))
        if text is None:
            continue
        parsed = envfile.parse(text) if file_name in ENV_FILES else phpunit_xml.parse(text)
        resolved.defined[file_name] = parsed
        own[file_name] = {key: Setting(entry.value, file_name) for key, entry in parsed.items()}

    fallback = own.get(".env.testing", own.get(".env", {}))
    for file_name, settings in own.items():
        merged = dict(settings)
        if file_name in PHPUNIT_FILES:
            for key, setting in fallback.items():
                merged.setdefault(key, setting)
        resolved.files[file_name] = _with_defaults(merged, source_dir)
    return resolved


def _inside(path: str, directory: str) -> bool:
    real_dir = os.path.realpath(directory)
    return os.path.realpath(path).startswith(real_dir + os.sep)


def _sqlite_in_source(value: str, source_dir: str) -> bool:
    return os.path.isabs(value) and _inside(value, source_dir)


def suffixed(value: str, slug_underscored: str) -> str:
    """`ankor_cache_` → `ankor_cache_{slug}_`; `ankor` → `ankor_{slug}`."""
    if value.endswith("_"):
        return f"{value[:-1]}_{slug_underscored}_"
    return f"{value}_{slug_underscored}"


def rewritten_keys(resolved: Resolved, file_name: str) -> List[str]:
    """The keys `file_name` defines that a copy rewrites (FR5), in REWRITE_KEYS order."""
    settings = resolved.files[file_name]
    source_host = resolved.source_host()
    keys = []
    for key in REWRITE_KEYS:
        if not resolved.defines(file_name, key):
            continue
        value = settings[key].value
        if key in ("APP_NAME", "APP_URL"):
            keys.append(key)
        elif key == "DB_DATABASE":
            connection = _value(settings, "DB_CONNECTION")
            if connection == "mysql" or (
                connection == "sqlite" and _sqlite_in_source(value, resolved.source_dir)
            ):
                keys.append(key)
        elif key == "SESSION_DOMAIN":
            if source_host and value == source_host:
                keys.append(key)
        elif value:
            keys.append(key)
    return keys


def plan_changes(resolved: Resolved, names) -> Dict[str, Dict[str, str]]:
    """Per file, each key it defines that the copy rewrites, with the new value.

    `names` is the `names.Derived` for the copy.
    """
    copy_host = urlsplit(names.url).hostname
    planned: Dict[str, Dict[str, str]] = {}
    for file_name, settings in resolved.files.items():
        changes: Dict[str, str] = {}
        for key in rewritten_keys(resolved, file_name):
            value = settings[key].value
            if key == "APP_NAME":
                changes[key] = names.app_name
            elif key == "APP_URL":
                changes[key] = names.url
            elif key == "SESSION_DOMAIN":
                changes[key] = copy_host
            elif key == "DB_DATABASE" and _value(settings, "DB_CONNECTION") == "mysql":
                # A KeyError here means the caller derived names from other databases;
                # skipping the key would leave the copy on the source's database.
                changes[key] = names.databases[value]
            elif key == "DB_DATABASE":
                relative = os.path.relpath(
                    os.path.realpath(value), os.path.realpath(resolved.source_dir)
                )
                changes[key] = os.path.join(names.copy_dir, relative)
            else:
                changes[key] = suffixed(value, names.slug_underscored)
        planned[file_name] = changes
    return planned


def conflicts(resolved: Resolved) -> List[Conflict]:
    """What blocks a copy (blocking) and what is only reported, per file.

    Each conflict names the key and the file, never the value.
    """
    found: List[Conflict] = []
    source_host = resolved.source_host()
    databases = resolved.mysql_databases()

    def block(key: str, file_name: str, why: str) -> None:
        found.append(Conflict(key, file_name, True, f"{file_name}: {key} {why}"))

    def report(key: str, file_name: str, why: str) -> None:
        found.append(Conflict(key, file_name, False, f"{file_name}: {key} {why}"))

    for file_name, settings in resolved.files.items():
        defined = resolved.defined.get(file_name, {})
        blocked = set()

        def own_block(key: str, why: str) -> None:
            if key not in blocked:
                blocked.add(key)
                block(key, file_name, why)

        for key, entry in defined.items():
            value = settings[key].value
            if key == "DB_URL" and value:
                own_block(key, "is set; DB_URL configuration is not supported, as the copy could use the source's database")
            elif key.endswith("_DATABASE") and key != "DB_DATABASE" and value:
                own_block(key, "names a database the copy would share with the source; only DB_DATABASE is rewritten")
            if key in REWRITE_KEYS:
                if entry.duplicate:
                    own_block(key, "is defined more than once, so it cannot be rewritten")
                elif entry.multiline:
                    own_block(key, "has a multi-line value, so it cannot be rewritten")
                elif "${" in getattr(entry, "raw", entry.value):
                    own_block(key, "refers to another variable with ${...}, so it cannot be rewritten")

        connection = settings.get("DB_CONNECTION")
        if connection is not None and connection.origin == file_name:
            if connection.value not in SUPPORTED_CONNECTIONS:
                own_block("DB_CONNECTION", "selects a database connection other than mysql or sqlite")
        database = settings.get("DB_DATABASE")
        if _value(settings, "DB_CONNECTION") == "mysql" and database.origin == DEFAULT:
            own_block(
                "DB_DATABASE",
                "is not set, so the copy would use Laravel's default database, shared with the source",
            )
        elif _value(settings, "DB_CONNECTION") == "mysql" and not database.value:
            own_block("DB_DATABASE", "is empty, so there is no MySQL database to copy")
        if resolved.defines(file_name, "DB_DATABASE") and not _value(settings, "DB_CONNECTION"):
            own_block(
                "DB_CONNECTION",
                "is not set, so which database DB_DATABASE names depends on config/database.php",
            )
        if (
            _value(settings, "DB_CONNECTION") == "sqlite"
            and database is not None
            and database.origin == file_name
            and os.path.isabs(database.value)
            and not _inside(database.value, resolved.source_dir)
        ):
            own_block("DB_DATABASE", "names a SQLite file outside the source directory")

        rewritten = set(rewritten_keys(resolved, file_name))
        for key in defined:
            if key in rewritten or key in blocked:
                continue
            value = settings[key].value
            if source_host and source_host in value:
                report(key, file_name, "holds the source's host and is left unchanged")
            elif value and value in databases:
                report(key, file_name, "equals a source database name and is left unchanged")
            elif key.endswith("_PREFIX"):
                report(key, file_name, "is a prefix the copy does not change")
    return found


# --- FR17: prefixes a config file sets as a literal, which no .env rewrite reaches ---

# (file under the source, path of array keys, the key's name in the report)
PREFIX_CONFIG_KEYS = (
    ("config/cache.php", ("prefix",), "prefix"),
    ("config/database.php", ("redis", "options", "prefix"), "redis.options.prefix"),
    ("config/horizon.php", ("prefix",), "prefix"),
    ("config/session.php", ("cookie",), "cookie"),
)


@dataclass
class HardcodedPrefix:
    file: str
    line: int
    key: str


def _php_tokens(text: str):
    """(kind, value, line) for the strings, `=>`, brackets and commas of a PHP file.

    Comments are skipped; any other code is one `other` token per character run.
    """
    i, line, n = 0, 1, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif c.isspace():
            i += 1
        elif text.startswith("//", i) or c == "#":
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            line += text.count("\n", i, end)
            i = end
        elif c in "'\"":
            j, chars = i + 1, []
            while j < n and text[j] != c:
                if text[j] == "\\" and j + 1 < n:
                    j += 1
                chars.append(text[j])
                j += 1
            yield ("str", "".join(chars), line)
            line += text.count("\n", i, j)
            i = j + 1
        elif text.startswith("=>", i):
            yield ("arrow", "=>", line)
            i += 2
        elif c in "[(":
            yield ("open", c, line)
            i += 1
        elif c in "])":
            yield ("close", c, line)
            i += 1
        elif c == ",":
            yield ("comma", c, line)
            i += 1
        else:
            j = i + 1
            while j < n and not (text[j].isspace() or text[j] in "'\"[](),#" or text.startswith("=>", j) or text.startswith("//", j) or text.startswith("/*", j)):
                j += 1
            yield ("other", text[i:j], line)
            i = j


def _literal_keys(text: str, path: tuple):
    """The line of each `path` key in the file's returned array whose value is one string literal."""
    tokens = list(_php_tokens(text))
    frames: List[Optional[str]] = []  # the key each open bracket belongs to; None for none
    found = []
    pending: Optional[str] = None  # a key whose `=>` was just read
    for index, (kind, value, line) in enumerate(tokens):
        if kind == "open":
            frames.append(pending if value == "[" else None)
            pending = None
        elif kind == "close":
            if frames:
                frames.pop()
            pending = None
        elif kind == "str" and index + 1 < len(tokens) and tokens[index + 1][0] == "arrow":
            pending = value
            keys = tuple(frames[1:]) + (value,)
            if frames and keys == path:
                rest = tokens[index + 2 : index + 4]
                if (
                    len(rest) == 2
                    and rest[0][0] == "str"
                    and rest[1][0] in ("comma", "close")
                    and "APP_NAME" not in rest[0][1]
                ):
                    found.append(line)
        elif kind != "arrow":
            pending = None
    return found


def hardcoded_prefixes(source_dir: str) -> List[HardcodedPrefix]:
    """Cache, Redis, Horizon and session-cookie prefixes set as literal strings (FR17).

    A literal does not change with `.env`, so the copy would share it with the
    source. A missing or unreadable file is passed over; bytes that are not
    UTF-8 are replaced, since only the ASCII keys and quotes matter here.
    """
    found = []
    for file_name, path, key in PREFIX_CONFIG_KEYS:
        text = _read(os.path.join(source_dir, file_name), errors="replace")
        if text is None:
            continue
        found.extend(HardcodedPrefix(file_name, line, key) for line in _literal_keys(text, path))
    return found
