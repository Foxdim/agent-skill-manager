import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from manager import collection, vibe


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve()
        previous = Path.cwd()
        os.chdir(self.project)
        self.addCleanup(os.chdir, previous)
        self.skills = self.project / "private skills"
        self.target = self.skills / "vibe"
        self.args = SimpleNamespace(path=str(self.skills), action="install", yes=False)

    def test_vibe_preview_is_offline_and_readonly(self):
        with patch.object(vibe, "download") as fetch, patch.object(vibe, "invoke") as execute, redirect_stdout(io.StringIO()):
            vibe.cmd_vibe(self.args)
            fetch.assert_not_called()
            execute.assert_not_called()
        self.assertFalse(self.skills.exists())

    def test_digest_mismatch_blocks_execution(self):
        self.args.yes = True
        with patch.object(vibe.urllib.request, "urlopen", return_value=io.BytesIO(b"bad")), \
                patch.object(vibe, "invoke") as execute, redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                vibe.cmd_vibe(self.args)
            execute.assert_not_called()
        self.assertFalse(self.skills.exists())

    def test_vibe_receipt_and_project_root_with_fixture_runtime(self):
        runtime = b"""import sys, json, pathlib
root = pathlib.Path(sys.argv[sys.argv.index('--artifact-root') + 1]) / 'session'
root.mkdir()
(root / 'args.json').write_text(json.dumps(sys.argv[1:]))
for name in ('host-launch-receipt', 'runtime-input-packet', 'governance-capsule', 'stage-lineage'):
    (root / (name + '.json')).write_text(json.dumps({'launch_status': 'verified', 'run_id': 'fixture'}))
print(json.dumps({'session_root': str(root), 'run_id': 'fixture'}))
"""
        files = {"SKILL.md": b"fixture", "apps/vgo-cli/src/vgo_cli/main.py": runtime}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            for path, data in files.items():
                z.writestr(f"{vibe.PACKAGE}/{path}", data)

        def fixture_install(source, action, flag, root):
            self.assertEqual((action, flag, root), ("install", "--skills-dir", str(self.skills)))
            records = []
            for name, data in files.items():
                self.assertEqual((source / name).read_bytes(), data)
                dest = self.target / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                records.append({"path": name, "sha256": hashlib.sha256(data).hexdigest()})
            receipt = {"schema_version": 1, "receipt_kind": "vibe-skill-install", "skill_id": "vibe",
                       "skills_dir": root, "install_root": str(self.target), "files": records,
                       "package_digest_sha256": hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()}
            path = self.target / ".vibeskills/install-receipt.json"
            path.parent.mkdir()
            path.write_text(json.dumps(receipt))

        self.args.yes = True
        with patch.object(vibe, "download", side_effect=[b"license", b"notices", archive.getvalue()]), \
                patch.object(vibe, "invoke", side_effect=fixture_install), redirect_stdout(io.StringIO()):
            vibe.cmd_vibe(self.args)
        self.assertEqual((self.target / "LICENSE").read_bytes(), b"license")
        nested = self.project / "src"
        nested.mkdir()
        (self.project / "AGENTS.md").touch()
        prompt = "verbatim 'task' with $shell and spaces"
        command = [sys.executable, str(ROOT / "scripts/skill_manager.py"), "vibe", "run", prompt,
                   "--path", str(self.skills), "--yes"]
        output = subprocess.check_output(command, cwd=nested, text=True)
        self.assertIn("launch verified", output)
        argv = json.loads((self.project / "session/args.json").read_text())
        self.assertEqual(argv, ["canonical-entry", "--repo-root", str(self.target),
                                "--artifact-root", str(self.project), "--prompt", prompt])
        (self.target / "SKILL.md").write_text("changed")
        result = subprocess.run(command, cwd=nested, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("modified", result.stderr)

    def test_zero_exit_without_matching_evidence_is_not_a_launch(self):
        root = self.project / "session"
        root.mkdir()
        result = {"session_root": str(root), "run_id": "new"}
        with redirect_stderr(io.StringIO()):
            for run_id in ("old", "new"):
                (root / "host-launch-receipt.json").write_text(json.dumps({"run_id": run_id, "launch_status": "verified"}))
                with self.assertRaises(SystemExit):
                    vibe.verify_launch(result, self.project)

    def test_collection_requires_explicit_selection_and_terms(self):
        args = SimpleNamespace(action="select", query="engineering/reviewer", accept_commons_clause=False)
        row = {"name": "reviewer", "path": args.query, "domain": "engineering"}
        with patch.object(collection, "registry", return_value=[row]), redirect_stdout(io.StringIO()):
            collection.cmd_collection(args)
            self.assertFalse(list(self.project.iterdir()))
            args.accept_commons_clause = True
            collection.cmd_collection(args)
            with self.assertRaises(FileExistsError):
                collection.cmd_collection(args)
        data = json.loads((self.project / "borghei-reviewer.json").read_text())
        self.assertEqual(data["skills"][0]["install"]["subdir"], args.query)
        self.assertIn("Commons-Clause", data["skills"][0]["license"])
