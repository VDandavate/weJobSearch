import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]


class ApplicationMigrationTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        base = Path(fixture.name).resolve()
        self.primary = base / "primary"
        self.primary.mkdir()
        self.active = base / "active application"
        self.git(self.primary, "init", "-qb", "main")
        self.git(self.primary, "config", "user.name", "Fixture")
        self.git(self.primary, "config", "user.email", "fixture@example.invalid")
        self.git(self.primary, "commit", "--allow-empty", "-qm", "Baseline")
        self.git(self.primary, "worktree", "add", "-qb", "active", str(self.active))
        self.rollout = base / "rollout.json"

    def git(self, root, *args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    def write(self, path, contents):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)

    def inventory(self, directory):
        return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in directory.rglob("*") if path.is_file()}

    def locate(self, name, settings=None):
        args = [sys.executable, str(repository / "scripts/locateApplication.py")]
        if settings is not None:
            args += ["--settings", str(settings)]
        args.append(name)
        return subprocess.run(args, cwd=self.primary, capture_output=True, text=True)

    def testMovesOnlySelectedPackageAndPreservesDraftAndHistory(self):
        package = self.active / "userProfile/applications/fixtureLead"
        renamed = self.active / "userProfile/applications/fixtureLeadRenamed"
        destination = self.primary / "userProfile/applications/fixtureLead"
        reference = self.active / "PackageIndex.md"
        self.write(package / "posting.md", b"Fictional role and source\n")
        self.write(package / "reviewed.pdf", b"Fictional binary\x00\xff")
        self.write(reference, b"Package: userProfile/applications/fixtureLead\n")
        self.git(self.active, "add", "--", "userProfile/applications/fixtureLead", "PackageIndex.md")
        self.git(self.active, "commit", "-qm", "Reviewed fixture package")
        self.git(self.active, "branch", "historical")
        previous = self.git(self.active, "rev-parse", "historical")
        self.write(package / "unfinished.md", b"Untracked fixture draft\n")
        original = self.inventory(package)
        unrelated = self.primary / "Unrelated.md"
        self.write(unrelated, b"Unrelated fixture")

        self.write(destination / "conflict.md", b"Conflicting fixture")
        self.assertIn("Conflicting package paths", self.locate("fixtureLead").stderr)
        self.assertEqual(self.inventory(package), original)
        self.assertEqual((destination / "conflict.md").read_bytes(), b"Conflicting fixture")
        (destination / "conflict.md").unlink()
        destination.rmdir()
        self.assertEqual(json.loads(self.locate("fixtureLead").stdout)["kind"], "current")

        self.git(self.active, "mv", "--", "userProfile/applications/fixtureLead",
                 "userProfile/applications/fixtureLeadRenamed")
        self.write(reference, b"Package: userProfile/applications/fixtureLeadRenamed\n")
        self.assertEqual(self.inventory(renamed), original)
        self.assertEqual(unrelated.read_bytes(), b"Unrelated fixture")
        self.assertEqual(reference.read_bytes(), b"Package: userProfile/applications/fixtureLeadRenamed\n")
        self.assertEqual(json.loads(self.locate("fixtureLeadRenamed").stdout)["kind"], "current")
        self.git(self.active, "add", "--", "PackageIndex.md")
        self.git(self.active, "commit", "-qm", "Rename the approved fixture package")
        self.assertEqual(self.git(self.active, "merge-base", previous, "HEAD"), previous)
        self.assertEqual(self.git(self.active, "rev-parse", "historical"), previous)
        self.assertEqual(self.git(self.active, "status", "--short", "--",
                                  "userProfile/applications/fixtureLeadRenamed/unfinished.md"),
                         "?? userProfile/applications/fixtureLeadRenamed/unfinished.md")

    def testLocateUsesSyntheticApplicationsDir(self):
        package = self.active / "myApps/fixtureLead"
        self.write(package / "posting.md", b"Fictional role\n")
        settings = self.primary / "settings.yaml"
        settings.write_text("applicationsDir: myApps\n")
        found = self.locate("fixtureLead", settings=settings)
        self.assertEqual(found.returncode, 0, found.stderr)
        self.assertEqual(json.loads(found.stdout)["kind"], "current")
        self.assertTrue(json.loads(found.stdout)["path"].endswith("myApps/fixtureLead"))
        proposed = self.locate("brandNew", settings=settings)
        self.assertEqual(json.loads(proposed.stdout)["kind"], "new")
        self.assertTrue(json.loads(proposed.stdout)["path"].endswith("myApps/brandNew"))


if __name__ == "__main__":
    unittest.main()
