"""Two-tier AGENTS.md onboarding: Skill Manager Controller + built-in Agent Workflow.

Managed blocks are versioned via an ``<!-- asm-version: X -->`` comment right
after the start marker. ``init --refresh`` replaces only installed managed
blocks and preserves all unrelated content; ``status`` reports installed block
versions and whether they lag the manager version.
"""

import difflib
import json
import re
import sys
from pathlib import Path

from . import core
from .core import (
    AGENT_TARGETS,
    CLAUDE_BRIDGE_END,
    CLAUDE_BRIDGE_START,
    CONTROLLER_END,
    CONTROLLER_START,
    LEGACY_WORKFLOW_MARKER,
    SKILL_MANAGER_STATE_REL,
    TEMPLATES_DIR,
    VERSION,
    WORKFLOW_END,
    WORKFLOW_START,
    WORKFLOW_STATE_REL,
    emit_json,
    fail,
    resolve_project_file,
    write_text,
)
from .project import ensure_project_skills

BLOCK_VERSION_RE = re.compile(r"<!--\s*asm-version:\s*([0-9][0-9.]*)\s*-->")


def resolve_instructions_path(explicit_file=None):
    path = Path.cwd() / (explicit_file or "AGENTS.md")
    if path.name.lower() == "agents.md" and path.parent.resolve() != Path.cwd():
        fail("AGENTS.md must be at the project root; use --project-root to select another project")
    if path.is_symlink() or not path.resolve().is_relative_to(Path.cwd()):
        fail("instructions must stay within the selected project")
    return path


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
    if path.resolve() != path:
        fail(f"refusing redirected state file: {path}")
    if only_if_exists and not path.exists():
        return
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def block_version(text, start, end):
    match = re.search(re.escape(start) + r"(.*?)" + re.escape(end), text, flags=re.DOTALL)
    if not match:
        return None
    found = BLOCK_VERSION_RE.search(match.group(1))
    return found.group(1) if found else None


def with_version(block):
    head, _, tail = block.partition("\n")
    return f"{head}\n<!-- asm-version: {VERSION} -->\n{tail}"


def controller_block_text():
    template_path = TEMPLATES_DIR / "controller.md"
    if not template_path.exists():
        fail(f"missing controller template: {template_path}")
    raw = template_path.read_text(encoding="utf-8-sig").strip()
    return with_version(raw)


def workflow_block_text():
    template_path = TEMPLATES_DIR / "agent-workflow.md"
    if not template_path.exists():
        fail(f"missing workflow template: {template_path}")
    return with_version(template_path.read_text(encoding="utf-8-sig").strip())


def validate_blocks(text):
    spans = []
    for start, end in ((CONTROLLER_START, CONTROLLER_END), (WORKFLOW_START, WORKFLOW_END),
                       (CLAUDE_BRIDGE_START, CLAUDE_BRIDGE_END)):
        if start not in text and end not in text:
            continue
        if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
            fail(f"malformed or duplicate instruction markers: {start}")
        spans.append((text.index(start), text.index(end)))
    spans.sort()
    if any(a[1] >= b[0] for a, b in zip(spans, spans[1:])):
        fail("overlapping managed blocks")


def has_controller(text):
    validate_blocks(text)
    return CONTROLLER_START in text


def has_workflow(text):
    validate_blocks(text)
    return WORKFLOW_START in text or LEGACY_WORKFLOW_MARKER in text


def strip_marked_block(text, start, end):
    validate_blocks(text)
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
    without_current = strip_marked_block(text, CONTROLLER_START, CONTROLLER_END)
    remainder = without_current.strip()
    if remainder:
        return f"{block}\n\n{remainder}\n"
    return f"{block}\n"


def install_controller_block(instructions_path):
    existing = instructions_path.read_text(encoding="utf-8-sig") if instructions_path.exists() else ""
    was_present = has_controller(existing)
    updated = prepend_or_replace_controller(existing, controller_block_text())
    write_text(instructions_path, updated)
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
    cleaned = strip_marked_block(existing, CONTROLLER_START, CONTROLLER_END)
    if cleaned.strip():
        write_text(instructions_path, cleaned)
    else:
        instructions_path.unlink()
    save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
    return "removed"


def ensure_memory():
    directory = Path.cwd() / ".agent-docs"
    if directory.resolve() != directory or directory.is_symlink():
        fail("refusing redirected project memory")
    files = {directory / "PROJECT.md": "# Project\n", directory / "CHANGE.md": "# Changes\n"}
    for path in files:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            fail(f"invalid project memory file: {path}")
    directory.mkdir(exist_ok=True)
    for path, heading in files.items():
        if not path.exists():
            with path.open("x", encoding="utf-8") as handle:
                handle.write(heading)


def install_workflow_block(instructions_path, force=False):
    existing = instructions_path.read_text(encoding="utf-8-sig") if instructions_path.exists() else ""
    block = workflow_block_text()
    installed = has_workflow(existing)
    ensure_memory()
    if installed and not force:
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
    write_text(instructions_path, updated)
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
        write_text(instructions_path, cleaned)
    else:
        instructions_path.unlink()
    save_json_state(WORKFLOW_STATE_REL, {"declined": True})
    return "removed"


