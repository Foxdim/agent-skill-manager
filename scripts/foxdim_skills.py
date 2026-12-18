#!/usr/bin/env python3
"""FOXDIM Agent Skill Manager - browse, install, update and remove catalog skills."""

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "catalog" / "skills.json"
MANIFEST_NAME = ".foxdim-skills.json"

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


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def load_catalog():
    if not CATALOG_PATH.exists():
        fail(f"catalog not found: {CATALOG_PATH}")
    try:
        data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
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


def resolve_root(args, default_agent=None):
    if getattr(args, "path", None):
        return Path(args.path).expanduser().resolve()
    agent = getattr(args, "agent", None) or default_agent or "kilo"
    if agent not in AGENT_TARGETS:
        known = ", ".join(AGENT_TARGETS)
        fail(f"unknown agent '{agent}' (known agents: {known})")
    scope = getattr(args, "scope", "global")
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
            data = json.loads(path.read_text(encoding="utf-8"))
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
    print(f"{skill['name']:<28} [{skill.get('category', '-')}]")
    print(f"  {skill.get('summary', '')}")


def cmd_list(args):
    catalog = load_catalog()
    if not catalog:
        print("catalog is empty")
        return
    print(f"{len(catalog)} skill(s) in catalog:\n")
    for skill in catalog:
        print_skill_line(skill)


def cmd_search(args):
    catalog = load_catalog()
    matches = [s for s in catalog if skill_matches(s, args.query)]
    if not matches:
        print(f"no skills match '{args.query}'")
        return
    print(f"{len(matches)} match(es) for '{args.query}':\n")
    for skill in matches:
        print_skill_line(skill)


def cmd_info(args):
    skill = find_skill(load_catalog(), args.name)
    print(json.dumps(skill, indent=2, ensure_ascii=False))


def cmd_install(args):
    if not git_available():
        fail("git is required but was not found in PATH")
    skill = find_skill(load_catalog(), args.name)
    targets = skill_targets(skill)
    agent = args.agent or (targets[0] if targets else "kilo")
    if not args.path and targets and agent not in targets:
        supported = ", ".join(targets)
        fail(
            f"skill '{skill['name']}' does not declare agent '{agent}'\n"
            f"supported targets: {supported} (or use --path to override)"
        )
    root = resolve_root(args, default_agent=agent)
    target = root / skill["name"]
    manifest = load_manifest(root)
    branch = skill.get("branch", "main")

    if target.exists() and not args.force:
        if (target / ".git").exists():
            print(f"'{target}' already exists, pulling latest instead of re-cloning")
            run_git(["pull", "--ff-only"], cwd=str(target))
        else:
            fail(
                f"path exists but is not a git checkout: {target}\n"
                "use --force to replace it"
            )
    elif target.exists() and args.force:
        if (target / ".git").exists():
            print(f"force update: pulling latest in {target}")
            run_git(["pull", "--ff-only"], cwd=str(target))
        else:
            print(f"force replace: removing {target}")
            remove_tree(target)
            run_git(["clone", "--branch", branch, skill["repo"], str(target)])
    else:
        root.mkdir(parents=True, exist_ok=True)
        print(f"cloning {skill['repo']} -> {target}")
        run_git(["clone", "--branch", branch, skill["repo"], str(target)])

    verify = skill.get("install", {}).get("verify")
    if verify and not (target / verify).exists():
        print(f"warning: expected '{verify}' not found inside {target}")

    entry = manifest["skills"].get(skill["name"], {})
    entry.update(
        {
            "repo": skill["repo"],
            "branch": branch,
            "version": skill.get("version"),
            "installedAt": entry.get("installedAt")
            or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    manifest["skills"][skill["name"]] = entry
    save_manifest(root, manifest)
    print(f"installed: {skill['name']} -> {target}")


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


def cmd_update(args):
    if not git_available():
        fail("git is required but was not found in PATH")
    catalog = load_catalog()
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
        entry = manifest["skills"].setdefault(name, {})
        entry.update(
            {
                "repo": entry.get("repo"),
                "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
    save_manifest(root, manifest)


def cmd_remove(args):
    root = resolve_root(args)
    manifest = load_manifest(root)
    target = root / args.name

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
        print(f"no skills installed (directory does not exist: {root})")
        return

    catalog_names = {s["name"] for s in load_catalog()}
    entries = dict(manifest["skills"])
    for child in sorted(root.iterdir()):
        if child.is_dir() and child.name not in entries:
            entries[child.name] = {"repo": None, "managed": False}

    if not entries:
        print(f"no skills installed in {root}")
        return

    print(f"skills in {root}:\n")
    for name, entry in entries.items():
        managed = "managed" if name in manifest["skills"] else "manual"
        in_catalog = "" if name in catalog_names else " (not in catalog)"
        version = entry.get("version")
        version_text = f" v{version}" if version else ""
        print(f"{name:<28} [{managed}]{version_text}{in_catalog}")


def cmd_check(args):
    catalog = load_catalog()
    print(f"catalog OK: {CATALOG_PATH}")
    print(f"{len(catalog)} skill(s) defined")
    if not git_available():
        print("warning: git not found in PATH; install/update will not work")
    for agent, targets in AGENT_TARGETS.items():
        for scope, root in targets.items():
            print(f"agent '{agent}' {scope}: {root}")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="foxdim-skills",
        description="FOXDIM Agent Skill Manager - install catalog skills into agent skill directories.",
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
            "--path",
            default=None,
            help="explicit skills directory (overrides --agent/--scope)",
        )

    p = sub.add_parser("list", help="list all catalog skills")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="search catalog by keyword")
    p.add_argument("query")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("info", help="show full catalog entry for a skill")
    p.add_argument("name")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("install", help="install a skill from the catalog")
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="replace existing directory")
    add_target_flags(p)
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("update", help="git pull installed skill(s)")
    p.add_argument("name", nargs="?")
    p.add_argument("--all", action="store_true")
    add_target_flags(p)
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("remove", help="remove an installed skill")
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="delete even if not a git checkout")
    add_target_flags(p)
    p.set_defaults(func=cmd_remove)

    p = sub.add_parser("installed", help="list skills installed in a target directory")
    add_target_flags(p)
    p.set_defaults(func=cmd_installed)

    p = sub.add_parser("check", help="validate catalog and show target directories")
    p.set_defaults(func=cmd_check)

    return parser


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()