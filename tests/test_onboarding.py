import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

DRIVER = (
    "import sys, argparse\n"
    f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
    "from manager import onboarding\n"
    "def ns(**kw):\n"
    "    base = dict(file=None, remove=False, all=False, decline=False, controller=False,\n"
    "                workflow=False, no_workflow=False, claude_bridge=False, yes=False,\n"
    "                skill=[], agent=None, scope=None, refresh=False, profile=None,\n"
    "                json=False, action='status', force=False, name=None)\n"
    "    base.update(kw)\n"
    "    return argparse.Namespace(**base)\n"
)


def run_module(tmp, code, **kwargs):
    script = DRIVER + f"\nargs = ns(**{kwargs!r})\n" + code
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(tmp),
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise AssertionError(f"module call failed ({result.returncode}):\n{result.stderr}\n{result.stdout}")
    return result.stdout


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.addCleanup(self._tmp.cleanup)

    def test_init_yes_installs_versioned_blocks(self):
        out = run_module(
            self.tmp,
            "onboarding.cmd_init(ns(agent='kilo', scope='project', controller=True, yes=True))\n"
            "print('---')\n"
            "onboarding.cmd_status(ns(json=True))",
        )
        text = (self.tmp / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("<!-- agent-skill-manager:start -->", text)
        self.assertIn("<!-- agent-workflow:start -->", text)
        self.assertIn("<!-- asm-version: 4.0.0 -->", text)
        payload = json.loads(out.split("---", 1)[1])
        self.assertTrue(payload["controllerInstalled"])
        self.assertTrue(payload["workflowInstalled"])
        self.assertEqual(payload["controllerVersion"], "4.0.0")
        self.assertEqual(payload["workflowVersion"], "4.0.0")
        self.assertFalse(payload["controllerOutdated"])
        self.assertFalse(payload["workflowOutdated"])
        self.assertEqual(payload["managerVersion"], "4.0.0")

    def test_outdated_flag_after_version_tamper(self):
        run_module(self.tmp, "onboarding.cmd_init(ns(agent='kilo', scope='project', yes=True))")
        agents = self.tmp / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8").replace("asm-version: 4.0.0", "asm-version: 0.0.1"), encoding="utf-8")
        out = run_module(self.tmp, "onboarding.cmd_status(ns(json=True))")
        payload = json.loads(out)
        self.assertTrue(payload["controllerInstalled"])
        self.assertEqual(payload["controllerVersion"], "0.0.1")
        self.assertTrue(payload["controllerOutdated"])
        self.assertTrue(payload["workflowOutdated"])

    def test_refresh_preserves_unrelated_content_and_skips_missing_blocks(self):
        (self.tmp / "AGENTS.md").write_text("# My Notes\nkeep this line\n", encoding="utf-8")
        run_module(self.tmp, "onboarding.cmd_init(ns(refresh=True))")
        text = (self.tmp / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# My Notes", text)
        self.assertIn("keep this line", text)
        self.assertNotIn("<!-- agent-skill-manager:start -->", text)
        self.assertNotIn("<!-- agent-workflow:start -->", text)

        run_module(self.tmp, "onboarding.cmd_init(ns(agent='kilo', scope='project', yes=True))")
        agents = self.tmp / "AGENTS.md"
        before = agents.read_text(encoding="utf-8")
        agents.write_text(before.replace("asm-version: 4.0.0", "asm-version: 0.0.1"), encoding="utf-8")
        out = run_module(self.tmp, "onboarding.cmd_init(ns(refresh=True))\nonboarding.cmd_status(ns(json=True))")
        after_text = agents.read_text(encoding="utf-8")
        self.assertIn("refreshed controller, workflow", out)
        self.assertIn("# My Notes", after_text)
        self.assertIn("keep this line", after_text)
        self.assertEqual(after_text.count("asm-version: 4.0.0"), 2)
        payload = json.loads(out.split("\n", 1)[1])
        self.assertFalse(payload["controllerOutdated"])
        self.assertFalse(payload["workflowOutdated"])

    def test_workflow_status_decline_and_install(self):
        inst = self.tmp / "AGENTS.md"
        out = run_module(self.tmp, "onboarding.cmd_workflow(ns(action='status', json=True))")
        payload = json.loads(out)
        self.assertFalse(payload["workflowInstalled"])
        self.assertFalse(payload["workflowDeclined"])

        run_module(self.tmp, "onboarding.cmd_workflow(ns(action='install'))")
        self.assertIn("<!-- agent-workflow:start -->", inst.read_text(encoding="utf-8"))
        payload = json.loads(run_module(self.tmp, "onboarding.cmd_workflow(ns(action='status', json=True))"))
        self.assertTrue(payload["workflowInstalled"])
        self.assertEqual(payload["workflowVersion"], "4.0.0")

        run_module(self.tmp, "onboarding.cmd_workflow(ns(action='decline'))")
        state = json.loads((self.tmp / ".agents" / "agent-workflow.json").read_text(encoding="utf-8"))
        self.assertTrue(state["declined"])
        self.assertTrue(inst.read_text(encoding="utf-8").count("<!-- agent-workflow:start -->") == 1)

        run_module(self.tmp, "onboarding.cmd_workflow(ns(action='remove'))")
        text = inst.read_text(encoding="utf-8") if inst.exists() else ""
        self.assertNotIn("<!-- agent-workflow:start -->", text)

    def test_init_skill_records_project_skills(self):
        run_module(
            self.tmp,
            "onboarding.cmd_init(ns(agent='kilo', scope='project', yes=True, "
            "skill=['impeccable']))",
        )
        data = json.loads((self.tmp / "skills.project.json").read_text(encoding="utf-8"))
        self.assertIn("impeccable", data["skills"])
        payload = json.loads(run_module(self.tmp, "onboarding.cmd_status(ns(json=True))"))
        self.assertTrue(payload["projectFileExists"])
        self.assertIn("impeccable", payload["projectSkills"])

    def test_remove_preserves_unrelated_content(self):
        run_module(self.tmp, "onboarding.cmd_init(ns(agent='kilo', scope='project', yes=True))")
        inst = self.tmp / "AGENTS.md"
        inst.write_text(inst.read_text(encoding="utf-8") + "\n## Extra\nhandwritten notes\n", encoding="utf-8")
        run_module(self.tmp, "onboarding.cmd_init(ns(remove=True, all=True))")
        text = inst.read_text(encoding="utf-8") if inst.exists() else ""
        self.assertNotIn("<!-- agent-skill-manager:start -->", text)
        self.assertNotIn("<!-- agent-workflow:start -->", text)


if __name__ == "__main__":
    unittest.main()
