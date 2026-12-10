"""Run acceptance scenarios of the Isogeo plugin inside a real QGIS (see README.md).

Each run: build the plugin from a git ref (or the working tree) with its own
tools/plugin_packager.py, install it in an isolated QGIS profile (--profiles-path under _runs/),
copy the local config.json, _auth/ and _user/db_connections.json, then launch QGIS with
harness/entry.py and wait for it to exit.

Run (with QGIS's Python): "C:/Program Files/QGIS 3.44.8/apps/Python312/python.exe" run_recette.py
    --ref worktree --scenarios smoke
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RUNS = HERE / "_runs"
# QGIS profiles live outside the repository: under _runs, plugin paths (3.7.1 embedded SDK) exceed
# the 260 characters Windows limit and Python fails to import them.
PROFILES = Path(os.environ.get("RECETTE_PROFILES", os.environ["LOCALAPPDATA"] + r"\isogeo_recette"))
HARNESS_START_TIMEOUT = 120  # seconds: a plugin load error dialog blocks QGIS before the harness
DOCKER_START_TIMEOUT = 600
BOGUS_DB_NAME = "Recette KO"
# contains a quote and a backslash, which connection strings escape (A8: masking must still work)
BOGUS_DB_PASSWORD = "recette-dummy-pa'ss\\word-A8"  # pragma: allowlist secret
BOGUS_DB_PASSWORD_MARK = BOGUS_DB_PASSWORD.split("'")[0]  # found in the password escaped or not
PLUGIN_DIRNAME = "isogeo_search_engine"
QGIS_ROOT = Path(os.environ.get("QGIS_ROOT", r"C:\Program Files\QGIS 3.44.8"))
# QGIS major version from the install folder name ("QGIS 4.2.2"): profile settings in
# QGIS<major>.ini
_major = re.match(r"QGIS (\d+)\.", QGIS_ROOT.name)
QGIS_MAJOR = int(_major.group(1)) if _major else 3
QGIS_INI = """[PythonPlugins]
{plugin}=true

[app]
plugin_installer\\checkOnStart=false
plugin_installer\\allowExperimental=false

[locale]
overrideFlag=true
userLocale={locale}

[qgis]
checkVersion=false
"""


def git(*args, cwd=REPO):
    proc = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return proc.stdout


def export_sources(ref: str, dest: Path):
    """Copy the plugin sources of `ref` ("worktree" = current files, tracked or not ignored)."""
    if ref == "worktree":
        for rel in git("ls-files", "-c", "-o", "--exclude-standard").splitlines():
            src = REPO / rel
            if src.is_file() and not rel.startswith("tests/recette/"):
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest / rel)
    else:
        archive = dest.parent / "src.zip"
        git("archive", "--format=zip", "-o", str(archive), ref)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(dest)


def build_plugin(ref: str, plugins_dir: Path):
    """Package the plugin like the release process does and extract the zip into plugins_dir."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        export_sources(ref, src)
        proc = subprocess.run(
            [sys.executable, "tools/plugin_packager.py"], cwd=src, capture_output=True, text=True
        )
        if proc.returncode:
            raise RuntimeError("plugin_packager failed:\n" + proc.stdout + proc.stderr)
        with zipfile.ZipFile(src / "build" / "latest" / (PLUGIN_DIRNAME + ".zip")) as zf:
            zf.extractall(plugins_dir)
    allow_on_tested_qgis(plugins_dir / PLUGIN_DIRNAME / "metadata.txt")


def allow_on_tested_qgis(metadata: Path):
    """3.7.1 declares qgisMaximumVersion=3.41: raise it in the test copy only (code untouched) so
    the reference version loads on the tested QGIS; the change is printed in the run output."""
    text = metadata.read_text(encoding="utf-8")
    patched = re.sub(r"(?m)^qgisMaximumVersion=3\.\d+$", "qgisMaximumVersion=3.99", text)
    if patched != text:
        metadata.write_text(patched, encoding="utf-8")
        print("NOTE: qgisMaximumVersion raised to 3.99 in the test copy of", metadata.parent.name)


