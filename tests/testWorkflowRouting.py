import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]

# WorkflowRoutingTests from the Resume reference are not copied here: they
# assert data-repo docs (AGENTS.md routing, docs/JobSearch.md), which belong
# to the user-data repo and Unit 12 (workflowWiring), not the engine repo.


class ApplicationLookupTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name).resolve() / "primary"
        self.root.mkdir()
        self.other = Path(fixture.name).resolve() / "legacy checkout"
        self.git("init", "-qb", "main")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--allow-empty", "-qm", "Fixture")
        self.git("worktree", "add", "-qb", "legacy", str(self.other))

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def lookup(self, applicationId):
        return subprocess.run(
            [sys.executable, str(repository / "scripts/locateApplication.py"), applicationId],
            cwd=self.root, capture_output=True, text=True,
        )

    def testExistingCurrentAndConflictingDestination(self):
        current = self.other / "userProfile/applications/fictionalRole"
        current.mkdir(parents=True)
        result = self.lookup("fictionalRole")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "kind": "current", "path": str(current), "worktree": str(self.other),
        })
        destination = self.root / "userProfile/applications/fictionalRole"
        self.assertFalse(destination.exists())
        destination.mkdir(parents=True)
        result = self.lookup("fictionalRole")
        self.assertIn("conflicting", result.stderr.lower())
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(current.is_dir())
        self.assertTrue(destination.is_dir())

    def testLegacyLayoutIsNotFound(self):
        legacyOnly = self.other / "applications/fictionalRole"
        legacyOnly.mkdir(parents=True)
        result = self.lookup("fictionalRole")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["kind"], "new")

    def testPackageOnBranchWithoutWorktreeIsFound(self):
        scratch = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["git", "worktree", "remove", "--force", str(scratch)],
                                               cwd=self.root, capture_output=True))
        self.git("worktree", "add", "-q", "-b", "application", str(scratch))
        package = scratch / "userProfile/applications/fictionalRole"
        package.mkdir(parents=True)
        (package / "assessment.md").write_text("Fixture assessment\n")
        subprocess.run(["git", "add", "."], cwd=scratch, check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-qm", "Fixture package"], cwd=scratch, check=True, capture_output=True)
        self.git("worktree", "remove", "--force", str(scratch))
        result = self.lookup("fictionalRole")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "kind": "current", "path": "userProfile/applications/fictionalRole",
            "branch": "refs/heads/application",
        })

    def testConflictingPackageOnTwoBranchesIsReported(self):
        for branch in ("branchA", "branchB"):
            scratch = Path(tempfile.mkdtemp())
            self.addCleanup(lambda p=scratch: subprocess.run(
                ["git", "worktree", "remove", "--force", str(p)], cwd=self.root, capture_output=True))
            self.git("worktree", "add", "-q", "-b", branch, str(scratch))
            package = scratch / "userProfile/applications/fictionalRole"
            package.mkdir(parents=True)
            (package / "assessment.md").write_text("Fixture assessment\n")
            subprocess.run(["git", "add", "."], cwd=scratch, check=True, capture_output=True)
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                            "commit", "-qm", "Fixture package"], cwd=scratch, check=True, capture_output=True)
            self.git("worktree", "remove", "--force", str(scratch))
        result = self.lookup("fictionalRole")
        self.assertIn("conflicting", result.stderr.lower())
        self.assertNotEqual(result.returncode, 0)

    def testNewDestinationAndUnsafePaths(self):
        target = self.root / "userProfile/applications/fictionalRole"
        result = self.lookup("fictionalRole")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "kind": "new", "path": str(target), "worktree": str(self.root),
        })
        self.assertFalse(target.exists())
        self.assertIn("single directory", self.lookup("../fictionalRole").stderr)
        target.parent.mkdir(parents=True)
        target.symlink_to(self.other, target_is_directory=True)
        self.assertIn("link", self.lookup("fictionalRole").stderr)


if __name__ == "__main__":
    unittest.main()
