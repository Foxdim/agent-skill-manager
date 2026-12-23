"""Shared constants and helpers for Brain Army."""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

VERSION = "4.0.0"

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"

# Keep persisted filenames and block markers stable across the v4 rename.
PROJECT_FILE = "skills.project.json"
MANIFEST_NAME = ".agent-skill-manager.json"
DEPS_FILE = "skill.deps.json"
ALLOWED_DEP_PROGRAMS = {"python", "pip", "npm", "npx", "git"}
SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
COMMIT_RE = re.compile(r"[a-fA-F0-9]{7,64}")
PROFILE = None
CATALOGS = []

CONTROLLER_START = "<!-- agent-skill-manager:start -->"
CONTROLLER_END = "<!-- agent-skill-manager:end -->"
WORKFLOW_START = "<!-- agent-workflow:start -->"
WORKFLOW_END = "<!-- agent-workflow:end -->"
LEGACY_WORKFLOW_MARKER = "<!-- agent-workflow -->"
CLAUDE_BRIDGE_START = "<!-- agent-skill-manager:claude-bridge:start -->"
CLAUDE_BRIDGE_END = "<!-- agent-skill-manager:claude-bridge:end -->"

SKILL_MANAGER_STATE_REL = Path(".agents") / "skill-manager.json"
WORKFLOW_STATE_REL = Path(".agents") / "agent-workflow.json"

AGENT_TARGETS = {
    "kilo": {
        "global": Path.home() / ".agents" / "skills",
        "project": Path(".agents") / "skills",
    },
    "codex": {
        "global": Path.home() / ".codex" / "skills",
        "project": Path(".agents") / "skills",
    },
    "openclaw": {
        "global": Path.home() / ".openclaw" / "skills",
        "project": Path(".agents") / "skills",
    },
    "claude": {
        "global": Path.home() / ".claude" / "skills",
        "project": Path(".claude") / "skills",
    },
    "hermes": {
        "global": Path.home() / ".hermes" / "skills",
        "project": Path(".hermes") / "skills",
    },
}


def target_dir_for(agent, scope):
    if not isinstance(agent, str) or agent not in AGENT_TARGETS or scope not in ("project", "global"):
        fail(f"invalid agent/scope: {agent}/{scope}")
    path = Path.cwd() / AGENT_TARGETS[agent][scope]
    if scope == "project" and path.resolve() != path:
        fail(f"refusing redirected project skills directory: {path}")
    return path


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_name(name):
    if (not isinstance(name, str) or not SKILL_NAME_RE.fullmatch(name)
            or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", name)):
        fail(f"invalid skill or profile name: {name!r}")
    return name


def safe_target(root, name):
    target = root / validate_name(name)
    if target.is_symlink() or target.resolve() != root.resolve() / name:
        fail(f"refusing redirected skill path: {target}")
    return target


def resolve_root(args, default_agent=None):
    if getattr(args, "path", None):
        return Path(args.path).expanduser().resolve()
    if getattr(args, "project", False):
        project, _ = load_project_file()
        return target_dir_for(project.get("agent", "kilo"), project.get("scope", "project"))
    return target_dir_for(getattr(args, "agent", None) or default_agent or "kilo", getattr(args, "scope", "global"))


def project_root(explicit=None):
    if explicit:
        root = Path(explicit).expanduser().resolve(strict=True)
        if not root.is_dir() or root == Path(root.anchor):
            fail("--project-root must be a project directory, not a filesystem root")
        return root
    # Expand Windows short names before comparing descendants to the root.
    here = Path.cwd().resolve()
    candidates = []
    for path in (here, *here.parents):
        if path == Path.home() or path == path.parent:
            break
        if (path / ".git").exists():  # Includes worktree .git files.
            return path
        candidates.append(path)
    for markers in ((PROJECT_FILE,), (".agent-docs", SKILL_MANAGER_STATE_REL, WORKFLOW_STATE_REL),
                    (".kilo", "AGENTS.md"),
                    ("package.json", "pyproject.toml", "composer.json", "go.mod", "Cargo.toml")):
        for path in candidates:
            if any((path / marker).exists() for marker in markers):
                return path
    return here


def resolve_project_file():
    return Path.cwd() / PROJECT_FILE


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def emit_json(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def read_json(path, *, optional=False):
    if optional and not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        fail(f"cannot read {path}: {exc}")
    if not isinstance(data, dict):
        fail(f"{path} must contain a JSON object")
    return data


def load_project_file():
    path = resolve_project_file()
    data = read_json(path)
    if PROFILE:
        profiles = data.get("profiles")
        if not isinstance(profiles, dict) or not isinstance(profiles.get(PROFILE), dict):
            fail(f"unknown project profile: {PROFILE}")
        data = profiles[PROFILE]
    if not isinstance(data.get("skills"), list):
        fail(f"{path.name} must contain a 'skills' list")
    for name in data["skills"]:
        validate_name(name)
    if len(set(data["skills"])) != len(data["skills"]):
        fail(f"duplicate skills in {path.name}")
    routing = data.get("routing", {})
    if not isinstance(routing, dict):
        fail("routing must be an object")
    for field in ("prefer", "exclude", "frameworks"):
        values = routing.get(field, [])
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            fail(f"routing.{field} must be a string list")
    target_dir_for(data.get("agent", "kilo"), data.get("scope", "project"))
    return data, path


def write_text(path, text):
    """Atomically write text to path (temp file in same dir + os.replace)."""
    path = Path(path)
    if path.is_symlink():
        fail(f"refusing to replace symbolic link: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        if path.exists():
            os.chmod(tmp_name, stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path


def write_json(path, data):
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def save_project_file(path, data):
    if PROFILE:
        document = read_json(path, optional=True) or {"skills": []}
        if not isinstance(document.setdefault("profiles", {}), dict):
            fail("invalid project profiles")
        document["profiles"][PROFILE] = data
        data = document
    write_json(path, data)


def load_manifest(root):
    path = root / MANIFEST_NAME
    if path.is_symlink():
        fail(f"refusing redirected manifest: {path}")
    if not path.exists():
        return {"skills": {}}
    data = read_json(path)
    if not isinstance(data.get("skills"), dict):
        fail(f"invalid skills manifest: {path}")
    for name, entry in data["skills"].items():
        validate_name(name)
        if not isinstance(entry, dict):
            fail(f"invalid manifest entry: {name}")
        for key in ("commit", "pinnedCommit", "previousCommit"):
            if key in entry and (not isinstance(entry[key], str) or not COMMIT_RE.fullmatch(entry[key])):
                fail(f"invalid {key} for {name} in {path}")
        if entry.get("pinPolicy", "catalog") not in ("catalog", "explicit", "branch"):
            fail(f"invalid manifest pin policy: {name}")
    return data


def save_manifest(root, data):
    write_json(root / MANIFEST_NAME, data)


def run_git(args, cwd=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR"):
        env.pop(key, None)
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env)
    if result.returncode:
        fail(f"git {args[0]} failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def load_catalog():
    from .catalog import read_catalogs
    return read_catalogs()
