import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "handoffWithoutCustomization.py"
trackerRel = "userProfile/JobApplicationTracker.md"

TRACKER = """# Job Application Tracker

| Employer | Role | Requisition | Status | Last updated | Sent | Fit |
| --- | --- | --- | --- | --- | --- | --- |
| Acme | [Program Director](https://example.invalid/1) | R-1 | Passed | 2026-12-01 | None | 40% |
"""


def handoffInput():
    return {
        "employer": "Globex",
        "title": "PMO Director",
        "roleUrl": "https://example.invalid/globex",
        "requisition": "GLX-9",
        "captureDate": "2026-12-13",
        "jd": {"organization": "Globex", "title": "PMO Director",
               "sourceUrl": "https://example.invalid/globex", "requisition": "GLX-9",
               "captureDate": "2026-12-13", "observedStatus": "live",
               "completeness": "complete", "authority": "employer",
               "unverifiable": [], "fullText": "Globex posting text."},
    }


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-qb", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        for rel, text in [
            ("master/ApprovedBaselines.json", json.dumps({
                "reference": "fixture",
                "sources": {"word": "fixture/word.txt", "pdf": "fixture/resume.pdf",
                            "careerNarrative": "docs/CareerProfile.md",
                            "changeHistory": "master/changes.md"}})),
            ("fixture/word.txt", "word"), ("fixture/resume.pdf", "pdf"),
            ("docs/CareerProfile.md", "narrative"), ("master/changes.md", "changes"),
            (trackerRel, TRACKER),
        ]:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", "Fixture baseline and tracker")
        self.mainRev = self.git("rev-parse", "main").stdout.strip()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True,
                              text=True, check=True)

    def runHandoff(self, *extra):
        payload = self.root / "handoff.json"
        payload.write_text(json.dumps(handoffInput()))
        return subprocess.run([sys.executable, str(script), str(payload), *extra],
                              cwd=self.root, capture_output=True, text=True)

    def staged(self):
        out = self.git("diff", "--cached", "--name-only").stdout
        return {line for line in out.splitlines() if line}

    def testWithoutCommitStagesExactlyTwoPathsAndReturnsBaseline(self):
        result = self.runHandoff()
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD").stdout.strip(), self.mainRev)
        self.assertEqual(self.staged(), {out["jdPath"], trackerRel})
        self.assertEqual(out["baselinePdf"], "fixture/resume.pdf")
        self.assertEqual(out["baselineRevision"], self.mainRev)
        self.assertEqual(out["reusableAnswers"], [])
        self.assertFalse(out["committed"])

    def testWithCommitCreatesExactlyOneCommitWithLeadRow(self):
        result = self.runHandoff("--commit")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertTrue(out["committed"])
        self.assertEqual(self.git("rev-parse", "HEAD~1").stdout.strip(), self.mainRev)
        names = {line for line in self.git(
            "show", "--name-only", "--format=", "HEAD").stdout.splitlines() if line}
        self.assertEqual(names, {out["jdPath"], trackerRel})
        trackerText = (self.root / trackerRel).read_text()
        lastRow = [line for line in trackerText.splitlines()
                   if line.startswith("| Globex")][0]
        self.assertIn("| Lead |", lastRow)
        self.assertIn("| None |", lastRow)
        self.assertIn("| Unverified |", lastRow)

    def testTrackerWithoutDataRowsRefusesAndLeavesNoJdBehind(self):
        headerOnly = TRACKER.splitlines()[:3]
        (self.root / trackerRel).write_text("\n".join(headerOnly) + "\n")
        result = self.runHandoff()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "userProfile/jobDescriptions/globexPmoDirector.md").exists())

    def testReusableAnswersReturnedWhenPresent(self):
        reusable = self.root / "userProfile/answers/reusable.md"
        reusable.parent.mkdir(parents=True, exist_ok=True)
        reusable.write_text("# Reusable answers\nSalary expectation: see prefs.\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "Reusable answers")
        result = self.runHandoff()
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertIn("Salary expectation: see prefs.", out["reusableAnswers"])


if __name__ == "__main__":
    unittest.main()
