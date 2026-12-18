# FOXDIM Agent Skill Manager

Curated skill library and CLI manager for AI coding agents. Skill definitions are maintained manually in `catalog/skills.json`; the manager installs them into agent skill directories (`~/.agents/skills`, `~/.claude/skills`, ...) via git. Agents read the catalog descriptions and decide which skill to install for a task.

> Türkçe: FOXDIM için hazırlanmış, elle tutulan bir skill kataloğu ve bu kataloğu agent skill dizinlerine kuran CLI. Agent'lar kataloğtaki açıklamaları okuyup göreve uygun skill'i seçer ve kurar.

## Contents

```
foxdim-agent-skill-manager/
├── SKILL.md                  # Agent-facing instructions (install this as a skill)
├── catalog/
│   ├── skills.json           # Manual skill definitions (the source of truth)
│   └── _template.json        # Template for adding new skills
└── scripts/
    └── foxdim_skills.py      # Manager CLI (Python 3, stdlib only)
```

## Quick start

```bash
# See what's in the catalog
python scripts/foxdim_skills.py list

# Search by task keywords
python scripts/foxdim_skills.py search dashboard design

# Install a skill (global, for Kilo)
python scripts/foxdim_skills.py install astra-html-design

# Project-local install, or for Claude Code
python scripts/foxdim_skills.py install astra-html-design --scope project
python scripts/foxdim_skills.py install astra-html-design --agent claude

# Custom target directory
python scripts/foxdim_skills.py install astra-html-design --path ~/.config/myagent/skills

# Keep up to date / clean up
python scripts/foxdim_skills.py update --all
python scripts/foxdim_skills.py installed
python scripts/foxdim_skills.py remove astra-html-design
```

## Commands

| Command | Description |
| --- | --- |
| `list` | List all catalog skills |
| `search <query>` | Search by name, summary, description, keywords, whenToUse |
| `info <name>` | Show the full catalog entry as JSON |
| `install <name>` | Clone the skill repo into the target skills directory (`--force` to replace) |
| `update [name]` / `update --all` | `git pull --ff-only` installed skill(s) |
| `remove <name>` | Delete an installed skill (manifest entry cleaned up) |
| `installed` | List skills present in a target directory |
| `check` | Validate the catalog and print all target directories |

Install flags: `--agent kilo|openclaw|claude|hermes`, `--scope global|project`, `--path <dir>`.

Target directories:

| Agent | Global | Project |
| --- | --- | --- |
| kilo | `~/.agents/skills/` | `.agents/skills/` |
| openclaw | `~/.openclaw/skills/` | `.agents/skills/` |
| claude | `~/.claude/skills/` | `.claude/skills/` |
| hermes | `~/.hermes/skills/` | `.hermes/skills/` |

Each skill declares its supported agents in `install.targets`; `install` without `--agent`
uses the first declared target, and requesting an undeclared agent is rejected
(`--path` bypasses the check).

Installs are tracked in a `.foxdim-skills.json` manifest inside the target skills directory, so `update` and `installed` know what the manager placed there. Manually cloned skills are also detected by `installed` (marked as `manual`).

## Catalog format

Each entry in `catalog/skills.json` (see `catalog/_template.json`):

| Field | Required | Description |
| --- | --- | --- |
| `name` | yes | Unique skill id, also the install directory name |
| `repo` | yes | Git URL of the skill repository |
| `summary` | yes | One-line English description (what the agent matches on) |
| `keywords` | recommended | Search keywords — the main signal for agent decisions together with the summary |
| `branch`, `version`, `license`, `category`, `title` | no | Metadata |
| `install.verify` | no | File that must exist after install (e.g. `SKILL.md`) |
| `install.targets` | recommended | Agents this skill supports (`kilo`, `openclaw`, `claude`, `hermes`); first entry is the install default |

## Adding a skill

1. Publish the skill as a GitHub repo with `SKILL.md` at the root.
2. Add an entry to `catalog/skills.json` following the template. Write `summary`/`keywords` carefully — agents use them to decide whether to install — and list supported agents in `install.targets`.
3. Verify: `python scripts/foxdim_skills.py info <name>`, then test-install with `--path` to a temp dir.
4. Commit and push.

## Using this manager as an agent skill

Copy this repo into your agent's skill directory (or clone it and symlink):

```bash
# Kilo (global)
git clone https://github.com/Foxdim/foxdim-agent-skill-manager.git ~/.agents/skills/foxdim-skill-manager
```

Then the agent reads `SKILL.md`, searches the catalog when relevant, and installs matching skills on demand.

## Current catalog

| Skill | Category | Summary |
| --- | --- | --- |
| [astra-html-design](https://github.com/Foxdim/astra-html-design-skill) | frontend | Design guide for quality, responsive, accessible HTML/CSS/JS interfaces |

## License

MIT — see [LICENSE](LICENSE).