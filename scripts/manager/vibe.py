"""Optional adapter for the upstream public VibeSkills release, not a Git skill."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .core import fail, read_json, resolve_root, safe_target
from .installer import reject_unsafe_root

VERSION = "4.1.2"
REPO = "foryourhealth111-pixel/Vibe-Skills"
PACKAGE = f"vibe-skills-{VERSION}-public"
URL = f"https://github.com/{REPO}/releases/download/v{VERSION}/{PACKAGE}.zip"
DIGEST = "91807452d9aed882218bf36e650037802b7c0c212519869e60b501644af0db65"
NOTICES = {
    "LICENSE": "c91896da341b5b88aa8c8454e1824a299d9a6822355153c73aae98b65bdbc2af",
    "THIRD_PARTY_LICENSES.md": "21517e484e2a5918c0322a58b0c1b7db015eefd7756a4e44aaf14bf29d90dd28",
}


def download(url, expected):
    with urllib.request.urlopen(url, timeout=45) as response:
        data = response.read(16 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != expected:
        fail(f"Vibe SHA-256 mismatch: {url}")
    return data


def check_receipt(target):
    path = target / ".vibeskills/install-receipt.json"
    if path.resolve() != path or not path.is_file():
        fail(f"no local Vibe install receipt at {path}")
    receipt = read_json(path)
    if (receipt.get("receipt_kind") != "vibe-skill-install" or receipt.get("skill_id") != "vibe"
            or receipt.get("schema_version") != 1 or receipt.get("install_root") != str(target)
            or receipt.get("skills_dir") != str(target.parent) or not isinstance(receipt.get("files"), list)):
        fail("invalid Vibe installation receipt")
    digest = hashlib.sha256(json.dumps(receipt["files"], sort_keys=True).encode()).hexdigest()
    if digest != receipt.get("package_digest_sha256"):
        fail("Vibe receipt file list changed")
    required = {"SKILL.md", "apps/vgo-cli/src/vgo_cli/main.py"}
    for entry in receipt["files"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            fail("invalid Vibe file record")
        name = entry["path"]
        file = target / name
        if (Path(name).is_absolute() or file.resolve() != file or not file.is_relative_to(target) or not file.is_file()
                or hashlib.sha256(file.read_bytes()).hexdigest() != entry.get("sha256")):
            fail(f"Vibe file missing, redirected or modified: {name}")
        required.discard(name)
    if required:
        fail("incomplete Vibe receipt: " + ", ".join(sorted(required)))
    print(f"Vibe: {len(receipt['files'])} receipt files match at {target}; runtime not yet verified", flush=True)


def invoke(source, action, *options):
    env = {**os.environ, "PYTHONPATH": str(source / "apps/vgo-cli/src"), "PYTHONNOUSERSITE": "1",
           "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run([sys.executable, "-m", "vgo_cli.main", action, "--repo-root", str(source), *options],
                            cwd=source, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    if result.returncode:
        fail(f"Vibe {action} exited with {result.returncode}; no fallback was run")
    if action == "canonical-entry":
        return json.loads(result.stdout)


def verify_launch(result, workspace):
    if not isinstance(result, dict) or not isinstance(result.get("session_root"), str) or not result.get("run_id"):
        fail("Vibe returned no session root or run ID")
    session = Path(result["session_root"])
    if session.resolve() != session or not session.is_relative_to(workspace) or session == workspace:
        fail("Vibe session outside the project")
    for name in ("host-launch-receipt", "runtime-input-packet", "governance-capsule", "stage-lineage"):
        path = session / f"{name}.json"
        if not path.is_file() or path.is_symlink():
            fail(f"missing local Vibe launch evidence: {path}")
        proof = read_json(path)
        if not proof or proof.get("run_id", result["run_id"]) != result["run_id"]:
            fail(f"invalid Vibe evidence for this run: {path}")
        if name == "host-launch-receipt" and (proof.get("launch_status") != "verified" or proof.get("run_id") != result["run_id"]):
            fail("Vibe launch not verified")
    print(f"Vibe launch verified: {session}; follow runtime-summary.json for the next approval or verification step")


def cmd_vibe(args):
    root = resolve_root(args)
    reject_unsafe_root(root)
    target = safe_target(root, "vibe")
    if args.action in ("status", "run"):
        check_receipt(target)
        if args.action == "status":
            return
        if not args.prompt or not args.prompt.strip():
            fail("vibe run requires the original task as a single argument")
        workspace = Path.cwd()
        if workspace.is_relative_to(target) or workspace in (Path.home(), Path(workspace.anchor)):
            fail("select a separate project with --project-root")
        if not args.yes:
            print(f"preview: run Vibe canonical-entry from {target} with artifact root {workspace}; approve with --yes")
            return
        result = invoke(target, "canonical-entry", "--artifact-root", str(workspace), "--prompt", args.prompt)
        verify_launch(result, workspace)
        return
    print(f"VibeSkills {VERSION} (Apache-2.0 + third-party terms)\n{URL}\nSHA-256: {DIGEST}")
    print(f"Notices: https://github.com/{REPO}/blob/v{VERSION}/THIRD_PARTY_LICENSES.md")
    if args.action == "install":
        if target.exists():
            fail("Vibe already exists; do not overwrite an existing runtime")
        print("Upstream Python code will run from the verified, temporary release directory:")
        print(json.dumps([sys.executable, "-m", "vgo_cli.main", "install", "--repo-root", "<release>",
                          "--skills-dir", str(root)]), flush=True)
        if not args.yes:
            print("preview only; approve with --yes after review")
            return
    notices = {name: download(f"https://raw.githubusercontent.com/{REPO}/v{VERSION}/{name}", sha)
               for name, sha in NOTICES.items()}
    with zipfile.ZipFile(io.BytesIO(download(URL, DIGEST))) as archive:
        names = set(archive.namelist())
        if not all(f"{PACKAGE}/{file}" in names for file in ("SKILL.md", "apps/vgo-cli/src/vgo_cli/main.py")):
            fail("incomplete Vibe release")
        if args.action == "verify":
            print("release and notices verified; no upstream code executed")
            return
        with tempfile.TemporaryDirectory(prefix="asm-vibe-") as tmp:
            archive.extractall(tmp)  # Only the exact digest-pinned public archive reaches extraction.
            invoke(Path(tmp) / PACKAGE, "install", "--skills-dir", str(root))
    check_receipt(target)
    for name, data in notices.items():
        with (target / name).open("xb") as handle:
            handle.write(data)
