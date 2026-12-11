"""Story 02-01 S2: fixture Herd config trees, built in a temporary directory.

The tree copies the shape recorded in the story's `**Probed**` line for the
real `~/Library/Application Support/Herd/config/valet/`:

- `config.json` holds `tld` and `paths`; `paths` has trailing-slash entries,
  duplicates, and the `Sites` directory itself as an entry;
- `Sites/{name}` entries are symlinks to app directories;
- `Certificates/{site}.{tld}.crt` exists for a secured site;
- `Nginx/{site}.{tld}` holds a `# ISOLATED_PHP_VERSION=` line for an isolated
  site.

All paths sit under the given root, so no symlink is committed and the real
Herd directory is never read.

Layout under `root`:

    herd/                         the Herd config dir passed to load()
      config.json                 tld + paths (see build_herd_tree)
      Sites/coupons     -> apps/ice-coupons          linked, not parked
      Sites/viaalias    -> apps-alias/other-app      linked through a symlinked dir
      Sites/both-link   -> work/git/both             linked and parked
      Sites/plain-app   -> elsewhere2/plain-app      same basename as an unlinked app
      Sites/broken      -> gone/nothing              a leftover link to nothing
      Certificates/ankor.{tld}.crt|.key|.conf, coupons.{tld}.key (no .crt)
      Nginx/ankor.{tld}       line 1 `# ISOLATED_PHP_VERSION=8.5`
      Nginx/coupons.{tld}     `# ISOLATED_PHP_VERSION=8.3` on line 2
      Nginx/both-link.{tld}   no version line
    work/git/ankor, work/git/both  apps in the parked directory
    alias -> work                  a symlink, so alias/git is work/git
    apps/ice-coupons, apps/other-app
    apps-alias -> apps
    elsewhere/plain-app            neither linked nor parked
    elsewhere2/plain-app
"""

import json
import os
from pathlib import Path
from types import SimpleNamespace

NGINX_BODY = """server {
    listen 127.0.0.1:80;
    server_name {host} www.{host} *.{host};
    root /;
    charset utf-8;
    client_max_body_size 512M;
}
"""


def _dir(path):
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_herd_tree(root, tld="test", paths=None):
    """Build the fixture tree under `root` and return its paths.

    `paths` replaces config.json's `paths` list when given (a list of str).
    """
    root = Path(root)
    herd = _dir(root / "herd")
    sites = _dir(herd / "Sites")
    certs = _dir(herd / "Certificates")
    nginx = _dir(herd / "Nginx")

    work_git = _dir(root / "work" / "git")
    ankor = _dir(work_git / "ankor")
    both = _dir(work_git / "both")
    (ankor / "sub").mkdir()
    alias = root / "alias"
    alias.symlink_to(root / "work", target_is_directory=True)

    apps = _dir(root / "apps")
    ice = _dir(apps / "ice-coupons")
    other = _dir(apps / "other-app")
    apps_alias = root / "apps-alias"
    apps_alias.symlink_to(apps, target_is_directory=True)

    plain = _dir(root / "elsewhere" / "plain-app")
    plain2 = _dir(root / "elsewhere2" / "plain-app")

    (sites / "coupons").symlink_to(ice, target_is_directory=True)
    (sites / "viaalias").symlink_to(apps_alias / "other-app", target_is_directory=True)
    (sites / "both-link").symlink_to(both, target_is_directory=True)
    (sites / "plain-app").symlink_to(plain2, target_is_directory=True)
    (sites / "broken").symlink_to(root / "gone" / "nothing")

    for name in (f"ankor.{tld}.crt", f"ankor.{tld}.key", f"ankor.{tld}.conf", f"coupons.{tld}.key"):
        (certs / name).write_text("fixture\n")

    (nginx / f"ankor.{tld}").write_text(
        "# ISOLATED_PHP_VERSION=8.5\n" + NGINX_BODY.replace("{host}", f"ankor.{tld}")
    )
    (nginx / f"coupons.{tld}").write_text(
        "# Herd site\n# ISOLATED_PHP_VERSION=8.3\n" + NGINX_BODY.replace("{host}", f"coupons.{tld}")
    )
    (nginx / f"both-link.{tld}").write_text(
        NGINX_BODY.replace("{host}", f"both-link.{tld}")
        + '# fastcgi_pass "unix:/tmp/herd83.sock";\n'
    )

    if paths is None:
        paths = [
            str(sites),
            str(work_git) + "/",
            str(work_git),
            str(alias / "git") + "/",
            str(work_git) + "/",
        ]
    config = {"tld": tld, "paths": paths, "loopback": "127.0.0.1"}
    (herd / "config.json").write_text(json.dumps(config, indent=4) + "\n")

    return SimpleNamespace(
        root=root,
        herd=herd,
        sites=sites,
        certs=certs,
        nginx=nginx,
        work_git=work_git,
        ankor=ankor,
        both=both,
        alias=alias,
        apps=apps,
        ice=ice,
        other=other,
        apps_alias=apps_alias,
        plain=plain,
        plain2=plain2,
        tld=tld,
        expected_parked=sorted({os.path.realpath(sites), os.path.realpath(work_git)}),
    )


def exercise_everything(module, layout):
    """Load the fixture through `module.load` and call every HerdState query.

    Used by the no-process tests: it asserts nothing about the answers, only
    that loading and querying can run.
    """
    state = module.load(str(layout.herd))
    _ = state.tld
    _ = list(state.parked_paths)
    for d in (layout.ankor, layout.ankor / "sub", layout.alias / "git" / "ankor",
              layout.work_git / "ankor-invoice-export", layout.ice, layout.plain):
        state.is_parked(str(d))
    for d in (layout.ice, layout.ankor, layout.both, layout.other, layout.plain):
        state.source_site(str(d))
    for site in ("ankor", "coupons", "both-link", "plain-app", "nowhere"):
        state.is_linked(site)
        state.is_secured(site)
        state.isolated_version(site)
    return state
