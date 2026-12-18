# 🧰 Agent Skill Manager

<p align="center">
  <img src="https://img.shields.io/badge/AGENT-SKILL%20MANAGER-7C5CFC?style=for-the-badge&logo=github&logoColor=white" />
  <img src="https://img.shields.io/badge/BUILT--IN-AGENT%20WORKFLOW-6546D8?style=for-the-badge&logo=githubactions&logoColor=white" />
  <img src="https://img.shields.io/badge/AI-CODING%20SKILL-00A67E?style=for-the-badge&logo=openai&logoColor=white" />
  <img src="https://img.shields.io/badge/LICENSE-MIT-blue?style=for-the-badge" />
</p>

**One catalog. Two-tier `AGENTS.md` control. Skills installed the moment they are needed.**

Agent Skill Manager is a curated skill ecosystem and CLI for AI coding agents — combining a **Skill Manager Controller** at the top of `AGENTS.md`, a built-in **Agent Workflow (`WORKING PROTOCOL`)** engineering tier, approval-gated dependency setup (`skill.deps.json`), and Agent Manager worktree syncing.

<p align="center">

🌐 **[FOXDIM](https://www.foxdim.com)** · ⭐ **[GitHub Repository](https://github.com/Foxdim/agent-skill-manager)**

</p>

---

## 🚀 What is Agent Skill Manager?

A curated skill catalog (`catalog/skills.json`) paired with a zero-dependency Python 3 CLI (`scripts/foxdim_skills.py`) and built-in `AGENTS.md` templates (`templates/`).

Once installed globally into your coding agent (`~/.agents/skills/agent-skill-manager`, `~/.claude/skills/agent-skill-manager`, …), it upgrades every project with a **two-tier `AGENTS.md` ecosystem**:

1. **Tier 1 — Skill Manager Controller (`<!-- agent-skill-manager:start -->`, placed at the very top of `AGENTS.md`):** Instructs the agent to search/load skills before non-trivial tasks and route all skill installations, updates, and dependency checks through the manager.
2. **Tier 2 — Built-in Agent Workflow (`<!-- agent-workflow:start -->`, optional second tier):** Adds full engineering discipline — `.agent-docs/` project memory (`PROJECT.md` & `CHANGE.md`), codebase pattern reuse, secret/destructive-command safety rules, and mandatory build/lint/test verification before replying.

## ✨ Features

| 🧠 Two-Tier `AGENTS.md` Onboarding | 📚 Curated Skill Catalog |
|---|---|
| Asks before creating or editing `AGENTS.md` | Skills maintained in `catalog/skills.json` |
| Prepends **Skill Manager Controller** at the very top | Search by name, summary, keywords, category |
| Explains & offers **Agent Workflow (`WORKING PROTOCOL`)** | `--json` output for structured agent decisions |
| Remembers declined choices without nagging | Built-in `agent-workflow` + external Git skills |

| 📦 Approval-Gated Dependencies | 🩺 Health Checks & Repair |
|---|---|
| Per-skill `skill.deps.json` | `doctor` verifies bins, venv, packages |
| Isolated Python `.venv` per skill | Post-install `check` assertions |
| `pip` / `npm` package installation | `status` inspects `AGENTS.md` tiers |
| Playwright browsers & OS-filtered steps | `deps <name>` repairs broken environments |

| 💬 Chat & CLI Triggers | 🧩 Agent Manager Ready |
|---|---|
| `agent-skill-manager install` in chat | Worktrees inherit `AGENTS.md` tiers automatically |
| `skill manager install` / `agent-workflow install` | `foxdim.project.json` pins project skills |
| Interactive or flag-driven `init` & `workflow` CLI | `sync` prepares skills inside new worktrees |

## 🛠️ Supported Agents

| Agent | Global directory | Project directory |
| --- | --- | --- |
| Kilo | `~/.agents/skills/` | `.agents/skills/` |
| OpenClaw | `~/.openclaw/skills/` | `.agents/skills/` |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| Hermes | `~/.hermes/skills/` | `.hermes/skills/` |

Custom paths are supported anywhere via `--path <dir>`.

---

## 📦 1. Installation

One command clones `agent-skill-manager` into your agent's global skills directory and validates the catalog. Re-running it updates the existing installation (and automatically migrates any legacy `foxdim-skill-manager` folder).

### Windows

```powershell
# Global install for Kilo
powershell -ExecutionPolicy Bypass -File install.ps1

# Global install + initialize current project (Controller + Workflow + a skill)
powershell -ExecutionPolicy Bypass -File install.ps1 -Init -Skill astra-html-design -Yes
```

One-liner from GitHub:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Foxdim/agent-skill-manager/main/install.ps1)))
```

### macOS / Linux

```bash
# Global install for Kilo
./install.sh

# Global install + initialize current project
./install.sh --init --skill astra-html-design --yes

