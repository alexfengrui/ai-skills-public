import json
import shutil
import subprocess
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = "skills/gq-readiness-free/SKILL.md"
FROZEN_SHA256 = "a9f37eb133a73d0aea81e4f7a9ec9bc34a361994d01ea3715e078712fbd3917e"
FLAT = ("skillhub", "meyo", "clawhub", "modelscope", "profy")
LAYOUT = {platform: ["SKILL.md"] for platform in FLAT}
LAYOUT["openai"] = [".codex-plugin/plugin.json", SOURCE]


def build(root, *args):
    return subprocess.run(
        [sys.executable, "tools/build_distributions.py", *args],
        cwd=root, capture_output=True, text=True,
    )


class DistributionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))

    def test_catalog_and_frozen_source(self):
        repo = self.catalog["repository"]
        self.assertEqual(repo["owner"], "alexfengrui")
        self.assertEqual(repo["name"], "ai-skills-public")
        self.assertEqual(repo["url"], "https://github.com/alexfengrui/ai-skills-public")
        self.assertIn(repo["url"], (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(repo["default_branch"], "main")
        self.assertEqual(repo["release_tag"], "gq-readiness-free-v0.1.0")
        self.assertEqual(self.catalog["source_of_truth"], SOURCE)
        self.assertEqual(sha256((ROOT / SOURCE).read_bytes()).hexdigest(), FROZEN_SHA256)
        self.assertEqual(self.catalog["openai_manifest"]["version"], self.catalog["skill"]["version"])
        platforms = self.catalog["platforms"]
        self.assertEqual(set(platforms), {"github", *LAYOUT})
        self.assertEqual(platforms["github"]["path"], "skills/gq-readiness-free")
        for name, platform in platforms.items():
            self.assertEqual(platform["campaign"], f"{name}-gq-free-v1")

    def test_reproducible_release(self):
        first, second = self.temp / "first", self.temp / "second"
        for output in (first, second):
            result = build(ROOT, "--output", output)
            self.assertEqual(result.returncode, 0, result.stderr)
        manifest = "release-manifest.json"
        filenames = {name: f"gq-readiness-free-{name}-0.1.0.zip" for name in LAYOUT}
        for output in (first, second):
            self.assertEqual({p.name for p in output.iterdir()}, {manifest, *filenames.values()})
        data = (first / manifest).read_bytes()
        self.assertEqual(data, (second / manifest).read_bytes())
        release = json.loads(data)
        self.assertEqual(release["source_sha256"], FROZEN_SHA256)
        self.assertEqual(set(release["packages"]), set(LAYOUT))
        for name, members in LAYOUT.items():
            with self.subTest(platform=name):
                filename = filenames[name]
                payload = (first / filename).read_bytes()
                duplicate = (second / filename).read_bytes()
                self.assertTrue(payload == duplicate, "ZIP bytes differ between builds")
                digest = sha256(payload).hexdigest()
                self.assertEqual(digest, sha256(duplicate).hexdigest())
                self.assertEqual(release["packages"][name], {
                    "file": filename, "members": members, "sha256": digest,
                })
                path = f"distributions/{name}"
                if name in FLAT:
                    path += "/gq-readiness-free"
                self.assertEqual(self.catalog["platforms"][name]["path"], path)
                with ZipFile(first / filename) as archive:
                    self.assertEqual(archive.namelist(), members)
                    for info in archive.infolist():
                        self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                        self.assertEqual(info.create_system, 3)
                        self.assertEqual(info.external_attr >> 16, 0o100644)
                        self.assertEqual(info.compress_type, ZIP_STORED)
                        expected = (ROOT / path / info.filename).read_bytes()
                        self.assertTrue(archive.read(info) == expected, info.filename)

    def test_check_rejects_drift_in_isolated_copy(self):
        for directory in ("tools", "skills", "distributions"):
            shutil.copytree(ROOT / directory, self.temp / directory)
        shutil.copy(ROOT / "catalog.json", self.temp)
        initial = build(self.temp, "--check")
        self.assertEqual(initial.returncode, 0, initial.stderr)
        for name, members in LAYOUT.items():
            with self.subTest(platform=name):
                path = self.temp / self.catalog["platforms"][name]["path"] / members[0]
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                result = build(self.temp, "--check")
                path.write_bytes(original)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stderr, "")
                self.assertIn("distributions_match=false", result.stdout)
                self.assertIn(f"{name}: content differs for {members[0]}", result.stdout)
