# Agent Skill Manager

<p align="center">
  <img src="https://img.shields.io/badge/AGENT-SKILL%20MANAGER-7C5CFC?style=for-the-badge&logo=github&logoColor=white" />
  <img src="https://img.shields.io/badge/PYTHON-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img src="https://img.shields.io/badge/LICENSE-MITNC--1.0-red?style=for-the-badge" alt="License: MITNC-1.0" /></a>
</p>

Skill installer, dependency runner, and two-tier `AGENTS.md` controller for AI coding agents (Kilo, Codex, Claude Code, OpenClaw, Hermes). Python 3 stdlib only.

<p align="center">
  <a href="https://www.foxdim.com"><strong>FOXDIM</strong></a> · <a href="https://github.com/Foxdim/agent-skill-manager"><strong>GitHub</strong></a>
</p>

---

## Quick Start

```bash
# 1. Install the manager globally (release-pinned)
curl -fsSL https://raw.githubusercontent.com/Foxdim/agent-skill-manager/v2.1.0/install.sh | bash -s -- --tag v2.1.0

# 2. Initialize your project (adds Controller to AGENTS.md + optional WORKING PROTOCOL)
python ~/.agents/skills/agent-skill-manager/scripts/skill_manager.py init

# 3. Install or inspect skills
python ~/.agents/skills/agent-skill-manager/scripts/skill_manager.py install astra-html-design
```