def has_claude_bridge(text):
    return bool(re.search(r"(^|\s)@AGENTS\.md(\s|$)", text))


def install_claude_bridge(instructions_filename="AGENTS.md"):
    claude_path = Path.cwd() / "CLAUDE.md"
    if claude_path.name.lower() == instructions_filename.lower():
        return "not_needed"
    existing = claude_path.read_text(encoding="utf-8-sig") if claude_path.exists() else ""
    ref_token = f"@{instructions_filename}"
    if re.search(rf"(^|\s){re.escape(ref_token)}(\s|$)", existing):
        return "already_present"
    bridge_block = f"{CLAUDE_BRIDGE_START}\n{ref_token}\n{CLAUDE_BRIDGE_END}"
    remainder = strip_marked_block(existing, CLAUDE_BRIDGE_START, CLAUDE_BRIDGE_END).strip()
    updated = f"{bridge_block}\n\n{remainder}\n" if remainder else f"{bridge_block}\n"
    write_text(claude_path, updated)
    return "installed"


def remove_claude_bridge():
    claude_path = Path.cwd() / "CLAUDE.md"
    if not claude_path.exists():
        return "not_installed"
    existing = claude_path.read_text(encoding="utf-8-sig")
    if CLAUDE_BRIDGE_START not in existing or CLAUDE_BRIDGE_END not in existing:
        return "not_installed"
    cleaned = strip_marked_block(existing, CLAUDE_BRIDGE_START, CLAUDE_BRIDGE_END)
    if cleaned.strip():
        write_text(claude_path, cleaned)
    else:
        claude_path.unlink()
    return "removed"


def project_status(instructions_path=None):
    inst = instructions_path or resolve_instructions_path()
    text = inst.read_text(encoding="utf-8-sig") if inst.exists() else ""
    claude_path = Path.cwd() / "CLAUDE.md"
    claude_text = claude_path.read_text(encoding="utf-8-sig") if claude_path.exists() else ""
    sm_state = load_json_state(SKILL_MANAGER_STATE_REL)
    wf_state = load_json_state(WORKFLOW_STATE_REL)
    project_path = resolve_project_file()
    project_skills = core.load_project_file()[0]["skills"] if project_path.exists() else []
    project_profile = core.PROFILE
    ctrl_installed = has_controller(text)
    wf_installed = has_workflow(text)
    ctrl_version = block_version(text, CONTROLLER_START, CONTROLLER_END)
    wf_version = block_version(text, WORKFLOW_START, WORKFLOW_END)
    return {
        "projectRoot": str(Path.cwd()),
        "memoryDirectory": str(Path.cwd() / ".agent-docs"),
        "memoryReady": all(p.is_file() and p.resolve() == p for p in
                           (Path.cwd() / ".agent-docs" / name for name in ("PROJECT.md", "CHANGE.md"))),
        "instructionsFile": str(inst),
        "instructionsExists": inst.exists(),
        "controllerInstalled": ctrl_installed,
        "controllerDeclined": bool(sm_state.get("declined")) and not ctrl_installed,
        "controllerVersion": ctrl_version,
        "controllerOutdated": ctrl_installed and ctrl_version != VERSION,
        "workflowInstalled": wf_installed,
        "workflowDeclined": bool(wf_state.get("declined")) and not wf_installed,
        "workflowVersion": wf_version,
        "workflowOutdated": wf_installed and wf_version != VERSION,
        "managerVersion": VERSION,
        "claudeBridgeInstalled": has_claude_bridge(claude_text),
        "projectFile": str(project_path),
        "projectFileExists": project_path.exists(),
        "projectProfile": project_profile,
        "projectSkills": project_skills,
    }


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
    st = project_status(resolve_instructions_path(getattr(args, "file", None)))
    if getattr(args, "json", False):
        emit_json(st)
        return
    print(f"instructions file : {st['instructionsFile']} ({'exists' if st['instructionsExists'] else 'missing'})")
    print(f"manager version   : {st['managerVersion']}")

    def tier(state, installed, declined, version, outdated):
        if installed:
            label = f"v{version}" if version else "v?"
            return f"{state} {label}{' (outdated - run init --refresh)' if outdated else ''}"
        return "declined" if declined else "not installed"

    print(f"tier 1 controller : {tier('installed', st['controllerInstalled'], st['controllerDeclined'], st['controllerVersion'], st['controllerOutdated'])}")
    print(f"tier 2 workflow   : {tier('installed', st['workflowInstalled'], st['workflowDeclined'], st['workflowVersion'], st['workflowOutdated'])}")
    print(f"claude @AGENTS.md : {'installed' if st['claudeBridgeInstalled'] else 'not present'}")
    if st["projectFileExists"]:
        skills_str = ", ".join(st["projectSkills"]) or "(none)"
        profile_str = f" profile: {st['projectProfile']}" if st["projectProfile"] else ""
        print(f"project skills    : {skills_str} ({st['projectFile']}{profile_str})")
    else:
        print("project skills    : (no skills.project.json)")


