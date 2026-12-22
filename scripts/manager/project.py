"""Project skill pinning state (skills.project.json) and .gitignore hygiene."""

import re
from datetime import date
from pathlib import Path

from . import core
from .catalog import check_agent_support, find_skill, source_matches
from .core import (COMMIT_RE, fail, load_catalog, load_manifest, load_project_file,
                   read_json, resolve_project_file, safe_target, save_project_file,
                   target_dir_for, validate_name, write_json, write_text)

GITIGNORE_START = "# agent-skill-manager:begin"
GITIGNORE_END = "# agent-skill-manager:end"


def project_names():
    return [name for name in load_project_file()[0]["skills"] if name != "agent-workflow"]


def lock_document():
    path = Path.cwd() / "skills.lock.json"
    doc = read_json(path) if path.exists() else {"schemaVersion": 1, "skills": {}}
    if doc.get("schemaVersion") != 1 or not isinstance(doc.get("skills"), dict):
        fail("invalid skills.lock.json")
    selected = doc
    if core.PROFILE:
        profiles = doc.setdefault("profiles", {})
        if not isinstance(profiles, dict):
            fail("invalid lock profiles")
        selected = profiles.setdefault(core.PROFILE, {"skills": {}})
        if not isinstance(selected, dict) or not isinstance(selected.get("skills"), dict):
            fail(f"invalid lock profile {core.PROFILE}")
    for name, entry in selected["skills"].items():
        validate_name(name)
        if not isinstance(entry, dict):
            fail(f"invalid lock for {name}")
        sha = entry.get("commit")
        if not isinstance(sha, str) or len(sha) not in (40, 64) or not COMMIT_RE.fullmatch(sha):
            fail(f"lock must contain a full commit SHA for {name}")
        if not entry.get("repo") or entry.get("policy") not in ("branch", "catalog", "explicit"):
            fail(f"invalid lock source or pin policy for {name}")
    return path, doc, selected["skills"]


def load_lock():
    return lock_document()[2]


def lock_entry(skill, sha, policy):
    entry = {"repo": skill["repo"], "branch": skill.get("branch", "main"), "commit": sha, "policy": policy}
    if skill.get("install", {}).get("subdir"):
        entry["subdir"] = skill["install"]["subdir"]
    return entry


def record_lock(skill, sha, policy):
    path, doc, entries = lock_document()
    entries[skill["name"]] = lock_entry(skill, sha, policy)
    write_json(path, doc)


def forget_skill(name):
    data, path = load_project_file()
    lock_path, doc, entries = lock_document()
    data["skills"].remove(name)
    save_project_file(path, data)
    if entries.pop(name, None):
        write_json(lock_path, doc)


def update_gitignore_block():
    gitignore = Path.cwd() / ".gitignore"
    if not (Path.cwd() / ".git").exists() and not gitignore.exists():
        return
    lines = [
        GITIGNORE_START,
        ".agents/skills/",
        ".agents/skill-manager.json",
        ".agents/agent-workflow.json",
    ]
    lines += [".claude/skills/", ".hermes/skills/", core.MANIFEST_NAME, GITIGNORE_END]
    block = "\n".join(lines)
    text = gitignore.read_text(encoding="utf-8-sig") if gitignore.exists() else ""
    if GITIGNORE_START in text and GITIGNORE_END in text:
        pattern = re.escape(GITIGNORE_START) + r".*?" + re.escape(GITIGNORE_END)
        updated = re.sub(pattern, block, text, flags=re.DOTALL)
    else:
        prefix = text.rstrip() + "\n\n" if text.strip() else ""
        updated = prefix + block + "\n"
    if text != updated:
        write_text(gitignore, updated)


def project_for_add(agent, scope):
    path = resolve_project_file()
    if path.exists():
        doc = read_json(path)
        if not isinstance(doc.get("profiles", {}), dict):
            fail("invalid project profiles")
        if not core.PROFILE or core.PROFILE in doc.get("profiles", {}):
            return load_project_file()[0]
    return {"agent": agent, "scope": scope, "skills": []}


def ensure_project_skills(agent, scope, skill_names):
    data = project_for_add(agent, scope)
    for name in skill_names:
        validate_name(name)
        if name not in data["skills"]:
            data["skills"].append(name)
    path = resolve_project_file()
    save_project_file(path, data)
    update_gitignore_block()
    return data, path


def cmd_add(args):
    from .installer import install_skill
    if args.name == "agent-workflow":
        from .onboarding import install_workflow_block, resolve_instructions_path
        print("agent-workflow:", install_workflow_block(resolve_instructions_path(), force=args.force))
        return
    skill = find_skill(load_catalog(), args.name)
    project = project_for_add(args.agent or "kilo", "project")
    agent = project.get("agent", "kilo")
    if args.agent and agent != args.agent:
        fail(f"project uses {agent}, not {args.agent}; use a separate --profile")
    if project.get("scope") == "global" and not args.yes:
        fail("project selects global skills; explicitly approve this scope with --yes")
    check_agent_support(skill, agent)
    root = target_dir_for(agent, project.get("scope", "project"))
    locked = load_lock().get(args.name, {})
    if locked and not source_matches(locked, skill):
        fail(f"source mismatch between lock and catalog: {args.name}")
    pin = args.commit or locked.get("commit") or skill.get("commit")
    policy = "explicit" if args.commit else locked.get("policy", "catalog")
    sha = install_skill(skill, root, pin=pin, policy=policy, yes=args.yes, no_deps=args.no_deps, force=args.force)
    if sha:
        ensure_project_skills(agent, "project", [args.name])
        record_lock(skill, sha, policy)


