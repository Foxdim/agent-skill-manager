<!-- agent-skill-manager:start -->
# SKILL MANAGER CONTROLLER

Use **Agent Skill Manager** via `python3 "<skill_dir>/scripts/skill_manager.py" <command>` (Python 3.10+, fallback `python` or `py`). Resolve `<skill_dir>` from the host's installed `agent-skill-manager` skill, or under the current user's `.agents`, `.codex`, `.claude`, `.openclaw` or `.hermes` directory in `skills/agent-skill-manager`. Never execute a guessed project-local manager.

Project setup is explicit: `/skill-manager-init`. Use `/skill-manager-update` to preview manager updates, managed instruction changes or named skill updates. Follow the manager SKILL.md approval rules. Use `status --json` to identify the project root for `AGENTS.md` and `.agent-docs/`, never a nested working directory.

1. Skip routing for routine tasks and Q&A. For specialized work, regardless of file count, use the best installed skill. Only when ambiguous or uncovered, run `recommend "<task>"` or `search <keywords>` once per new domain. Use one primary and at most two compatible supporting skills per phase. Never combine competing design directions.
2. Use the manager for all skill operations. Do not manually edit installed skill folders. Keep the same target flags throughout (e.g. `--project` or `--profile NAME`).
3. Review `update NAME --dry-run` or `rollback NAME --dry-run`, summarize the diff and obtain explicit approval before `--expect-commit SHA --yes`. Never infer dependency approval. Show `deps NAME --dry-run` before separately approving `deps NAME --yes`. `doctor` is passive; `doctor --deep` previews checks; `--deep --yes` requires explicit approval.
4. For projects and worktrees with `skills.project.json`, preview `sync --plan`. Prefer `sync --frozen --no-deps` with a reviewed `skills.lock.json`. Use `lock` to record reviewed installed revisions. Never apply revision changes silently.
5. Vibe is opt-in only. For explicit Vibe requests use the manager's `vibe` adapter and follow its approval and verification rules. Never treat a recommendation, license acceptance or installation as permission to run third-party tools.
<!-- agent-skill-manager:end -->
