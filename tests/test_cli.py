import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI = REPO_ROOT / "scripts" / "skill_manager.py"


def remove_tree(path):
    def on_error(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onerror=on_error)


class SkillManagerCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="skill-manager-test-"))

    def tearDown(self):
        if self.tmp.exists():
            remove_tree(self.tmp)

    def run_cli(self, *args, cwd=None, catalog=None):
        env = os.environ.copy()
        if catalog is not None:
            env["AGENT_SKILL_MANAGER_CATALOG"] = str(catalog)
        else:
            env.pop("AGENT_SKILL_MANAGER_CATALOG", None)
        return subprocess.run(
            [sys.executable, str(CLI), *args],
            cwd=str(cwd or self.tmp),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def git(self, repo, *args):
        res = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
        return res.stdout.strip()

    def test_strict_check_and_codex_target(self):
        res = self.run_cli("check", "--strict", cwd=REPO_ROOT)
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("strict schema & template checks: OK", res.stdout)
        self.assertIn("agent 'codex' global:", res.stdout)
        self.assertIn("agent 'claude' global:", res.stdout)

    def test_two_tier_onboarding_top_prepend_and_claude_bridge(self):
        proj = self.tmp / "proj"
        proj.mkdir()
        (proj / "AGENTS.md").write_text(
            "# Custom Project Rules\n\nKeep public API routes intact.\n",
            encoding="utf-8",
        )

        # Install Tier 1 controller + Claude @AGENTS.md bridge
        r1 = self.run_cli("init", "--agent", "claude", "--controller", cwd=proj)
        self.assertEqual(r1.returncode, 0, msg=r1.stderr)
        self.assertTrue((proj / "CLAUDE.md").exists())
        self.assertIn("@AGENTS.md", (proj / "CLAUDE.md").read_text(encoding="utf-8"))

        # Install Tier 2 built-in workflow
        r2 = self.run_cli("workflow", "install", cwd=proj)
        self.assertEqual(r2.returncode, 0, msg=r2.stderr)

        agents_text = (proj / "AGENTS.md").read_text(encoding="utf-8")
        i_ctrl = agents_text.index("<!-- agent-skill-manager:start -->")
        i_custom = agents_text.index("# Custom Project Rules")
        i_wf = agents_text.index("<!-- agent-workflow:start -->")
        self.assertEqual(i_ctrl, 0)
        self.assertLess(i_ctrl, i_custom)
        self.assertLess(i_custom, i_wf)

        st = json.loads(self.run_cli("status", "--json", cwd=proj).stdout)
        self.assertTrue(st["controllerInstalled"])
        self.assertTrue(st["workflowInstalled"])
        self.assertTrue(st["claudeBridgeInstalled"])

        # Remove both tiers: custom content stays, empty CLAUDE.md deleted
        r3 = self.run_cli("init", "--agent", "claude", "--remove", "--all", cwd=proj)
        self.assertEqual(r3.returncode, 0, msg=r3.stderr)
        self.assertFalse((proj / "CLAUDE.md").exists())
        remaining = (proj / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# Custom Project Rules", remaining)
        self.assertNotIn("agent-skill-manager:start", remaining)
        self.assertNotIn("agent-workflow:start", remaining)

    def test_commit_pinning_and_supply_chain_update_diff(self):
        upstream = self.tmp / "upstream-skill"
        upstream.mkdir()
        (upstream / "SKILL.md").write_text("# Demo Skill\nv1 safe instructions\n", encoding="utf-8")
        (upstream / "skill.deps.json").write_text(
            json.dumps(
                {
                    "python": {"venv": False, "packages": []},
                    "postInstall": [
                        {
                            "id": "echo-check",
                            "description": "Verify python runs",
                            "run": ["{python}", "-c", "print('dep-ok')"],
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        self.git(upstream, "init", "-b", "main")
        self.git(upstream, "add", "-A")
        self.git(upstream, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "v1")
        c1 = self.git(upstream, "rev-parse", "HEAD")

        (upstream / "SKILL.md").write_text("# Demo Skill\nv2 updated prompt surface\n", encoding="utf-8")
        self.git(upstream, "add", "-A")
        self.git(upstream, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "v2")
        c2 = self.git(upstream, "rev-parse", "HEAD")

        catalog_path = self.tmp / "catalog.json"
        catalog_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "skills": [
                        {
                            "name": "demo-skill",
                            "repo": upstream.as_posix(),
                            "branch": "main",
                            "version": "1.0.0",
                            "summary": "Demo skill for pinning and diff tests.",
                            "keywords": ["demo"],
                            "install": {"verify": "SKILL.md", "targets": ["kilo", "codex", "claude"]},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        skills_dir = self.tmp / "installed-skills"

        # 1. Install pinned to c1 (even though upstream main is at c2)
        r_inst = self.run_cli(
            "install",
            "demo-skill",
            "--commit",
            c1[:10],
            "--no-deps",
            "--path",
            str(skills_dir),
            catalog=catalog_path,
        )
        self.assertEqual(r_inst.returncode, 0, msg=r_inst.stderr)
        checked_out = self.git(skills_dir / "demo-skill", "rev-parse", "HEAD")
        self.assertEqual(checked_out, c1)

        # 2. Dry-run unpinned update shows SKILL.md diff without mutating HEAD
        r_dry = self.run_cli(
            "update",
            "demo-skill",
            "--unpin",
            "--dry-run",
            "--path",
            str(skills_dir),
            catalog=catalog_path,
        )
        self.assertEqual(r_dry.returncode, 0, msg=r_dry.stderr)
        self.assertIn("+v2 updated prompt surface", r_dry.stdout)
        self.assertEqual(self.git(skills_dir / "demo-skill", "rev-parse", "HEAD"), c1)

        # 3. Non-interactive update without --yes is blocked by approval gate
        r_block = self.run_cli(
            "update",
            "demo-skill",
            "--unpin",
            "--path",
            str(skills_dir),
            catalog=catalog_path,
        )
        self.assertNotEqual(r_block.returncode, 0)
        self.assertEqual(self.git(skills_dir / "demo-skill", "rev-parse", "HEAD"), c1)

        # 4. Approved update advances to c2
        r_upd = self.run_cli(
            "update",
            "demo-skill",
            "--unpin",
            "--yes",
            "--no-deps",
            "--path",
            str(skills_dir),
            catalog=catalog_path,
        )
        self.assertEqual(r_upd.returncode, 0, msg=r_upd.stderr)
        self.assertEqual(self.git(skills_dir / "demo-skill", "rev-parse", "HEAD"), c2)

        # 5. Deps non-interactive approval gate vs --yes
        r_dep_block = self.run_cli(
            "deps", "demo-skill", "--path", str(skills_dir), catalog=catalog_path
        )
        self.assertNotEqual(r_dep_block.returncode, 0)
        r_dep_ok = self.run_cli(
            "deps", "demo-skill", "--yes", "--path", str(skills_dir), catalog=catalog_path
        )
        self.assertEqual(r_dep_ok.returncode, 0, msg=r_dep_ok.stderr)

    def test_sha256_full_commit_pinning(self):
        upstream = self.tmp / "sha256-skill"
        upstream.mkdir()
        (upstream / "SKILL.md").write_text("# SHA-256 Skill\n", encoding="utf-8")
        self.git(upstream, "init", "--object-format=sha256", "-b", "main")
        self.git(upstream, "add", "-A")
        self.git(upstream, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init")
        full_sha256 = self.git(upstream, "rev-parse", "HEAD")
        self.assertEqual(len(full_sha256), 64)

        catalog_path = self.tmp / "sha256-catalog.json"
        catalog_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "skills": [
                        {
                            "name": "sha256-skill",
                            "repo": upstream.as_posix(),
                            "branch": "main",
                            "commit": full_sha256,
                            "version": "1.0.0",
                            "summary": "SHA-256 repository skill.",
                            "keywords": ["sha256"],
                            "install": {"verify": "SKILL.md", "targets": ["kilo"]},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        r_chk = self.run_cli("check", "--strict", cwd=REPO_ROOT, catalog=catalog_path)
        self.assertEqual(r_chk.returncode, 0, msg=r_chk.stderr)

        skills_dir = self.tmp / "sha256-installed"
        r_inst = self.run_cli(
            "install",
            "sha256-skill",
            "--commit",
            full_sha256,
            "--no-deps",
            "--path",
            str(skills_dir),
            catalog=catalog_path,
        )
        self.assertEqual(r_inst.returncode, 0, msg=r_inst.stderr)
        self.assertEqual(self.git(skills_dir / "sha256-skill", "rev-parse", "HEAD"), full_sha256)

    def test_strict_requires_catalog_commit_pin_and_project_file(self):
        unpinned_catalog = self.tmp / "unpinned-catalog.json"
        unpinned_catalog.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "skills": [
                        {
                            "name": "unpinned-skill",
                            "repo": "https://github.com/example/unpinned-skill.git",
                            "branch": "main",
                            "version": "1.0.0",
                            "summary": "Missing commit pin.",
                            "keywords": ["ui"],
                            "install": {"verify": "SKILL.md", "targets": ["kilo"]},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        r_strict_fail = self.run_cli("check", "--strict", cwd=REPO_ROOT, catalog=unpinned_catalog)
        self.assertNotEqual(r_strict_fail.returncode, 0)
        self.assertIn("missing required pinned 'commit' SHA", r_strict_fail.stderr)

        proj = self.tmp / "proj-new"
        proj.mkdir()
        r_new = self.run_cli("init", "--yes", "--skill", "astra-html-design", cwd=proj)
        self.assertEqual(r_new.returncode, 0, msg=r_new.stderr)
        self.assertTrue((proj / "skills.project.json").exists())
        self.assertIn("scripts/skill_manager.py", (proj / "AGENTS.md").read_text(encoding="utf-8").replace("\\", "/"))
        st = json.loads(self.run_cli("status", "--json", cwd=proj).stdout)
        self.assertTrue(st["projectFileExists"])
        self.assertEqual(Path(st["projectFile"]).name, "skills.project.json")
        self.assertEqual(st["projectSkills"], ["astra-html-design"])


if __name__ == "__main__":
    unittest.main()
