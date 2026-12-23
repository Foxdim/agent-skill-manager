import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BootstrapTests(unittest.TestCase):
    def test_local_installer_and_project_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            repo = base / "source"
            dest = base / "global skills" / "brain-army"
            work = base / "my project"
            work.mkdir()
            for folder in ("scripts", "templates", "catalog"):
                shutil.copytree(ROOT / folder, repo / folder, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copyfile(ROOT / "SKILL.md", repo / "SKILL.md")
            for args in (["init", "-b", "main"], ["add", "-A"],
                         ["-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-m", "fixture"],
                         ["tag", "test-tag"]):
                subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
            env = {**os.environ, "HOME": tmp, "USERPROFILE": tmp, "XDG_CONFIG_HOME": str(base / ".config")}
            env.pop("AGENT_SKILL_MANAGER_CATALOG", None)
            env.pop("BRAIN_ARMY_CATALOG", None)
            if os.name == "nt":
                command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "install.ps1"),
                           "-Repo", repo.as_posix(), "-Dest", str(dest), "-Tag", "test-tag", "-Init", "-Yes"]
            else:
                command = ["bash", str(ROOT / "install.sh"), "--repo", str(repo), "--dest", str(dest),
                           "--tag", "test-tag", "--init", "--yes"]
            for _ in range(2):
                result = subprocess.run(command, env=env, cwd=work, capture_output=True, text=True, stdin=subprocess.DEVNULL)
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            status = subprocess.check_output([sys.executable, str(dest / "scripts/brain_army.py"), "status", "--json"],
                                             env=env, cwd=work, text=True)
            self.assertTrue(json.loads(status)["controllerInstalled"])
            self.assertTrue(json.loads(status)["workflowInstalled"])
            folder = base / ".config/kilo/command"
            self.assertEqual(list(folder.iterdir()), [folder / "brain-army.md"])
            prompt = (folder / "brain-army.md").read_text(encoding="utf-8")
            for text in ((dest / "scripts/brain_army.py").as_posix(), "/brain-army init", "/brain-army update", "$ARGUMENTS"):
                self.assertIn(text, prompt)
            legacy = subprocess.check_output([sys.executable, str(dest / "scripts/skill_manager.py"), "status", "--json"],
                                             env=env, cwd=work, text=True)
            self.assertEqual(json.loads(legacy), json.loads(status))
            self.assertEqual((work / "AGENTS.md").read_text(encoding="utf-8").count("<!-- agent-workflow:start -->"), 1)
            (repo / "SKILL.md").write_text("updated instructions", encoding="utf-8")
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-am", "new"],
                           cwd=repo, check=True, capture_output=True)
            sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
            update = [sys.executable, str(dest / "scripts/brain_army.py"), "self-update"]
            self.assertIn(sha, subprocess.check_output([*update, "--dry-run"], cwd=work, env=env, text=True))
            wrong = subprocess.run([*update, "--yes", "--expect-commit", "0" * 40], cwd=work, env=env, capture_output=True)
            self.assertNotEqual(wrong.returncode, 0)
            self.assertEqual((dest / "SKILL.md").read_bytes(), (ROOT / "SKILL.md").read_bytes())
            subprocess.run([*update, "--yes", "--expect-commit", sha], cwd=work, env=env, check=True, capture_output=True)
            self.assertEqual((dest / "SKILL.md").read_text(), "updated instructions")
            (dest / "SKILL.md").write_text("local edit", encoding="utf-8")
            result = subprocess.run(command, env=env, cwd=work, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((dest / "SKILL.md").read_text(), "local edit")