def install_local_files(plugin_dir: Path):
    """Local, git-ignored files: QA config, OAuth credentials (copied, never read), DB
    connections."""
    # RECETTE_CONFIG=<file>: another API (e.g. v3) than the QA one of config.json
    config = REPO / (os.environ.get("RECETTE_CONFIG") or "config.json")
    shutil.copy2(config, plugin_dir / "config.json")
    # RECETTE_AUTH_DIR=_auth_recette: credentials of the seeded acceptance application
    auth_dir = REPO / (os.environ.get("RECETTE_AUTH_DIR") or "_auth")  # empty: not the repo root
    shutil.copytree(auth_dir, plugin_dir / "_auth", dirs_exist_ok=True)
    (plugin_dir / "_user").mkdir(exist_ok=True)
    db_connections = REPO / "_user" / "db_connections.json"
    if db_connections.is_file():
        shutil.copy2(db_connections, plugin_dir / "_user" / "db_connections.json")
        if os.environ.get("RECETTE_BOGUS_DB") == "1":
            add_bogus_db_connection(plugin_dir / "_user" / "db_connections.json")


def add_bogus_db_connection(db_file: Path):
    """RECETTE_BOGUS_DB=1: append to the test copy an unreachable clone of the first PostgreSQL
    connection, with a dummy password that can be looked for in the plugin logs (A8)."""
    content = json.loads(db_file.read_text(encoding="utf-8"))
    connections = content.get("PostgreSQL") or []
    if connections:
        bogus = dict(connections[0], connection_name=BOGUS_DB_NAME, host="127.0.0.1", port="1")
        bogus["password"] = BOGUS_DB_PASSWORD
        incomplete = dict(bogus, connection_name=BOGUS_DB_NAME + " incomplete", host="")
        connections.extend([bogus, incomplete])  # unreachable / rejected as invalid at loading
        db_file.write_text(json.dumps(content, indent=4), encoding="utf-8")


def read_user_ini():
    """The user's default profile QGIS3.ini (may hold credentials: never print it). QGIS 3 on
    purpose, also when testing QGIS 4: the user's real settings and connections live there."""
    profile = Path(os.environ["APPDATA"]) / "QGIS" / "QGIS3" / "profiles" / "default"
    return (profile / "QGIS" / "QGIS3.ini").read_text(encoding="utf-8", errors="replace")


def qgis_pg_connection_lines():
    """RECETTE_QGIS_PG_CONNECTIONS="name1,name2": [PostgreSQL] lines of these QGIS connections in
    the user's default profile, copied as they are (credentials included) and never printed."""
    wanted = {n.strip() for n in os.environ.get("RECETTE_QGIS_PG_CONNECTIONS", "").split(",") if n}
    if not wanted:
        return []
    from urllib.parse import unquote

    lines, section = [], None
    for line in read_user_ini().splitlines():
        if line.startswith("["):
            section = line
        elif section == "[PostgreSQL]" and line.startswith("connections\\"):
            if unquote(line.split("\\")[1], encoding="latin-1") in wanted:
                lines.append(line)
    print("NOTE: {} QGIS PostgreSQL setting(s) copied for {}".format(len(lines), sorted(wanted)))
    return lines


def prepare_profile(profiles_path: Path, profile: str, ref: str, locale: str):
    profile_dir = profiles_path / "profiles" / profile
    plugins_dir = profile_dir / "python" / "plugins"
    plugins_dir.mkdir(parents=True)
    build_plugin(ref, plugins_dir)
    install_local_files(plugins_dir / PLUGIN_DIRNAME)
    ini = profile_dir / "QGIS" / "QGIS{}.ini".format(QGIS_MAJOR)
    ini.parent.mkdir(parents=True)
    ini_text = QGIS_INI.format(plugin=PLUGIN_DIRNAME, locale=locale)
    if os.environ.get("RECETTE_USER_SETTINGS") == "1":
        ini_text = user_settings_with(ini_text)
    else:
        pg_lines = qgis_pg_connection_lines()
        if pg_lines:
            ini_text += "\n[PostgreSQL]\n" + "\n".join(pg_lines) + "\n"
    ini.write_text(ini_text, encoding="utf-8")
    return profile_dir


