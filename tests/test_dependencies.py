import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
CLI = SCRIPTS / "skill_manager.py"

DEPS_FAIL_STEP = {
    "id": "fail-marker",
    "description": "fails if executed",
    "run": ["{python}", "-c", "raise SystemExit(3)"],
}
DEPS_OK_STEP = {
    "id": "ok-marker",
    "description": "prints a marker",
    "run": ["{python}", "-c", "print('dep-ok-marker')"],
}


def remove_tree(path):
    def on_error(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onerror=on_error)


class DepsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="asm-deps-test-"))
        self.skills = self.tmp / "skills"
        self.skills.mkdir()
        self.catalog = self.tmp / "catalog.json"
        self.catalog.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "skills": [
                        {
                            "name": "demo-skill",
                            "repo": (self.tmp / "fake-repo").as_posix(),
                            "branch": "main",
                            "summary": "Fixture demo skill.",
                            "keywords": ["demo"],
                            "install": {"verify": "SKILL.md", "targets": ["kilo"]},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        if self.tmp.exists():
            remove_tree(self.tmp)

    def run_cli(self, *args, cwd=None):
        env = os.environ.copy()
        env["AGENT_SKILL_MANAGER_CATALOG"] = str(self.catalog)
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

    def make_skill(self, deps, name="demo-skill", root=None, manifest=False):
        target = Path(root or self.skills) / name
        target.mkdir(parents=True, exist_ok=True)
        (target / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
        if deps is not None:
            (target / DEPS_NAME).write_text(json.dumps(deps), encoding="utf-8")
        if manifest:
            manifest_path = Path(root or self.skills) / ".agent-skill-manager.json"
            data = {"skills": {}}
            if manifest_path.exists():
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
            data["skills"][name] = {"repo": (self.tmp / "fake-repo").as_posix(),
                                     "commit": "a" * 40, "branch": "main"}
            manifest_path.write_text(json.dumps(data), encoding="utf-8")
        return target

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


DEPS_NAME = "skill.deps.json"


class TestDepsCommand(DepsTestCase):
    def test_dry_run_shows_exact_argv_without_running(self):
        self.make_skill({"python": {"venv": False}, "postInstall": [DEPS_FAIL_STEP]})
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("[fail-marker]", res.stdout)
        self.assertIn("raise SystemExit(3)", res.stdout)
        self.assertNotIn("fail-marker: exit", res.stdout)

    def test_yes_runs_steps_and_never_marks_unmanaged_directory(self):
        self.make_skill({"python": {"venv": False}, "postInstall": [DEPS_OK_STEP]}, manifest=False)
        res = self.run_cli("deps", "demo-skill", "--yes", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("dep-ok-marker", res.stdout)
        self.assertFalse((self.skills / ".agent-skill-manager.json").exists())

    def test_yes_updates_only_existing_managed_entry(self):
        self.make_skill({"python": {"venv": False}, "postInstall": [DEPS_OK_STEP]}, manifest=True)
        res = self.run_cli("deps", "demo-skill", "--yes", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        manifest = json.loads((self.skills / ".agent-skill-manager.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["skills"]["demo-skill"]["deps"], "installed")

    def test_non_interactive_run_requires_yes(self):
        self.make_skill({"python": {"venv": False}, "postInstall": [DEPS_OK_STEP]})
        res = self.run_cli("deps", "demo-skill", "--path", str(self.skills))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("--yes", res.stderr)

    def test_path_program_rejected_exact_name_guard(self):
        self.make_skill(
            {"postInstall": [{"id": "sneaky", "run": ["/usr/bin/git", "status"]}]}
        )
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("disallowed program", res.stderr)

    def test_exact_allowed_program_passes_validation(self):
        self.make_skill({"postInstall": [{"id": "ok", "run": ["git", "--version"]}]})
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)

    def test_npm_only_plan_has_no_venv_step(self):
        self.make_skill({"npm": {"packages": ["left-pad"]}})
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("npm-packages", res.stdout)
        self.assertNotIn("python-venv", res.stdout)

    def test_python_plan_creates_venv_but_venv_false_skips_it(self):
        self.make_skill({"python": {"packages": ["somepkg>=1"]}})
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertIn("python-venv", res.stdout)
        self.assertIn("python-packages", res.stdout)

        other = self.tmp / "skills2"
        other.mkdir()
        self.make_skill({"python": {"venv": False, "packages": ["somepkg"]}}, root=other)
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(other))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertNotIn("python-venv", res.stdout)
        self.assertIn("python-packages", res.stdout)

    def test_os_filter_excludes_step(self):
        self.make_skill(
            {
                "python": {"venv": False},
                "postInstall": [
                    {**DEPS_OK_STEP, "os": ["linux" if os.name == "nt" else "windows"]},
                ],
            }
        )
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("nothing to do", res.stdout + res.stderr + "")
        self.assertNotIn("ok-marker", res.stdout)

    def test_project_scope_uses_project_skills_without_name(self):
        proj = self.tmp / "proj"
        proj.mkdir()
        (proj / "skills.project.json").write_text(
            json.dumps({"agent": "kilo", "scope": "project", "skills": ["demo-skill"]}),
            encoding="utf-8",
        )
        root = proj / ".agents" / "skills"
        self.make_skill({"python": {"venv": False}, "postInstall": [DEPS_FAIL_STEP]}, root=root)
        res = self.run_cli("deps", "--project", "--dry-run", cwd=proj)
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("demo-skill", res.stdout)
        self.assertIn("[fail-marker]", res.stdout)

    def test_missing_skill_fails(self):
        res = self.run_cli("deps", "demo-skill", "--dry-run", "--path", str(self.skills))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("not installed", res.stderr)

    def test_named_project_deps_never_run_other_skills(self):
        (self.tmp / "skills.project.json").write_text(json.dumps({"skills": ["demo-skill", "other"]}))
        root = self.tmp / ".agents/skills"
        self.make_skill({"postInstall": [DEPS_OK_STEP]}, root=root)
        self.make_skill({"postInstall": [DEPS_FAIL_STEP]}, name="other", root=root)
        result = self.run_cli("deps", "demo-skill", "--project", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("fail-marker", result.stdout)


class TestDoctorCommand(DepsTestCase):
    def test_passive_reports_missing_bin_without_running_checks(self):
        self.make_skill(
            {
                "bins": [
                    {
                        "name": "definitely-missing-bin-zz",
                        "check": ["definitely-missing-bin-zz", "--version"],
                        "min": "1",
                    }
                ]
            }
        )
        res = self.run_cli("doctor", "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 1)
        self.assertNotIn("Traceback", res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["demo-skill"]["status"], "problems")
        self.assertIn("missing program: definitely-missing-bin-zz", data["demo-skill"]["issues"])

    def test_deep_previews_checks_and_never_runs_them(self):
        self.make_skill(
            {
                "python": {"venv": False},
                "postInstall": [
                    {"id": "bad-check", "check": ["{python}", "-c", "raise SystemExit(4)"]},
                ],
            }
        )
        res = self.run_cli("doctor", "--deep", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("preview only", res.stdout)
        self.assertIn("raise SystemExit(4)", res.stdout)
        self.assertNotIn("deep checks executed", res.stdout)

    def test_deep_yes_executes_checks_and_reports_without_crash(self):
        self.make_skill(
            {
                "bins": [
                    {
                        "name": "definitely-missing-bin-zz",
                        "check": ["definitely-missing-bin-zz", "--version"],
                        "min": "1",
                    }
                ],
                "python": {"venv": False},
                "postInstall": [
                    {"id": "bad-check", "check": ["{python}", "-c", "raise SystemExit(4)"]},
                ],
            }
        )
        res = self.run_cli("doctor", "--deep", "--yes", "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 1)
        self.assertNotIn("Traceback", res.stdout + res.stderr)
        data = json.loads(res.stdout)
        issues = data["demo-skill"]["issues"]
        self.assertTrue(any("command not found" in i for i in issues), msg=issues)
        self.assertTrue(any("deep check failed: post-install check 'bad-check'" in i for i in issues), msg=issues)
        self.assertEqual(len(data["demo-skill"]["deepChecks"]), 2)

    def test_project_lock_head_mismatch_detected(self):
        proj = self.tmp / "proj-lock"
        proj.mkdir()
        (proj / "skills.project.json").write_text(
            json.dumps({"agent": "kilo", "scope": "project", "skills": ["demo-skill"]}),
            encoding="utf-8",
        )
        root = proj / ".agents" / "skills"
        target = self.make_skill(None, root=root)
        self.git(target, "init", "-b", "main")
        (target / "x.txt").write_text("x", encoding="utf-8")
        self.git(target, "add", "-A")
        self.git(target, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init")
        head = self.git(target, "rev-parse", "HEAD")
        lock_path = proj / "skills.lock.json"
        lock_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "skills": {
                        "demo-skill": {
                            "repo": (self.tmp / "fake-repo").as_posix(),
                            "branch": "main",
                            "commit": "b" * 40,
                            "policy": "catalog",
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        res = self.run_cli("doctor", "--project", "--json", cwd=proj)
        self.assertEqual(res.returncode, 1)
        issues = json.loads(res.stdout)["demo-skill"]["issues"]
        self.assertTrue(any("does not match lock" in i for i in issues), msg=issues)

        lock_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "skills": {
                        "demo-skill": {
                            "repo": (self.tmp / "fake-repo").as_posix(),
                            "branch": "main",
                            "commit": head,
                            "policy": "catalog",
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        res = self.run_cli("doctor", "--project", "--json", cwd=proj)
        self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)

    def test_doctor_missing_project_file_json(self):
        res = self.run_cli("doctor", "--project", "--json", cwd=self.tmp)
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(json.loads(res.stdout), {})


class TestPreviewDepsUnit(DepsTestCase):
    def test_preview_loads_from_source_renders_for_target(self):
        sys.path.insert(0, str(SCRIPTS))
        try:
            from manager.dependencies import preview_deps
        finally:
            sys.path.pop(0)
        source = self.tmp / "checkout"
        source.mkdir()
        (source / DEPS_NAME).write_text(
            json.dumps({"python": {"venv": False}, "postInstall": [DEPS_OK_STEP]}),
            encoding="utf-8",
        )
        target = self.tmp / "skills" / "demo-skill"
        target.mkdir(parents=True)
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            state = preview_deps("demo-skill", source, target)
        self.assertEqual(state, "planned")
        out = buffer.getvalue()
        self.assertIn("planned dependency steps", out)
        self.assertIn(str(target), out)

    def test_preview_without_deps_file(self):
        sys.path.insert(0, str(SCRIPTS))
        try:
            from manager.dependencies import preview_deps
        finally:
            sys.path.pop(0)
        source = self.tmp / "empty-checkout"
        source.mkdir()
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            state = preview_deps("demo-skill", source, self.tmp / "nowhere")
        self.assertEqual(state, "none")
        self.assertIn("no skill.deps.json", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
