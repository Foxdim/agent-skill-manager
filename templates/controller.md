<!-- agent-skill-manager:start -->
# SKILL MANAGER CONTROLLER

This project is managed by **Agent Skill Manager** (`python "{manager_script}"`).

1. **Zero-Overhead Fast Path vs. Catalog Search:**
   - **Skip catalog CLI calls completely** for: Q&A/explanations, single-file edits, routine bug fixes, refactors, unit tests, config/CLI/git tasks, or any domain already covered by an installed skill in `<available_skills>` (load that installed skill directly via `skill`).
   - **Search the catalog at most once per new domain** (`python "{manager_script}" search <keywords>`) **only** when starting a new specialized capability (new frontend/dashboard UI, browser/Playwright automation, 3D/CMS integration, or full UX/accessibility audit) **and** `<available_skills>` has no matching skill. Never re-run catalog searches on follow-up turns.
2. **All Skill Operations Go Through the Manager:** Whenever the user asks to browse, search, install, update, check, or remove skills (or manage project skills), always run `python "{manager_script}" <command>` (or load the `agent-skill-manager` skill). Never manually clone, edit, or delete directories inside `.agents/skills/`, `.claude/skills/`, or global skill folders.
3. **Dependency & Update Approval Gate:** Never install `skill.deps.json` dependencies or apply `update` diffs silently. Always preview first (`deps <name> --dry-run`, `sync --plan`, or `update <name> --dry-run`), show the plan/diff to the user, and pass `--yes` only after explicit approval.
4. **Project & Agent Manager Sync:** If `skills.project.json` exists, keep its skills synced (`sync` / `doctor --project`). When starting Agent Manager sessions or worktrees for this project, ensure required skills are synced inside that worktree too.
5. **Path Fallback:** If `{manager_script}` does not exist on this machine, check `~/.agents/skills/agent-skill-manager/scripts/skill_manager.py` (or `~/.claude/skills/agent-skill-manager/scripts/skill_manager.py`), or reinstall the manager and run `init --controller`.
<!-- agent-skill-manager:end -->