# One-liner from GitHub
curl -fsSL https://raw.githubusercontent.com/Foxdim/agent-skill-manager/main/install.sh | bash
```

Bootstrap flags: `--agent kilo|openclaw|claude|hermes`, `--dest <dir>`, `--branch`, `--repo`, `--skill <name>` (repeatable), `--init`, `--yes`.

**Manual Git clone alternative:**

```bash
git clone https://github.com/Foxdim/agent-skill-manager.git ~/.agents/skills/agent-skill-manager
python ~/.agents/skills/agent-skill-manager/scripts/foxdim_skills.py check
```

### 🔍 Verify Installation

```bash
python ~/.agents/skills/agent-skill-manager/scripts/foxdim_skills.py check
python ~/.agents/skills/agent-skill-manager/scripts/foxdim_skills.py list
```

---

## 🔄 2. Updating

| Target | Command |
| --- | --- |
| The manager itself | Re-run `install.ps1` / `install.sh` (or `git pull` inside `~/.agents/skills/agent-skill-manager`) |
| One installed skill | `python scripts/foxdim_skills.py update <name>` |
| All installed skills | `python scripts/foxdim_skills.py update --all` |
| Pinned project skills | `python scripts/foxdim_skills.py sync` |
| Health & tier check | `python scripts/foxdim_skills.py status` / `doctor --project` |

`update` records the new commit SHA and version in `.foxdim-skills.json`. Whenever an update changes a skill's `skill.deps.json`, the new dependency plan is printed so you can review and apply it with `deps <name> --yes`.

---

## 💡 3. Starting & Activating Skills in a Project

### A. First-Turn Onboarding or Chat Command

Once `agent-skill-manager` is installed globally, open any project in your agent and either start working normally (automatic first-turn check) or type any of these in chat:

```text
agent-skill-manager install
agent skill manager install
skill manager install
```

The agent runs a clean **2-step interactive onboarding** in your language:

1. **Step 1 — `AGENTS.md` & Skill Manager Controller:**
   - Asks: *"Create `AGENTS.md` (or update existing `AGENTS.md`) and place the **Skill Manager Controller** at the very top?"*
   - On **Yes**, prepends `<!-- agent-skill-manager:start --> ... <!-- agent-skill-manager:end -->` to the **very top** of `AGENTS.md` without touching existing content. This reminds the agent on every turn to search for relevant skills before coding and to run all skill operations (`install`, `update`, `deps`, `remove`) through the manager.
   - On **No** during automatic onboarding, records `.agents/skill-manager.json` (`"declined": true`) so it never nags again.
2. **Step 2 — Built-in Agent Workflow (`WORKING PROTOCOL`):**
   - Explains what **Agent Workflow** adds (project memory in `.agent-docs/PROJECT.md` & `CHANGE.md`, skill & pattern-reuse discipline, secret/destructive-op safety, build/lint/test verification) and asks: *"Also add the **Agent Workflow (`WORKING PROTOCOL`)** tier to `AGENTS.md`?"*
   - On **Yes**, appends `<!-- agent-workflow:start --> ... <!-- agent-workflow:end -->` to `AGENTS.md`, completing the two-tier ecosystem.

Resulting `AGENTS.md` layout:

```markdown
<!-- agent-skill-manager:start -->
# SKILL MANAGER CONTROLLER
... (top-priority skill discovery, manager delegation & dependency approval rules) ...
<!-- agent-skill-manager:end -->

(any existing project instructions remain untouched here)

