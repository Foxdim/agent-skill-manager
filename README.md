# Brain Army

<p align="center">
  <img src="https://img.shields.io/badge/BRAIN-ARMY-7C5CFC?style=for-the-badge&logo=github&logoColor=white" alt="Brain Army" />
  <img src="https://img.shields.io/badge/PYTHON-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img src="https://img.shields.io/badge/LICENSE-MITNC--1.0-red?style=for-the-badge" alt="License: MITNC-1.0" /></a>
</p>

**One Agent. An Army of Skills.**

Brain Army helps Kilo, Codex, Claude Code, OpenClaw and Hermes select skills, review updates and share project instructions. Requires Git and Python 3.10+; no third-party Python dependencies.

<p align="center">
  <a href="https://www.foxdim.com"><strong>FOXDIM</strong></a> · <a href="https://github.com/Foxdim/brain-army"><strong>GitHub</strong></a>
</p>

---

## Quick Start

After [installation](#1-installation), open your project in Kilo or Claude Code and run:

```text
/brain-army init
```

Use `/brain-army help` for actions, `/brain-army status` to inspect setup, or `/brain-army search threejs` to find skills. `/brain-army update` previews a manager update. Use `/brain-army update instructions` for managed blocks or `/brain-army update NAME` (or `all`) for installed skills. Applying changes requires separate approval. Other hosts can use the Python CLI below.

```bash
# From this checkout (Python 3.10+ and Git). Use python or py on Windows.
manager="$PWD/scripts/brain_army.py"
python3 "$manager" check --strict

# Set project to the existing directory you intend to manage
project=/absolute/path/to/project
python3 "$manager" --project-root "$project" init --controller --skill astra-html-design
python3 "$manager" --project-root "$project" sync --plan
python3 "$manager" --project-root "$project" sync --no-deps

# Check in skills.project.json and skills.lock.json, not downloaded checkouts.
python3 "$manager" --project-root "$project" doctor --project
```

**Upgrading from Agent Skill Manager:** Brain Army 4.0 keeps existing manifests, project locks, instruction markers and the `scripts/skill_manager.py` entry point. New installations use `skills/brain-army`. After upgrading, register `commands` again for each original host and scope, then preview `/brain-army update instructions`. Previously managed slash commands remain aliases. The installer does not delete or move old checkouts. Avoid activating two copies in the same host.

---

## How It Works

Once installed into your agent's global skill folder, `brain-army` manages two layers inside a project's `AGENTS.md`:

1. **Tier 1 — Brain Army Controller:** Keeps routine questions and edits on the fast path. A specialized task can require a skill even for one file. Prefer installed skills and use the router only for ambiguity or uncovered domains. Selection is guidance to the host agent, not an always-running hook.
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

Use a reviewed revision. The installers clone from the configured remote, not uncommitted local changes. `--init` targets the selected project; dependencies require separate approval. Kilo and Claude bootstrap automatically register `/brain-army` globally. For a reviewed source checkout, `python3 "$manager" commands --agent kilo --scope project --project-root "$project"` registers it only in that project. Global targets are `$XDG_CONFIG_HOME/kilo/command/` (default `~/.config/kilo/command/`) and `~/.claude/commands/`; project targets are `.kilo/command/` and `.claude/commands/`. Prompts embed the chosen manager path: regenerate after moving it. Custom commands without the managed marker are not overwritten. Reload the host to rediscover commands if necessary.

**Windows (PowerShell):**

```powershell
./install.ps1 -Agent claude -Tag <reviewed-tag>
```

**macOS / Linux:**

```bash
./install.sh --agent kilo --tag <reviewed-tag>
```

**Manual Git clone:**

```bash
git clone --branch <reviewed-tag> https://github.com/Foxdim/brain-army.git ~/.agents/skills/brain-army
python3 ~/.agents/skills/brain-army/scripts/brain_army.py check --strict
python3 ~/.agents/skills/brain-army/scripts/brain_army.py commands --agent kilo --scope global
```

---

## 2. Updating & Supply-Chain Review

`self-update --dry-run` compares a clean standalone manager checkout with its HTTPS or local Git origin in a temporary directory. It targets `main` unless `--branch NAME` is given, including when installed from a tag. Review the switch and full diff. `self-update --expect-commit FULL_SHA --yes` only fast-forwards to that revision. Repeat any branch override. Re-run `check --strict` and `commands` with the original agent/scope. Preview `init --refresh --dry-run` separately before approving `init --refresh`. This preserves unrelated content and does not install missing tiers. Existing installations using older releases must first upgrade to a reviewed release containing these commands.

Because `SKILL.md` files become agent instructions (a prompt-injection surface), `update` **fetches first and prints the incoming `SKILL.md`, `skill.deps.json`, and `scripts/` diff before modifying your checkout**:

```bash
# Preview incoming commits and SKILL.md / skill.deps.json diffs without applying
python3 "$manager" update --project --all --dry-run

# After review, bind approval to the full target SHA printed by the preview
python3 "$manager" update astra-html-design --project --expect-commit <full-sha> --yes

# Pin an installed skill to an audited commit SHA (or --unpin later)
python3 "$manager" add astra-html-design --commit <sha> --no-deps
```

`update --yes` only approves the revision. Review `deps <name> --project --dry-run` separately, then run `deps <name> --project --yes` only after approval. `update --unpin` follows the branch on future updates; `sync` still reproduces the recorded revision. `rollback <name> --project --dry-run` previews a one-step return to the previous managed commit. Rollback does not undo packages or other side effects. Re-run the installer at a reviewed tag to update the manager itself, then `init --refresh` to update existing managed instruction blocks.

---

## 3. Starting & Activating Skills in a Project

### Explicit Onboarding

Run `/brain-army init` in chat. Starting a conversation does not trigger onboarding:

1. **Step 1 (`AGENTS.md` Controller):** Asks whether to create/update `AGENTS.md` with the **Brain Army Controller** at the very top (preserving existing rules). Declining saves `{"declined": true}` in `.agents/skill-manager.json` so it does not ask again.
2. **Step 2 (`WORKING PROTOCOL`):** Explains the built-in **Agent Workflow** tier and asks whether to append it to `AGENTS.md`.
3. **Dependencies (`skill.deps.json`):** When a skill needs a Python `.venv`, `pip`/`npm` packages, or Playwright browsers, the agent prints the plan (`deps <name> --dry-run`) and asks for your approval before running `deps <name> --yes`.
4. **Agent Manager worktrees:** Commit the instruction and project files for other worktrees to inherit them. Preview `sync --plan` there, then run `sync --frozen --no-deps` against a reviewed lock.

You can also toggle Tier 2 independently (`agent-workflow install` / `agent-workflow remove`) or remove the setup (`brain-army remove`).

### Project Roots, Locks and Profiles

The nearest Git repository or worktree root takes precedence over nested instruction files. Outside Git the manager checks for project settings, memory/state, `.kilo` or `AGENTS.md`, then common package manifests. `status --json` reports `projectRoot`, `instructionsFile`, `memoryDirectory` and `memoryReady`. In an unmarked directory the CLI cannot infer a parent: use `--project-root PATH` to specify the actual root instead of the CLI working directory. The slash commands must confirm an ambiguous root before writing. `workflow install` and `init --workflow` initialize missing `.agent-docs/PROJECT.md` and `CHANGE.md` at that root without replacing notes. Controller-only setup does not opt into memory. Nested files are not automatically moved or removed.

`--path` is an explicit skills directory, not a project root. `--project` selects the project configuration instead of global skills for commands such as `update`, `remove`, `doctor`, `scan` and `deps`.

- `add NAME --no-deps` writes project intent and records an exact full Git revision after a successful installation. Existing name-only projects can run `lock` on their clean managed checkouts or `sync --plan` followed by `sync --no-deps` to create the first lock. Review the resulting lock before sharing.
- `sync --plan` may contact Git remotes and use temporary checkouts. It never installs, writes the project, changes installed Git metadata, or runs dependency steps. `sync --frozen` checks lock membership, source and revision; it never rewrites the lock. Changing an existing revision requires review. `sync` is not a pruning command.
- `add NAME --profile web --agent claude --no-deps` creates an independent named configuration and lock under `profiles.web`. Use `--profile web` on subsequent commands. Profiles targeting the same agent and scope share a physical installation; they do not isolate environments. For isolation use separate worktrees. Keep the base project as the default without `--profile`.
- `remove` rejects unmanaged and redirected directories. Dirty managed checkouts (including ignored files) require `--force`, which discards local changes; it cannot bypass ownership checks. `remove NAME --project` also removes the selected project's intent and lock entry. A project with global scope cannot initiate a global removal; use an explicit global target and edit project intent separately.

### Local Routing

```bash
python3 "$manager" scan --json
python3 "$manager" recommend "Laravel admin dashboard tasarla" --json
python3 "$manager" explain astra-html-design "Laravel admin dashboard tasarla"
python3 "$manager" conflicts
python3 "$manager" list --catalog /path/to/extra.json
```

Routing uses local metadata and never installs or executes a candidate. Each catalog entry may declare `domains`, `intents`, `frameworks`, `priority`, `role` (`primary` or `supporting`), `conflicts`, and `compatibleWith`. Use `--project` with a project `routing` object containing `prefer`, `exclude`, and `frameworks` string lists. `BRAIN_ARMY_CATALOG` (legacy fallback: `AGENT_SKILL_MANAGER_CATALOG`) replaces the default catalog; repeated `--catalog PATH` merges additional trusted local catalogs. Duplicate names are rejected. Catalog sources and untrusted project files must be reviewed before use.

---

## Optional Integrations

**[VibeSkills 4.1.2](https://github.com/foryourhealth111-pixel/Vibe-Skills/releases/tag/v4.1.2)** is a separate runtime, not a bundle imported into the default router. Its [Apache-2.0 license](https://github.com/foryourhealth111-pixel/Vibe-Skills/blob/v4.1.2/LICENSE) does not replace [third-party terms](https://github.com/foryourhealth111-pixel/Vibe-Skills/blob/v4.1.2/THIRD_PARTY_LICENSES.md). The adapter pins the public ZIP and both notices by SHA-256, preserves notices, and uses the upstream Python installer, not a Git checkout. No Vibe code is bundled here.

```bash
python3 "$manager" vibe verify                     # network; no execution or installation
python3 "$manager" vibe install --dry-run          # offline; inspect target and installer argv
# Only after approving the external installer:
python3 "$manager" vibe install --yes
python3 "$manager" vibe status                     # local receipt and file hashes only
python3 "$manager" --project-root "$project" vibe run "original task" --dry-run
```

Repeat `vibe run` with `--yes` **instead of** `--dry-run` only for an explicitly approved launch. It forwards the prompt unchanged to `canonical-entry` with the selected project as artifact root. Arguments can be visible to local processes: do not pass secrets. Use the same `--scope project`, `--agent` or `--path` throughout if not using global Kilo skills. The local receipt detects drift, not authorship or task success. Follow the installed Vibe skill for approval boundaries, re-entry, verification and cleanup. Do not treat launch as delivery. The upstream receipt owns the installation; use the [upstream lifecycle](https://github.com/foryourhealth111-pixel/Vibe-Skills/blob/v4.1.2/docs/install/README.en.md) for updates, not Git `sync`, `update` or `remove`.

**[Borghei Claude-Skills](https://github.com/borghei/Claude-Skills/blob/8af464db1719d78007b18bb60079f805ab857739/LICENSE)** (Amin Borghei) is **MIT + Commons Clause**, not plain MIT. The terms restrict selling the software, including paid products or services deriving substantial value from it. Preserve the full notice and attribution. It is excluded from default recommendations and installs. Search downloads only the digest-pinned registry (411 entries); select by exact path to disambiguate duplicate names. Review terms and the individual source before use.

```bash
python3 "$manager" borghei search code-reviewer
python3 "$manager" borghei select engineering/code-reviewer
# Only if the license is acceptable for the intended use:
python3 "$manager" borghei select engineering/code-reviewer --accept-commons-clause
python3 "$manager" info code-reviewer --catalog ./borghei-code-reviewer.json
python3 "$manager" add code-reviewer --catalog ./borghei-code-reviewer.json --no-deps
```

Selection writes only a new catalog at the project root, never a checkout. Pass that catalog again on future operations, including sync; paths passed via `--catalog` are relative to the invocation directory. Not every upstream skill is independently audited. A selected subtree with its own license or symbolic links requires separate review and is rejected.

## Security Model & Dependencies (`skill.deps.json`)

Skills with runtime tools declare them in `skill.deps.json` at their repo root (see [`catalog/_deps_template.json`](catalog/_deps_template.json)):

- `bins`: required CLI binaries and optional `min` version check.
- `python`: isolated `<skill>/.venv` + `pip` packages or `requirements` file.
- `npm`: local `npm install --no-save --prefix <skill>`.
- `postInstall`: argv lists (`{python}`, `{skill_dir}`) with `os` filter, `optional`, and `check` assertions for `doctor`.

**Security boundary:** Commands run as argv arrays without shell string interpolation, and `postInstall` entrypoints are limited to `{python}`, `python`, `pip`, `npm`, `npx`, and `git`. Note that **`pip`, `npm`, `npx`, and `git` can still execute arbitrary package or postinstall code** — the executable list is only a structural guardrail. Your actual protection is:
1. Inspecting the printed command plan before confirming (`--dry-run` / interactive prompt),
2. Reviewing `update --dry-run` diffs on `SKILL.md` and `skill.deps.json`, and
3. Pinning audited commits via `"commit"` in `catalog/skills.json` (strict validation requires a full 40- or 64-character Git object ID) or `--commit <sha>`. Schema validation does not establish authorship or check remote availability.

`doctor` does not run skill-supplied commands by default. `doctor --deep` previews active checks and `doctor --deep --yes` runs them. Treat checks as executable code. The manager is not a sandbox. The lock covers skill Git revisions only, not third-party dependency versions.

---

## CLI Reference

| Command | Description |
| --- | --- |
| `commands --agent kilo\|claude --scope project\|global` | Register `/brain-army` for the selected host |
| `self-update [--dry-run]` | Preview a manager fast-forward; apply only with `--expect-commit FULL_SHA --yes` |
| `vibe verify\|install\|status\|run` | Verify the pinned release, preview setup, inspect a receipt, or launch the governed runtime |
| `borghei search\|select` | Search the opt-in registry or preview one local catalog entry |
| `status [--json]` | Show `AGENTS.md` Tier 1, Tier 2, Claude `@AGENTS.md` bridge & project skills |
| `init` | Set up `AGENTS.md` tiers (`--controller`, `--workflow`, `--no-workflow`, `--claude-bridge`, `--decline`, `--remove [--all]`, `--yes`, `--skill <name>`) |
| `workflow install\|remove\|decline\|status` | Manage the built-in `WORKING PROTOCOL` tier in `AGENTS.md` |
| `list [--json]` / `search <query> [--json]` | Browse or search `catalog/skills.json` |
| `info <name>` | Print full catalog JSON entry |
| `install <name>` | Clone a verified skill and preview dependencies (`--commit <sha>`, `--no-deps`, `--yes`, `--force`). Only the `deps` command installs packages. |
| `add <name>` / `lock` / `sync` | Record project intent, generate the revision lock, preview or sync (`--plan`, `--frozen`) |
| `outdated` / `rollback <name>` | Compare available revisions or restore the previous managed revision |
| `scan` / `recommend` / `explain` / `conflicts` | Inspect installed skills, select and explain candidates, report conflicts |
| `archive [--keep 25]` | Preview moving whole older `## YYYY-MM-DD` sections of `.agent-docs/CHANGE.md` to `.agent-docs/archive/` by date. Only `--yes` applies; unrecognized formats are not automatically migrated. |
| `update [name] [--all]` | Fetch, show `SKILL.md`/`skill.deps.json` diff, and update (`--dry-run`, `--commit`, `--unpin`, `--yes`) |
| `deps [name] [--project]` | Preview (`--dry-run`), install, or repair `skill.deps.json` dependencies |
| `doctor [name] [--project] [--json]` | Passive checks by default; preview active checks with `--deep` (exit 1 on issues) |
| `installed [--json]` / `remove <name>` | List or remove installed skills |
| `check [--strict]` | Validate catalog schema, required commit pins, templates, and target paths |

---

## Catalog & Contributing a Skill

| Skill | Category | Summary |
| --- | --- | --- |
| **[astra-html-design](https://github.com/Foxdim/astra-html-design-skill)** | `frontend` | Design guide for responsive, accessible HTML, CSS & JS interfaces |
| [seo](https://github.com/Bhanunamikaze/Agentic-SEO-Skill/blob/445c46c268d947fac25c4b57d38aaf723129fe62/LICENSE) | `seo` | MIT; site and repository audits |
| [docmd-skills, docmd-writer, docmd-dev](https://github.com/docmd-io/docmd/blob/db3a8432183f3e1c1677247e39810ed71a7a7995/packages/skills/LICENSE) | `documentation` | MIT; site configuration, writing and framework development |
| [n8n-architect](https://github.com/EtienneLescot/n8n-as-code/blob/1bf5880d8d70e40af5c8b743e2daabf608e0a276/LICENSE) | `automation` | MIT for n8n-as-code, not the n8n platform. Review all `npx` and `update-ai` operations separately. |
| [CloudAI-X Three.js skills](https://github.com/cloudai-x/threejs-skills/tree/208aaaf983468db1eb9d110ad3cb53afbd0039eb/skills) | `3d-graphics` | [MIT](https://github.com/cloudai-x/threejs-skills/blob/208aaaf983468db1eb9d110ad3cb53afbd0039eb/LICENSE); 18 individually installable guides targeting Three.js r188, including React Three Fiber, WebXR, physics and spatial audio. |
| [3dassets](https://github.com/3dassets-dev/3dassets/blob/8c489a614726701529f0c370a1ea4e1d5b522a0f/LICENSE) | `3d-assets` | CC0-1.0; HTTP guide for finding GLB models and game packs. The catalog itself is not bundled. |
| [Three.js Game Skills](https://github.com/majidmanzarpour/threejs-game-skills/blob/def2d5b2525bde4cfc1a4f4be33049f7a09c60c9/LICENSE) | `threejs-games` | MIT; 10 individual skills for game direction, gameplay, graphics, VFX, UI, generation, debugging and QA. |

Use `search cloudai-x/threejs-skills` for the original 18 guides or `search threejs-game-skills` for the 10 game skills. `recommend "Three.js Rapier physics"` selects a guide; `add threejs-physics --no-deps` installs only that guide in your project. This does not install Three.js, Rapier or any npm packages. Existing manual skill directories are not adopted or overwritten.

`add 3dassets --no-deps` installs the skill repository, not its remote models. Read access needs no key. Check the [live license list](https://3dassets.dev/api/v1/licenses) and the individual asset metadata, preserve attribution when present and do not mirror the service. MCP is optional and the manager does not register it.

`add threejs-game-director --no-deps` installs the director alone. Install any required siblings separately in the same scope, for example `threejs-gameplay-systems` for the starter or `threejs-qa-release` for verification. The optional generators use Tripo, Gemini and ElevenLabs. Their service terms and fees are separate from the MIT license. Review scripts, credential access, external requests and costs before use; installation does not authorize these actions.

Use `info NAME` then `add NAME --no-deps` on demand. No package or upstream setup runs as part of a Git skill install. The new Git sources pin `licenseSha256` for the root `LICENSE`. A mismatch blocks the checkout. For monorepos `install.subdir` is part of the lock and manifest. Git history is retained locally, but only the selected subtree and root license are materialized. The projected index intentionally differs from upstream HEAD; manage it through the CLI rather than resetting it with Git.

*(Tier 2 `WORKING PROTOCOL` lives directly in [`templates/agent-workflow.md`](templates/agent-workflow.md).)*

### Adding a Skill (PR or Issue)

We welcome high-signal skills! You can either open a **[Skill Proposal Issue](../../issues/new?template=skill-proposal.yml)** or submit a PR:

1. Ensure the skill has a root `SKILL.md` (and optional `skill.deps.json`) or specify `install.subdir` and a reviewed root `license` and `licenseSha256` for a monorepo.
2. Add an entry to [`catalog/skills.json`](catalog/skills.json) following [`catalog/_template.json`](catalog/_template.json) with an audited `"commit"` SHA (`check --strict` requires a pinned commit SHA for every catalog entry).
3. Run validation and smoke tests locally (also enforced by GitHub Actions CI):
   ```bash
   python scripts/brain_army.py check --strict
   python -m unittest discover -s tests -v
   ```

---

## License

MIT + NO CLAUDE License (MITNC-1.0) — see [LICENSE](LICENSE). Developed by **[FOXDIM](https://www.foxdim.com)**.
