"""Story 02-02 S4: `create`'s Herd commands (FR8).

Criterion:
- with the copy's parent parked, `create` issues no `herd link`; with it
  unparked, it issues `herd link {copy dir name}` with cwd the copy;
  `herd secure {copy dir name}` is issued only when the source `APP_URL` is
  `https`; `herd isolate {version}` is issued in the copy only when the source
  site is isolated — asserted on `FakeRunner`'s log over fixture Herd trees
  `[integration]`

The isolated version is written in Herd's real Nginx form (probed:
`# ISOLATED_PHP_VERSION=8.5` for ankor), and `herd isolate` takes that bare
version (Herd CLI: `herd isolate 8.2`). Each test whose assertion is that a
command is absent also asserts a Herd command the same run must issue, so a
`create` that issues no Herd command at all fails it.

Interfaces: see install_fixture_02_02_4.
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from install_fixture_02_02_4 import (  # noqa: E402
    COPY_NAME,
    herd_calls,
    in_copy,
    isolate_source,
    make_layout,
    run_create,
    set_app_url,
    unisolated_nginx,
    unpark,
    write,
)


# --- link ------------------------------------------------------------------------


def test_parked_parent_issues_no_herd_link(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    set_app_url(lay, "https://ankor.test")
    isolate_source(lay, "8.5")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert herd_calls(runner.calls, "link") == []
    # Floor: the same run's Herd steps did run.
    assert [c.argv for c in herd_calls(runner.calls, "secure")] == [["herd", "secure", COPY_NAME]]
    assert [c.argv for c in herd_calls(runner.calls, "isolate")] == [["herd", "isolate", "8.5"]]


def test_unparked_parent_links_the_copy_dir_name_in_the_copy(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    unpark(lay)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    links = herd_calls(runner.calls, "link")
    assert [c.argv for c in links] == [["herd", "link", COPY_NAME]]
    assert in_copy(links[0], lay), f"herd link ran in {links[0].cwd}, not the copy"


# --- secure ----------------------------------------------------------------------


def test_https_source_secures_the_copy_dir_name(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    set_app_url(lay, "https://ankor.test")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert [c.argv for c in herd_calls(runner.calls, "secure")] == [["herd", "secure", COPY_NAME]]


def test_unparked_https_source_secures_and_links(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    unpark(lay)
    set_app_url(lay, "https://ankor.test")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert [c.argv for c in herd_calls(runner.calls, "secure")] == [["herd", "secure", COPY_NAME]]
    assert [c.argv for c in herd_calls(runner.calls, "link")] == [["herd", "link", COPY_NAME]]


@pytest.mark.parametrize("source_has_certificate", [False, True], ids=["no-cert", "cert-in-herd"])
def test_http_source_is_not_secured(tmp_path, monkeypatch, capsys, source_has_certificate):
    """Securing follows APP_URL's scheme, not whether Herd holds a certificate for the source."""
    lay = make_layout(tmp_path, monkeypatch)
    isolate_source(lay, "8.5")
    if source_has_certificate:
        write(lay.herd / "Certificates" / "ankor.test.crt", "-----BEGIN CERTIFICATE-----\nfixture\n")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert herd_calls(runner.calls, "secure") == []
    # Floor: the same run's Herd steps did run.
    assert [c.argv for c in herd_calls(runner.calls, "isolate")] == [["herd", "isolate", "8.5"]]


# --- isolate ---------------------------------------------------------------------


@pytest.mark.parametrize("version", ["8.5", "8.3"])
def test_isolated_source_isolates_the_copy_at_its_version(tmp_path, monkeypatch, capsys, version):
    lay = make_layout(tmp_path, monkeypatch)
    isolate_source(lay, version)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    isolates = herd_calls(runner.calls, "isolate")
    assert [c.argv for c in isolates] == [["herd", "isolate", version]]
    assert in_copy(isolates[0], lay), f"herd isolate ran in {isolates[0].cwd}, not the copy"


def test_unparked_isolated_source_isolates_the_copy(tmp_path, monkeypatch, capsys):
    lay = make_layout(tmp_path, monkeypatch)
    unpark(lay)
    isolate_source(lay, "8.5")
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    isolates = herd_calls(runner.calls, "isolate")
    assert [c.argv for c in isolates] == [["herd", "isolate", "8.5"]]
    assert in_copy(isolates[0], lay)


def _no_nginx_file(lay):
    pass


def _nginx_file_without_isolation(lay):
    unisolated_nginx(lay)


def _another_site_isolated(lay):
    write(
        lay.herd / "Nginx" / "coupons.test",
        "# ISOLATED_PHP_VERSION=8.3\nserver {\n    server_name coupons.test;\n}\n",
    )


@pytest.mark.parametrize(
    "arrange",
    [_no_nginx_file, _nginx_file_without_isolation, _another_site_isolated],
    ids=["no-nginx-file", "nginx-without-isolation", "another-site-isolated"],
)
def test_source_not_isolated_issues_no_isolate(tmp_path, monkeypatch, capsys, arrange):
    lay = make_layout(tmp_path, monkeypatch)
    set_app_url(lay, "https://ankor.test")
    arrange(lay)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert herd_calls(runner.calls, "isolate") == []
    # Floor: the same run's Herd steps did run.
    assert [c.argv for c in herd_calls(runner.calls, "secure")] == [["herd", "secure", COPY_NAME]]