<!-- agent-workflow:start -->
# WORKING PROTOCOL
... (built-in engineering protocol: language, .agent-docs/ memory, skills, style, safety, verification) ...
<!-- agent-workflow:end -->
```

You can also manage the second tier independently in chat (`agent-workflow install` / `agent-workflow remove`) or remove the setup (`agent-skill-manager remove`).

### B. Installing Skills & Dependency Approval Gate

Whenever you ask the agent for a task (or say *"install a skill for X"*), `AGENTS.md` directs it to search the catalog (`search <keywords>`) and install matching skills via the manager.

When a skill includes `skill.deps.json` (Python `.venv`, `pip`/`npm` packages, Playwright browsers, etc.):

1. The manager prints every command in the dependency plan (`deps <name> --dry-run` / `sync --plan`).
2. **The agent asks you first:** *"Should I install these dependencies?"*
3. Only after your explicit approval does it run with `--yes`.

### C. Agent Manager Sessions & Worktrees

When you spawn parallel Agent Manager sessions or Git worktrees:

1. Every worktree inherits `AGENTS.md` (both the top **Skill Manager Controller** and **Working Protocol**).
2. If the project pins skills in `foxdim.project.json` (via `add <skill>` or `init --skill <skill>`), run `sync` inside the worktree (or `install <name> --path <worktree>/.agents/skills`) so required skills are ready for that session too — with the same user approval gate for dependencies.

---

## 🧩 Skill Dependencies (`skill.deps.json`)

A skill repository can declare its runtime requirements in `skill.deps.json` at its root (template: [`catalog/_deps_template.json`](catalog/_deps_template.json)):

```json
{
  "bins": [
    { "name": "node", "check": ["node", "--version"], "min": "18" }
  ],
  "python": {
    "venv": true,
    "packages": ["playwright>=1.45"]
  },
  "npm": { "packages": [] },
  "postInstall": [
    {
      "id": "playwright-browsers",
      "description": "Download Chromium for Playwright",
      "run": ["{python}", "-m", "playwright", "install", "chromium"],
      "check": ["{python}", "-c", "import playwright"],
      "os": ["windows", "darwin", "linux"]
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `bins[]` | Required CLI tools; `check` prints version, `min` enforces minimum version |
| `python.venv` | Creates `<skill>/.venv` so packages never pollute global Python |
| `python.packages` / `python.requirements` | `pip` packages or requirements file inside the skill repo |
| `npm.packages` | Installed locally via `npm install --no-save --prefix <skill>` |
| `postInstall[]` | Argv steps supporting `{python}` / `{skill_dir}`, `os` filter, `optional`, and `check` |

**Security:** `postInstall` executables are restricted to `{python}`, `python`, `pip`, `npm`, `npx`, and `git` (never arbitrary shell strings), and always require user confirmation unless `--yes` is explicitly passed after approval.

---

## ⌨️ CLI Commands

| Command | Description |
| --- | --- |
| `status [--json]` | Inspect `AGENTS.md` Tier 1 (Controller), Tier 2 (Workflow) & project skills |
| `init` | Interactive 2-step `AGENTS.md` setup (`--controller`, `--workflow`, `--no-workflow`, `--decline`, `--remove [--all]`, `--yes`, `--skill <name>`) |
| `workflow install\|remove\|decline\|status` | Manage the built-in Agent Workflow (`WORKING PROTOCOL`) tier in `AGENTS.md` |
| `list [--json]` | List all catalog skills (external & built-in) |
| `search <query> [--json]` | Search catalog by name, summary, keywords, category |
| `info <name>` | Show full catalog entry as JSON |
| `install <name>` | Install a skill and set up dependencies (`--force`, `--no-deps`, `--yes`) |
| `add <name>` | Pin a skill in `foxdim.project.json` and install it |
| `sync [--plan] [--no-deps] [--yes]` | Install/update all skills listed in `foxdim.project.json` |
| `update [name] [--all]` | `git pull` installed skill(s) and check changed dependencies |
| `remove <name>` | Remove an installed skill |
| `installed [--json]` | List skills installed in a target directory |
| `deps [name] [--project] [--dry-run] [--yes]` | Preview, install, or repair `skill.deps.json` dependencies |
| `doctor [name] [--project] [--json]` | Health-check skills & dependencies (exit 1 on problems) |
| `check` | Validate catalog JSON and print agent target paths |

---

## 📋 Current Catalog

| Skill | Category | Mode | Summary |
| --- | --- | --- | --- |
| **[agent-workflow](https://github.com/Foxdim/agent-workflow)** | `workflow` | **Built-in (Tier 2)** | Structured engineering `WORKING PROTOCOL` for `AGENTS.md`: `.agent-docs/` memory, skill selection, discipline, safety & verification |
| **[astra-html-design](https://github.com/Foxdim/astra-html-design-skill)** | `frontend` | External Git | Design guide for modern, responsive, accessible HTML, CSS & JS interfaces |

### Adding a New Skill to the Catalog

1. Publish a GitHub repo containing `SKILL.md` at its root (and optional `skill.deps.json`).
2. Add an entry to [`catalog/skills.json`](catalog/skills.json) following [`catalog/_template.json`](catalog/_template.json) with clear `summary` and `keywords`.
3. Test with `python scripts/foxdim_skills.py info <name>` and `install <name> --path <temp_dir>`.
4. Commit and push.

---

## 🎯 Design Philosophy

> Control at the top. Discipline in the workflow. The right skill before the right guess.

- 🧭 **Top-of-file authority:** `AGENTS.md` starts with the Skill Manager Controller so the agent never forgets to check skills or use the manager.
- 🧱 **Modular two-tier setup:** Use the Skill Manager Controller alone, or layer the built-in `WORKING PROTOCOL` right underneath it.
- 🔒 **Consent at every boundary:** `AGENTS.md` creation, Workflow addition, and `skill.deps.json` installations all ask before acting.
- 🩺 **Observable & repairable:** `status` and `doctor` tell you the exact state; `init`, `workflow`, and `deps` repair it cleanly.

---

## 🤝 Contributing

Contributions, new skill proposals, and improvements are welcome:

- Open an issue for bugs or ideas.
- Propose new catalog skills or dependency templates.
- Submit a pull request.

## 📄 License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.

---

<p align="center">

### ✨ Controlled agents. Structured workflows. Skills on demand.

**Developed by FOXDIM**

🌐 [www.foxdim.com](https://www.foxdim.com)

[![FOXDIM](https://img.shields.io/badge/FOXDIM-Technology%20%26%20Software-6546D8?style=for-the-badge)](https://www.foxdim.com)

</p>
