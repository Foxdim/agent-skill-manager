"""Git operations: inspect in isolation, then apply only the selected revision."""

import hashlib
import os
import shutil
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .core import (COMMIT_RE, emit_json, fail, load_catalog, load_manifest, now_iso,
                   resolve_root, run_git, safe_target, save_manifest, validate_name)
from .catalog import check_agent_support, find_skill, source_matches
from .dependencies import preview_deps


def validate_commit_ref(commit, full=False):
    if commit is not None and (not isinstance(commit, str) or not COMMIT_RE.fullmatch(commit)
                               or (full and len(commit) not in (40, 64))):
        fail(f"invalid commit SHA: {commit!r}")


def check_checkout(target, entry, *, clean=True):
    git_dir = target / ".git"
    if not entry or not entry.get("repo") or not entry.get("commit"):
        fail(f"not a managed checkout: {target}")
    if not git_dir.is_dir() or git_dir.is_symlink():
        fail(f"not a standalone git checkout: {target}")
    if run_git(["config", "--get", "remote.origin.url"], target) != entry["repo"]:
        fail(f"origin differs from the managed repository: {target}")
    head = run_git(["rev-parse", "HEAD"], target)
    if clean:
        if entry.get("subdir"):
            # The index projects the selected subtree plus the upstream notice.
            status = (run_git(["diff", "--cached", "--name-only", f"HEAD:{entry['subdir']}", "--", ".", ":(exclude)LICENSE"], target)
                      or run_git(["diff", "--cached", "--name-only", "HEAD", "--", "LICENSE"], target)
                      or run_git(["diff", "--name-only"], target)
                      or run_git(["ls-files", "--others", "--exclude-standard"], target))
        else:
            status = run_git(["--no-optional-locks", "status", "--porcelain", "--untracked-files=all"], target)
        if status or not head.startswith(entry["commit"]):
            fail(f"local changes or unrecorded commits in {target}; preserve them before continuing")
    return head


def pin_policy(entry):
    # Older manifests did not distinguish a user pin from a catalog default.
    return entry.get("pinPolicy", "explicit" if entry.get("pinnedCommit") else "catalog")


def verify_skill(source, skill):
    verify = skill.get("install", {}).get("verify", "SKILL.md")
    path = source / verify
    if not path.is_file() or not path.resolve().is_relative_to(source.resolve()):
        fail(f"expected {verify} in {skill['name']}")
    for relative in ("SKILL.md", "skill.deps.json", ".venv", "node_modules"):
        if (source / relative).is_symlink():
            fail(f"refusing redirected skill resource: {relative}")
    if skill.get("licenseSha256"):
        notice = source / "LICENSE"
        if notice.is_symlink() or not notice.is_file() or hashlib.sha256(notice.read_bytes()).hexdigest() != skill["licenseSha256"]:
            fail(f"{skill['name']}: LICENSE missing or changed; review the upstream terms before installing")


def checkout_skill(source, sha, skill):
    subdir = skill.get("install", {}).get("subdir")
    if not subdir:
        run_git(["checkout", "--detach", sha], source)
        return
    tree = f"{sha}:{subdir}"
    files = run_git(["ls-tree", "-r", tree], source).splitlines()
    if not files or any(not line.startswith(("100644 blob ", "100755 blob ")) for line in files):
        fail(f"{subdir}: expected regular files only")
    if any(line.split("\t", 1)[-1].lower() in ("license", "license.md", "license.txt", "copying") for line in files):
        fail(f"{subdir}: review the separate subtree license first")
    if not run_git(["ls-tree", sha, "--", "LICENSE"], source).startswith("100644 blob "):
        fail("missing regular LICENSE file")
    # Keep upstream HEAD for locks/rollback, but never expose sibling skills to the host.
    run_git(["read-tree", "-m", "-u", tree], source)
    run_git(["restore", "--source=" + sha, "--staged", "--worktree", "--", "LICENSE"], source)
    run_git(["update-ref", "--no-deref", "HEAD", sha], source)


def retry_readonly(func, path, exc):
    if os.name != "nt" or not isinstance(exc[1], PermissionError):
        raise exc[1]
    os.chmod(path, stat.S_IWRITE)
    func(path)


