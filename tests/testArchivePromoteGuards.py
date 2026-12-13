import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "archivePromoteGuards.py"
APP = "acmeDirector"


class ArchivePromoteTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.origin = self.root / "origin.git"
        self.work = self.root / "work"
        self.work.mkdir()
        self.git(self.root, "init", "--bare", "-q", str(self.origin))
        self.main("init", "-qb", "main")
        self.main("config", "user.name", "Fixture")
        self.main("config", "user.email", "fixture@example.invalid")
        self.main("remote", "add", "origin", str(self.origin))
        for rel, text in [
            ("master/ApprovedBaselines.json", json.dumps({
                "reference": "fixture",
                "sources": {"word": "fixture/word.txt", "pdf": "fixture/resume.pdf",
                            "careerNarrative": "docs/CareerProfile.md",
                            "changeHistory": "master/changes.md"}})),
            ("fixture/word.txt", "word"), ("fixture/resume.pdf", "pdf"),
            ("docs/CareerProfile.md", "narrative"), ("master/changes.md", "changes"),
            ("shared.txt", "line one\n"),
        ]:
            path = self.work / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.main("add", "-A")
        self.main("commit", "-qm", "Fixture main")
        self.mainRev = self.main("rev-parse", "main").stdout.strip()
        self.main("push", "-q", "-u", "origin", "main")
        # Application branch with a package file, pushed to origin.
        self.main("checkout", "-qb", APP)
        pkg = self.work / "userProfile/applications" / APP / "assessment.md"
        pkg.parent.mkdir(parents=True)
        pkg.write_text("assessment\n")
        self.main("add", "-A")
        self.main("commit", "-qm", "Application package")
        self.appRev = self.main("rev-parse", "HEAD").stdout.strip()
        self.main("push", "-q", "-u", "origin", APP)
        self.main("checkout", "-q", "main")

    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                              text=True, check=True)

    def main(self, *args):
        return self.git(self.work, *args)

    def runGuard(self, *args):
        return subprocess.run([sys.executable, str(script), *args],
                              cwd=self.work, capture_output=True, text=True)

    def refTips(self):
        out = self.main("show-ref").stdout
        return {line.split()[1]: line.split()[0] for line in out.splitlines()}

    def testArchiveHappyPathTagPushedBeforeDelete(self):
        result = self.runGuard("archive", APP)
        self.assertEqual(result.returncode, 0, result.stderr)
        remoteTag = self.git(self.origin, "rev-parse",
                             f"refs/tags/applied/{APP}").stdout.strip()
        self.assertEqual(remoteTag, self.appRev)
        self.assertNotIn(f"refs/heads/{APP}", self.refTips())
        remoteRefs = self.git(self.origin, "show-ref").stdout
        self.assertNotIn(f"refs/heads/{APP}", remoteRefs)

    def testArchiveWithoutRemoteRefusesBranchUntouched(self):
        self.main("remote", "remove", "origin")
        before = self.refTips()
        result = self.runGuard("archive", APP)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.refTips().get(f"refs/heads/{APP}"), before[f"refs/heads/{APP}"])

    def testArchiveRefusesWhileWorktreeCheckedOut(self):
        wt = self.root / "wt"
        self.main("worktree", "add", "-q", str(wt), APP)
        result = self.runGuard("archive", APP)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("worktree", result.stderr.lower())
        self.assertIn(f"refs/heads/{APP}", self.refTips())

    def testArchiveMissingBranchReportsNothingToDelete(self):
        result = self.runGuard("archive", "noSuchApp")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nothing", result.stdout.lower())

    def testPromoteReadyPathMovesNoRefs(self):
        before = self.refTips()
        result = self.runGuard("promote-check", APP)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertTrue(out["ready"])
        self.assertEqual(self.refTips(), before)
        worktrees = self.main("worktree", "list", "--porcelain").stdout
        self.assertEqual(worktrees.count("worktree "), 1)

    def testPromoteDirtyTreeRefuses(self):
        (self.work / "shared.txt").write_text("dirty\n")
        before = self.refTips()
        result = self.runGuard("promote-check", APP)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dirty", result.stderr.lower())
        self.assertEqual(self.refTips(), before)

    def testPromoteSelfRevisionRefuses(self):
        result = self.runGuard("promote-check", APP, "--proposed-rev", self.mainRev)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already", result.stderr.lower())

    def testPromoteConflictRefusesRefsUnchanged(self):
        # Main advances shared.txt; application branch also edits it from old base.
        self.main("checkout", "-q", APP)
        (self.work / "shared.txt").write_text("application line\n")
        self.main("add", "-A")
        self.main("commit", "-qm", "App edits shared")
        self.main("checkout", "-q", "main")
        (self.work / "shared.txt").write_text("main line\n")
        self.main("add", "-A")
        self.main("commit", "-qm", "Main edits shared")
        self.main("push", "-q", "origin", "main")
        before = self.refTips()
        result = self.runGuard("promote-check", APP)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("conflict", result.stderr.lower())
        self.assertEqual(self.refTips(), before)
        worktrees = self.main("worktree", "list", "--porcelain").stdout
        self.assertEqual(worktrees.count("worktree "), 1)


if __name__ == "__main__":
    unittest.main()
