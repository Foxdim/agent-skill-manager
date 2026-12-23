import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
CLI = SCRIPTS / "skill_manager.py"


def write_skill(root, name, description="", keywords="", body="# Skill\n"):
    target = root / name
    target.mkdir(parents=True, exist_ok=True)
    front = f"---\ndescription: {description}\n"
    if keywords:
        front += f"keywords: {keywords}\n"
    front += "---\n"
    (target / "SKILL.md").write_text(front + body, encoding="utf-8")


class RouterCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="router-test-"))
        self.skills = self.tmp / "skills"
        self.skills.mkdir()
        self.catalog = self.tmp / "catalog.json"
        self.write_catalog([
            {
                "name": "ui-expert",
                "repo": "https://example.com/ui-expert.git",
                "summary": "Design and review web interfaces with taste and polish.",
                "keywords": ["ui", "design", "frontend", "css"],
                "domains": ["frontend", "design-review"],
                "frameworks": ["tailwind"],
                "role": "primary",
                "priority": 10,
                "install": {"verify": "SKILL.md", "targets": ["kilo", "claude"]},
            },
            {
                "name": "ui-polish",
                "repo": "https://example.com/ui-polish.git",
                "summary": "Final polish pass for interfaces.",
                "keywords": ["polish", "ui"],
                "domains": ["frontend"],
                "role": "supporting",
                "priority": 5,
                "conflicts": ["ui-expert"],
                "install": {"verify": "SKILL.md", "targets": ["kilo", "claude"]},
            },
            {
                "name": "a11y-checker",
                "repo": "https://example.com/a11y.git",
                "summary": "Accessibility audit for web pages.",
                "keywords": ["accessibility", "audit", "erisilebilirlik"],
                "domains": ["design-review"],
                "role": "supporting",
                "priority": 3,
                "compatibleWith": ["ui-expert"],
                "install": {"verify": "SKILL.md", "targets": ["kilo"]},
            },
        ])

    def tearDown(self):
        for path in sorted(self.tmp.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_dir():
                path.rmdir()
            elif path.exists():
                path.unlink()
        self.tmp.rmdir()

    def write_catalog(self, skills):
        self.catalog.write_text(
            json.dumps({"schemaVersion": 1, "skills": skills}), encoding="utf-8")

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

    def test_scan_lists_installed_and_catalog_state(self):
        write_skill(self.skills, "ui-expert", "Design interfaces.", "ui, design")
        res = self.run_cli("scan", "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        names = [s["name"] for s in payload["skills"]]
        self.assertIn("ui-expert", names)
        record = next(s for s in payload["skills"] if s["name"] == "ui-expert")
        self.assertTrue(record["managed"] is False)
        self.assertTrue(record["inCatalog"])
        self.assertIn("frontend", record["domains"])
        text = self.run_cli("scan", "--path", str(self.skills))
        self.assertEqual(text.returncode, 0, msg=text.stderr)
        self.assertIn("ui-expert", text.stdout)

    def test_scan_infers_domains_from_turkish_cues(self):
        write_skill(self.skills, "ses-skill", "Seslendirme ve konusma sentezi araci.", "")
        res = self.run_cli("scan", "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        record = next(s for s in json.loads(res.stdout)["skills"] if s["name"] == "ses-skill")
        self.assertIn("media-tts", record["domains"])

    def test_recommend_picks_primary_and_respects_conflicts(self):
        write_skill(self.skills, "ui-expert", "Design interfaces.")
        write_skill(self.skills, "ui-polish", "Final polish pass.")
        write_skill(self.skills, "a11y-checker", "Accessibility audit.")
        res = self.run_cli("recommend", "ui design frontend polish", "--json",
                           "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["primary"]["name"], "ui-expert")
        self.assertTrue(payload["primary"]["reasons"])
        support_names = [s["name"] for s in payload["supports"]]
        self.assertIn("a11y-checker", support_names)
        self.assertNotIn("ui-polish", support_names)
        self.assertLessEqual(len(payload["supports"]), 2)

    def test_recommend_turkish_query_routes_to_frontend_skill(self):
        write_skill(self.skills, "ui-expert", "Design interfaces.")
        res = self.run_cli("recommend", "modern bir arayuz tasarlamak istiyorum",
                           "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertIsNotNone(payload["primary"])
        self.assertEqual(payload["primary"]["name"], "ui-expert")

    def test_threejs_catalog_routes_only_in_3d_context(self):
        self.catalog = REPO_ROOT / "catalog/skills.json"
        entries = json.loads(self.run_cli("search", "cloudai-x/threejs-skills", "--json").stdout)
        self.assertEqual(len(entries), 18)
        self.assertEqual(len({s["commit"] for s in entries}), 1)
        for skill in entries:
            self.assertEqual(skill["install"]["subdir"], "skills/" + skill["name"])
            self.assertEqual(skill["license"], "MIT")
        for query, expected in [("Three.js", "fundamentals"), ("Three.js konumsal ses", "audio"),
                                ("GLB dosyasini STL olarak disa aktar", "exporters"), ("3D etiket", "labels"),
                                ("Three.js fizik ve çarpışma", "physics"), ("WebXR VR", "webxr"),
                                ("React Three Fiber", "react-three-fiber"), ("WebGPU shader", "shaders")]:
            with self.subTest(query=query):
                res = self.run_cli("recommend", query, "--json", "--path", str(self.skills))
                self.assertEqual(json.loads(res.stdout)["primary"]["name"], "threejs-" + expected)
        for query in ("React dashboard", "add audio to a podcast", "three buttons", "CSS animation"):
            res = self.run_cli("recommend", query, "--json", "--path", str(self.skills))
            primary = json.loads(res.stdout)["primary"]
            self.assertFalse(primary and primary["name"].startswith("threejs-"), query)

    def test_game_and_asset_catalog_routing(self):
        self.catalog = REPO_ROOT / "catalog/skills.json"
        games = json.loads(self.run_cli("search", "threejs-game-skills", "--json").stdout)
        self.assertEqual(len(games), 10)
        self.assertEqual(len({s["commit"] for s in games}), 1)
        for skill in games:
            self.assertEqual(skill["install"]["subdir"], "skills/" + skill["name"])
            self.assertEqual(skill["license"], "MIT")
        asset = json.loads(self.run_cli("info", "3dassets").stdout)
        self.assertEqual(asset["license"], "CC0-1.0")
        self.assertNotIn("subdir", asset["install"])
        cases = {
            "3D oyun yap": "threejs-game-director",
            "Three.js ile yarış oyunu yap": "threejs-game-director",
            "Three.js oyununda skor sistemi": "threejs-gameplay-systems",
            "Three.js game graphics": "threejs-aaa-graphics-builder",
            "Three.js VFX portal": "threejs-aaa-vfx-builder",
            "3D oyun HUD tasarla": "threejs-game-ui-designer",
            "Three.js game Tripo model": "threejs-3d-generator",
            "Three.js game Gemini image": "threejs-image-generator",
            "Three.js game ElevenLabs SFX": "threejs-audio-generator",
            "3D oyun için müziği üret": "threejs-audio-generator",
            "Three.js game debug": "threejs-debug-profiler",
            "Three.js game playtest": "threejs-qa-release",
            "threejs-qa-release": "threejs-qa-release",
            "Ücretsiz GLB model bul": "3dassets",
            "Three.js oyun için ücretsiz GLB model bul": "3dassets",
            "3D oyun için model bul": "3dassets",
            "Three.js game asset pack": "3dassets",
            "3dassets.dev": "3dassets",
            "Godot CC0 asset pack": "3dassets",
            "Three.js GLB model yükle": "threejs-loaders",
            "Three.js FPS optimize": "threejs-performance",
            "React dashboard UI": "astra-html-design",
        }
        for query, name in cases.items():
            with self.subTest(query=query):
                res = self.run_cli("recommend", query, "--path", str(self.skills), "--json")
                self.assertEqual(json.loads(res.stdout)["primary"]["name"], name)
        self.assertEqual(list(self.skills.iterdir()), [])

    def test_recommend_simple_task_avoids_skills(self):
        write_skill(self.skills, "ui-expert", "Design interfaces.")
        res = self.run_cli("recommend", "fix typo", "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["simple"])
        self.assertIsNone(payload["primary"])
        self.assertIn("no skill needed", payload["note"])

    def test_catalog_only_and_turkish_routine(self):
        res = self.run_cli("recommend", "Tek dosyada modern bir arayüz tasarla", "--json", "--path", str(self.skills))
        primary = json.loads(res.stdout)["primary"]
        self.assertEqual(primary["name"], "ui-expert")
        self.assertFalse(primary["installed"])
        res = self.run_cli("recommend", "HTML yazım hatasını düzelt", "--json", "--path", str(self.skills))
        self.assertIsNone(json.loads(res.stdout)["primary"])
        self.assertEqual(list(self.skills.iterdir()), [])

    def test_recommend_project_exclude_and_prefer(self):
        proj = self.tmp / "proj"
        proj.mkdir()
        (proj / "skills.project.json").write_text(json.dumps({
            "agent": "kilo", "scope": "project", "skills": [],
            "routing": {"prefer": ["a11y-checker"], "exclude": ["ui-expert"], "frameworks": []},
        }), encoding="utf-8")
        write_skill(proj / ".agents" / "skills", "ui-expert")
        write_skill(proj / ".agents" / "skills", "a11y-checker")
        res = self.run_cli("recommend", "ui accessibility design", "--json", "--project", cwd=proj)
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        if payload["primary"]:
            self.assertNotEqual(payload["primary"]["name"], "ui-expert")
        for support in payload["supports"]:
            self.assertNotEqual(support["name"], "ui-expert")

    def test_explain_reports_reasons_and_agent_support(self):
        write_skill(self.skills, "a11y-checker", "Accessibility audit.")
        res = self.run_cli("explain", "a11y-checker", "accessibility audit",
                           "--json", "--path", str(self.skills), "--agent", "kilo")
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["installed"])
        self.assertTrue(payload["agentSupport"])
        self.assertGreater(payload["matches"][0]["score"], 0)
        self.assertTrue(any("probability" in r for r in payload["reasons"]))

    def test_explain_flags_unsupported_agent(self):
        res = self.run_cli("explain", "a11y-checker", "--json",
                           "--path", str(self.skills), "--agent", "claude")
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertFalse(payload["agentSupport"])
        self.assertTrue(any("does not declare support" in r for r in payload["reasons"]))

    def test_explain_unknown_skill_fails(self):
        res = self.run_cli("explain", "no-such-skill", "--path", str(self.skills))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("error:", res.stderr)

    def test_conflicts_pairs_declared_and_compatible(self):
        write_skill(self.skills, "ui-expert")
        write_skill(self.skills, "ui-polish")
        write_skill(self.skills, "a11y-checker")
        res = self.run_cli("conflicts", "ui-expert", "ui-polish", "a11y-checker",
                           "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        results = {tuple(r["pair"]): r for r in json.loads(res.stdout)["results"]}
        self.assertEqual(results[("ui-expert", "ui-polish")]["relation"], "conflict")
        self.assertEqual(results[("a11y-checker", "ui-expert")]["relation"], "compatible")
        text = self.run_cli("conflicts", "ui-expert", "a11y-checker", "--path", str(self.skills))
        self.assertEqual(text.returncode, 0, msg=text.stderr)
        self.assertIn("compatible", text.stdout)

    def test_conflicts_competing_design_skills(self):
        write_skill(self.skills, "brandkit")
        write_skill(self.skills, "frontend-design")
        res = self.run_cli("conflicts", "--json", "--path", str(self.skills))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        results = json.loads(res.stdout)["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["relation"], "conflict")


if __name__ == "__main__":
    unittest.main()
