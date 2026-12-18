---
name: agent-skill-manager
description: "FOXDIM Agent Skill Manager and two-tier AGENTS.md onboarding controller (with built-in Agent Workflow). Load on the FIRST turn of every new session (unless AGENTS.md containing '<!-- agent-skill-manager:start -->' or '<!-- foxdim-skills:start -->' is already loaded in context), whenever the user runs 'agent-skill-manager install', 'agent skill manager install', 'skill manager install', 'agent-skill-manager remove', 'skill manager remove', 'agent-workflow install', or 'agent-workflow remove', AND whenever the user asks to browse/search/install/update/remove skills or a non-trivial task could match a catalog skill."
metadata:
  version: "2.0.0"
---

# FOXDIM AGENT SKILL MANAGER

`<skill_dir>` refers to the directory containing this `SKILL.md` (run CLI commands via `python "<skill_dir>/scripts/foxdim_skills.py" <command>`). Always reply and ask questions in the user's language.

Execute the matching case below before handling the user's task.

---

## Case 1: Explicit Project Setup (`agent-skill-manager install` / `agent skill manager install` / `skill manager install`)

Triggered when the user runs `agent-skill-manager install`, `agent skill manager install`, `skill manager install`, or asks to set up/enable Skill Manager in the project. Overrides any previous `declined` state.

1. Respect any active scope lock ("review only", "do not edit"); if locked, report it and stop.
2. Check current project status:
   `python "<skill_dir>/scripts/foxdim_skills.py" status --json`
