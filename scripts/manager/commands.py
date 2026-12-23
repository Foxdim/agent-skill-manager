"""Register host prompts and review the manager's own Git checkout."""

import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from .core import REPO_ROOT, TEMPLATES_DIR, fail, run_git, write_text


def cmd_commands(args):
    if args.scope == "project":
        directory = Path.cwd() / (".kilo/command" if args.agent == "kilo" else ".claude/commands")
    elif args.agent == "kilo":
        directory = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kilo/command"
    else:
        directory = Path.home() / ".claude/commands"
    if not directory.is_absolute() or directory.resolve() != directory:
        fail(f"refusing redirected command directory: {directory}")
    changes = {}
    for name in ("brain-army", "skill-manager-init", "skill-manager-update"):
        target = directory / f"{name}.md"
        # Only refresh legacy aliases where a previous install registered them.
        legacy = name != "brain-army"
        if legacy and not target.exists():
            continue
        template = (TEMPLATES_DIR / "commands" / target.name).read_text(encoding="utf-8")
        script = REPO_ROOT / "scripts/brain_army.py"
        content = template.replace("{{manager}}", script.as_posix()).replace("{{agent}}", args.agent)
        if target.is_symlink():
            fail(f"refusing redirected command: {target}")
        if target.exists():
            existing = target.read_text(encoding="utf-8")
            if existing == content:
                continue
            if legacy and "<!-- managed by agent-skill-manager -->" not in existing:
                continue
            if not legacy and "<!-- managed by brain-army -->" not in existing:
                fail(f"preserve custom command before registering: {target}")
        changes[target] = content
    for target, content in changes.items():
        write_text(target, content)
    print(f"/brain-army: {directory} ({len(changes)} changed)")


def cmd_self_update(args):
    if not (REPO_ROOT / ".git").is_dir() or (REPO_ROOT / ".git").is_symlink():
        fail("self-update requires a standalone manager Git installation")

    def git(*argv):
        return run_git(list(argv), REPO_ROOT)

    origin = git("config", "--get", "remote.origin.url")
    if not (origin.startswith("https://") or Path(origin).is_absolute()):
        fail("self-update requires an HTTPS or local manager origin")
    if origin.startswith("https://") and (urlsplit(origin).username is not None or "?" in origin):
        fail("use a credential-free manager origin and a Git credential helper")
    before = git("rev-parse", "HEAD")
    if git("--no-optional-locks", "status", "--porcelain"):
        fail("preserve local manager changes before self-update")
    branch = args.branch
    git("check-ref-format", "--branch", branch)
    with tempfile.TemporaryDirectory(prefix="asm-manager-") as tmp:
        run_git(["clone", "--no-local", "--no-checkout", "--single-branch", "--branch", branch, "--", origin, tmp])
        after = run_git(["rev-parse", "HEAD"], tmp)
        print(f"manager {origin} ({branch}): {before} -> {after}")
        if args.expect_commit and args.expect_commit != after:
            fail("manager revision changed; preview again")
        if before == after:
            return
        run_git(["merge-base", "--is-ancestor", before, after], tmp)
        print(run_git(["diff", "--no-ext-diff", "--no-textconv", before, after], tmp))
        if not args.yes:
            return
        if not args.expect_commit:
            fail("self-update requires --expect-commit FULL_SHA after preview")
        if git("rev-parse", "HEAD") != before or git("status", "--porcelain"):
            fail("manager changed during review")
        git("fetch", "--no-tags", "--", Path(tmp).as_posix(), "HEAD")
        git("merge", "--ff-only", after)
        print("manager updated; re-run check --strict and commands, then preview init --refresh --dry-run")
