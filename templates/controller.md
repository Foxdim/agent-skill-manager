<!-- agent-skill-manager:start -->
# SKILL MANAGER CONTROLLER

This project is managed by **FOXDIM Agent Skill Manager** (`python "{manager_script}"`).

1. **Check & Search Skills Before Acting:** Skip skill checks only for pure Q&A or trivial edits. Before starting any non-trivial task (UI/frontend, dashboards, browser/Playwright automation, scraping, audits, multi-file features, specialized stacks):
   - First inspect `<available_skills>` and load the best matching installed skill via `skill`.
   - If no installed skill covers the domain, search the FOXDIM catalog (`python "{manager_script}" search <keywords>` or `list`) before writing ad-hoc code. When a catalog skill matches, tell the user which skill fits and install it through the manager.
2. **All Skill Operations Go Through the Manager:** Whenever the user asks to browse, search, install, update, check, or remove skills (or manage project skills), always run `python "{manager_script}" <command>` (or load the `agent-skill-manager` skill). Never manually clone, edit, or delete directories inside `.agents/skills/`, `.claude/skills/`, or global skill folders.
3. **Dependency Approval Gate:** Never install `skill.deps.json` dependencies silently. Always preview the plan (`deps <name> --dry-run` or `sync --plan`), ask the user whether to install the dependencies, and run with `--yes` only after explicit approval.
4. **Project & Agent Manager Sync:** If `foxdim.project.json` exists, keep its skills synced (`sync` / `doctor --project`). When starting Agent Manager sessions or worktrees for this project, ensure required skills are synced inside that worktree too.
5. **Path Fallback:** If `{manager_script}` does not exist on this machine, check `~/.agents/skills/agent-skill-manager/scripts/foxdim_skills.py` (or `~/.claude/skills/agent-skill-manager/scripts/foxdim_skills.py`), or reinstall the manager and run `init --controller`.
<!-- agent-skill-manager:end -->
