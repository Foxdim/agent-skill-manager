---
name: foxdim-skill-manager
description: Browse, search, install, update and remove FOXDIM agent skills from a curated catalog. Use when the user asks to find, install, update or remove agent skills, or when the current task matches a catalog skill (e.g. frontend design work may need the astra-html-design skill).
---

# FOXDIM Skill Manager

A curated skill library for AI coding agents. Skill definitions live in `catalog/skills.json` (manually maintained); the CLI in `scripts/foxdim_skills.py` installs them into agent skill directories via git.

## Decision flow for agents

1. When a task arrives, check whether it matches a catalog skill:
   - Run `python scripts/foxdim_skills.py search <keywords>` (or read `catalog/skills.json` directly).
   - Compare the task against each skill's `summary` and `keywords` fields.
2. If a skill matches, tell the user which skill you picked and why, then install it:
   - `python scripts/foxdim_skills.py install <name> --agent kilo --scope global`
   - Without `--agent`, the first entry of the skill's `install.targets` is used.
   - Use `--scope project` for project-local installs, or `--path <dir>` for a custom skills directory.
3. After install, verify the skill file exists (the manager prints a warning if the catalog's `install.verify` file is missing) and read the installed `SKILL.md` before using the skill.
4. If nothing in the catalog matches, proceed without installing anything. Do not install skills speculatively.

## Commands

| Command | Purpose |
| --- | --- |
| `list` | List all catalog skills |
| `search <query>` | Search catalog by name, summaries, keywords, category |
| `info <name>` | Show the full catalog entry (JSON) |
| `install <name>` | Clone the skill repo into the target skills directory |
| `update [name] --all` | `git pull` installed skill(s) |
| `remove <name>` | Delete an installed skill |
| `installed` | List what is installed in a target directory |
| `check` | Validate catalog and print target directories |

## Target directories

| Agent | Global | Project |
| --- | --- | --- |
| kilo | `~/.agents/skills/` | `.agents/skills/` |
| openclaw | `~/.openclaw/skills/` | `.agents/skills/` |
| claude | `~/.claude/skills/` | `.claude/skills/` |
| hermes | `~/.hermes/skills/` | `.hermes/skills/` |

Pass `--path <dir>` to install into any other directory. Each skill declares its
supported agents in `install.targets`; installing for an undeclared agent is rejected.

## Adding a new skill to the catalog

1. Create a GitHub repo containing a valid `SKILL.md` at its root.
2. Add an entry to `catalog/skills.json` following `catalog/_template.json`. Every skill must have `name`, `repo`, `summary` and `keywords` so agents can decide correctly; list supported agents in `install.targets`.
3. Test with `python scripts/foxdim_skills.py info <name>` and a real install into a temporary `--path`.
4. Commit and push.