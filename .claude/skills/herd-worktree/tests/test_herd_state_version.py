"""The isolated PHP version is read in the form `herd isolate` accepts."""
import os

import pytest

from herd_state import HerdState


def _state(tmp_path, first_line):
    nginx = tmp_path / "Nginx"
    nginx.mkdir()
    (nginx / "app.test").write_text(first_line + "\nserver {\n}\n", encoding="utf-8")
    return HerdState(config_dir=os.fspath(tmp_path), tld="test", parked_paths=[])


@pytest.mark.parametrize("written, expected", [("84", "8.4"), ("85", "8.5"), ("8.4", "8.4")])
def test_isolated_version_is_dotted_whichever_form_herd_wrote(tmp_path, written, expected):
    state = _state(tmp_path, f"# ISOLATED_PHP_VERSION={written}")
    assert state.isolated_version("app") == expected, "herd isolate would be given a version it rejects"
