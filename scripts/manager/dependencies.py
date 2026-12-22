"""Skill dependencies (skill.deps.json): validated plans, gated execution, passive doctor checks."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .core import (ALLOWED_DEP_PROGRAMS, DEPS_FILE, PROJECT_FILE, SKILL_NAME_RE, emit_json, fail,
                   load_catalog, load_manifest, load_project_file, now_iso,
                   resolve_project_file, resolve_root, safe_target, save_manifest)

VALID_OS = {"windows", "darwin", "linux"}


def current_os():
    if sys.platform == "win32" or sys.platform.startswith("cygwin"):
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def venv_python(target):
    if sys.platform == "win32":
        return Path(target) / ".venv" / "Scripts" / "python.exe"
    return Path(target) / ".venv" / "bin" / "python"


def validate_deps(data, where):
    if not isinstance(data, dict):
        fail(f"{DEPS_FILE} in {where} must be a JSON object")
    bins = data.get("bins", [])
    if not isinstance(bins, list):
        fail(f"{DEPS_FILE} in {where}: 'bins' must be a list")
    for entry in bins:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
            fail(f"{DEPS_FILE} in {where}: each 'bins' entry needs a non-empty 'name': {entry!r}")
        minimum = entry.get("min")
        if minimum is not None and not isinstance(minimum, str):
            fail(f"{DEPS_FILE} in {where}: bin '{entry['name']}' has a non-string 'min'")
        check = entry.get("check")
        if check is not None and (not isinstance(check, list) or not all(isinstance(a, str) for a in check)):
            fail(f"{DEPS_FILE} in {where}: bin '{entry['name']}' has an invalid 'check' argv list")
    for section in ("python", "npm"):
        cfg = data.get(section, {})
        if not isinstance(cfg, dict):
            fail(f"{DEPS_FILE} in {where}: '{section}' must be an object")
        packages = cfg.get("packages", [])
        if not isinstance(packages, list) or not all(isinstance(p, str) and p.strip() for p in packages):
            fail(f"{DEPS_FILE} in {where}: '{section}.packages' must be a list of non-empty strings")
        if section == "python":
            if "venv" in cfg and not isinstance(cfg["venv"], bool):
                fail(f"{DEPS_FILE} in {where}: 'python.venv' must be a boolean")
            requirements = cfg.get("requirements")
            if requirements is not None and (not isinstance(requirements, str) or not requirements.strip()):
                fail(f"{DEPS_FILE} in {where}: 'python.requirements' must be a non-empty string")
    steps = data.get("postInstall", [])
    if not isinstance(steps, list):
        fail(f"{DEPS_FILE} in {where}: 'postInstall' must be a list")
    for step in steps:
        if not isinstance(step, dict):
            fail(f"{DEPS_FILE} in {where}: each 'postInstall' entry must be an object: {step!r}")
        step_id = step.get("id", "post-install")
        for field in ("id", "description"):
            if field in step and not isinstance(step[field], str):
                fail(f"{DEPS_FILE} in {where}: post-install '{step_id}' has a non-string '{field}'")
        if "optional" in step and not isinstance(step["optional"], bool):
            fail(f"{DEPS_FILE} in {where}: post-install '{step_id}' has a non-boolean 'optional'")
        os_filter = step.get("os")
        if os_filter is not None:
            if not isinstance(os_filter, list) or any(not isinstance(value, str) or value not in VALID_OS for value in os_filter):
                fail(f"{DEPS_FILE} in {where}: post-install '{step_id}' has an invalid 'os' filter "
                     f"(use any of: {', '.join(sorted(VALID_OS))})")
        for field in ("run", "check"):
            argv = step.get(field)
            if argv is not None and (not isinstance(argv, list) or not all(isinstance(a, str) for a in argv)):
                fail(f"{DEPS_FILE} in {where}: post-install '{step_id}' has an invalid '{field}' argv list")
        run = step.get("run") or []
        if run:
            program = run[0]
            if program != "{python}" and program not in ALLOWED_DEP_PROGRAMS:
                fail(f"post-install step '{step_id}' uses disallowed program '{program}'; "
                     f"allowed: {', '.join(sorted(ALLOWED_DEP_PROGRAMS))} or {{python}} (exact names only)")


def load_deps(target):
    path = Path(target) / DEPS_FILE
    if path.is_symlink():
        fail(f"refusing redirected dependency manifest: {path}")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        fail(f"invalid {DEPS_FILE} in {target}: {exc}")
    validate_deps(data, target)
    requirements = data.get("python", {}).get("requirements")
    if requirements and not (path.parent / requirements).resolve().is_relative_to(path.parent.resolve()):
        fail("requirements file must stay within the skill directory")
    return data


def wants_venv(deps):
    cfg = deps.get("python") or {}
    if "venv" in cfg:
        return bool(cfg["venv"])
    return bool(cfg.get("packages") or cfg.get("requirements"))


def uses_python(deps):
    cfg = deps.get("python") or {}
    return bool(cfg.get("packages") or cfg.get("requirements"))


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


def npm_package_name(spec):
    if spec.startswith("@"):
        return "@" + spec[1:].split("@", 1)[0]
    return spec.split("@", 1)[0]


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
    target = Path(target)
    steps = []
    py = deps.get("python") or {}
    npm = deps.get("npm") or {}
    use_venv = wants_venv(deps)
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
        run = step.get("run") or []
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


def print_dep_plan(name, plan, preview=False):
    label = "planned dependency steps" if preview else "dependency steps"
    print(f"{label} for '{name}' ({len(plan)}):")
    for i, step in enumerate(plan, 1):
        suffix = " [optional]" if step.get("optional") else ""
        print(f"  {i}. [{step['id']}] {step['description']}{suffix}")
        if step.get("cwd"):
            print(f"     cwd: {step['cwd']}")
        print(f"     argv: {json.dumps(step['argv'], ensure_ascii=False)}")


def preview_deps(name, source, target):
    """Load skill.deps.json from a temporary checkout but render the plan for the eventual target."""
    deps = load_deps(source)
    if deps is None:
        print(f"{name}: no {DEPS_FILE} in revision - no dependency steps")
        return "none"
    plan = build_dep_plan(target, deps)
    if not plan:
        print(f"{name}: dependency steps filtered out for this OS - nothing to do")
        return "none"
    print_dep_plan(name, plan, preview=True)
    return "planned"


def deps_prereq_missing(deps):
    missing = []

    def add(name):
        if name and name not in missing:
            missing.append(name)

    for bin_entry in deps.get("bins", []):
        name = bin_entry.get("name")
        if not shutil.which(name or ""):
            add(name)
    if uses_python(deps) and not Path(sys.executable).exists():
        add("python")
    if (deps.get("npm") or {}).get("packages") and not shutil.which("npm"):
        add("npm")
    for step in deps.get("postInstall", []):
        if step.get("optional") or (step.get("os") and current_os() not in step["os"]):
            continue
        run = step.get("run") or []
        if not run:
            continue
        program = run[0]
        if program == "{python}":
            continue
        if program not in ALLOWED_DEP_PROGRAMS:
            fail(f"post-install step '{step.get('id', '?')}' uses disallowed program '{program}'; "
                 f"allowed: {', '.join(sorted(ALLOWED_DEP_PROGRAMS))} or {{python}} (exact names only)")
        if not shutil.which(program):
            add(program)
    return missing


def run_dep_step(step):
    print(f"  -> [{step['id']}] {step['description']}")
    print(f"     $ {' '.join(step['argv'])}")
    try:
        result = subprocess.run(step["argv"], cwd=step.get("cwd"), stdin=subprocess.DEVNULL)
        code = result.returncode
    except FileNotFoundError:
        code = 127
        print(f"     warning: command not found: {step['argv'][0]}")
    except OSError as exc:
        code = 1
        print(f"     warning: could not run step: {exc}")
    if code != 0:
        if step.get("optional"):
            print(f"     warning: optional step failed (exit {code})")
            return
        fail(f"dependency step '{step['id']}' failed (exit {code})")


def handle_dep_setup(name, target, dep_mode, yes):
    deps = load_deps(target)
    if deps is None:
        return None
    plan = build_dep_plan(target, deps)
    if not plan:
        print(f"{name}: no dependency steps apply here - nothing to do")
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
            f"install them first, then run: agent-skill-manager deps {name}"
        )
    if not yes:
        try:
            if not sys.stdin.isatty():
                raise EOFError
            answer = input(f"run {len(plan)} dependency step(s)? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            fail(
                "dependency steps need approval; re-run with --yes "
                "(or --dry-run to only show them)"
            )
        if answer not in ("y", "yes", "e", "evet"):
            print("  (dependency steps cancelled; repair later with the deps command)")
            return "cancelled"
    for step in plan:
        run_dep_step(step)
    return "installed"


def deps_passive_issues(target, deps):
    """No skill code, venv creation or arbitrary subprocesses; only PATH lookups and file checks."""
    target = Path(target)
    issues = []
    for bin_entry in deps.get("bins", []):
        name = bin_entry.get("name")
        if not name:
            continue
        if not shutil.which(name):
            issues.append(f"missing program: {name}")
    if wants_venv(deps):
        if not venv_python(target).exists():
            issues.append("Python venv not created")
    for pkg in (deps.get("npm") or {}).get("packages", []):
        name = npm_package_name(pkg)
        if not (target / "node_modules" / name).exists():
            issues.append(f"npm package not installed: {name}")
    return issues


def deep_check_commands(target, deps):
    """Exact argv of every check doctor --deep would run. Never executed by this function."""
    target = Path(target)
    checks = []
    use_venv = wants_venv(deps)
    run_py = str(venv_python(target)) if use_venv else sys.executable
    for bin_entry in deps.get("bins", []):
        name = bin_entry.get("name")
        if not name:
            continue
        check = bin_entry.get("check") or [name, "--version"]
        checks.append({"description": f"version check for '{name}'", "argv": list(check), "min": bin_entry.get("min")})
    py = deps.get("python") or {}
    if py.get("packages") and (not use_venv or venv_python(target).exists()):
        for pkg in py["packages"]:
            name = re.split(r"[<>=!~\[ ;]", pkg, 1)[0]
            checks.append(
                {
                    "description": f"python package '{name}'",
                    "argv": [run_py, "-m", "pip", "show", name],
                }
            )
    for step in deps.get("postInstall", []):
        check = step.get("check")
        if not check:
            continue
        os_filter = step.get("os")
        if os_filter and current_os() not in os_filter:
            continue
        checks.append(
            {
                "description": f"post-install check '{step.get('id', 'check')}'",
                "argv": expand_dep_args(check, target, run_py),
                "cwd": str(target),
            }
        )
    return checks


def run_deep_check(check):
    """Return an issue string when a deep check fails; never crash on a missing command."""
    try:
        result = subprocess.run(
            check["argv"],
            cwd=check.get("cwd"),
            capture_output=True,
            timeout=120,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return f"deep check failed: command not found: {check['argv'][0]}"
    except subprocess.TimeoutExpired:
        return f"deep check timed out: {check['description']}"
    except OSError as exc:
        return f"deep check could not run ({check['description']}): {exc}"
    if result.returncode != 0:
        return f"deep check failed: {check['description']} (exit {result.returncode})"
    if check.get("min"):
        found = parse_version((result.stdout + result.stderr).decode("utf-8", "replace"))
        minimum = parse_version(check["min"])
        if not found or not minimum or not version_at_least(found, minimum):
            return f"{check['description']}: expected >= {check['min']}"
    return None


def git_head(target):
    """Trusted git read only; returns None instead of crashing when HEAD is unavailable."""
    if shutil.which("git") is None or not (Path(target) / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(target),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def selected_project_skills(args):
    names = load_project_file()[0]["skills"]
    if args.name and args.name not in names:
        fail(f"{args.name} is not listed in this project")
    return [args.name] if args.name else names


def cmd_deps(args):
    if getattr(args, "project", False):
        proj_path = resolve_project_file()
        if not proj_path.exists():
            print(f"no {PROJECT_FILE} in current project; nothing to check")
            return
        names = selected_project_skills(args)
        if not names:
            print(f"no skills listed in {proj_path.name}")
            return
    else:
        if not args.name:
            fail("provide a skill name or use --project")
        names = [args.name]
    root = resolve_root(args)
    catalog_by_name = {s["name"]: s for s in load_catalog()}
    mode = "plan" if args.dry_run else "run"
    for name in names:
        if name == "agent-workflow" or catalog_by_name.get(name, {}).get("builtin"):
            print(f"{name}: built-in tier - no external dependencies")
            continue
        target = safe_target(root, name)
        if not target.is_dir():
            fail(f"'{name}' is not installed in {root}")
        if load_deps(target) is None:
            print(f"{name}: no {DEPS_FILE} - nothing to do")
            continue
        state = handle_dep_setup(name, target, mode, args.yes)
        if state == "installed":
            manifest = load_manifest(root)
            entry = manifest["skills"].get(name)
            if entry is not None:
                entry["deps"] = "installed"
                entry["updatedAt"] = now_iso()
                save_manifest(root, manifest)


def cmd_doctor(args):
    from .catalog import source_matches
    if args.project and not resolve_project_file().exists():
        return emit_json({}) if args.json else print(f"no {PROJECT_FILE} in current project")
    root = resolve_root(args)
    manifest = load_manifest(root)
    catalog_by_name = {s["name"]: s for s in load_catalog()}
    deep = bool(getattr(args, "deep", False))
    if getattr(args, "project", False):
        from .project import load_lock
        names = selected_project_skills(args)
        lock = load_lock()
    elif args.name:
        names = [args.name]
        lock = {}
    else:
        names = set(manifest["skills"])
        if root.is_dir():
            names.update(p.name for p in root.iterdir() if not p.is_symlink() and SKILL_NAME_RE.fullmatch(p.name)
                         and (p / "SKILL.md").is_file())
        names = sorted(names)
        lock = {}

    results = {}
    failures = 0
    for name in names:
        issues = []
        deep_checks = []
        cat_skill = catalog_by_name.get(name, {})
        if name == "agent-workflow" or cat_skill.get("builtin"):
            from .onboarding import has_workflow, resolve_instructions_path
            inst_path = resolve_instructions_path()
            text = inst_path.read_text(encoding="utf-8-sig") if inst_path.exists() else ""
            issues = [] if has_workflow(text) else [f"WORKING PROTOCOL not installed in {inst_path}"]
        else:
            target = safe_target(root, name)
            if not target.is_dir():
                issues = [f"not installed at {target}"]
            else:
                deps = load_deps(target)
                if not (target / "SKILL.md").is_file():
                    issues.append("missing SKILL.md")
                locked = lock.get(name)
                if locked:
                    head = git_head(target)
                    if not head or head != locked["commit"].lower():
                        issues.append(f"installed commit {(head or 'unknown')[:12]} does not match lock {locked['commit'][:12]}")
                    if cat_skill and not source_matches(locked, cat_skill):
                        issues.append("catalog source differs from lock")
                if deps:
                    issues.extend(deps_passive_issues(target, deps))
                    if deep:
                        deep_checks = deep_check_commands(target, deps)
                        if args.yes:
                            for check in deep_checks:
                                issue = run_deep_check(check)
                                if issue:
                                    issues.append(issue)
        status = "ok" if not issues else "problems"
        if issues:
            failures += 1
        results[name] = {"status": status, "issues": issues}
        if deep:
            results[name]["deepChecks"] = [check["argv"] for check in deep_checks]
        if args.json:
            continue
        print(f"{name}: {status}")
        for issue in issues:
            print(f"  - {issue}")
        if deep:
            if args.yes:
                print(f"  deep checks executed: {len(deep_checks)}")
            else:
                print(f"  deep checks (preview only; re-run with --deep --yes to execute): {len(deep_checks)}")
                for check in deep_checks:
                    print(f"    argv: {json.dumps(check['argv'], ensure_ascii=False)}")

    if args.json:
        emit_json(results)
    if failures:
        print(
            f"\n{failures} skill(s) with problems; repair with: agent-skill-manager deps <name>",
            file=sys.stderr,
        )
        sys.exit(1)
