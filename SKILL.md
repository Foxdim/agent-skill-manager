---
name: agent-skill-manager
description: "Agent Skill Manager and two-tier AGENTS.md onboarding controller (with built-in Agent Workflow). Load on the FIRST turn of every new session (unless AGENTS.md containing '<!-- agent-skill-manager:start -->' is already loaded in context), whenever the user runs 'agent-skill-manager install', 'agent skill manager install', 'skill manager install', 'agent-skill-manager remove', 'skill manager remove', 'agent-workflow install', or 'agent-workflow remove', AND whenever the user asks to browse/search/install/update/remove skills or starts a new specialized domain not covered by <available_skills>."
metadata:
  version: "2.1.0"
---

# AGENT SKILL MANAGER

`<skill_dir>` refers to the directory containing this `SKILL.md` (run CLI commands via `python "<skill_dir>/scripts/skill_manager.py" <command>`). Always reply and ask questions in the user's language.

Execute the matching case below before handling the user's task.

---

## Case 1: Explicit Project Setup (`agent-skill-manager install` / `agent skill manager install` / `skill manager install`)

Triggered when the user runs `agent-skill-manager install`, `agent skill manager install`, `skill manager install`, or asks to set up/enable Skill Manager in the project. Overrides any previous `declined` state.

1. Respect any active scope lock ("review only", "do not edit"); if locked, report it and stop.
2. Check current project status:
   `python "<skill_dir>/scripts/skill_manager.py" status --json`
