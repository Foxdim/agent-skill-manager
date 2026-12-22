"""Local catalog merging and read-only discovery."""

import os
import re
import shutil
from pathlib import Path

from . import core
from .core import (AGENT_TARGETS, COMMIT_RE, REPO_ROOT, TEMPLATES_DIR, emit_json,
                   fail, load_manifest, read_json, resolve_root, validate_name)


def read_catalogs(strict=False):
    default = REPO_ROOT / "catalog/skills.json"
    paths = [Path(os.environ.get("AGENT_SKILL_MANAGER_CATALOG") or default), *core.CATALOGS]
    skills = {}
    for path in paths:
        data = read_json(path)
        if not isinstance(data.get("skills"), list) or (strict and data.get("schemaVersion") != 1):
            fail(f"invalid catalog schema: {path}")
        for skill in data["skills"]:
            if not isinstance(skill, dict):
                fail(f"invalid entry in {path}")
            name = validate_name(skill.get("name"))
            if name in skills or name == "agent-workflow":
                fail(f"duplicate or reserved skill name: {name}")
            for key in ("repo", "summary", "branch"):
                value = skill.get(key, "main" if key == "branch" else None)
                if not isinstance(value, str) or not value.strip() or value.startswith("-") or "\n" in value:
                    fail(f"invalid {key} for {name}")
            if "::" in skill["repo"] or ("://" in skill["repo"] and not skill["repo"].startswith(("https://", "ssh://", "file://"))):
                fail(f"unsupported repository transport for {name}")
            if Path(skill["repo"]).is_absolute():
                skill = {**skill, "repo": Path(skill["repo"]).as_posix()}
            elif ":" not in skill["repo"]:
                skill = {**skill, "repo": (path.parent / skill["repo"]).resolve().as_posix()}
            cfg = skill.get("install", {})
            if not isinstance(cfg, dict):
                fail(f"invalid install configuration for {name}")
            subdir = cfg.get("subdir", "")
            if not isinstance(subdir, str) or (subdir and not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", subdir)):
                fail(f"invalid skill subdirectory for {name}")
            if subdir or "licenseSha256" in skill:
                digest = skill.get("licenseSha256")
                if not skill.get("license") or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
                    fail(f"expected a reviewed license and licenseSha256 for {name}")
            targets = cfg.get("targets", [])
            if not isinstance(targets, list) or any(not isinstance(t, str) or t not in AGENT_TARGETS for t in targets):
                fail(f"invalid agent targets for {name}")
            verify = cfg.get("verify", "SKILL.md")
            if not isinstance(verify, str) or Path(verify).is_absolute() or ".." in Path(verify).parts:
                fail(f"invalid verification path for {name}")
            for key in ("keywords", "domains", "intents", "frameworks", "conflicts", "compatibleWith"):
                values = skill.get(key, [])
                if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
                    fail(f"invalid {key} for {name}")
            priority = skill.get("priority", 0)
            if (skill.get("role", "primary") not in ("primary", "supporting")
                    or type(priority) is not int or not 0 <= priority <= 100):
                fail(f"invalid routing metadata for {name}")
            if name in skill.get("conflicts", []) or set(skill.get("conflicts", [])) & set(skill.get("compatibleWith", [])):
                fail(f"contradictory skill relationships for {name}")
            pin = skill.get("commit")
            if strict and not pin:
                fail(f"{name}: missing required pinned 'commit' SHA")
            if pin is not None and (not isinstance(pin, str) or not COMMIT_RE.fullmatch(pin) or (strict and len(pin) not in (40, 64))):
                fail(f"invalid commit SHA for {name}")
            if strict and not (skill.get("keywords") and targets and cfg.get("verify")):
                fail(f"{name}: keywords, install.verify and install.targets are required")
            skills[name] = skill
    return list(skills.values())


def source_matches(entry, skill):
    return (entry.get("repo") == skill["repo"] and entry.get("branch", "main") == skill.get("branch", "main")
            and entry.get("subdir", "") == skill.get("install", {}).get("subdir", ""))


def find_skill(catalog, name):
    validate_name(name)
    for skill in catalog:
        if skill["name"] == name:
            return skill
    fail(f"skill not found: {name}")


def check_agent_support(skill, agent):
    targets = skill.get("install", {}).get("targets", [])
    if targets and agent not in targets:
        fail(f"{skill['name']} does not support {agent}; supported: {', '.join(targets)}")


def cmd_catalog(args):
    catalog = read_catalogs(getattr(args, "strict", False))
    if args.command == "check":
        if args.strict:
            for file in ("_template.json", "_deps_template.json"):
                read_json(REPO_ROOT / "catalog" / file)
            for file, tokens in (("controller.md", [core.CONTROLLER_START, core.CONTROLLER_END]),
                                 ("agent-workflow.md", [core.WORKFLOW_START, core.WORKFLOW_END, "# WORKING PROTOCOL"])):
                text = (TEMPLATES_DIR / file).read_text(encoding="utf-8-sig")
                for token in tokens:
                    if text.count(token) != 1:
                        fail(f"{file}: expected one {token}")
            print("strict schema & template checks: OK")
        print(f"catalog OK: {len(catalog)} skill(s)")
        if not shutil.which("git"):
            print("warning: git not found")
        for agent, scopes in AGENT_TARGETS.items():
            for scope, path in scopes.items():
                print(f"agent '{agent}' {scope}: {Path.cwd() / path}")
        return
    if args.command == "info":
        return emit_json(find_skill(catalog, args.name))
    if args.command == "installed":
        root = resolve_root(args)
        entries = load_manifest(root)["skills"]
        if root.exists():
            for child in sorted(root.iterdir()):
                if child.is_dir() and not child.is_symlink():
                    entries.setdefault(child.name, {"repo": None, "managed": False})
        if args.json:
            return emit_json(entries)
        for name, entry in entries.items():
            print(f"{name} [{'managed' if entry.get('repo') else 'manual'}] {entry.get('commit', '')} {entry.get('deps', '')}")
        if not entries:
            print(f"no skills installed in {root}")
        return
    if args.command == "search":
        keys = ("name", "title", "summary", "category", "keywords", "domains", "frameworks", "repo", "license")
        catalog = [s for s in catalog if args.query.lower() in " ".join(str(s.get(k, "")) for k in keys).lower()]
    if args.json:
        return emit_json(catalog)
    print(f"{len(catalog)} skill(s)")
    for skill in catalog:
        print(f"{skill['name']:<28} [{skill.get('category', '-')}]\n  {skill['summary']}")
