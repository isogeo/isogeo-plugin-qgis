"""Reproduce locally the security scan of plugins.qgis.org on the plugin ZIP, before uploading it.

plugins.qgis.org blocks a version as soon as its scan of the uploaded ZIP finds anything with:
- Bandit, run with every enabled rule (critical, and warning unless skipped at upload);
- detect-secrets, with every enabled detector.
Scanner: https://github.com/qgis/QGIS-Plugins-Website (qgis-app/plugins/security_scanner.py).
Rules are read from its rule files: critical and warning enabled, info disabled (admins may adjust).

By default the ZIP is built from the working tree with tools/plugin_packager.py, like the Azure
pipeline: its files, and so the reported lines, are those of the repository.

From the repository root, with the dev venv (bandit and detect-secrets installed):
    .venv/Scripts/python.exe tools/qgis_security_scan.py                   # working tree
    .venv/Scripts/python.exe tools/qgis_security_scan.py --ref 4.0.1       # tag, branch or commit
    .venv/Scripts/python.exe tools/qgis_security_scan.py --zip build.zip   # an already built ZIP
    .venv/Scripts/python.exe tools/qgis_security_scan.py --skip B603,B607  # rules skipped at upload
Exit code: 0 if the version would pass, 1 if it would be blocked.
"""

import argparse
import json
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RULES_URL = (
    "https://raw.githubusercontent.com/qgis/QGIS-Plugins-Website/master/"
    "qgis-app/plugins/management/commands/data/{}_rules.json"
)


def run(cmd, **kwargs):
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


def load_rules(tool: str, skipped: set):
    """(enabled, disabled) rule codes of the scanner for a tool, enabled ones mapped to severity."""
    with urllib.request.urlopen(RULES_URL.format(tool), timeout=30) as response:
        rules = json.load(response)["rules"]
    enabled = {
        r["check_code"]: r["severity"]
        for r in rules
        if r["enabled"] and not (r["can_be_skipped"] and r["check_code"] in skipped)
    }
    return enabled, {r["check_code"] for r in rules} - set(enabled)


def build_zip(ref: str, workdir: Path) -> Path:
    """Plugin ZIP of a git ref, or of the working tree, packaged like the CI."""
    tree = ref or run(["git", "stash", "create"], cwd=REPO).stdout.strip() or "HEAD"
    archive = subprocess.run(["git", "archive", tree], cwd=REPO, capture_output=True, check=True)
    src = workdir / "src"
    with tarfile.open(fileobj=BytesIO(archive.stdout)) as tar:
        tar.extractall(src)
    out = run([sys.executable, "tools/plugin_packager.py"], cwd=src)
    if out.returncode:
        sys.exit("plugin_packager failed: " + out.stderr)
    return src / "build" / "latest" / "isogeo_search_engine.zip"


def bandit_findings(root: Path, rules: dict) -> list:
    cmd = [sys.executable, "-m", "bandit", "-r", str(root), "-f", "json", "--quiet"]
    out = run(cmd + ["-t", ",".join(sorted(rules))])
    if not out.stdout.strip():
        sys.exit("bandit error: " + out.stderr[:500])
    return [
        (
            Path(i["filename"]).relative_to(root).as_posix(),
            i["line_number"],
            i["test_id"],
            i["issue_text"],
        )
        for i in json.loads(out.stdout)["results"]
    ]


def secrets_findings(root: Path, disabled: set) -> list:
    cmd = [sys.executable, "-m", "detect_secrets", "scan", "--all-files"]
    cmd += ["--exclude-files", r"metadata\.txt", "--exclude-files", r"\.secrets\.baseline"]
    baseline = next(root.rglob(".secrets.baseline"), None)
    if baseline:
        cmd += ["--baseline", str(baseline.relative_to(root))]
    for name in sorted(disabled):
        cmd += ["--disable-plugin", name]
    out = run(cmd + ["."], cwd=root)
    if not out.stdout.strip():
        sys.exit("detect-secrets error: " + out.stderr[:500])
    return [
        (Path(f).as_posix(), s["line_number"], s["type"], "Potential {} detected".format(s["type"]))
        for f, secrets in json.loads(out.stdout)["results"].items()
        for s in secrets
    ]


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--ref", help="git tag, branch or commit to build (default: working tree)")
    parser.add_argument("--zip", type=Path, help="scan this plugin ZIP instead of building one")
    parser.add_argument("--skip", default="", help="rule codes skipped at upload, comma-separated")
    args = parser.parse_args()
    skipped = {code.strip() for code in args.skip.split(",") if code.strip()}
    bandit_rules, _ = load_rules("bandit", skipped)
    secrets_rules, secrets_disabled = load_rules("secrets", skipped)

    with tempfile.TemporaryDirectory() as tmp:
        # long path: with a Windows 8.3 short cwd, detect-secrets silently skips every file
        workdir = Path(tmp).resolve()
        package = args.zip.resolve() if args.zip else build_zip(args.ref, workdir)
        root = workdir / "zip"
        with zipfile.ZipFile(package) as zf:
            zf.extractall(root)
        sections = (
            ("Bandit Security Analysis", bandit_findings(root, bandit_rules), bandit_rules),
            ("Secrets Detection", secrets_findings(root, secrets_disabled), secrets_rules),
        )

    print("Scanned: {}".format(args.zip or "ZIP packaged from " + (args.ref or "working tree")))
    print(
        "Enabled: {} bandit rules, {} secrets detectors".format(
            len(bandit_rules), len(secrets_rules)
        )
    )
    for title, findings, rules in sections:
        print("\n[{}] {} issue(s)".format(title, len(findings)))
        for path, line, code, message in sorted(findings):
            severity = " ({})".format(rules[code]) if code in rules else ""
            print("  - {}:{} {}{} {}".format(path, line, code, severity, message))
    blocked = any(findings for _, findings, _ in sections)
    print("\n" + ("BLOCKED on plugins.qgis.org" if blocked else "PASSED: no blocking issue"))
    sys.exit(1 if blocked else 0)


if __name__ == "__main__":
    main()
