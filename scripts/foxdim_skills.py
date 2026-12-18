#!/usr/bin/env python3
"""FOXDIM Agent Skill Manager - browse, install, update and remove catalog skills."""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = Path(
    os.environ.get("FOXDIM_SKILLS_CATALOG")
    or (REPO_ROOT / "catalog" / "skills.json")
)
MANIFEST_NAME = ".foxdim-skills.json"
PROJECT_FILE = "foxdim.project.json"
DEPS_FILE = "skill.deps.json"
TEMPLATES_DIR = REPO_ROOT / "templates"

CONTROLLER_START = "<!-- agent-skill-manager:start -->"
CONTROLLER_END = "<!-- agent-skill-manager:end -->"
LEGACY_TRIGGER_START = "<!-- foxdim-skills:start -->"
LEGACY_TRIGGER_END = "<!-- foxdim-skills:end -->"
WORKFLOW_START = "<!-- agent-workflow:start -->"
WORKFLOW_END = "<!-- agent-workflow:end -->"
LEGACY_WORKFLOW_MARKER = "<!-- agent-workflow -->"
GITIGNORE_START = "# foxdim-skills:begin"
GITIGNORE_END = "# foxdim-skills:end"

SKILL_MANAGER_STATE_REL = Path(".agents") / "skill-manager.json"
WORKFLOW_STATE_REL = Path(".agents") / "agent-workflow.json"

ALLOWED_DEP_PROGRAMS = {"python", "pip", "npm", "npx", "git"}