*(Windows PowerShell one-liner below under [Installation](#1-installation).)*

---

## How It Works

Once installed into your agent's global skill folder, `agent-skill-manager` manages two layers inside a project's `AGENTS.md`:

1. **Tier 1 — Skill Manager Controller (`<!-- agent-skill-manager:start -->`, prepended at the very top of `AGENTS.md`):** Uses a **zero-overhead fast path** (skips CLI calls for Q&A, single-file edits, routine bug fixes, refactors, tests, git/CLI tasks, and skills already visible in `<available_skills>`), searches `catalog/skills.json` at most once when starting an uncovered specialized domain, and routes all skill operations (`install`, `update`, `deps`, `remove`) through the CLI.
2. **Tier 2 — Working Protocol (`<!-- agent-workflow:start -->`, optional built-in tier):** Adds `.agent-docs/` project memory (`PROJECT.md` & `CHANGE.md`), pattern reuse rules, safety constraints, and build/lint/test verification before replying.

> **Claude Code support:** Claude Code reads `CLAUDE.md` instead of `AGENTS.md`. Running `init --agent claude` (or running `init` in any repo that already has `CLAUDE.md` or `.claude/`) automatically adds `@AGENTS.md` to `CLAUDE.md` so both tiers load in Claude Code.

### Supported Agents

| Agent | Global skills path | Project skills path | Instructions file |
| --- | --- | --- | --- |
| **Kilo** | `~/.agents/skills/` | `.agents/skills/` | `AGENTS.md` |
| **Codex** | `~/.codex/skills/` | `.agents/skills/` | `AGENTS.md` |
| **Claude Code** | `~/.claude/skills/` | `.claude/skills/` | `CLAUDE.md` (`@AGENTS.md` bridge) |
| **OpenClaw** | `~/.openclaw/skills/` | `.agents/skills/` | `AGENTS.md` |
| **Hermes** | `~/.hermes/skills/` | `.hermes/skills/` | `AGENTS.md` |

Custom directories work anywhere with `--path <dir>`.

---

## 1. Installation

Pinning to a release tag (`v2.1.0`) is recommended over piping `main`.

**Windows (PowerShell):**

```powershell
# Release-pinned one-liner
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Foxdim/agent-skill-manager/v2.1.0/install.ps1))) -Tag v2.1.0

# From a local checkout (e.g. for Claude Code or Codex)
powershell -ExecutionPolicy Bypass -File install.ps1 -Agent claude
```

**macOS / Linux:**

```bash
# Release-pinned one-liner
curl -fsSL https://raw.githubusercontent.com/Foxdim/agent-skill-manager/v2.1.0/install.sh | bash -s -- --tag v2.1.0

# From a local checkout
./install.sh --agent codex
```

**Manual Git clone:**

```bash
git clone --branch v2.1.0 https://github.com/Foxdim/agent-skill-manager.git ~/.agents/skills/agent-skill-manager
python ~/.agents/skills/agent-skill-manager/scripts/skill_manager.py check --strict
```

---

## 2. Updating & Supply-Chain Review

Because `SKILL.md` files become agent instructions (a prompt-injection surface), `update` **fetches first and prints the incoming `SKILL.md`, `skill.deps.json`, and `scripts/` diff before modifying your checkout**:

```bash
# Preview incoming commits and SKILL.md / skill.deps.json diffs without applying
python scripts/skill_manager.py update --all --dry-run

# Interactive review & apply (or pass --yes after reviewing --dry-run output)
python scripts/skill_manager.py update astra-html-design

# Pin an installed skill to an audited commit SHA (or --unpin later)
python scripts/skill_manager.py install astra-html-design --commit <sha>
```

To update the manager itself, re-run `install.ps1` / `install.sh` with `-Tag <new-tag>` (or without `-Tag` to track `main`).

---

## 3. Starting & Activating Skills in a Project

### Chat or First-Turn Onboarding

Open a project in your agent (or type `agent-skill-manager install` / `skill manager install` in chat):

1. **Step 1 (`AGENTS.md` Controller):** Asks whether to create/update `AGENTS.md` with the **Skill Manager Controller** at the very top (preserving existing rules). Declining saves `{"declined": true}` in `.agents/skill-manager.json` so it does not ask again.
2. **Step 2 (`WORKING PROTOCOL`):** Explains the built-in **Agent Workflow** tier and asks whether to append it to `AGENTS.md`.
3. **Dependencies (`skill.deps.json`):** When a skill needs a Python `.venv`, `pip`/`npm` packages, or Playwright browsers, the agent prints the plan (`deps <name> --dry-run`) and asks for your approval before running `deps <name> --yes`.
4. **Agent Manager worktrees:** Worktrees inherit `AGENTS.md` (and `CLAUDE.md`). If `skills.project.json` pins project skills (`add <name>`), run `sync` inside the worktree to install them there too.

You can also toggle Tier 2 independently (`agent-workflow install` / `agent-workflow remove`) or remove the setup (`agent-skill-manager remove`).

---

## Security Model & Dependencies (`skill.deps.json`)

Skills with runtime tools declare them in `skill.deps.json` at their repo root (see [`catalog/_deps_template.json`](catalog/_deps_template.json)):

- `bins`: required CLI binaries and optional `min` version check.
- `python`: isolated `<skill>/.venv` + `pip` packages or `requirements` file.
- `npm`: local `npm install --no-save --prefix <skill>`.
- `postInstall`: argv lists (`{python}`, `{skill_dir}`) with `os` filter, `optional`, and `check` assertions for `doctor`.

**Security boundary:** Commands run as argv arrays without shell string interpolation, and `postInstall` entrypoints are limited to `{python}`, `python`, `pip`, `npm`, `npx`, and `git`. Note that **`pip`, `npm`, `npx`, and `git` can still execute arbitrary package or postinstall code** — the executable list is only a structural guardrail. Your actual protection is:
1. Inspecting the printed command plan before confirming (`--dry-run` / interactive prompt),
2. Reviewing `update --dry-run` diffs on `SKILL.md` and `skill.deps.json`, and
3. Pinning audited commits via `"commit"` in `catalog/skills.json` (enforced by `check --strict` in CI) or `--commit <sha>`.

---

## CLI Reference

| Command | Description |
| --- | --- |
| `status [--json]` | Show `AGENTS.md` Tier 1, Tier 2, Claude `@AGENTS.md` bridge & project skills |
| `init` | Set up `AGENTS.md` tiers (`--controller`, `--workflow`, `--no-workflow`, `--claude-bridge`, `--decline`, `--remove [--all]`, `--yes`, `--skill <name>`) |
| `workflow install\|remove\|decline\|status` | Manage the built-in `WORKING PROTOCOL` tier in `AGENTS.md` |
| `list [--json]` / `search <query> [--json]` | Browse or search `catalog/skills.json` |
| `info <name>` | Print full catalog JSON entry |
| `install <name>` | Clone skill & run dependency flow (`--commit <sha>`, `--no-deps`, `--yes`, `--force`) |
| `add <name>` / `sync` | Pin skill in `skills.project.json` / sync all project-pinned skills |
| `update [name] [--all]` | Fetch, show `SKILL.md`/`skill.deps.json` diff, and update (`--dry-run`, `--commit`, `--unpin`, `--yes`) |
| `deps [name] [--project]` | Preview (`--dry-run`), install, or repair `skill.deps.json` dependencies |
| `doctor [name] [--project] [--json]` | Verify binaries, venv, packages, and post-install checks (exit 1 on issues) |
| `installed [--json]` / `remove <name>` | List or remove installed skills |
| `check [--strict]` | Validate catalog schema, required commit pins, templates, and target paths |

---

## Catalog & Contributing a Skill

| Skill | Category | Summary |
| --- | --- | --- |
| **[astra-html-design](https://github.com/Foxdim/astra-html-design-skill)** | `frontend` | Design guide for responsive, accessible HTML, CSS & JS interfaces |

*(Tier 2 `WORKING PROTOCOL` lives directly in [`templates/agent-workflow.md`](templates/agent-workflow.md).)*

### Adding a Skill (PR or Issue)

We welcome high-signal skills! You can either open a **[Skill Proposal Issue](../../issues/new?template=skill-proposal.yml)** or submit a PR:

1. Ensure the skill repository has a root `SKILL.md` (and optional `skill.deps.json`).
2. Add an entry to [`catalog/skills.json`](catalog/skills.json) following [`catalog/_template.json`](catalog/_template.json) with an audited `"commit"` SHA (`check --strict` requires a pinned commit SHA for every catalog entry).
3. Run validation and smoke tests locally (also enforced by GitHub Actions CI):
   ```bash
   python scripts/skill_manager.py check --strict
   python -m unittest discover -s tests -v
   ```

---

## License

MIT + NO CLAUDE License (MITNC-1.0) — see [LICENSE](LICENSE). Developed by **[FOXDIM](https://www.foxdim.com)**.