@contextmanager
def inspect_revision(skill, pin, current=None, *, parent=None, local_only=False):
    """No fetch, index or checkout writes in the installed skill during a preview."""
    validate_commit_ref(pin)
    branch = skill.get("branch", "main")
    with tempfile.TemporaryDirectory(prefix="asm-", dir=parent) as tmp:
        source = Path(tmp) / "checkout"
        if local_only:
            run_git(["clone", "--no-checkout", "--local", "--no-hardlinks", "--", current.as_posix(), str(source)])
        else:
            run_git(["clone", "--no-local", "--no-checkout", "--single-branch", "--branch", branch,
                     "--", skill["repo"], str(source)])
        if current and not local_only:
            run_git(["fetch", "--no-tags", "--", current.as_posix(), "HEAD"], source)
        sha = run_git(["rev-parse", "--verify", f"{pin or 'HEAD'}^{{commit}}"], source)
        if pin and not sha.startswith(pin.lower()):
            fail("requested commit does not match resolved revision")
        if skill.get("licenseSha256"):
            run_git(["config", "core.autocrlf", "false"], source)
        checkout_skill(source, sha, skill)
        verify_skill(source, skill)
        yield source, sha


def reject_unsafe_root(root):
    if not root.is_absolute() or root == Path(root.anchor) or root == Path.home():
        fail(f"not a dedicated skill directory: {root}")


def print_diff(skill, source, before, after):
    print(f"=== {skill['name']}: {before} -> {after} ===")
    subdir = skill.get("install", {}).get("subdir")
    paths = ["--", subdir, "LICENSE"] if subdir else []
    print(run_git(["diff", "--stat", before, after, *paths], source))
    print(run_git(["diff", before, after, *(paths or ["--", "SKILL.md", "skill.deps.json", "scripts", "templates", "LICENSE"])], source))


def available_revision(skill, pin):
    if pin and len(pin) in (40, 64):
        return pin.lower()
    if not pin:
        ref = "refs/heads/" + skill.get("branch", "main")
        return run_git(["ls-remote", "--exit-code", "--", skill["repo"], ref]).split()[0]
    with inspect_revision(skill, pin) as (_, sha):
        return sha


def approved(name, yes):
    if yes:
        return True
    if not sys.stdin.isatty():
        fail(f"review {name} changes first; use --yes to apply the reviewed revision")
    return input(f"Apply changes to {name}? [y/N] ").strip().lower() in ("yes", "y", "evet", "e")


def install_skill(skill, root, *, pin=None, policy="catalog", preview=False, yes=False,
                  no_deps=True, force=False, expected=None, rollback=False):
    name = skill["name"]
    reject_unsafe_root(root)
    target = safe_target(root, name)
    validate_commit_ref(pin)
    validate_commit_ref(expected, full=True)
    manifest = load_manifest(root)
    entry = manifest["skills"].get(name, {})
    before = None
    if target.exists():
        before = check_checkout(target, entry)
        if not source_matches(entry, skill):
            fail(f"repository changed for {name}; review and remove the previous installation first")
    if before and pin and before == pin.lower():
        if expected and expected.lower() != before:
            fail(f"reviewed commit changed for {name}; preview again")
        verify_skill(target, skill)
        after = before
        print(f"{name}: already at {after}")
        if preview:
            if not no_deps:
                preview_deps(name, target, target)
            return after
    else:
        if not preview and not before:
            root.mkdir(parents=True, exist_ok=True)
        with inspect_revision(skill, pin, target if before else None,
                              parent=root if not preview and not before else None,
                              local_only=rollback) as (source, after):
            if expected and expected.lower() != after:
                fail(f"reviewed commit changed for {name}; preview again")
            if before and before != after:
                print_diff(skill, source, before, after)
            else:
                print(f"{name}: {'already at' if before else 'install'} {after}")
            if preview:
                if not no_deps:
                    preview_deps(name, source, target)
                return after
            if before and before != after:
                if not approved(name, yes):
                    print(f"{name}: skipped")
                    return None
                if check_checkout(target, entry) != before:
                    fail(f"checkout changed during review: {target}")
                if not rollback:
                    run_git(["fetch", "--no-tags", "--", source.as_posix(), "HEAD"], target)
                run_git(["update-ref", "refs/agent-skill-manager/previous", before], target)
                checkout_skill(target, after, skill)
                entry["previousCommit"] = before
            elif not before:
                source.rename(target)
    if before != after or entry.get("pinPolicy") != policy or entry.get("pinnedCommit") != (after if pin else None) or force:
        entry.update(repo=skill["repo"], branch=skill.get("branch", "main"), commit=after,
                     version=skill.get("version"), installedAt=entry.get("installedAt") or now_iso(),
                     updatedAt=now_iso(), pinPolicy=policy)
        if skill.get("install", {}).get("subdir"):
            entry["subdir"] = skill["install"]["subdir"]
        if pin:
            entry["pinnedCommit"] = after
        else:
            entry.pop("pinnedCommit", None)
        if before != after:
            entry.pop("deps", None)
        manifest["skills"][name] = entry
        save_manifest(root, manifest)
    if (target / "skill.deps.json").exists():
        if not no_deps:
            preview_deps(name, target, target)
        print(f"{name}: dependencies not run; review with deps {name} --dry-run in the same scope")
    return after