def cmd_workflow(args):
    inst = resolve_instructions_path(getattr(args, "file", None))
    if args.action == "status":
        st = project_status(inst)
        payload = {
            "instructionsFile": st["instructionsFile"],
            "workflowInstalled": st["workflowInstalled"],
            "workflowDeclined": st["workflowDeclined"],
            "workflowVersion": st["workflowVersion"],
            "workflowOutdated": st["workflowOutdated"],
        }
        if getattr(args, "json", False):
            emit_json(payload)
        else:
            state = "installed" if payload["workflowInstalled"] else ("declined" if payload["workflowDeclined"] else "not installed")
            if payload["workflowInstalled"] and payload["workflowVersion"]:
                state += f" v{payload['workflowVersion']}"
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
        result = install_workflow_block(inst, force=getattr(args, "force", False))
        if result == "already_installed":
            print(f"agent-workflow: WORKING PROTOCOL is already installed in {inst}")
        else:
            print(f"agent-workflow: installed WORKING PROTOCOL into {inst}")
        return


def cmd_init(args):
    agent = getattr(args, "agent", None) or "kilo"
    scope = getattr(args, "scope", None) or "project"
    if agent not in AGENT_TARGETS:
        fail(f"unknown agent '{agent}' (known: {', '.join(AGENT_TARGETS)})")
    instructions_path = resolve_instructions_path(getattr(args, "file", None))

    if args.remove:
        ctrl_res = remove_controller_block(instructions_path)
        print(f"controller: {ctrl_res} ({instructions_path})")
        if args.all:
            wf_res = remove_workflow_block(instructions_path)
            print(f"workflow: {wf_res} ({instructions_path})")
        if not instructions_path.exists() or args.all or agent == "claude" or args.claude_bridge:
            cb_res = remove_claude_bridge()
            if cb_res == "removed":
                print(f"claude bridge: removed ({Path.cwd() / 'CLAUDE.md'})")
        return

    if args.decline:
        save_json_state(SKILL_MANAGER_STATE_REL, {"declined": True})
        print(f"recorded declined state in {SKILL_MANAGER_STATE_REL}")
        return

    if getattr(args, "refresh", False):
        existing = instructions_path.read_bytes().decode("utf-8") if instructions_path.exists() else ""
        validate_blocks(existing)
        updated = existing
        newline = "\r\n" if "\r\n" in existing else "\n"
        refreshed = []
        for name, start, end, template in (("controller", CONTROLLER_START, CONTROLLER_END, controller_block_text),
                                           ("workflow", WORKFLOW_START, WORKFLOW_END, workflow_block_text)):
            if start in existing:
                updated = replace_block(updated, start, end, template().replace("\n", newline))
                refreshed.append(name)
        if getattr(args, "dry_run", False):
            diff = difflib.unified_diff(existing.splitlines(True), updated.splitlines(True),
                                        fromfile=str(instructions_path), tofile=f"managed v{VERSION}")
            print("".join(diff) or "no instruction changes")
            return
        if updated != existing:
            write_text(instructions_path, updated)
        if refreshed:
            print(f"refreshed {', '.join(refreshed)} (v{VERSION}) in {instructions_path}; unrelated content preserved")
        else:
            print(f"nothing to refresh: no managed blocks installed in {instructions_path}")
        return

    explicit_mode = any(
        [
            args.controller,
            args.workflow,
            args.no_workflow,
            args.yes,
            args.claude_bridge,
            bool(args.skill),
        ]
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

    if do_workflow:
        if instructions_path.exists():
            validate_blocks(instructions_path.read_text(encoding="utf-8-sig"))
        ensure_memory()
    if do_controller:
        res = install_controller_block(instructions_path)
        print(f"controller ({res}) at top of: {instructions_path}")

    if do_workflow:
        wf_res = install_workflow_block(instructions_path)
        print(f"workflow ({wf_res}) in: {instructions_path}")
    elif decline_workflow:
        save_json_state(WORKFLOW_STATE_REL, {"declined": True})
        print(f"workflow: skipped (recorded in {WORKFLOW_STATE_REL})")

    should_bridge_claude = (
        agent == "claude"
        or args.claude_bridge
        or (Path.cwd() / "CLAUDE.md").exists()
        or (Path.cwd() / ".claude").exists()
    )
    if should_bridge_claude and (do_controller or do_workflow or args.claude_bridge):
        cb_res = install_claude_bridge(instructions_path.name)
        if cb_res in ("installed", "already_present"):
            print(f"claude bridge ({cb_res}): {Path.cwd() / 'CLAUDE.md'} -> @{instructions_path.name}")

    if args.skill:
        data, project_path = ensure_project_skills(agent, scope, args.skill)
        print(f"project file: {project_path} (skills: {', '.join(data['skills'])})")
        print("next: run `sync` to install the listed skills")