3. If **both** `controllerInstalled` and `workflowInstalled` are `true` (and in Claude Code, `claudeBridgeInstalled` is `true`), do not modify files; reply in one concise line that both Skill Manager Controller and Agent Workflow are already active.
4. **Step 1 — `AGENTS.md` & Tier 1 (Skill Manager Controller)** (run if `controllerInstalled` is `false` or Claude bridge is missing in Claude Code):
   - Ask the user once in their language via the `question` tool (or a 1-line Yes/No prompt if no `question` tool exists):
     - **Header:** `Skill Manager`
     - **Question (if `AGENTS.md` does not exist, translated to user's language):** *"Create `AGENTS.md` and add the **Skill Manager Controller** at the very top (so the agent researches/loads skills before tasks and handles all skill commands via the manager)?"*
     - **Question (if `AGENTS.md` exists, translated):** *"Add the **Skill Manager Controller** to the very top of `AGENTS.md` (preserving all existing content)?"*
     - **Option 1:** Yes, set up `AGENTS.md` (Recommended)
     - **Option 2:** No
   - If **No**: do not create or edit `AGENTS.md`; reply concisely and stop.
   - If **Yes**:
     - Run `python "<skill_dir>/scripts/skill_manager.py" init --controller` (if running inside **Claude Code**, add `--agent claude` so `CLAUDE.md` also receives `@AGENTS.md`, since Claude Code reads `CLAUDE.md` rather than `AGENTS.md` directly).
     - Proceed immediately to Step 2.
5. **Step 2 — Tier 2 (Built-in `Agent Workflow` / `WORKING PROTOCOL`)** (run if `workflowInstalled` is `false`):
   - Briefly explain **Agent Workflow (`WORKING PROTOCOL`)** in 3 short points (in the user's language) and ask via `question` tool:
     - **What it adds:** (1) Project memory in `.agent-docs/PROJECT.md` & `CHANGE.md`, (2) Automatic skill selection & existing-codebase reuse discipline, (3) Secret/destructive-command safety rules and build/lint/test verification before replying.
     - **Header:** `Agent Workflow`
     - **Question (translated):** *"Also add the **Agent Workflow (`WORKING PROTOCOL`)** tier to `AGENTS.md`?"*
     - **Option 1:** Yes, add Workflow system (Recommended)
     - **Option 2:** No, keep only Skill Manager Controller
   - If **Yes**: run `python "<skill_dir>/scripts/skill_manager.py" workflow install`.
   - If **No**: run `python "<skill_dir>/scripts/skill_manager.py" workflow decline`.
6. Reply in one concise line confirming which tier(s) are now active in `AGENTS.md` (and `CLAUDE.md` when in Claude Code).

---

## Case 2: Automatic First-Turn Onboarding (first message in a new session)

1. Check `AGENTS.md` in context or run `python "<skill_dir>/scripts/skill_manager.py" status --json`:
   - If `controllerInstalled` is `true`: do **not** ask onboarding questions. Follow `AGENTS.md` and proceed to the user's request (if in Claude Code and `claudeBridgeInstalled` is `false`, mention or run `init --claude-bridge` only after asking).
   - If `controllerDeclined` is `true`: do **not** ask again; proceed directly to the user's request.
2. Respect scope locks ("review only", "do not edit"): if locked, do not prompt or write files; handle the user's request directly.
3. Run **Step 1** from Case 1 (with Option 2 labeled *"No, don't ask again"* in the user's language):
   - If **No**: run `python "<skill_dir>/scripts/skill_manager.py" init --decline` (remembers choice in `.agents/skill-manager.json` so future sessions never nag), do not touch `AGENTS.md`, and immediately handle the user's original message.
   - If **Yes**: run `init --controller` (adding `--agent claude` when running inside Claude Code), then (unless `workflowInstalled` or `workflowDeclined` is already `true`) run **Step 2** from Case 1 (`workflow install` on Yes, `workflow decline` on No), confirm in one short line, and immediately handle the user's original message.

---

## Case 3: Remove & Standalone Workflow Commands

- **`agent-skill-manager remove` / `skill manager remove`**:
  Ask via `question` tool whether to remove only the **Skill Manager Controller** (`python "<skill_dir>/scripts/skill_manager.py" init --remove`) or **both Controller and Agent Workflow** (`python "<skill_dir>/scripts/skill_manager.py" init --remove --all`). Preserves all other `AGENTS.md` / `CLAUDE.md` content and deletes files only if empty afterward.
- **`agent-workflow install`**:
  Run `python "<skill_dir>/scripts/skill_manager.py" workflow install` and confirm in one concise line.
- **`agent-workflow remove`**:
  Run `python "<skill_dir>/scripts/skill_manager.py" workflow remove` and confirm in one concise line (noting `.agent-docs/` was preserved if it exists).

---

## Case 4: Catalog Search, Skill Installation, Updates & Supply-Chain Safety

1. **Zero-overhead fast path vs. catalog search:**
   - Do **not** run catalog CLI searches for Q&A, single-file edits, routine bug fixes, refactors, tests, git/CLI tasks, or domains already matched by an installed skill in `<available_skills>`.
   - Search the catalog once (`python "<skill_dir>/scripts/skill_manager.py" search <keywords>` or `list --json`) only when the user asks for a skill or starts a new specialized domain with no match in `<available_skills>`.
2. **Install (with optional commit pinning):**
   - Global: `python "<skill_dir>/scripts/skill_manager.py" install <name> --agent kilo --scope global --no-deps` (pass `--commit <sha>` to pin an audited commit).
   - Project-pinned: `python "<skill_dir>/scripts/skill_manager.py" add <name> --no-deps`.
3. **Dependency approval gate (mandatory — never run silently):**
   - Note that `pip`, `npm`, `npx`, and `git` can execute arbitrary package/postinstall code; user review and approval is the actual security boundary.
   - Always preview first: `python "<skill_dir>/scripts/skill_manager.py" deps <name> --dry-run` (or `sync --plan`).
   - Show the exact commands to the user and ask whether to run them; pass `--yes` **only** after explicit user approval.
4. **Supply-chain safe updates (mandatory diff review before applying):**
   - Because `SKILL.md` files become agent instructions (prompt-injection surface), never update blindly.
   - Always preview incoming diffs first: `python "<skill_dir>/scripts/skill_manager.py" update <name> --dry-run` (or `update --all --dry-run`).
   - Inspect the printed `SKILL.md` / `skill.deps.json` / `scripts/` diff, summarize changes to the user, and apply with `update <name> --yes` only after approval.
5. **Agent Manager sessions & worktrees:**
   - Worktrees inherit `AGENTS.md` (and `CLAUDE.md` bridge when present). If `skills.project.json` pins skills, run `sync` inside the worktree with the same dependency approval rule.

---

## Target Directories

| Agent | Global | Project |
| --- | --- | --- |
| `kilo` | `~/.agents/skills/` | `.agents/skills/` |
| `codex` | `~/.codex/skills/` | `.agents/skills/` |
| `openclaw` | `~/.openclaw/skills/` | `.agents/skills/` |
| `claude` | `~/.claude/skills/` | `.claude/skills/` |
| `hermes` | `~/.hermes/skills/` | `.hermes/skills/` |