def user_settings_with(overrides: str):
    """RECETTE_USER_SETTINGS=1: the user's default profile QGIS3.ini (copied as is, never printed),
    with the harness settings (plugin enabled, locale, no update check) written over it."""
    text = read_user_ini()
    if os.environ.get("RECETTE_DROP_NEWSFEED") == "1":  # QGIS news feed cache, see perf analysis
        lines = text.splitlines()
        kept = [line for line in lines if not line.startswith("NewsFeed\\")]
        text = "\n".join(kept) + "\n"
        print("NOTE: {} NewsFeed settings dropped".format(len(lines) - len(kept)))
    section = None
    for line in overrides.splitlines():
        if line.startswith("["):
            section = line
        elif "=" in line:
            text = set_ini_value(text, section, *line.split("=", 1))
    print("NOTE: user QGIS settings copied into the test profile")
    return text


def set_ini_value(text: str, section: str, key: str, value: str):
    """Set key=value in an ini section (QSettings format), adding the section or the key if
    needed."""
    lines = text.splitlines()
    if section not in lines:
        return text + "\n{}\n{}={}\n".format(section, key, value)
    start = lines.index(section) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("[")), len(lines))
    for i in range(start, end):
        if lines[i].split("=", 1)[0] == key:
            lines[i] = "{}={}".format(key, value)
            break
    else:
        lines.insert(start, "{}={}".format(key, value))
    return "\n".join(lines) + "\n"


def update_plugin(profiles_path: Path, profile: str, ref: str):
    """Like an update from the plugin manager: the plugin folder (with _user/) is replaced, the
    profile settings (QSettings) are kept."""
    plugins_dir = profiles_path / "profiles" / profile / "python" / "plugins"
    shutil.rmtree(plugins_dir / PLUGIN_DIRNAME)
    build_plugin(ref, plugins_dir)
    install_local_files(plugins_dir / PLUGIN_DIRNAME)


def launch_qgis(profiles_path: Path, profile: str, scenario: str, out_dir: Path, timeout: int):
    env = dict(
        os.environ, QGIS_ROOT=str(QGIS_ROOT), RECETTE_HOME=str(HERE), RECETTE_SCENARIO=scenario,
        RECETTE_OUT=str(out_dir), RECETTE_PLUGIN=PLUGIN_DIRNAME,
    )
    cmd = [
        "cmd", "/c", str(HERE / "launch_qgis.bat"), "--profiles-path", str(profiles_path),
        "--profile", profile, "--nologo", "--noversioncheck", "--code",
        str(HERE / "harness" / "entry.py"),
    ]
    proc = subprocess.Popen(cmd, env=env)
    start = time.time()
    while proc.poll() is None:
        elapsed = time.time() - start
        if elapsed > timeout or (elapsed > HARNESS_START_TIMEOUT and not out_dir.is_dir()):
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            return "timeout" if out_dir.is_dir() else "harness_not_started"
        time.sleep(2)
    return proc.returncode


def launch_qgis_docker(
    image: str, profiles_path: Path, profile: str, scenario: str, out_dir: Path, timeout: int
):
    """Same as launch_qgis in a Linux QGIS image (e.g. qgis/qgis:release-3_16) under a virtual X
    display: profile, harness and _runs are mounted, RECETTE_* variables passed through."""
    name = "recette-{}".format(out_dir.parent.name + "-" + out_dir.name).lower()[:60]
    env = {k: v for k, v in os.environ.items() if k.startswith("RECETTE_")}
    env.update(
        RECETTE_HOME="/recette", RECETTE_SCENARIO=scenario, RECETTE_PLUGIN=PLUGIN_DIRNAME,
        RECETTE_OUT="/runs/{}/{}".format(out_dir.parent.name, out_dir.name),
    )
    cmd = [
        "docker", "run", "--rm", "--init", "--name", name,  # --init: xvfb-run as PID 1 hangs
        "-v", "{}:/profiles".format(profiles_path), "-v", "{}:/recette:ro".format(HERE),
        "-v", "{}:/runs".format(RUNS),
        *[arg for k, v in env.items() for arg in ("-e", "{}={}".format(k, v))],
        image, "xvfb-run", "-a", "qgis", "--profiles-path", "/profiles", "--profile", profile,
        "--nologo", "--noversioncheck", "--code", "/recette/harness/entry.py",
    ]
    proc = subprocess.Popen(cmd)
    start = time.time()
    while proc.poll() is None:
        elapsed = time.time() - start
        # first start of a fresh profile in a fresh container is slow (caches, srs.db, fonts)
        if elapsed > timeout or (elapsed > DOCKER_START_TIMEOUT and not out_dir.is_dir()):
            subprocess.run(["docker", "kill", name], capture_output=True)
            return "timeout" if out_dir.is_dir() else "harness_not_started"
        time.sleep(2)
    return proc.returncode


