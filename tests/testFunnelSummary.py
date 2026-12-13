import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "funnelSummary.py"
trackerRel = "userProfile/JobApplicationTracker.md"

TRACKER = """# Job Application Tracker

| Employer | Role | Requisition | Status | Last updated | Sent | Fit |
| --- | --- | --- | --- | --- | --- | --- |
| Acme | PM Director | R-1 | Applied | 2026-12-13 | None | 80% |
| Globex | PMO Lead | R-2 | Applied (owner reported) | 2026-10-29 | None | 60% |
| Initech | Program Manager | R-3 | Lead | 2026-12-01 | None | Unverified |
| Umbrella | Portfolio Director | R-4 | Passed | 2026-10-01 | None | 40% |
| Hooli | TPM | R-5 | Lead | 2026-12-13 | None | 90% |
"""
# Run date 2026-12-13: Globex is exactly 45 days old (overdue);
# Umbrella is older but Passed (not live, excluded).


class FunnelSummaryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-qb", "main")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True,
                              text=True, check=True)

    def writeTracker(self, text=TRACKER):
        path = self.root / trackerRel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.git("add", "--", trackerRel)
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Fixture tracker")

    def summarize(self, runDate="2026-12-13"):
        return subprocess.run([sys.executable, str(script), "--run-date", runDate],
                              cwd=self.root, capture_output=True, text=True)

    def testCountsEveryOutput(self):
        self.writeTracker()
        result = self.summarize()
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["countsByStatus"], {"Applied": 2, "Lead": 2, "Passed": 1})
        self.assertEqual(out["countsByFit"],
                         {"80%": 1, "60%": 1, "Unverified": 1, "40%": 1, "90%": 1})
        self.assertEqual([row["employer"] for row in out["overdue"]], ["Globex"])
        self.assertEqual([row["employer"] for row in out["manualReview"]], ["Initech"])

    def testFortyFourDaysIsNotOverdue(self):
        self.writeTracker()
        out = json.loads(self.summarize("2026-12-12").stdout)
        self.assertEqual(out["overdue"], [])

    def testMissingTrackerRefusesNonzero(self):
        result = self.summarize()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tracker", result.stderr.lower())

    def testLegacySixColumnFitReadsUnverified(self):
        legacy = TRACKER.replace(" | Fit |\n| --- | --- | --- | --- | --- | --- | --- |",
                                 " |\n| --- | --- | --- | --- | --- | --- |")
        legacy = "\n".join(line.rsplit(" | ", 1)[0] + " |" if line.startswith("|") else line
                           for line in legacy.splitlines())
        self.writeTracker(legacy + "\n")
        out = json.loads(self.summarize().stdout)
        self.assertEqual(out["countsByFit"].get("Unverified"), 5)


if __name__ == "__main__":
    unittest.main()
