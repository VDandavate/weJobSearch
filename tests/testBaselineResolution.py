import json
from pathlib import Path
import subprocess
import tempfile
import unittest

resolver = Path(__file__).resolve().parents[1] / "scripts" / "resolveBaseline.py"


class BaselineResolutionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-q", "-b", "main")
        self.sources = {
            "word": "master/Sample.docx",
            "pdf": "master/Sample.pdf",
            "careerNarrative": "docs/Sample.md",
            "changeHistory": "master/History.md",
        }
        for path in self.sources.values():
            self.write(path, "Fictional evidence")
        self.register()
        self.commit()
        self.git("switch", "-qc", "candidate")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", *args], text=True
        ).strip()

    def write(self, path, contents):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents, encoding="utf-8")

    def register(self):
        self.write("master/ApprovedBaselines.json", json.dumps({
            "reference": "sample", "sources": self.sources,
        }))

    def commit(self):
        self.git("add", "--", "master", "docs")
        self.git("commit", "-qm", "Fixture baseline")

    def resolve(self, *args):
        return subprocess.run(["python3", str(resolver), *args], cwd=self.root,
                              capture_output=True, text=True)

    def testResolvesOnlyCommittedOwnerSourcesFromMain(self):
        self.write(self.sources["word"], "Unapproved working tree edit")
        result = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        revision = self.git("rev-parse", "main")
        self.assertEqual(data["revision"], revision)
        self.assertEqual(data["reference"], "sample")
        self.assertEqual(data["sources"], self.sources)
        self.assertEqual(data["sourceBlobs"], {
            key: self.git("rev-parse", f"{revision}:{path}")
            for key, path in self.sources.items()
        })
        self.assertNotIn("personId", data)
        self.assertNotIn("candidates", data)

    def testDistinguishesUnrelatedCommitsFromChangedEvidence(self):
        first = json.loads(self.resolve().stdout)
        self.git("switch", "-q", "main")
        self.write("docs/Unrelated.md", "Unrelated fictional content")
        self.commit()
        second = json.loads(self.resolve().stdout)
        self.assertNotEqual(first["revision"], second["revision"])
        self.assertEqual(first["sourceBlobs"], second["sourceBlobs"])

        renamed = "master/Renamed.docx"
        self.git("mv", self.sources["word"], renamed)
        self.sources["word"] = renamed
        self.write(renamed, "Updated fictional evidence")
        self.register()
        self.commit()
        self.git("switch", "-q", "candidate")
        third = json.loads(self.resolve().stdout)
        self.assertEqual(third["sources"]["word"], renamed)
        self.assertNotEqual(second["sourceBlobs"]["word"], third["sourceBlobs"]["word"])

    def testResolvesSyntheticRegistryPath(self):
        self.git("switch", "-q", "main")
        self.write("config/MyBaselines.json", json.dumps({
            "reference": "sample", "sources": self.sources,
        }))
        self.git("add", "--", "config")
        self.git("commit", "-qm", "Synthetic registry path")
        self.git("switch", "-qc", "synthetic")
        settings = self.root / "settings.yaml"
        settings.write_text("baselineRegistryPath: config/MyBaselines.json\n")
        result = self.resolve("--settings", str(settings))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["sources"], self.sources)
        missing = self.resolve("--settings", str(self.root / "missing.yaml"))
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("missing.yaml", missing.stderr)

    def testMissingSourceLeavesProfileIntact(self):
        self.git("switch", "-q", "main")
        self.sources["pdf"] = "master/Missing.pdf"
        self.register()
        self.commit()
        profile = "userProfile/JobSearchProfile.md"
        self.write(profile, "Reviewed fixture")
        result = self.resolve()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Fix the pdf source 'master/Missing.pdf'", result.stderr)
        self.assertIn("local main", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual((self.root / profile).read_text(), "Reviewed fixture")


if __name__ == "__main__":
    unittest.main()