3. If **both** `controllerInstalled` and `workflowInstalled` are `true`, do not modify `AGENTS.md`; reply in one concise line that both Skill Manager Controller and Agent Workflow are already active in `AGENTS.md`.
4. **Step 1 — `AGENTS.md` & Tier 1 (Skill Manager Controller)** (run if `controllerInstalled` is `false`):
   - Ask the user once in their language via the `question` tool (or a 1-line Yes/No prompt if no `question` tool exists):
     - **Header:** `Skill Manager`
     - **Question (if `AGENTS.md` does not exist, translated to user's language):** *"Create `AGENTS.md` and add the **Skill Manager Controller** at the very top (so the agent researches/loads skills before tasks and handles all skill commands via the manager)?"*
     - **Question (if `AGENTS.md` exists, translated):** *"Add the **Skill Manager Controller** to the very top of `AGENTS.md` (preserving all existing content)?"*
     - **Option 1:** Yes, set up `AGENTS.md` (Recommended)
     - **Option 2:** No
   - If **No**: do not create or edit `AGENTS.md`; reply concisely and stop.
   - If **Yes**: run `python "<skill_dir>/scripts/foxdim_skills.py" init --controller` (prepends `<!-- agent-skill-manager:start --> ... <!-- agent-skill-manager:end -->` to the very top of `AGENTS.md`). Proceed immediately to Step 2.
5. **Step 2 — Tier 2 (Built-in `Agent Workflow` / `WORKING PROTOCOL`)** (run if `workflowInstalled` is `false`):
   - Briefly explain **Agent Workflow (`WORKING PROTOCOL`)** in 3 short points (in the user's language) and ask via `question` tool:
     - **What it adds:** (1) Project memory in `.agent-docs/PROJECT.md` & `CHANGE.md`, (2) Automatic skill selection & existing-codebase reuse discipline, (3) Secret/destructive-command safety rules and build/lint/test verification before replying.
     - **Header:** `Agent Workflow`
     - **Question (translated):** *"Also add the **Agent Workflow (`WORKING PROTOCOL`)** tier to `AGENTS.md` to complete the ecosystem?"*
     - **Option 1:** Yes, add Workflow system (Recommended)
     - **Option 2:** No, keep only Skill Manager Controller
   - If **Yes**: run `python "<skill_dir>/scripts/foxdim_skills.py" workflow install`.
   - If **No**: run `python "<skill_dir>/scripts/foxdim_skills.py" workflow decline`.
6. Reply in one concise line confirming which tier(s) are now active in `AGENTS.md`.

---

## Case 2: Automatic First-Turn Onboarding (first message in a new session)

1. Check `AGENTS.md` in context or run `python "<skill_dir>/scripts/foxdim_skills.py" status --json`:
   - If `controllerInstalled` is `true`: do **not** ask onboarding questions. Follow `AGENTS.md` and proceed to the user's request (if `foxdim.project.json` exists, check `doctor --project` if skills look missing).
   - If `controllerDeclined` is `true`: do **not** ask again; proceed directly to the user's request.
2. Respect scope locks ("review only", "do not edit"): if locked, do not prompt or write files; handle the user's request directly.
3. Run **Step 1** from Case 1 (with Option 2 labeled *"No, don't ask again"* in the user's language):
   - If **No**: run `python "<skill_dir>/scripts/foxdim_skills.py" init --decline` (remembers choice in `.agents/skill-manager.json` so future sessions never nag), do not touch `AGENTS.md`, and immediately handle the user's original message.
   - If **Yes**: run `python "<skill_dir>/scripts/foxdim_skills.py" init --controller`, then (unless `workflowInstalled` or `workflowDeclined` is already `true`) run **Step 2** from Case 1 (`workflow install` on Yes, `workflow decline` on No), confirm in one short line, and immediately handle the user's original message.

---

## Case 3: Remove & Standalone Workflow Commands

- **`agent-skill-manager remove` / `skill manager remove`**:
  Ask via `question` tool whether to remove only the **Skill Manager Controller** (`python "<skill_dir>/scripts/foxdim_skills.py" init --remove`) or **both Controller and Agent Workflow** (`python "<skill_dir>/scripts/foxdim_skills.py" init --remove --all`). Preserves all other `AGENTS.md` content and deletes `AGENTS.md` only if empty afterward.
- **`agent-workflow install`**:
  Run `python "<skill_dir>/scripts/foxdim_skills.py" workflow install` and confirm in one concise line.
- **`agent-workflow remove`**:
  Run `python "<skill_dir>/scripts/foxdim_skills.py" workflow remove` and confirm in one concise line (noting `.agent-docs/` was preserved if it exists).

---

## Case 4: Catalog Search, Skill Installation & Dependencies

1. When a non-trivial task arrives (or the user asks for a skill), check whether a catalog skill matches:
   - `python "<skill_dir>/scripts/foxdim_skills.py" search <keywords>` (or `list --json`).
   - Compare the task against each skill's `summary` and `keywords`.
2. If a skill matches, tell the user which skill fits and why, then install it:
   - Global install: `python "<skill_dir>/scripts/foxdim_skills.py" install <name> --agent kilo --scope global --no-deps` (or check deps first).
   - Project-pinned install: `python "<skill_dir>/scripts/foxdim_skills.py" add <name> --no-deps` (records in `foxdim.project.json`).
3. **Dependency approval (mandatory — never install silently):**
   - Check the plan first: `python "<skill_dir>/scripts/foxdim_skills.py" deps <name> --dry-run` (or `sync --plan`).
   - If steps exist (`skill.deps.json`: venv, pip/npm packages, Playwright browsers, post-install steps), show the steps and ask the user whether to install them.
   - Run `deps <name> --yes` (or `install <name> --yes` / `sync --yes`) **only** after explicit user approval.
4. Read the installed skill's `SKILL.md` before writing code. Do not install skills speculatively when nothing in the catalog matches.

### Agent Manager sessions & worktrees

When launching Agent Manager sessions or worktrees for a project:
1. New worktrees inherit `AGENTS.md`, so the spawned agent automatically sees the Controller and Working Protocol.
2. If `foxdim.project.json` pins project skills, run `sync` inside the worktree (or `install <name> --path "<worktree>/.agents/skills"`), keeping the same user-approval rule for any dependency steps.

---

## CLI Reference (`scripts/foxdim_skills.py`)

| Command | Purpose |
| --- | --- |
| `status [--json]` | Show `AGENTS.md` Tier 1 (Controller), Tier 2 (Workflow) & project skill status |
| `init [--controller] [--workflow] [--no-workflow] [--decline] [--remove [--all]] [--yes]` | Set up or remove the two-tier `AGENTS.md` ecosystem |
| `workflow install\|remove\|decline\|status` | Manage the built-in Agent Workflow (`WORKING PROTOCOL`) tier in `AGENTS.md` |
| `list [--json]` | List all catalog skills (including built-in `agent-workflow`) |
| `search <query> [--json]` | Search catalog by name, summary, keywords, category |
| `info <name>` | Show full catalog entry as JSON |
| `install <name>` | Install a catalog skill (`--agent`, `--scope`, `--path`, `--no-deps`, `--yes`) |
| `add <name>` | Pin a skill in `foxdim.project.json` and install it |
| `sync [--plan] [--no-deps] [--yes]` | Install/update all skills listed in `foxdim.project.json` |
| `update [name] [--all]` | `git pull` installed skill(s) and re-check changed dependencies |
| `deps [name] [--project] [--dry-run] [--yes]` | Preview, install, or repair `skill.deps.json` dependencies |
| `doctor [name] [--project] [--json]` | Health-check installed skills and dependencies (exit 1 on issues) |
| `installed [--json]` | List installed skills in a target directory |
| `remove <name>` | Remove an installed skill |
| `check` | Validate catalog and print target directories |