AGENT_TARGETS = {
    "kilo": {
        "global": Path.home() / ".agents" / "skills",
        "project": Path.cwd() / ".agents" / "skills",
    },
    "openclaw": {
        "global": Path.home() / ".openclaw" / "skills",
        "project": Path.cwd() / ".agents" / "skills",
    },
    "claude": {
        "global": Path.home() / ".claude" / "skills",
        "project": Path.cwd() / ".claude" / "skills",
    },
    "hermes": {
        "global": Path.home() / ".hermes" / "skills",
        "project": Path.cwd() / ".hermes" / "skills",
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def emit_json(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def load_catalog():
    if not CATALOG_PATH.exists():
        fail(f"catalog not found: {CATALOG_PATH}")
    try:
        data = json.loads(CATALOG_PATH.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        fail(f"invalid catalog JSON: {exc}")
    skills = data.get("skills", [])
    if not isinstance(skills, list):
        fail("catalog 'skills' must be a list")
    for skill in skills:
        for field in ("name", "repo", "summary"):
            if not skill.get(field):
                fail(f"catalog entry missing required field '{field}': {skill}")
    return skills


def find_skill(catalog, name):
    for skill in catalog:
        if skill["name"] == name:
            return skill
    known = ", ".join(s["name"] for s in catalog) or "(empty)"
    fail(f"skill not found: {name}\navailable skills: {known}")


def load_project_file():
    path = Path.cwd() / PROJECT_FILE
    if not path.exists():
        fail(f"project file not found: {path}\nrun 'init' first: foxdim-skills init")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        fail(f"invalid {PROJECT_FILE}: {exc}")
    if not isinstance(data.get("skills"), list):
        fail(f"{PROJECT_FILE} must contain a 'skills' list")
    agent = data.get("agent", "kilo")
    if agent not in AGENT_TARGETS:
        fail(f"unknown agent '{agent}' in {PROJECT_FILE}")
    if data.get("scope", "project") not in ("global", "project"):
        fail(f"invalid 'scope' in {PROJECT_FILE} (use 'global' or 'project')")
    return data, path


def save_project_file(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def check_agent_support(skill, agent):
    targets = skill_targets(skill)
    if targets and agent not in targets:
        fail(
            f"skill '{skill['name']}' does not declare agent '{agent}'\n"
            f"supported targets: {', '.join(targets)}"
        )


def resolve_root(args, default_agent=None):
    if getattr(args, "path", None):
        return Path(args.path).expanduser().resolve()
    if getattr(args, "project", False):
        project, _ = load_project_file()
        agent = project.get("agent") or default_agent or "kilo"
        scope = project.get("scope", "project")
    else:
        agent = getattr(args, "agent", None) or default_agent or "kilo"
        scope = getattr(args, "scope", "global")
    if agent not in AGENT_TARGETS:
        known = ", ".join(AGENT_TARGETS)
        fail(f"unknown agent '{agent}' (known agents: {known})")
    return AGENT_TARGETS[agent][scope]


def skill_targets(skill):
    targets = skill.get("install", {}).get("targets")
    return targets if isinstance(targets, list) and targets else []


def manifest_file(root):
    return root / MANIFEST_NAME


def load_manifest(root):
    path = manifest_file(root)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data.get("skills"), dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {"skills": {}}


def save_manifest(root, data):
    root.mkdir(parents=True, exist_ok=True)
    manifest_file(root).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def run_git(args, cwd=None):
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        fail(f"git {' '.join(args)} failed:\n{detail}")
    return result.stdout.strip()


def git_available():
    return shutil.which("git") is not None


def remove_tree(path):
    def on_error(func, target, _exc_info):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onerror=on_error)


def skill_matches(skill, query):
    haystack = " ".join(
        [
            skill.get("name", ""),
            skill.get("title", ""),
            skill.get("summary", ""),
            skill.get("category", ""),
            " ".join(skill.get("keywords", [])),
        ]
    ).lower()
    return query.lower() in haystack


def print_skill_line(skill):
    category = skill.get("category", "-")
    if skill.get("builtin"):
        category = f"{category}, built-in"
    print(f"{skill['name']:<28} [{category}]")
    print(f"  {skill.get('summary', '')}")


# ---------------------------------------------------------------------------
# dependencies (skill.deps.json)
# ---------------------------------------------------------------------------


def current_os():
    if os.name == "nt":
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def venv_python(target):
    if os.name == "nt":
        return target / ".venv" / "Scripts" / "python.exe"
    return target / ".venv" / "bin" / "python"


def load_deps(target):
    path = target / DEPS_FILE
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        fail(f"invalid {DEPS_FILE} in {target}: {exc}")
    if not isinstance(data, dict):
        fail(f"{DEPS_FILE} in {target} must be a JSON object")
    return data


def parse_version(text):
    match = re.search(r"(\d+(?:\.\d+)*)", text or "")
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def version_at_least(found, minimum):
    if found is None or minimum is None:
        return True
    size = max(len(found), len(minimum))
    found = found + (0,) * (size - len(found))
    minimum = minimum + (0,) * (size - len(minimum))
    return found >= minimum


def deps_prereq_missing(deps):
    missing = []

    def add(name):
        if name and name not in missing:
            missing.append(name)

    for bin_entry in deps.get("bins", []):
        name = bin_entry.get("name")
        if not shutil.which(name or ""):
            add(name)
    if (deps.get("python") or {}).get("packages") or (deps.get("python") or {}).get(
        "requirements"
    ):
        if not Path(sys.executable).exists():
            add("python")
    if (deps.get("npm") or {}).get("packages") and not shutil.which("npm"):
        add("npm")
    for step in deps.get("postInstall", []):
        run = step.get("run", [])
        if not run:
            continue
        program = os.path.basename(run[0]).lower()
        if program == "{python}":
            continue
        if program not in ALLOWED_DEP_PROGRAMS:
            fail(
                f"post-install step '{step.get('id', '?')}' uses disallowed program "
                f"'{run[0]}'; allowed: {', '.join(sorted(ALLOWED_DEP_PROGRAMS))} or {{python}}"
            )
        if not shutil.which(program):
            add(program)
    return missing


def expand_dep_args(args, target, run_py):
    expanded = []
    for arg in args:
        if arg == "{python}":
            expanded.append(run_py)
        elif arg == "{skill_dir}":
            expanded.append(str(target))
        else:
            expanded.append(arg)
    return expanded


def build_dep_plan(target, deps):
    steps = []
    py = deps.get("python") or {}
    npm = deps.get("npm") or {}
    use_venv = py.get("venv", True)
    venv_py = venv_python(target)
    run_py = str(venv_py) if use_venv else sys.executable

    if use_venv and not venv_py.exists():
        steps.append(
            {
                "id": "python-venv",
                "description": f"create Python venv at {target / '.venv'}",
                "argv": [sys.executable, "-m", "venv", str(target / ".venv")],
            }
        )

    if py.get("packages") or py.get("requirements"):
        argv = [run_py, "-m", "pip", "install", "--upgrade"]
        if py.get("requirements"):
            argv += ["-r", str(target / py["requirements"])]
        argv += py.get("packages", [])
        steps.append(
            {
                "id": "python-packages",
                "description": "install Python packages",
                "argv": argv,
            }
        )

    if npm.get("packages"):
        npm_bin = shutil.which("npm") or "npm"
        steps.append(
            {
                "id": "npm-packages",
                "description": "install npm packages",
                "argv": [npm_bin, "install", "--no-save", "--prefix", str(target)]
                + npm["packages"],
            }
        )

    for step in deps.get("postInstall", []):
        os_filter = step.get("os")
        if os_filter and current_os() not in os_filter:
            continue
        run = step.get("run", [])
        if not run:
            continue
        steps.append(
            {
                "id": step.get("id", "post-install"),
                "description": step.get("description", "post-install step"),
                "argv": expand_dep_args(run, target, run_py),
                "cwd": str(target),
                "optional": bool(step.get("optional", False)),
            }
        )
    return steps


def run_dep_step(step):
    print(f"  -> [{step['id']}] {step['description']}")
    print(f"     $ {' '.join(step['argv'])}")
    result = subprocess.run(step["argv"], cwd=step.get("cwd"))
    if result.returncode != 0:
        if step.get("optional"):
            print(f"     warning: optional step failed (exit {result.returncode})")
            return
        fail(f"dependency step '{step['id']}' failed (exit {result.returncode})")


def print_dep_plan(name, plan):
    print(f"dependency steps for '{name}' ({len(plan)}):")
    for i, step in enumerate(plan, 1):
        suffix = " [optional]" if step.get("optional") else ""
        print(f"  {i}. [{step['id']}] {step['description']}{suffix}")
        print(f"     $ {' '.join(step['argv'])}")


def handle_dep_setup(name, target, dep_mode, yes):
    deps = load_deps(target)
    if deps is None:
        return None
    plan = build_dep_plan(target, deps)
    if not plan:
        return "none"
    print_dep_plan(name, plan)
    if dep_mode == "skip":
        print("  (skipped: --no-deps)")
        return "skipped"
    if dep_mode == "plan":
        return "planned"
    missing = deps_prereq_missing(deps)
    if missing:
        fail(
            f"missing required programs for '{name}': {', '.join(missing)}\n"
            f"install them first, then run: foxdim-skills deps {name}"
        )
    if not yes:
        try:
            if not sys.stdin.isatty():
                raise EOFError
            answer = input(f"run {len(plan)} dependency step(s)? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            fail(
                "dependency steps need approval; re-run with --yes "
                "(or --plan / --dry-run to only show them)"
            )
        if answer not in ("y", "yes"):
            print("  (dependency steps cancelled; repair later with the deps command)")
            return "cancelled"
    for step in plan:
        run_dep_step(step)
    return "installed"


def npm_package_name(spec):
    if spec.startswith("@"):
        return "@" + spec[1:].split("@", 1)[0]
    return spec.split("@", 1)[0]


def deps_issues(target, deps):
    issues = []
    for bin_entry in deps.get("bins", []):
        name = bin_entry.get("name")
        if not name:
            continue
        if not shutil.which(name):
            issues.append(f"missing program: {name}")
            continue
        minimum = bin_entry.get("min")
        if minimum:
            check = bin_entry.get("check") or [name, "--version"]
            result = subprocess.run(
                check, capture_output=True, text=True, encoding="utf-8", errors="replace"
            )
            found = parse_version(result.stdout + result.stderr)
            if found and not version_at_least(found, parse_version(minimum)):
                issues.append(
                    f"{name} too old: found {'.'.join(map(str, found))}, need >= {minimum}"
                )
    py = deps.get("python") or {}
    use_venv = py.get("venv", True)
    venv_py = venv_python(target)
    if use_venv and not venv_py.exists():
        issues.append("Python venv not created")
    else:
        check_py = str(venv_py) if use_venv else sys.executable
        for pkg in py.get("packages", []):
            name = re.split(r"[<>=!~\[ ]", pkg, 1)[0]
            result = subprocess.run(
                [check_py, "-m", "pip", "show", name], capture_output=True
            )
            if result.returncode != 0:
                issues.append(f"python package not installed: {name}")
    for pkg in (deps.get("npm") or {}).get("packages", []):
        name = npm_package_name(pkg)
        if not (target / "node_modules" / name).exists():
            issues.append(f"npm package not installed: {name}")
    for step in deps.get("postInstall", []):
        check = step.get("check")
        if not check:
            continue
        os_filter = step.get("os")
        if os_filter and current_os() not in os_filter:
            continue
        result = subprocess.run(
            expand_dep_args(check, target, str(venv_python(target))),
            cwd=str(target),
            capture_output=True,
        )
        if result.returncode != 0:
            issues.append(f"post-install check failed: {step.get('id', 'check')}")
    return issues


# ---------------------------------------------------------------------------
# install core
# ---------------------------------------------------------------------------


def clone_skill(skill, target):
    branch = skill.get("branch", "main")
    run_git(["clone", "--depth", "1", "--branch", branch, skill["repo"], str(target)])


def install_skill(skill, root, force=False, dep_mode="run", yes=False):
    if not git_available():
        fail("git is required but was not found in PATH")
    target = root / skill["name"]
    branch = skill.get("branch", "main")
    manifest = load_manifest(root)

    if target.exists() and not force:
        if (target / ".git").exists():
            print(f"'{target}' already exists, pulling latest instead of re-cloning")
            run_git(["pull", "--ff-only"], cwd=str(target))
        else:
            fail(
                f"path exists but is not a git checkout: {target}\n"
                "use --force to replace it"
            )
    elif target.exists() and force:
        if (target / ".git").exists():
            print(f"force update: pulling latest in {target}")
            run_git(["pull", "--ff-only"], cwd=str(target))
        else:
            print(f"force replace: removing {target}")
            remove_tree(target)
            clone_skill(skill, target)
    else:
        root.mkdir(parents=True, exist_ok=True)
        print(f"cloning {skill['repo']} -> {target}")
        clone_skill(skill, target)

    verify = skill.get("install", {}).get("verify")
    if verify and not (target / verify).exists():
        print(f"warning: expected '{verify}' not found inside {target}")

    deps_state = handle_dep_setup(skill["name"], target, dep_mode, yes)

    entry = manifest["skills"].get(skill["name"], {})
    entry.update(
        {
            "repo": skill["repo"],
            "branch": branch,
            "version": skill.get("version"),
            "commit": run_git(["rev-parse", "--short", "HEAD"], cwd=str(target)),
            "installedAt": entry.get("installedAt") or now_iso(),
            "updatedAt": now_iso(),
        }
    )
    if deps_state:
        entry["deps"] = deps_state
    manifest["skills"][skill["name"]] = entry
    save_manifest(root, manifest)
    print(f"installed: {skill['name']} -> {target}")


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------


def cmd_list(args):
    catalog = load_catalog()
    if args.json:
        emit_json(catalog)
        return
    if not catalog:
        print("catalog is empty")
        return
    print(f"{len(catalog)} skill(s) in catalog:\n")
    for skill in catalog:
        print_skill_line(skill)


def cmd_search(args):
    catalog = load_catalog()
    matches = [s for s in catalog if skill_matches(s, args.query)]
    if args.json:
        emit_json(matches)
        return
    if not matches:
        print(f"no skills match '{args.query}'")
        return
    print(f"{len(matches)} match(es) for '{args.query}':\n")
    for skill in matches:
        print_skill_line(skill)


def cmd_info(args):
    skill = find_skill(load_catalog(), args.name)
    emit_json(skill)


def cmd_install(args):
    catalog = load_catalog()
    skill = find_skill(catalog, args.name)
    if skill.get("builtin") and skill["name"] == "agent-workflow":
        instructions_path = resolve_instructions_path()
        result = install_workflow_block(instructions_path, force=args.force)
        if result == "already_installed":
            print(f"agent-workflow (built-in): WORKING PROTOCOL is already installed in {instructions_path}")
        else:
            print(f"agent-workflow (built-in): installed WORKING PROTOCOL into {instructions_path}")
        return
    if not args.path and not args.project:
        targets = skill_targets(skill)
        agent = args.agent or (targets[0] if targets else "kilo")
        check_agent_support(skill, agent)
        args.agent = agent
    root = resolve_root(args)
    dep_mode = "skip" if args.no_deps else "run"
    install_skill(skill, root, force=args.force, dep_mode=dep_mode, yes=args.yes)


def cmd_update(args):
    if not git_available():
        fail("git is required but was not found in PATH")
    catalog = load_catalog()
    catalog_by_name = {s["name"]: s for s in catalog}
    root = resolve_root(args)
    manifest = load_manifest(root)

    if args.all:
        names = sorted(manifest["skills"].keys())
        if not names:
            print(f"no skills installed in {root}")
            return
    else:
        if not args.name:
            fail("provide a skill name or use --all")
        find_skill(catalog, args.name)
        names = [args.name]

    for name, target in resolve_installed_dirs(root, names):
        if not (target / ".git").exists():
            print(f"skip: {target} is not a git checkout")
            continue
        before = run_git(["rev-parse", "HEAD"], cwd=str(target))
        run_git(["pull", "--ff-only"], cwd=str(target))
        after = run_git(["rev-parse", "HEAD"], cwd=str(target))
        state = "updated" if before != after else "already up to date"
        print(f"{name}: {state} ({target})")
        if state == "updated" and not args.no_deps:
            deps = load_deps(target)
            if deps:
                mode = "run" if args.yes else "plan"
                dep_state = handle_dep_setup(name, target, mode, args.yes)
                if dep_state == "planned":
                    print(
                        f"  hint: dependency plan shown; apply with: "
                        f"foxdim-skills deps {name} --yes"
                    )
        entry = manifest["skills"].setdefault(name, {})
        catalog_skill = catalog_by_name.get(name)
        entry.update(
            {
                "repo": entry.get("repo") or (catalog_skill or {}).get("repo"),
                "version": (catalog_skill or {}).get("version", entry.get("version")),
                "commit": after[:7],
                "updatedAt": now_iso(),
            }
        )
    save_manifest(root, manifest)


def resolve_installed_dirs(root, names):
    manifest = load_manifest(root)
    dirs = []
    for name in names:
        target = root / name
        if target.exists():
            dirs.append((name, target))
        elif name in manifest["skills"]:
            fail(f"'{name}' is registered in manifest but missing at {target}")
        else:
            print(f"skip: '{name}' is not installed in {root}")
    return dirs


def cmd_remove(args):
    root = resolve_root(args)
    manifest = load_manifest(root)
    target = root / args.name

    if not target.exists() and args.name == "agent-workflow":
        instructions_path = resolve_instructions_path()
        result = remove_workflow_block(instructions_path)
        if result == "removed":
            preserved = " (.agent-docs/ preserved)" if (Path.cwd() / ".agent-docs").exists() else ""
            print(f"removed WORKING PROTOCOL from {instructions_path}{preserved}")
            return
        if args.name not in manifest["skills"]:
            print(f"agent-workflow is not installed in {instructions_path}")
            return

    if not target.exists():
        if args.name in manifest["skills"]:
            del manifest["skills"][args.name]
            save_manifest(root, manifest)
            print(f"removed manifest entry for '{args.name}' (directory was already gone)")
        else:
            fail(f"'{args.name}' is not installed in {root}")
        return

    if not args.force and not (target / ".git").exists():
        fail(
            f"{target} is not a git checkout; refusing to delete.\n"
            "use --force if you really want to remove it"
        )

    remove_tree(target)
    manifest["skills"].pop(args.name, None)
    save_manifest(root, manifest)
    print(f"removed: {args.name} ({target})")


def cmd_installed(args):
    root = resolve_root(args)
    manifest = load_manifest(root)
    if not root.exists():
        if args.json:
            emit_json({})
        else:
            print(f"no skills installed (directory does not exist: {root})")
        return

    catalog_names = {s["name"] for s in load_catalog()}
    entries = dict(manifest["skills"])
    for child in sorted(root.iterdir()):
        if child.is_dir() and child.name not in entries:
            entries[child.name] = {"repo": None, "managed": False}

    if args.json:
        emit_json(entries)
        return
    if not entries:
        print(f"no skills installed in {root}")
        return

    print(f"skills in {root}:\n")
    for name, entry in entries.items():
        managed = "managed" if name in manifest["skills"] else "manual"
        in_catalog = "" if name in catalog_names else " (not in catalog)"
        version = entry.get("version")
        version_text = f" v{version}" if version else ""
        deps = entry.get("deps")
        deps_text = f" deps:{deps}" if deps else ""
        print(f"{name:<28} [{managed}]{version_text}{deps_text}{in_catalog}")


def cmd_check(args):
    catalog = load_catalog()
    print(f"catalog OK: {CATALOG_PATH}")
    print(f"{len(catalog)} skill(s) defined")
    if not git_available():
        print("warning: git not found in PATH; install/update will not work")
    for agent, targets in AGENT_TARGETS.items():
        for scope, root in targets.items():
            print(f"agent '{agent}' {scope}: {root}")


def cmd_deps(args):
    root = resolve_root(args)
    catalog_by_name = {s["name"]: s for s in load_catalog()}
    if getattr(args, "project", False):
        if not (Path.cwd() / PROJECT_FILE).exists():
            print(f"no {PROJECT_FILE} in current project; nothing to check")
            return
        project, _ = load_project_file()
        names = project.get("skills", [])
        if not names:
            print(f"no skills listed in {PROJECT_FILE}")
            return
    else:
        if not args.name:
            fail("provide a skill name or use --project")
        names = [args.name]
    mode = "plan" if args.dry_run else "run"
    for name in names:
        if catalog_by_name.get(name, {}).get("builtin"):
            print(f"{name}: built-in skill - no external dependencies")
            continue
        target = root / name
        if not target.exists():
            fail(f"'{name}' is not installed in {root}")
        if load_deps(target) is None:
            print(f"{name}: no {DEPS_FILE} - nothing to do")
            continue
        state = handle_dep_setup(name, target, mode, args.yes)
        if state == "installed":
            manifest = load_manifest(root)
            entry = manifest["skills"].setdefault(name, {})
            entry["deps"] = "installed"
            entry["updatedAt"] = now_iso()
            save_manifest(root, manifest)


def cmd_doctor(args):
    root = resolve_root(args)
    manifest = load_manifest(root)
    catalog_by_name = {s["name"]: s for s in load_catalog()}
    if getattr(args, "project", False):
        if not (Path.cwd() / PROJECT_FILE).exists():
            if args.json:
                emit_json({})
            else:
                print(f"no {PROJECT_FILE} in current project (no pinned project skills)")
            return
        project, _ = load_project_file()
        names = project.get("skills", [])
    elif args.name:
        names = [args.name]
    else:
        names = sorted(manifest["skills"].keys())

    results = {}
    failures = 0
    for name in names:
        cat_skill = catalog_by_name.get(name, {})
        if cat_skill.get("builtin") and name == "agent-workflow":
            inst_path = resolve_instructions_path()
            text = inst_path.read_text(encoding="utf-8-sig") if inst_path.exists() else ""
            issues = [] if has_workflow(text) else [f"WORKING PROTOCOL not installed in {inst_path}"]
        else:
            target = root / name
            if not target.exists():
                issues = [f"not installed at {target}"]
            else:
                deps = load_deps(target)
                issues = deps_issues(target, deps) if deps else []
        status = "ok" if not issues else "problems"
        if issues:
            failures += 1
        results[name] = {"status": status, "issues": issues}
        if args.json:
            continue
        print(f"{name}: {status}")
        for issue in issues:
            print(f"  - {issue}")

    if args.json:
        emit_json(results)
    if failures:
        print(
            f"\n{failures} skill(s) with problems; repair with: foxdim-skills deps <name>",
            file=sys.stderr,
        )
        sys.exit(1)


# ---------------------------------------------------------------------------
# two-tier AGENTS.md onboarding (Controller + built-in Agent Workflow)
# ---------------------------------------------------------------------------


def resolve_instructions_path(explicit_file=None):
    return Path.cwd() / (explicit_file or "AGENTS.md")


def load_json_state(rel_path):
    path = Path.cwd() / rel_path
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_json_state(rel_path, data, only_if_exists=False):
    path = Path.cwd() / rel_path
    if only_if_exists and not path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def controller_block_text():
    template_path = TEMPLATES_DIR / "controller.md"
    if not template_path.exists():
        fail(f"missing controller template: {template_path}")
    script = REPO_ROOT / "scripts" / "foxdim_skills.py"
    raw = template_path.read_text(encoding="utf-8-sig").strip()
    return raw.replace("{manager_script}", str(script))


def workflow_block_text():
    template_path = TEMPLATES_DIR / "agent-workflow.md"
    if not template_path.exists():
        fail(f"missing workflow template: {template_path}")
    return template_path.read_text(encoding="utf-8-sig").strip()


def has_controller(text):
    return (CONTROLLER_START in text and CONTROLLER_END in text) or (
        LEGACY_TRIGGER_START in text and LEGACY_TRIGGER_END in text
    )


def has_workflow(text):
    return (
        (WORKFLOW_START in text and WORKFLOW_END in text)
        or (LEGACY_WORKFLOW_MARKER in text)
        or bool(re.search(r"^#\s+WORKING PROTOCOL\b", text, flags=re.MULTILINE))
    )


def strip_marked_block(text, start, end):
    if start not in text or end not in text:
        return text
    pattern = r"\n*" + re.escape(start) + r".*?" + re.escape(end) + r"\n*"
    cleaned = re.sub(pattern, "\n\n", text, flags=re.DOTALL).strip()
    return (cleaned + "\n") if cleaned else ""


def strip_legacy_workflow(text):
    if LEGACY_WORKFLOW_MARKER in text:
        pattern = (
            r"\n*"
            + re.escape(LEGACY_WORKFLOW_MARKER)
            + r"\s*#\s+WORKING PROTOCOL.*?(?=\n#\s+(?!WORKING PROTOCOL)|\Z)"
        )
        cleaned = re.sub(pattern, "\n\n", text, flags=re.DOTALL).strip()
        return (cleaned + "\n") if cleaned else ""
    return text


def replace_block(text, start, end, block):
    if start in text and end in text:
        pattern = re.escape(start) + r".*?" + re.escape(end)
        return re.sub(pattern, lambda _m: block, text, flags=re.DOTALL)
    prefix = text.rstrip() + "\n\n" if text.strip() else ""
    return prefix + block + "\n"


def prepend_or_replace_controller(text, block):
    without_legacy = strip_marked_block(text, LEGACY_TRIGGER_START, LEGACY_TRIGGER_END)
    without_current = strip_marked_block(without_legacy, CONTROLLER_START, CONTROLLER_END)
    remainder = without_current.strip()
    if remainder:
        return f"{block}\n\n{remainder}\n"
    return f"{block}\n"


def install_controller_block(instructions_path):
    existing = instructions_path.read_text(encoding="utf-8-sig") if instructions_path.exists() else ""
    was_present = has_controller(existing)
    updated = prepend_or_replace_controller(existing, controller_block_text())
    instructions_path.write_text(updated, encoding="utf-8")
    save_json_state(
        SKILL_MANAGER_STATE_REL,
        {"declined": False, "installed": True},
        only_if_exists=True,
    )
    return "updated" if was_present else "installed"


def remove_controller_block(instructions_path):
    if not instructions_path.exists():
        save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
        return "not_installed"
    existing = instructions_path.read_text(encoding="utf-8-sig")
    if not has_controller(existing):
        save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
        return "not_installed"
    cleaned = strip_marked_block(existing, LEGACY_TRIGGER_START, LEGACY_TRIGGER_END)
    cleaned = strip_marked_block(cleaned, CONTROLLER_START, CONTROLLER_END)
    if cleaned.strip():
        instructions_path.write_text(cleaned, encoding="utf-8")
    else:
        instructions_path.unlink()
    save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
    return "removed"


def install_workflow_block(instructions_path, force=False):
    existing = instructions_path.read_text(encoding="utf-8-sig") if instructions_path.exists() else ""
    block = workflow_block_text()
    if has_workflow(existing) and not force:
        save_json_state(
            WORKFLOW_STATE_REL,
            {"declined": False, "installed": True},
            only_if_exists=True,
        )
        return "already_installed"
    if WORKFLOW_START in existing and WORKFLOW_END in existing:
        updated = replace_block(existing, WORKFLOW_START, WORKFLOW_END, block)
        if not updated.endswith("\n"):
            updated += "\n"
    else:
        cleaned = strip_legacy_workflow(existing)
        prefix = cleaned.rstrip() + "\n\n" if cleaned.strip() else ""
        updated = prefix + block + "\n"
    instructions_path.write_text(updated, encoding="utf-8")
    save_json_state(
        WORKFLOW_STATE_REL,
        {"declined": False, "installed": True},
        only_if_exists=True,
    )
    return "installed"


def remove_workflow_block(instructions_path):
    if not instructions_path.exists():
        save_json_state(WORKFLOW_STATE_REL, {"declined": True})
        return "not_installed"
    existing = instructions_path.read_text(encoding="utf-8-sig")
    if not has_workflow(existing):
        save_json_state(WORKFLOW_STATE_REL, {"declined": True})
        return "not_installed"
    cleaned = strip_marked_block(existing, WORKFLOW_START, WORKFLOW_END)
    cleaned = strip_legacy_workflow(cleaned)
    if cleaned.strip():
        instructions_path.write_text(cleaned, encoding="utf-8")
    else:
        instructions_path.unlink()
    save_json_state(WORKFLOW_STATE_REL, {"declined": True})
    return "removed"


def project_status(instructions_path=None):
    inst = instructions_path or resolve_instructions_path()
    text = inst.read_text(encoding="utf-8-sig") if inst.exists() else ""
    sm_state = load_json_state(SKILL_MANAGER_STATE_REL)
    wf_state = load_json_state(WORKFLOW_STATE_REL)
    project_path = Path.cwd() / PROJECT_FILE
    project_skills = []
    if project_path.exists():
        try:
            pdata = json.loads(project_path.read_text(encoding="utf-8-sig"))
            if isinstance(pdata.get("skills"), list):
                project_skills = pdata["skills"]
        except (json.JSONDecodeError, OSError):
            pass
    ctrl_installed = has_controller(text)
    wf_installed = has_workflow(text)
    return {
        "instructionsFile": str(inst),
        "instructionsExists": inst.exists(),
        "controllerInstalled": ctrl_installed,
        "controllerDeclined": bool(sm_state.get("declined")) and not ctrl_installed,
        "workflowInstalled": wf_installed,
        "workflowDeclined": bool(wf_state.get("declined")) and not wf_installed,
        "projectFile": str(project_path),
        "projectFileExists": project_path.exists(),
        "projectSkills": project_skills,
    }


def update_gitignore_block(agent):
    gitignore = Path.cwd() / ".gitignore"
    if not (Path.cwd() / ".git").exists() and not gitignore.exists():
        return
    lines = [
        GITIGNORE_START,
        ".agents/skills/",
        ".agents/skill-manager.json",
        ".agents/agent-workflow.json",
    ]
    if agent == "claude":
        lines.append(".claude/skills/")
    lines += [MANIFEST_NAME, GITIGNORE_END]
    block = "\n".join(lines)
    text = gitignore.read_text(encoding="utf-8-sig") if gitignore.exists() else ""
    gitignore.write_text(replace_block(text, GITIGNORE_START, GITIGNORE_END, block), encoding="utf-8")


def ensure_project_skills(agent, scope, skill_names):
    project_path = Path.cwd() / PROJECT_FILE
    if project_path.exists():
        data = json.loads(project_path.read_text(encoding="utf-8-sig"))
        if not isinstance(data.get("skills"), list):
            fail(f"{PROJECT_FILE} must contain a 'skills' list")
        data.setdefault("agent", agent)
        data.setdefault("scope", scope)
    else:
        data = {"agent": agent, "scope": scope, "skills": []}
    for name in skill_names:
        if name not in data["skills"]:
            data["skills"].append(name)
    save_project_file(project_path, data)
    update_gitignore_block(data.get("agent", agent))
    return data, project_path


def prompt_yes_no(question, default=True):
    hint = "[Y/n]" if default else "[y/N]"
    try:
        if not sys.stdin.isatty():
            raise EOFError
        answer = input(f"{question} {hint} ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        fail(
            "interactive prompt unavailable; pass explicit flags "
            "(--controller, --workflow, --no-workflow, --decline, or --yes)"
        )
    if not answer:
        return default
    return answer in ("y", "yes", "e", "evet")


def cmd_status(args):
    st = project_status(resolve_instructions_path(args.file))
    if args.json:
        emit_json(st)
        return
    print(f"instructions file : {st['instructionsFile']} ({'exists' if st['instructionsExists'] else 'missing'})")
    ctrl = "installed" if st["controllerInstalled"] else ("declined" if st["controllerDeclined"] else "not installed")
    wf = "installed" if st["workflowInstalled"] else ("declined" if st["workflowDeclined"] else "not installed")
    print(f"tier 1 controller : {ctrl}")
    print(f"tier 2 workflow   : {wf}")
    if st["projectFileExists"]:
        skills_str = ", ".join(st["projectSkills"]) or "(none)"
        print(f"project skills    : {skills_str} ({st['projectFile']})")
    else:
        print("project skills    : (no foxdim.project.json)")


def cmd_workflow(args):
    inst = resolve_instructions_path(args.file)
    if args.action == "status":
        st = project_status(inst)
        payload = {
            "instructionsFile": st["instructionsFile"],
            "workflowInstalled": st["workflowInstalled"],
            "workflowDeclined": st["workflowDeclined"],
        }
        if args.json:
            emit_json(payload)
        else:
            state = "installed" if payload["workflowInstalled"] else ("declined" if payload["workflowDeclined"] else "not installed")
            print(f"agent-workflow: {state} ({inst})")
        return

    if args.action == "decline":
        save_json_state(WORKFLOW_STATE_REL, {"declined": True})
        print(f"agent-workflow: recorded declined state in {WORKFLOW_STATE_REL}")
        return

    if args.action == "remove":
        result = remove_workflow_block(inst)
        if result == "not_installed":
            print(f"agent-workflow: WORKING PROTOCOL is not present in {inst}")
        else:
            extra = " (.agent-docs/ preserved)" if (Path.cwd() / ".agent-docs").exists() else ""
            print(f"agent-workflow: removed WORKING PROTOCOL from {inst}{extra}")
        return

    if args.action == "install":
        result = install_workflow_block(inst, force=args.force)
        if result == "already_installed":
            print(f"agent-workflow: WORKING PROTOCOL is already installed in {inst}")
        else:
            print(f"agent-workflow: installed WORKING PROTOCOL into {inst}")
        return


def cmd_init(args):
    agent = args.agent or "kilo"
    scope = args.scope or "project"
    if agent not in AGENT_TARGETS:
        fail(f"unknown agent '{agent}' (known: {', '.join(AGENT_TARGETS)})")
    instructions_path = resolve_instructions_path(args.file)

    if args.remove:
        ctrl_res = remove_controller_block(instructions_path)
        print(f"controller: {ctrl_res} ({instructions_path})")
        if args.all:
            wf_res = remove_workflow_block(instructions_path)
            print(f"workflow: {wf_res} ({instructions_path})")
        return

    if args.decline:
        save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
        print(f"recorded declined state in {SKILL_MANAGER_STATE_REL}")
        return

    explicit_mode = any(
        [args.controller, args.workflow, args.no_workflow, args.yes, bool(args.skill)]
    )

    do_controller = False
    do_workflow = False
    decline_workflow = False

    if explicit_mode:
        do_controller = bool(args.controller or args.yes or args.skill or args.workflow)
        if args.workflow or (args.yes and not args.no_workflow):
            do_workflow = True
        elif args.no_workflow:
            decline_workflow = True
    else:
        st = project_status(instructions_path)
        if st["controllerInstalled"]:
            print(f"Skill Manager Controller is already active at the top of {instructions_path}")
            do_controller = True
        else:
            action_verb = "Update existing" if st["instructionsExists"] else "Create"
            if not prompt_yes_no(
                f"{action_verb} {instructions_path.name} and add Skill Manager Controller at the top?",
                default=True,
            ):
                save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
                print("cancelled; AGENTS.md was not modified.")
                return
            do_controller = True

        if not st["workflowInstalled"]:
            print("\nAgent Workflow (WORKING PROTOCOL) adds a second engineering tier:")
            print("  - Project memory (.agent-docs/PROJECT.md & CHANGE.md)")
            print("  - Automatic skill loading & codebase pattern reuse")
            print("  - Safety constraints & build/lint/test verification before replying")
            if prompt_yes_no(
                f"Also add Agent Workflow (WORKING PROTOCOL) to {instructions_path.name}?",
                default=True,
            ):
                do_workflow = True
            else:
                decline_workflow = True

    if do_controller:
        res = install_controller_block(instructions_path)
        print(f"controller ({res}) at top of: {instructions_path}")

    if do_workflow:
        wf_res = install_workflow_block(instructions_path)
        print(f"workflow ({wf_res}) in: {instructions_path}")
    elif decline_workflow:
        save_json_state(WORKFLOW_STATE_REL, {"declined": True})
        print(f"workflow: skipped (recorded in {WORKFLOW_STATE_REL})")

    if args.skill:
        data, project_path = ensure_project_skills(agent, scope, args.skill)
        print(f"project file: {project_path} (skills: {', '.join(data['skills'])})")
        print("next: run `sync` to install the listed skills")


def cmd_sync(args):
    if not (Path.cwd() / PROJECT_FILE).exists():
        print(f"no {PROJECT_FILE} in current project; nothing to sync")
        return
    project, _ = load_project_file()
    names = project.get("skills", [])
    if not names:
        print(f"no skills listed in {PROJECT_FILE}; nothing to sync")
        return
    catalog = load_catalog()
    agent = project.get("agent", "kilo")
    root = AGENT_TARGETS[agent][project.get("scope", "project")]
    dep_mode = "skip" if args.no_deps else ("plan" if args.plan else "run")
    update_gitignore_block(agent)
    for name in names:
        skill = find_skill(catalog, name)
        if skill.get("builtin") and skill["name"] == "agent-workflow":
            inst = resolve_instructions_path()
            res = install_workflow_block(inst, force=args.force)
            print(f"agent-workflow (built-in): {res} ({inst})")
            continue
        check_agent_support(skill, agent)
        install_skill(skill, root, force=args.force, dep_mode=dep_mode, yes=args.yes)


def cmd_add(args):
    catalog = load_catalog()
    skill = find_skill(catalog, args.name)
    project, _ = ensure_project_skills(args.agent or "kilo", "project", [args.name])
    print(f"added '{args.name}' to {PROJECT_FILE}")
    if skill.get("builtin") and skill["name"] == "agent-workflow":
        inst = resolve_instructions_path()
        res = install_workflow_block(inst, force=args.force)
        print(f"agent-workflow (built-in): {res} ({inst})")
        return
    agent = project.get("agent", "kilo")
    check_agent_support(skill, agent)
    root = AGENT_TARGETS[agent][project.get("scope", "project")]
    install_skill(
        skill, root, force=args.force, dep_mode="skip" if args.no_deps else "run", yes=args.yes
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        prog="foxdim-skills",
        description="FOXDIM Agent Skill Manager - install catalog skills and manage two-tier AGENTS.md onboarding.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_target_flags(p):
        p.add_argument(
            "--agent",
            choices=sorted(AGENT_TARGETS),
            default=None,
            help="target agent (install default: first target declared by the skill)",
        )
        p.add_argument(
            "--scope",
            choices=("global", "project"),
            default="global",
            help="install scope (default: global)",
        )
        p.add_argument(
            "--project",
            action="store_true",
            help="use agent/scope from foxdim.project.json",
        )
        p.add_argument(
            "--path",
            default=None,
            help="explicit skills directory (overrides --agent/--scope/--project)",
        )

    p = sub.add_parser("list", help="list all catalog skills")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="search catalog by keyword")
    p.add_argument("query")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("info", help="show full catalog entry for a skill")
    p.add_argument("name")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("install", help="install a skill from the catalog")
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="replace existing directory")
    p.add_argument("--no-deps", action="store_true", help="skip dependency setup")
    p.add_argument("--yes", action="store_true", help="auto-approve dependency steps")
    add_target_flags(p)
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("update", help="git pull installed skill(s)")
    p.add_argument("name", nargs="?")
    p.add_argument("--all", action="store_true")
    p.add_argument("--yes", action="store_true", help="auto-approve dependency steps")
    p.add_argument("--no-deps", action="store_true", help="skip dependency re-check")
    add_target_flags(p)
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("remove", help="remove an installed skill")
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="delete even if not a git checkout")
    add_target_flags(p)
    p.set_defaults(func=cmd_remove)

    p = sub.add_parser("installed", help="list skills installed in a target directory")
    p.add_argument("--json", action="store_true")
    add_target_flags(p)
    p.set_defaults(func=cmd_installed)

    p = sub.add_parser("check", help="validate catalog and show target directories")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("deps", help="show/install/repair a skill's dependencies")
    p.add_argument("name", nargs="?")
    p.add_argument("--dry-run", action="store_true", help="only print the dependency plan")
    p.add_argument("--yes", action="store_true", help="auto-approve dependency steps")
    add_target_flags(p)
    p.set_defaults(func=cmd_deps)

    p = sub.add_parser("doctor", help="check installed skills and their dependencies")
    p.add_argument("name", nargs="?")
    p.add_argument("--json", action="store_true")
    add_target_flags(p)
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("status", help="show AGENTS.md controller/workflow onboarding status")
    p.add_argument("--file", default=None, help="instructions filename (default: AGENTS.md)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("workflow", help="manage built-in Agent Workflow (WORKING PROTOCOL) in AGENTS.md")
    p.add_argument("action", choices=("install", "remove", "decline", "status"))
    p.add_argument("--file", default=None, help="instructions filename (default: AGENTS.md)")
    p.add_argument("--force", action="store_true", help="refresh existing workflow block")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_workflow)

    p = sub.add_parser("init", help="set up AGENTS.md Skill Manager Controller and optional Agent Workflow")
    p.add_argument("--agent", choices=sorted(AGENT_TARGETS), default=None)
    p.add_argument("--scope", choices=("global", "project"), default=None)
    p.add_argument("--file", default=None, help="instructions filename (default: AGENTS.md)")
    p.add_argument("--controller", action="store_true", help="prepend/update Skill Manager Controller at top of AGENTS.md")
    p.add_argument("--workflow", action="store_true", help="also install Agent Workflow (WORKING PROTOCOL) into AGENTS.md")
    p.add_argument("--no-workflow", action="store_true", help="skip Agent Workflow and record declined state")
    p.add_argument("--decline", action="store_true", help="record declined state without modifying AGENTS.md")
    p.add_argument("--remove", action="store_true", help="remove Skill Manager Controller from AGENTS.md")
    p.add_argument("--all", action="store_true", help="with --remove, also remove Agent Workflow from AGENTS.md")
    p.add_argument("--yes", action="store_true", help="non-interactive: install Controller + Workflow")
    p.add_argument("--skill", action="append", default=[], help="pin project skill in foxdim.project.json (repeatable)")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("sync", help="install/update all skills listed in foxdim.project.json")
    p.add_argument("--plan", action="store_true", help="show dependency plans without running")
    p.add_argument("--no-deps", action="store_true", help="skip dependency setup")
    p.add_argument("--yes", action="store_true", help="auto-approve dependency steps")
    p.add_argument("--force", action="store_true", help="replace existing directories")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("add", help="add a skill to foxdim.project.json and install it")
    p.add_argument("name")
    p.add_argument("--agent", choices=sorted(AGENT_TARGETS), default=None)
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-deps", action="store_true")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_add)

    return parser


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()