def cmd_lock(args):
    from .installer import check_checkout, pin_policy
    project, _ = load_project_file()
    agent = project.get("agent", "kilo")
    root = target_dir_for(agent, project.get("scope", "project"))
    catalog = load_catalog()
    manifest = load_manifest(root)["skills"]
    path, doc, entries = lock_document()
    previous = dict(entries)
    entries.clear()
    for name in project_names():
        skill = find_skill(catalog, name)
        check_agent_support(skill, agent)
        entry = manifest.get(name, {})
        if not source_matches(entry, skill):
            fail(f"{name}: not installed from catalog source; run sync first")
        sha = check_checkout(safe_target(root, name), entry)
        policy = pin_policy(entry)
        if previous.get(name, {}).get("commit", sha) != sha and not args.yes:
            fail(f"{name}: installed commit differs from lock; review and pass --yes to relock")
        entries[name] = lock_entry(skill, sha, policy)
    write_json(path, doc)
    print(f"locked {len(entries)} skill(s) in {path}")


def cmd_sync(args):
    from .installer import check_checkout, install_skill, pin_policy
    if not resolve_project_file().exists():
        if args.frozen:
            fail("missing skills.project.json")
        print("nothing to sync: no skills.project.json")
        return
    project, _ = load_project_file()
    names = project_names()
    agent = project.get("agent", "kilo")
    scope = project.get("scope", "project")
    if scope == "global" and not (args.plan or args.yes):
        fail("project requests global changes; review sync --plan and explicitly approve with --yes")
    root = target_dir_for(agent, scope)
    path, doc, entries = lock_document()
    if args.frozen and (not path.exists() or set(entries) != set(names)):
        fail("frozen sync requires a complete matching skills.lock.json")
    catalog = load_catalog()
    manifest = load_manifest(root)["skills"]
    jobs = []
    for name in names:
        skill = find_skill(catalog, name)
        check_agent_support(skill, agent)
        locked = entries.get(name, {})
        if locked and not source_matches(locked, skill):
            fail(f"source mismatch between lock and catalog: {name}")
        entry = manifest.get(name, {})
        policy = locked.get("policy", pin_policy(entry))
        pin = locked.get("commit") or entry.get("pinnedCommit") or skill.get("commit")
        target = safe_target(root, name)
        if target.exists():
            check_checkout(target, entry)
        jobs.append((skill, pin, policy))
    for skill, pin, policy in jobs:
        sha = install_skill(skill, root, pin=pin, policy=policy, preview=args.plan,
                            no_deps=args.no_deps, yes=args.yes, force=args.force)
        if not sha:
            fail(f"sync cancelled: {skill['name']}")
        if not (args.plan or args.frozen):
            entries[skill["name"]] = lock_entry(skill, sha, policy)
    if "agent-workflow" in project["skills"]:
        if args.plan:
            print("agent-workflow: would install WORKING PROTOCOL in AGENTS.md")
        else:
            from .onboarding import install_workflow_block, resolve_instructions_path
            print("agent-workflow:", install_workflow_block(resolve_instructions_path(), force=args.force))
    if not args.plan:
        if not args.frozen:
            for stale in set(entries) - set(names):
                del entries[stale]
            write_json(path, doc)
        update_gitignore_block()


def cmd_archive(args):
    """Move complete older dated sections only. Never split a day's notes."""
    memory = Path.cwd() / ".agent-docs"
    path = memory / "CHANGE.md"
    archive = memory / "archive"
    if memory.resolve() != memory or archive.resolve() != archive or path.is_symlink():
        fail("refusing redirected project memory")
    if not path.is_file():
        print("no CHANGE.md to archive")
        return
    text = path.read_bytes().decode("utf-8")
    dated = list(re.finditer(r"^## (\d{4}-\d{2}-\d{2})[ \t]*\r?$", text, re.M))
    if len(dated) != len(re.findall(r"^##\s", text, re.M)) or re.search(r"^\s*(```|~~~)", text, re.M):
        fail("unsupported CHANGE.md structure; archive these notes manually")
    if len(dated) < 2:
        print("nothing to archive")
        return
    sections = {}
    for i, match in enumerate(dated):
        day = match[1]
        date.fromisoformat(day)
        if day in sections:
            fail(f"duplicate date heading {day}; combine sections before archiving")
        end = dated[i + 1].start() if i + 1 < len(dated) else len(text)
        sections[day] = text[match.start():end]
    count = 0
    old = []
    for day in sorted(sections, reverse=True):
        if count >= args.keep:
            old.append(day)
        count += max(1, len(re.findall(r"^[-*] ", sections[day], re.M)))
    if not old:
        print("nothing to archive")
        return
    for day in old:
        dest = archive / f"{day}.md"
        if dest.is_symlink() or (dest.exists() and dest.read_bytes() != sections[day].encode()):
            fail(f"refusing to overwrite different notes at {dest}")
        print(f"{'archive' if args.yes else 'would archive'} {day} -> {dest}")
    if args.yes:
        for day in old:
            write_text(archive / f"{day}.md", sections.pop(day))
        write_text(path, text[:dated[0].start()] + "".join(sections.values()))
