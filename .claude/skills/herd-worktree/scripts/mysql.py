"""Connection options for the `mysql` and `mysqldump` clients (NFR2).

The password never goes in the argument list: it reaches the client only as
`MYSQL_PWD` in that child process's environment.
"""

from typing import Dict, List, Mapping, NamedTuple

# Laravel's defaults for the keys a MySQL connection reads.
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = "3306"
DEFAULT_USER = "root"


class Client(NamedTuple):
    options: List[str]
    env: Dict[str, str]


def client(settings: Mapping[str, str]) -> Client:
    """Options and env for one connection, from a file's effective settings.

    `DB_HOST=localhost` would make the client use a socket, as PHP's PDO does
    not, so it becomes TCP to 127.0.0.1. A set `DB_SOCKET` is used as Laravel
    uses it: the socket, with no host.
    """
    user = settings.get("DB_USERNAME") or DEFAULT_USER
    socket = settings.get("DB_SOCKET") or ""
    if socket:
        options = ["--protocol=SOCKET", f"--socket={socket}"]
    else:
        host = settings.get("DB_HOST") or DEFAULT_HOST
        if host == "localhost":
            host = DEFAULT_HOST
        port = settings.get("DB_PORT") or DEFAULT_PORT
        options = ["--protocol=TCP", f"--host={host}", f"--port={port}"]
    options.append(f"--user={user}")
    env = {}
    password = settings.get("DB_PASSWORD") or ""
    if password:
        env["MYSQL_PWD"] = password
    return Client(options, env)


def query(runner, connection: Client, sql: str, cwd: str):
    """Run one statement with `mysql` in batch mode, without column names."""
    argv = ["mysql"] + connection.options + ["--batch", "--skip-column-names", "-e", sql]
    return runner.run(argv, cwd=cwd, env=dict(connection.env))


def quoted(name: str) -> str:
    """`name` as an SQL string literal."""
    return "'" + name.replace("\\", "\\\\").replace("'", "''") + "'"


def identifier(name: str) -> str:
    """`name` as a backtick-quoted SQL identifier."""
    return "`" + name.replace("`", "``") + "`"
