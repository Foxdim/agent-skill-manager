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
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "source"
        self.work = self.base / "my project"
        self.work.mkdir()
        for folder in ("scripts", "templates", "catalog"):
            shutil.copytree(ROOT / folder, self.repo / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "SKILL.md", self.repo / "SKILL.md")
        for args in (["init", "-b", "main"], ["add", "-A"],
                     ["-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-m", "fixture"],
                     ["tag", "test-tag"]):
            subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)
        self.env = {**os.environ, "HOME": str(self.base), "USERPROFILE": str(self.base),
                    "XDG_CONFIG_HOME": str(self.base / ".config"), "BRAIN_ARMY_REPO": self.repo.as_posix()}
        self.env.pop("AGENT_SKILL_MANAGER_CATALOG", None)
        self.env.pop("BRAIN_ARMY_CATALOG", None)

    def streamed(self, *args):
        return subprocess.run([sys.executable, "-I", "-", *args], input=(ROOT / "install.py").read_text(),
                              env=self.env, cwd=self.work, capture_output=True, text=True, timeout=30)

    def test_automatic_install_repeat_and_approved_update(self):
        (self.base / ".config/kilo").mkdir(parents=True)
        (self.base / ".claude").mkdir()
        (self.base / ".codex").mkdir()
        first = self.streamed()
        self.assertEqual(first.returncode, 0, first.stderr)
        for agent in ("Kilo", "Claude Code", "Codex"):
            self.assertIn("Installed: " + agent, first.stdout)
        self.assertFalse((self.work / "AGENTS.md").exists())
        for host in (".config/kilo/command", ".claude/commands"):
            self.assertTrue((self.base / host / "brain-army.md").is_file())
        self.assertIn("Up to date: Kilo", self.streamed().stdout)
        (self.repo / "SKILL.md").write_text("new version")
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-am", "new"],
                       cwd=self.repo, check=True, capture_output=True)
        preview = self.streamed()
        self.assertNotEqual(preview.returncode, 0)
        self.assertIn("Update pending", preview.stderr)
        files = [self.base / folder / "skills/brain-army/SKILL.md" for folder in (".agents", ".claude", ".codex")]
        for path in files:
            self.assertEqual(path.read_bytes(), (ROOT / "SKILL.md").read_bytes())
        update = self.streamed("--yes")
        self.assertEqual(update.returncode, 0, update.stderr)
        for path in files:
            self.assertEqual(path.read_text(), "new version")

    def run_terminal(self, steps):
        import pty
        import select

        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(self.work)
            # Keep a controlling terminal but use stdin for the installer, as curl does.
            os.execve("/bin/sh", ["sh", "-c", 'exec "$1" -I - < "$2"', "sh", sys.executable,
                                  str(ROOT / "install.py")], self.env)
        self.addCleanup(os.close, fd)
        output = b""
        pending = b""
        try:
            for marker, keys in steps:
                while marker not in pending:
                    self.assertTrue(select.select([fd], [], [], 10)[0], output)
                    block = os.read(fd, 8192)
                    self.assertTrue(block, output)
                    output += block
                    pending += block
                pending = pending.split(marker, 1)[1]
                os.write(fd, keys)
        except BaseException:
            os.kill(pid, 9)
            os.waitpid(pid, 0)
            raise
        _, status = os.waitpid(pid, 0)
        self.assertEqual(status, 0, output)

    @unittest.skipIf(os.name == "nt", "POSIX terminal")
    def test_streamed_terminal_selection(self):
        (self.base / ".kilo").mkdir()
        (self.base / ".claude").mkdir()
        self.run_terminal([(b"[x] Claude Code", b"\x1b[B"), (b"> [x] Claude Code", b" "),
                           (b"> [ ] Claude Code", b"\r"), (b"Reload your agent", b"")])
        self.assertTrue((self.base / ".agents/skills/brain-army/SKILL.md").exists())
        self.assertFalse((self.base / ".claude/skills").exists())

    @unittest.skipIf(os.name == "nt", "POSIX terminal")
    def test_terminal_update_decline_and_review(self):
        (self.base / ".kilo").mkdir()
        self.assertEqual(self.streamed("--agent", "kilo").returncode, 0)
        skill = self.base / ".agents/skills/brain-army/SKILL.md"
        original = skill.read_bytes()
        (self.repo / "SKILL.md").write_text("review example\n")
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-am", "new"],
                       cwd=self.repo, check=True, capture_output=True)
        self.run_terminal([(b"[x] Kilo", b"\r"), (b"[y/N/diff]", b"n\n"), (b"Cancelled", b"")])
        self.assertEqual(skill.read_bytes(), original)
        self.run_terminal([(b"[x] Kilo", b"\r"), (b"[y/N/diff]", b"d\n"),
                           (b"+review example", b""), (b"[y/N]", b"y\n"), (b"Updated: Kilo", b"")])
        self.assertEqual(skill.read_text(), "review example\n")

    def test_local_installer_and_project_setup(self):
        base, repo, work, env = self.base, self.repo, self.work, self.env
        dest = base / "global skills" / "brain-army"
        with self.subTest(installer=os.name):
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