def summarize(out_dir: Path, exit_code):
    report_file = out_dir / "report.json"
    if not report_file.is_file():
        return {"scenario": out_dir.name, "exit": exit_code, "report": False}
    report = json.loads(report_file.read_text(encoding="utf-8"))
    kinds = [e["kind"] for e in report["events"]]
    return {
        "scenario": report["scenario"], "plugin_version": report["plugin_version"],
        "exit": exit_code, "exceptions": kinds.count("exception"),
        "harness_error": "harness_error" in kinds,
        "failed_checks": [c["name"] for c in report["checks"] if not c["ok"]],
        "passed_checks": [c["name"] for c in report["checks"] if c["ok"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ref", default="worktree", help='git ref or "worktree"')
    parser.add_argument("--scenarios", default="smoke", help="comma-separated module names")
    parser.add_argument("--locale", default="fr")
    parser.add_argument("--timeout", type=int, default=600, help="seconds per QGIS launch")
    parser.add_argument(
        "--keep-profile", action="store_true",
        help="reuse one profile for all scenarios (state persists between launches)",
    )
    parser.add_argument(
        "--refs", help="one ref per scenario (with --keep-profile: plugin update between them)"
    )
    parser.add_argument("--label", default="", help="suffix of the run directory name")
    parser.add_argument(
        "--catalog", choices=("qa", "seed"), default="qa",
        help="qa: shared QA catalog (_auth/); seed: acceptance catalog of seed/ (_auth_recette/)",
    )
    parser.add_argument(
        "--docker", metavar="IMAGE",
        help="run QGIS in this Linux image (e.g. qgis/qgis:release-3_16) instead of QGIS_ROOT",
    )
    args = parser.parse_args()
    if args.catalog == "seed":
        if not (RUNS / "seed_manifest.json").is_file():
            sys.exit("No seed manifest: run seed/seed_catalog.py --apply first.")
        os.environ.setdefault("RECETTE_AUTH_DIR", "_auth_recette")
        os.environ["RECETTE_CATALOG"] = "seed"  # read by the scenarios (common.seeded)

    scenarios = args.scenarios.split(",")
    refs = args.refs.split(",") if args.refs else [args.ref] * len(scenarios)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = "-".join(dict.fromkeys(refs)).replace("/", "-")
    run_dir = RUNS / "{}_{}{}".format(stamp, name, "_" + args.label if args.label else "")
    summaries = []
    profile = previous_ref = None
    for i, (scenario, ref) in enumerate(zip(scenarios, refs)):
        profiles_path = PROFILES / run_dir.name / ("p" if args.keep_profile else "p{}".format(i))
        if profile is None or not args.keep_profile:
            profile = "recette"
            prepare_profile(profiles_path, profile, ref, args.locale)
        elif ref != previous_ref:
            update_plugin(profiles_path, profile, ref)
        previous_ref = ref
        out_dir = run_dir / "{:02d}_{}".format(i, scenario)
        if args.docker:
            exit_code = launch_qgis_docker(
                args.docker, profiles_path, profile, scenario, out_dir, args.timeout
            )
        else:
            exit_code = launch_qgis(profiles_path, profile, scenario, out_dir, args.timeout)
        summaries.append(summarize(out_dir, exit_code))
        print(json.dumps(summaries[-1], ensure_ascii=False))
    (run_dir / "summary.json").write_text(json.dumps(summaries, indent=1), encoding="utf-8")
    print("Run directory:", run_dir)


if __name__ == "__main__":
    main()
