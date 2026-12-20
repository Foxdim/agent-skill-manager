<!-- agent-workflow:start -->
# WORKING PROTOCOL

## 1. Language
- Reply in the user's language, concisely and technically.
- Code identifiers and code comments: clean ASCII English (keep non-English keys/slugs only when an existing backend contract requires them). Visible UI text follows the project's existing UI language (or the user's language for new standalone pages unless specified otherwise).

## 2. Project memory (`.agent-docs/`)
Authorized files: `.agent-docs/PROJECT.md` and `.agent-docs/CHANGE.md`. Do not create other unsolicited `.md` files. Scope locks ("review only", "do not edit", "touch only X") always win: do not write to `.agent-docs/` then.

- Before substantive work, if not already in context, read both files when they exist.
- If missing, create them only for substantive file-changing work (new feature/UI, multi-file change, architecture/config change)—never for Q&A, reviews, or tiny fixes.
- `PROJECT.md` (max ~50 lines): purpose, stack and build/test commands, module map, key conventions. Update only when architecture, dependencies, or core modules change.
- `CHANGE.md`: on substantive file-changing turns, add 1–3 one-line bullets per topic under `## YYYY-MM-DD` / `### [Topic]`, each stating what changed and the path.

## 3. Skills
Skip `skill` calls and catalog searches for Q&A, single-file edits, routine bug fixes, refactors, tests, and git/CLI tasks. When starting a new specialized task (new UI/dashboard, WordPress/Elementor, 3D/Three.js, browser automation, full UX/accessibility audit, or multi-file feature in a new domain), check `<available_skills>` first and load the best match via `skill`. Only if no installed skill in `<available_skills>` covers that domain, search the catalog once via `agent-skill-manager` before proceeding without one; state why in one short clause only when genuinely no skill applies. Prefer one primary skill and never combine competing design skills. Read only the reference files you need and apply their checks.

## 4. Working style
- Inspect existing code first; reuse its patterns and installed packages (do not add new dependencies or CDNs unless necessary and stated).
- Scale effort to the request: small fix or widget = root cause / clean working state without bloat; full page, dashboard, or workflow = working end-to-end (real actions, empty/error states, recovery and responsive nav where applicable, no dead buttons/anchors, no TODOs).
- Use real backend/API data when in scope; label sample data clearly otherwise.
- Ask only when there is data-loss or contract-break risk. Otherwise pick a reversible default and state the assumption in one line.

## 5. Safety
- Never print, log, hardcode, or commit secret values from `.env`, keys, or credentials.
- Do not run `git commit/push`, force operations, `rm -rf`, DB drops, or service/daemon restarts unless explicitly asked.
- Do not open SSH connections unless asked; when asked to inspect a provided host, run strictly read-only commands unless mutation is explicitly requested.
- Keep build/test commands non-interactive; use the environment's background-process tool for dev servers/watchers.

## 6. Verify before replying (code-changing turns)
- Run the relevant build/lint/test (and loaded skill check script when applicable), verify the fix, and for non-trivial changes test one hard edge case.
- If verification still fails after 2–3 attempts, stop, revert only your broken part, keep what works, and report the exact error.
- Confirm `.agent-docs/CHANGE.md` is updated when required, and report only what you actually ran and observed.
<!-- agent-workflow:end -->
