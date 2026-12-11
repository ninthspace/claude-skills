"""Story 02-02 S1: `mysql.client(settings)` builds every MySQL connection.

Criterion: `mysql.client(settings)` builds every `mysql`/`mysqldump`
connection's options and env: `DB_HOST=localhost` → `--protocol=TCP -h
127.0.0.1`, a set `DB_SOCKET` → `--socket {path}`, missing keys → `127.0.0.1`,
`3306`, `root`, and the password only as `MYSQL_PWD` in the env; every MySQL
call in `plan`, `create`, `status` and `destroy` uses it `[unit]`.

Interface these tests fix (the story leaves it open):
- `scripts/mysql.py` defines `client(settings)`. `settings` is a mapping of
  setting name to plain `str` value (`{"DB_HOST": "localhost", ...}`), as
  `config.resolve(...).files[file]` gives after taking each `Setting.value`.
  A key may be missing.
- It returns the pair `(options, env)`, or an object with `.options` and
  `.env`: `options` a list of `str` arguments for `mysql`/`mysqldump`, `env`
  a mapping of the extra environment variables for that child process.
- Options may be spelt in the client's long or short forms (`-h X`, `-hX`,
  `--host=X`, `--host X`; likewise `-P`/`--port`, `-u`/`--user`,
  `-S`/`--socket`, `--protocol`).

`plan`'s use of it is tested in test_02_02_1_plan.py; `create`, `status` and
`destroy` do not exist yet.
"""

import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from plan_fixture_02_02_1 import FIXTURE_PASSWORD  # noqa: E402

_VALUED = {
    "-h": "host",
    "--host": "host",
    "-P": "port",
    "--port": "port",
    "-u": "user",
    "--user": "user",
    "-S": "socket",
    "--socket": "socket",
    "--protocol": "protocol",
}


def client(settings):
    mysql = importlib.import_module("mysql")
    built = mysql.client(dict(settings))
    if hasattr(built, "options") and hasattr(built, "env"):
        options, env = built.options, built.env
    else:
        options, env = built
    options = list(options)
    assert all(isinstance(o, str) for o in options), options
    return options, dict(env or {})


def parsed(options):
    """The connection the options select: host, port, user, socket, protocol."""
    found = {}
    i = 0
    while i < len(options):
        arg = options[i]
        name, value = arg, None
        if arg.startswith("--") and "=" in arg:
            name, value = arg.split("=", 1)
        elif not arg.startswith("--") and len(arg) > 2 and arg[:2] in ("-h", "-P", "-u", "-S"):
            name, value = arg[:2], arg[2:]
        if name in _VALUED:
            if value is None:
                value = options[i + 1] if i + 1 < len(options) else ""
                i += 1
            found[_VALUED[name]] = value
        i += 1
    return found


def password_options(options):
    return [o for o in options if o.startswith("--password") or (o.startswith("-p") and not o.startswith("--"))]


def test_localhost_becomes_tcp_to_127_0_0_1():
    options, _ = client(
        {"DB_HOST": "localhost", "DB_PORT": "3306", "DB_USERNAME": "root", "DB_PASSWORD": ""}
    )
    conn = parsed(options)
    assert conn.get("protocol", "").upper() == "TCP", options
    assert conn.get("host") == "127.0.0.1", options
    assert not any("localhost" in o for o in options), options


def test_set_socket_is_passed_as_socket():
    path = "/tmp/fixture-02-02-1/mysql.sock"
    options, _ = client({"DB_HOST": "127.0.0.1", "DB_SOCKET": path, "DB_USERNAME": "root"})
    assert parsed(options).get("socket") == path, options


def test_missing_keys_take_laravel_defaults():
    options, _ = client({})
    conn = parsed(options)
    assert conn.get("host") == "127.0.0.1", options
    assert conn.get("port") == "3306", options
    assert conn.get("user") == "root", options


def test_set_host_port_and_user_are_used():
    options, _ = client({"DB_HOST": "db.internal", "DB_PORT": "3307", "DB_USERNAME": "ankor_app"})
    conn = parsed(options)
    assert conn.get("host") == "db.internal", options
    assert conn.get("port") == "3307", options
    assert conn.get("user") == "ankor_app", options


def test_password_only_in_mysql_pwd():
    options, env = client(
        {
            "DB_HOST": "localhost",
            "DB_PORT": "3306",
            "DB_USERNAME": "root",
            "DB_PASSWORD": FIXTURE_PASSWORD,
        }
    )
    assert env.get("MYSQL_PWD") == FIXTURE_PASSWORD
    assert not any(FIXTURE_PASSWORD in o for o in options), "the password is in the options"
    assert password_options(options) == [], options
    others = {k: v for k, v in env.items() if k != "MYSQL_PWD"}
    assert not any(FIXTURE_PASSWORD in str(v) for v in others.values())


def test_option_parser_control():
    # Control for the checks above: an argument list that names localhost and
    # the password fails them.
    bad = ["-h", "localhost", f"--password={FIXTURE_PASSWORD}"]
    assert parsed(bad).get("host") == "localhost"
    assert password_options(bad) != []
