---
description: Initialize Agent Skill Manager at the project root
---
<!-- managed by agent-skill-manager -->
Handle /skill-manager-init for {{agent}}. Use the trusted manager at `{{manager}}` with Python 3.10+. Read the SKILL.md two directories above the script (Case 1). Run `status --json` first. Resolve the intended workspace project root, not a nested shell directory, the installed skill directory, the home directory or filesystem root. If discovery is ambiguous, confirm the absolute project path before writing. Pass that same `--project-root` to every call. Confirm the controller and optional workflow separately. Preserve existing rules and memory. Verify `projectRoot`, `instructionsFile` and `memoryDirectory` afterwards. Do not install other skills or dependencies.
