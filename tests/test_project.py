import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "scripts/brain_army.py"


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.repo = self.tmp / "upstream"
        self.root = self.tmp / "project"
        self.root.mkdir()
        self.repo.mkdir()
        self.git(self.repo, "init", "-b", "main")
        self.first = self.revision("first")
        self.second = self.revision("second")
        self.catalog = self.tmp / "catalog.json"
        self.catalog.write_text(json.dumps({"schemaVersion": 1, "skills": [{
            "name": "demo", "repo": str(self.repo), "summary": "fixture", "commit": self.second,
            "keywords": ["demo"], "install": {"verify": "SKILL.md", "targets": ["kilo", "claude"]},
        }]}), encoding="utf-8")
        self.target = self.root / ".agents/skills/demo"
        self.lock = self.root / "skills.lock.json"

    def git(self, cwd, *args):
        return subprocess.check_output(["git", *args], cwd=cwd, text=True, stderr=subprocess.PIPE).strip()

    def revision(self, label):
        (self.repo / "SKILL.md").write_text(label, encoding="utf-8")
        (self.repo / "skill.deps.json").write_text(json.dumps({
            "python": {"venv": False},
            "postInstall": [{"run": ["{python}", "-c", "print('dependency executed')"]}],
        }), encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-m", label)
        return self.git(self.repo, "rev-parse", "HEAD")

    def cli(self, *args, cwd=None, error=False):
        result = subprocess.run([sys.executable, str(CLI), *args], cwd=cwd or self.root,
                                env={**os.environ, "AGENT_SKILL_MANAGER_CATALOG": str(self.catalog),
                                     "HOME": str(self.tmp), "USERPROFILE": str(self.tmp)},
                                text=True, capture_output=True, stdin=subprocess.DEVNULL)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, not error, (args, result.stdout, result.stderr))
        return result.stderr if error else result.stdout

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*")}

    def test_previews_are_side_effect_free(self):
        self.cli("init", "--skill", "demo", "--skill", "agent-workflow")
        initial = self.snapshot()
        result = self.cli("sync", "--plan")
        self.assertIn("post-install", result.lower())
        self.assertIn("agent-workflow", result)
        self.assertEqual(initial, self.snapshot())
        self.cli("sync", "--frozen", error=True)
        self.assertEqual(initial, self.snapshot())
        self.cli("sync", "--no-deps")
        installed = self.snapshot()
        self.cli("update", "demo", "--project", "--unpin", "--dry-run")
        self.cli("update", "demo", "--project", "--commit", self.first, "--dry-run")
        self.cli("sync", "--plan", "--frozen")
        self.assertEqual(installed, self.snapshot())

    def test_lock_sync_update_rollback(self):
        self.cli("add", "demo", "--commit", self.first[:12], "--no-deps")
        self.assertEqual(json.loads(self.lock.read_text())["skills"]["demo"]["commit"], self.first)
        self.cli("lock")
        self.cli("sync", "--frozen", "--no-deps")
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.first)
        self.assertTrue(json.loads(self.cli("outdated", "--project", "--json"))["demo"]["outdated"])
        self.cli("update", "demo", "--project", "--unpin", "--yes", "--expect-commit", self.first, error=True)
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.first)
        other = self.tmp / "clean"
        other.mkdir()
        for fn in ("skills.project.json", "skills.lock.json"):
            (other / fn).write_bytes((self.root / fn).read_bytes())
        self.cli("sync", "--frozen", "--no-deps", cwd=other)
        self.assertEqual(self.git(other / ".agents/skills/demo", "rev-parse", "HEAD"), self.first)
        update = self.cli("update", "demo", "--commit", self.second, "--project", "--yes")
        self.assertNotIn("dependency executed", update)
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.second)
        self.repo.rename(self.tmp / "offline")
        self.cli("rollback", "demo", "--project", "--yes")
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.first)
        self.assertEqual(json.loads(self.lock.read_text())["skills"]["demo"]["commit"], self.first)
        self.cli("remove", "demo", "--project")
        self.assertFalse(self.target.exists())
        self.assertEqual(json.loads(self.lock.read_text())["skills"], {})

    def test_monorepo_projection_review_lock_and_offline_rollback(self):
        skill = self.repo / "packs/demo"
        skill.mkdir(parents=True)
        (self.repo / "LICENSE").write_bytes(b"fixture license")
        (skill / "SKILL.md").write_text("first instructions")
        old = self.revision("unrelated one")
        (skill / "SKILL.md").write_text("second instructions")
        (skill / "guide.txt").write_text("reference")
        new = self.revision("unrelated two")
        catalog = json.loads(self.catalog.read_text())
        entry = catalog["skills"][0]
        entry.update(license="fixture", licenseSha256=hashlib.sha256(b"fixture license").hexdigest(), commit=new)
        entry["install"]["subdir"] = "packs/demo"
        self.catalog.write_text(json.dumps(catalog))
        self.cli("add", "demo", "--commit", old, "--no-deps")
        self.assertEqual({p.name for p in self.target.iterdir()}, {"SKILL.md", ".git", "LICENSE"})
        self.assertEqual(json.loads(self.lock.read_text())["skills"]["demo"]["subdir"], "packs/demo")
        self.cli("sync", "--frozen")
        before = self.snapshot()
        changes = self.cli("update", "demo", "--project", "--commit", new, "--dry-run")
        self.assertIn("+second instructions", changes)
        self.assertNotIn("unrelated two", changes)
        self.assertEqual(before, self.snapshot())
        self.cli("update", "demo", "--project", "--commit", new, "--expect-commit", new, "--yes")
        self.assertEqual((self.target / "guide.txt").read_text(), "reference")
        self.cli("doctor", "--project")
        self.cli("lock")
        (self.repo / "LICENSE").write_bytes(b"changed terms")
        changed = self.revision("new license")
        self.assertIn("LICENSE", self.cli("update", "demo", "--project", "--commit", changed, "--yes", error=True))
        self.repo.rename(self.tmp / "offline")
        self.cli("rollback", "demo", "--project", "--yes")
        self.assertFalse((self.target / "guide.txt").exists())
        self.assertEqual((self.target / "SKILL.md").read_text(), "first instructions")
        entry["install"]["subdir"] = "packs/other"
        self.catalog.write_text(json.dumps(catalog))
        self.assertIn("source mismatch", self.cli("sync", "--frozen", error=True))
        (self.target / "SKILL.md").write_text("local change")
        self.assertIn("local changes", self.cli("remove", "demo", "--project", error=True))

    def test_rejects_unsafe_subdir(self):
        catalog = json.loads(self.catalog.read_text())
        entry = catalog["skills"][0]
        entry.update(license="fixture", licenseSha256="0" * 64)
        for subdir in ("../escape", "packs/../demo", "C:\\escape", "/abs", ".git", "bad:ref", "a//b"):
            entry["install"]["subdir"] = subdir
            self.catalog.write_text(json.dumps(catalog))
            self.assertIn("subdirectory", self.cli("check", "--strict", error=True))

    def test_profile_and_nested_project(self):
        self.cli("add", "demo", "--profile", "web", "--agent", "claude", "--no-deps")
        self.assertTrue((self.root / ".claude/skills/demo/SKILL.md").is_file())
        status = json.loads(self.cli("status", "--profile", "web", "--json"))
        self.assertEqual(status["projectProfile"], "web")
        self.assertEqual(status["projectSkills"], ["demo"])
        nested = self.root / "src"
        nested.mkdir()
        self.cli("--profile", "web", "sync", "--frozen", "--no-deps", cwd=nested)
        self.assertFalse((nested / "skills.lock.json").exists())
        self.cli("init", "--project-root", str(nested), "--controller")
        self.assertTrue((nested / "AGENTS.md").exists())
        self.cli("sync", "--profile", "missing", error=True)

    def test_refresh_keeps_custom_bytes_and_never_adds_missing_tier(self):
        path = self.root / "AGENTS.md"
        prefix = b"\xef\xbb\xbf  Project rules  \r\n\r\n"
        suffix = b"\r\n# WORKING PROTOCOL\r\nCustom notes without a trailing newline"
        path.write_bytes(prefix + b"<!-- agent-skill-manager:start -->\r\nold\r\n<!-- agent-skill-manager:end -->" + suffix)
        status = json.loads(self.cli("status", "--json"))
        self.assertTrue(status["controllerOutdated"])
        self.assertFalse(status["workflowInstalled"])
        self.cli("init", "--refresh")
        updated = path.read_bytes()
        self.assertTrue(updated.startswith(prefix) and updated.endswith(suffix))
        self.assertNotIn(str(CLI).encode(), updated)
        self.assertNotIn(b"\n", updated.replace(b"\r\n", b""))
        self.assertNotIn(b"agent-workflow:start", updated)
        self.assertFalse(json.loads(self.cli("status", "--json"))["controllerOutdated"])
        self.cli("init", "--refresh")
        self.assertEqual(path.read_bytes(), updated)

    def test_refresh_rejects_partial_or_overlapping_blocks(self):
        path = self.root / "AGENTS.md"
        for content in ("<!-- agent-workflow:start -->\nnotes", "<!-- agent-skill-manager:start -->\n"
                        "<!-- agent-workflow:start -->\n<!-- agent-skill-manager:end -->\n<!-- agent-workflow:end -->"):
            path.write_bytes(content.encode())
            self.cli("init", "--refresh", error=True)
            self.assertEqual(path.read_bytes(), content.encode())

    def test_failed_pin_does_not_leave_unreviewed_checkout(self):
        self.cli("add", "demo", "--commit", "a" * 40, "--no-deps", error=True)
        self.assertFalse(self.target.exists())
        self.assertFalse(self.lock.exists())
        self.assertFalse((self.root / "skills.project.json").exists())

    def test_legacy_short_pin_is_preserved_and_lock_detects_drift(self):
        self.cli("install", "demo", "--scope", "project", "--commit", self.first[:10], "--no-deps")
        manifest = self.target.parent / ".agent-skill-manager.json"
        data = json.loads(manifest.read_text())
        entry = data["skills"]["demo"]
        del entry["pinPolicy"]
        entry["commit"] = self.first[:12]
        entry["pinnedCommit"] = self.first[:10]
        manifest.write_text(json.dumps(data))
        self.cli("init", "--skill", "demo")
        self.cli("sync", "--no-deps")
        self.assertEqual(json.loads(self.lock.read_text())["skills"]["demo"]["commit"], self.first)
        before = self.snapshot()
        self.cli("update", "demo", "--project", "--unpin", error=True)
        self.assertEqual(self.snapshot(), before)
        lock = json.loads(self.lock.read_text())
        lock["skills"]["demo"]["repo"] = "unreviewed"
        self.lock.write_text(json.dumps(lock))
        before = self.snapshot()
        self.cli("sync", "--frozen", "--no-deps", error=True)
        self.assertEqual(self.snapshot(), before)

    def test_unpin_at_same_head_follows_next_branch_update(self):
        self.cli("add", "demo", "--no-deps")
        self.cli("update", "demo", "--project", "--unpin", "--yes")
        third = self.revision("third")
        self.cli("sync", "--frozen", "--no-deps")
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.second)
        self.cli("update", "demo", "--project", "--yes", "--expect-commit", third)
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), third)
        self.assertEqual(json.loads(self.lock.read_text())["skills"]["demo"]["commit"], third)

    def test_project_root_stops_at_nested_git_boundary(self):
        self.cli("init", "--controller")
        nested = self.root / "child"
        nested.mkdir()
        self.git(nested, "init", "-b", "main")
        status = json.loads(self.cli("status", "--json", cwd=nested))
        self.assertFalse(status["controllerInstalled"])
        self.assertEqual(Path(status["instructionsFile"]).parent, nested)

    def test_git_root_wins_over_nested_instructions_and_memory(self):
        self.git(self.root, "init", "-b", "main")
        nested = self.root / "src" / "feature"
        nested.mkdir(parents=True)
        (nested / "AGENTS.md").write_text("local rules")
        (nested / ".agent-docs").mkdir()
        self.cli("init", "--yes", cwd=nested)
        state = json.loads(self.cli("status", "--json", cwd=nested))
        self.assertEqual(Path(state["projectRoot"]), self.root)
        self.assertTrue(state["memoryReady"])
        self.assertEqual((nested / "AGENTS.md").read_text(), "local rules")
        self.assertFalse(list((nested / ".agent-docs").iterdir()))
        memory = self.root / ".agent-docs/PROJECT.md"
        memory.write_text("keep me")
        self.cli("workflow", "install", cwd=nested)
        self.assertEqual(memory.read_text(), "keep me")

    def test_non_git_workspace_and_preview(self):
        (self.root / "pyproject.toml").touch()
        nested = self.root / "src"
        nested.mkdir()
        self.cli("init", "--controller", cwd=nested)
        self.assertFalse((self.root / ".agent-docs").exists())
        rules = self.root / "AGENTS.md"
        rules.write_text("<!-- agent-skill-manager:start -->\nold\n<!-- agent-skill-manager:end -->")
        before = self.snapshot()
        self.assertIn("-old", self.cli("init", "--refresh", "--dry-run", cwd=nested))
        self.assertEqual(before, self.snapshot())
        self.cli("commands", cwd=nested)
        command = self.root / ".kilo/command/brain-army.md"
        self.assertIn("--project-root", command.read_text())
        command.write_text("custom command")
        self.cli("commands", cwd=nested, error=True)
        self.assertEqual(command.read_text(), "custom command")

    def test_claude_commands_keep_custom_alias_and_refresh_managed_alias(self):
        folder = self.root / ".claude/commands"
        folder.mkdir(parents=True)
        old = folder / "skill-manager-init.md"
        old.write_text("<!-- managed by agent-skill-manager -->\nold path")
        custom = folder / "skill-manager-update.md"
        custom.write_text("my command")
        self.cli("commands", "--agent", "claude")
        self.assertIn(CLI.as_posix(), old.read_text())
        self.assertEqual(custom.read_text(), "my command")
        prompt = (folder / "brain-army.md").read_text()
        self.assertIn("for claude", prompt)
        self.assertIn("$ARGUMENTS", prompt)
        self.assertIn("0 changed", self.cli("commands", "--agent", "claude"))

    @unittest.skipIf(os.name == "nt", "symlink privileges")
    def test_redirected_memory_is_rejected(self):
        (self.root / ".agent-docs").symlink_to(self.repo, target_is_directory=True)
        self.cli("workflow", "install", error=True)
        self.assertFalse((self.repo / "PROJECT.md").exists())

    def test_remove_refuses_unmanaged_redirected_and_dirty_paths(self):
        self.assertIn("invalid skill", self.cli("remove", "../other", "--path", str(self.root), "--force", error=True))
        self.git(self.root, "init", "-b", "main", "manual")
        self.assertIn("not managed", self.cli("remove", "manual", "--path", str(self.root), "--force", error=True))
        self.assertTrue((self.root / "manual/.git").exists())
        self.assertTrue((self.repo / "SKILL.md").exists())
        self.cli("add", "demo", "--no-deps")
        (self.target / "custom.txt").write_text("local", encoding="utf-8")
        self.cli("remove", "demo", "--project", error=True)
        self.assertTrue((self.target / "custom.txt").exists())
        if os.name != "nt":
            self.target.rename(self.tmp / "backup")
            self.target.symlink_to(self.repo, target_is_directory=True)
            self.cli("remove", "demo", "--project", "--force", error=True)
            self.assertTrue((self.repo / "SKILL.md").exists())

    def test_global_scope_requires_separate_sync_consent(self):
        self.cli("init", "--scope", "global", "--skill", "demo")
        before = self.snapshot()
        self.assertIn("global", self.cli("sync", "--no-deps", error=True))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.tmp / ".agents/skills/demo").exists())

    def test_malformed_manifest_is_not_overwritten(self):
        self.cli("add", "demo", "--no-deps")
        state = self.target.parent / ".agent-skill-manager.json"
        state.write_text("not valid JSON")
        before = self.snapshot()
        self.cli("remove", "demo", "--project", "--force", error=True)
        self.assertEqual(self.snapshot(), before)

    def test_memory_archive_is_opt_in_and_preserves_notes(self):
        memory = self.root / ".agent-docs"
        memory.mkdir()
        history = memory / "CHANGE.md"
        old = "## 2026-08-11\n- older\n"
        recent = "## 2026-12-22\n- latest\n- related\n"
        history.write_bytes(("# Changes\n" + old + recent).encode())
        before = self.snapshot()
        self.cli("archive", "--keep", "1")
        self.assertEqual(before, self.snapshot())
        self.cli("archive", "--keep", "1", "--yes")
        self.assertEqual(history.read_text(), "# Changes\n" + recent)
        self.assertEqual((memory / "archive/2026-08-11.md").read_text(), old)

    def test_catalog_merge_and_conflicts(self):
        extra = self.tmp / "extra.json"
        extra.write_text(json.dumps({"skills": [{"name": "other", "repo": "local", "summary": "Other"}]}))
        rows = json.loads(self.cli("list", "--json", "--catalog", str(extra)))
        self.assertEqual([r["name"] for r in rows], ["demo", "other"])
        self.cli("list", "--catalog", str(self.catalog), error=True)

    def test_catalog_rejects_invalid_metadata(self):
        catalog = json.loads(self.catalog.read_text())
        original = catalog["skills"][0]
        for invalid in ({"priority": 101}, {"conflicts": ["demo"]}, {"commit": "abcdef0"},
                        {"name": "../other"}, {"compatibleWith": ["one"], "conflicts": ["one"]}):
            with self.subTest(invalid=invalid):
                catalog["skills"][0] = {**original, **invalid}
                self.catalog.write_text(json.dumps(catalog))
                self.cli("check", "--strict", error=True)