def cmd_install(args):
    if args.name == "agent-workflow":
        from .onboarding import install_workflow_block, resolve_instructions_path
        print("agent-workflow:", install_workflow_block(resolve_instructions_path(), force=args.force))
        return
    skill = find_skill(load_catalog(), args.name)
    if args.project:
        from .project import cmd_add
        return cmd_add(args)
    if not args.path:
        args.agent = args.agent or (skill.get("install", {}).get("targets") or ["kilo"])[0]
        check_agent_support(skill, args.agent)
    root = resolve_root(args)
    entry = load_manifest(root)["skills"].get(args.name, {})
    policy = "explicit" if args.commit else pin_policy(entry)
    pin = args.commit or (entry.get("pinnedCommit") if policy != "catalog" else skill.get("commit"))
    return install_skill(skill, root, pin=pin, policy=policy, yes=args.yes, no_deps=args.no_deps, force=args.force)


def cmd_update(args):
    from .project import load_lock, project_names, record_lock
    root = resolve_root(args)
    entries = load_manifest(root)["skills"]
    catalog = load_catalog()
    project = project_names() if args.project else None
    lock = load_lock() if args.project else {}
    outdated = args.command == "outdated"
    if args.all and (args.commit or args.name or args.expect_commit):
        fail("--all cannot be combined with a name, --commit or --expect-commit")
    if not (args.name or args.all or outdated):
        fail("provide a skill name or use --all")
    names = [args.name] if args.name else sorted(project if project is not None else entries)
    results = {}
    for name in names:
        if project is not None and name not in project:
            fail(f"{name} is not listed in this project")
        skill = find_skill(catalog, name)
        entry = entries.get(name, {})
        target = safe_target(root, name)
        before = check_checkout(target, entry)
        if name in lock and not source_matches(lock[name], skill):
            fail(f"source mismatch between lock and catalog: {name}")
        policy = lock.get(name, {}).get("policy", pin_policy(entry))
        pin = lock.get(name, {}).get("commit") or entry.get("pinnedCommit")
        if args.command == "rollback":
            pin = entry.get("previousCommit")
            if not pin:
                fail(f"no previous revision recorded for {name}")
            policy = "explicit"
        elif args.commit:
            pin, policy = args.commit, "explicit"
        elif args.unpin or policy == "branch":
            pin, policy = None, "branch"
        elif policy == "catalog" or outdated:
            pin = skill.get("commit")
        if outdated:
            sha = available_revision(skill, pin)
            results[name] = {"current": before, "available": sha, "outdated": sha != before, "policy": policy}
            if not args.json:
                print(f"{name} [{policy}]: {before} -> {sha}" if before != sha else f"{name}: up to date")
            continue
        sha = install_skill(skill, root, pin=pin, policy=policy, preview=args.dry_run, yes=args.yes,
                            expected=args.expect_commit, rollback=args.command == "rollback")
        if args.project and not args.dry_run and sha:
            record_lock(skill, sha, policy)
    if outdated and args.json:
        emit_json(results)


def cmd_remove(args):
    from .project import forget_skill, project_names
    if args.name == "agent-workflow":
        from .onboarding import remove_workflow_block, resolve_instructions_path
        print("agent-workflow:", remove_workflow_block(resolve_instructions_path()))
        return
    root = resolve_root(args)
    name = validate_name(args.name)
    reject_unsafe_root(root)
    target = safe_target(root, name)
    manifest = load_manifest(root)
    entry = manifest["skills"].get(name)
    if args.project:
        from .project import load_lock
        load_lock()
        if name not in project_names():
            fail(f"{name} is not listed in this project")
    if not entry or not entry.get("repo") or not entry.get("commit"):
        fail(f"not managed by Agent Skill Manager: {name}")
    if target.exists():
        check_checkout(target, entry, clean=not args.force)
        if not args.force and run_git(["ls-files", "--others", "--ignored", "--exclude-standard"], target):
            fail(f"ignored local files in {target}; preserve them or explicitly use --force")
        shutil.rmtree(target, onerror=retry_readonly)
    del manifest["skills"][name]
    save_manifest(root, manifest)
    if args.project:
        forget_skill(name)
    print(f"removed: {name} ({target})")
