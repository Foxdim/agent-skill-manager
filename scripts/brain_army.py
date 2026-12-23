#!/usr/bin/env python3
"""Brain Army command-line entry point."""

import argparse
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from manager import core, router
from manager.catalog import cmd_catalog
from manager.commands import cmd_commands, cmd_self_update
from manager.dependencies import cmd_deps, cmd_doctor
from manager.installer import cmd_install, cmd_remove, cmd_update
from manager.onboarding import cmd_init, cmd_status, cmd_workflow
from manager.project import cmd_add, cmd_archive, cmd_lock, cmd_sync, ensure_project_skills


def build_parser(common):
    parser = argparse.ArgumentParser(prog="brain-army", parents=[common])
    parser.add_argument("--version", action="version", version=core.VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    agents = sorted(core.AGENT_TARGETS)

    def command(name, func, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=func)
        return p

    def add_target_flags(p):
        p.add_argument("--agent", choices=agents)
        p.add_argument("--scope", choices=("project", "global"), default="global")
        exclusive = p.add_mutually_exclusive_group()
        exclusive.add_argument("--project", action="store_true", help="use the selected project's agent and scope")
        exclusive.add_argument("--path", help="explicit skills directory")

    def json_flag(p):
        p.add_argument("--json", action="store_true")

    for name in ("list", "search", "info", "installed", "check"):
        p = command(name, cmd_catalog, f"{name} skills and catalog metadata")
        if name == "check":
            p.add_argument("--strict", action="store_true")
        elif name == "info":
            p.add_argument("name")
        else:
            json_flag(p)
            if name == "search":
                p.add_argument("query")
            if name == "installed":
                add_target_flags(p)

    for name, func in (("install", cmd_install), ("add", cmd_add), ("remove", cmd_remove)):
        p = command(name, func, f"{name} a skill" + (" and lock it in the project" if name == "add" else ""))
        p.add_argument("name")
        if name == "add":
            p.add_argument("--agent", choices=agents)
        else:
            add_target_flags(p)
        p.add_argument("--force", action="store_true", help="allow local changes on managed removal or refresh metadata")
        if name != "remove":
            p.add_argument("--commit", help="specific Git commit")
            p.add_argument("--no-deps", action="store_true")
            p.add_argument("--yes", action="store_true", help="approve revision changes, not dependencies")

    for name in ("update", "rollback", "outdated"):
        p = command(name, cmd_update, {"update": "review and apply available revisions", "rollback": "return to the previous managed revision", "outdated": "compare installed and available revisions"}[name])
        p.add_argument("name", nargs=None if name == "rollback" else "?")
        add_target_flags(p)
        p.set_defaults(all=False, commit=None, unpin=False, dry_run=False, yes=False, expect_commit=None)
        if name != "rollback":
            p.add_argument("--all", action="store_true")
        if name == "outdated":
            json_flag(p)
        else:
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--expect-commit", help="abort if the full reviewed revision no longer matches")
            p.add_argument("--yes", action="store_true", help="approve revision only; never run dependencies")
            p.add_argument("--no-deps", action="store_true", help=argparse.SUPPRESS)
        if name == "update":
            pins = p.add_mutually_exclusive_group()
            pins.add_argument("--commit")
            pins.add_argument("--unpin", action="store_true", help="track the branch tip on update")

    for name, func in (("doctor", cmd_doctor), ("deps", cmd_deps)):
        p = command(name, func, "check skill health" if name == "doctor" else "review or run dependency setup")
        add_target_flags(p)
        p.add_argument("name", nargs="?")
        p.add_argument("--yes", action="store_true")
        if name == "doctor":
            json_flag(p)
            p.add_argument("--deep", action="store_true", help="preview active checks; requires --yes to run")
        else:
            p.add_argument("--dry-run", action="store_true")

    p = command("borghei", cmd_collection, "search or select from the optional Commons Clause registry")
    p.add_argument("action", choices=("search", "select"))
    p.add_argument("query")
    p.add_argument("--accept-commons-clause", action="store_true")
    p = command("vibe", cmd_vibe, "verify, install, inspect or launch the optional Vibe runtime")
    p.add_argument("action", choices=("verify", "install", "status", "run"))
    p.add_argument("prompt", nargs="?")
    add_target_flags(p)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--yes", action="store_true")
    p = command("commands", cmd_commands, "register slash commands for a host")
    p.add_argument("--agent", choices=("kilo", "claude"), default="kilo")
    p.add_argument("--scope", choices=("project", "global"), default="project")
    p = command("self-update", cmd_self_update, "preview a fast-forward manager update")
    p.add_argument("--branch", default="main")
    p.add_argument("--expect-commit")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--yes", action="store_true")
    p = command("status", cmd_status, "inspect active project instructions")
    p.add_argument("--file")
    json_flag(p)
    p = command("workflow", cmd_workflow, "manage the built-in Working Protocol")
    p.add_argument("action", choices=("install", "remove", "decline", "status"))
    p.add_argument("--file")
    p.add_argument("--force", action="store_true")
    json_flag(p)
    p = command("init", cmd_init, "initialize or refresh project instructions")
    p.add_argument("--agent", choices=agents)
    p.add_argument("--scope", choices=("global", "project"))
    p.add_argument("--file")
    p.add_argument("--skill", action="append", default=[])
    p.add_argument("--dry-run", action="store_true", help="preview --refresh without changing instructions")
    for flag in ("controller", "workflow", "no-workflow", "claude-bridge", "decline", "remove", "all", "yes", "refresh"):
        p.add_argument("--" + flag, action="store_true")
    p = command("sync", cmd_sync, "reconcile installed skills with the project lock")
    p.add_argument("--plan", action="store_true", help="preview in temporary checkouts only")
    p.add_argument("--frozen", action="store_true", help="require a complete matching lock; never rewrite it")
    p.add_argument("--no-deps", action="store_true")
    p.add_argument("--yes", action="store_true", help="approve revision changes, not dependencies")
    p.add_argument("--force", action="store_true")
    p = command("lock", cmd_lock, "record installed managed revisions in skills.lock.json")
    p.add_argument("--yes", action="store_true", help="allow replacing mismatched pins")
    p = command("archive", cmd_archive, "preview archiving older dated CHANGE.md entries")
    p.add_argument("--keep", type=int, default=25, help="minimum recent entries to retain (default: 25)")
    p.add_argument("--yes", action="store_true", help="move older dates after review")
    router.register(sub, add_target_flags)
    return parser


def cmd_collection(args):
    from manager.collection import cmd_collection as invoke
    invoke(args)


def cmd_vibe(args):
    from manager.vibe import cmd_vibe as invoke
    if args.action != "run" and args.prompt is not None:
        core.fail("only vibe run accepts a task")
    if args.action in ("status", "verify") and (args.dry_run or args.yes):
        core.fail("approval flags apply only to vibe install/run")
    invoke(args)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    common = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    common.add_argument("--project-root", help="explicit project directory (otherwise discover up to the Git root)")
    common.add_argument("--profile", help="named project settings and lock")
    common.add_argument("--catalog", action="append", default=[], help="additional local catalog file (repeatable)")
    opts, rest = common.parse_known_args()
    parser = build_parser(common)
    args = parser.parse_args(rest)
    args.profile = core.PROFILE = core.validate_name(opts.profile) if opts.profile else None
    if args.profile and hasattr(args, "project"):
        if args.path:
            parser.error("--profile cannot be combined with --path")
        args.project = True
    if getattr(args, "path", None):
        args.path = Path(args.path).expanduser().resolve()
    core.CATALOGS = [Path(p).expanduser().resolve() for p in opts.catalog]
    env_path = os.environ.get("BRAIN_ARMY_CATALOG") or os.environ.get("AGENT_SKILL_MANAGER_CATALOG")
    if env_path:
        os.environ["BRAIN_ARMY_CATALOG"] = str(Path(env_path).expanduser().resolve())
    os.chdir(core.project_root(opts.project_root))
    if args.command == "archive" and args.keep < 1:
        parser.error("--keep must be positive")
    if args.command == "init":
        if args.dry_run and not args.refresh:
            parser.error("init --dry-run requires --refresh")
        for name in args.skill:
            core.validate_name(name)
        if args.workflow and args.no_workflow:
            parser.error("choose either --workflow or --no-workflow")
        if args.all and not args.remove:
            parser.error("--all requires --remove")
        if (args.remove or args.decline) and any((args.controller, args.workflow, args.skill, args.yes,
                                                 args.no_workflow, args.remove and args.decline)):
            parser.error("do not mix setup, removal and decline")
        if args.refresh and any((args.remove, args.decline, args.yes, args.skill, args.controller, args.workflow, args.no_workflow)):
            parser.error("--refresh only updates existing managed blocks")
    if getattr(args, "project", False) and args.command in ("remove", "update", "rollback"):
        if core.resolve_project_file().exists():
            data, _ = core.load_project_file()
            if data.get("scope") == "global" and not getattr(args, "dry_run", False):
                if args.command == "remove":
                    parser.error("project selects global skills; use explicit --agent and --scope global for removal")
                if args.command in ("update", "rollback") and not args.yes:
                    parser.error("review --dry-run first; project selects global skills")
    args.func(args)
    if args.command == "init" and args.profile and not args.skill and (args.controller or args.yes or args.workflow) and not (args.decline or args.remove):
        ensure_project_skills(args.agent or "kilo", args.scope or "project", [])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError) as exc:
        core.fail(str(exc))
