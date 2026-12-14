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

    def summarize(self, runDate="2026-12-13", settings=None):
        args = [sys.executable, str(script), "--run-date", runDate]
        if settings is not None:
            args += ["--settings", str(settings)]
        return subprocess.run(args, cwd=self.root, capture_output=True, text=True)

    def writeTrackerAt(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.git("add", "--", rel)
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Synthetic tracker")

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

    def testSyntheticColumnsAndStatusWords(self):
        self.writeTrackerAt("docs/tracker.md", """# Tracker

| Company | Title | ReqId | State | Updated | Sent | Score |
| --- | --- | --- | --- | --- | --- | --- |
| Acme | PM | R-1 | Done | 2026-12-13 | NotSent | 80% |
| Globex | PMO | R-2 | Waiting | 2026-12-01 | NotSent | Unknown |
""")
        settings = self.root / "settings.yaml"
        settings.write_text(
            "trackerPath: docs/tracker.md\n"
            "employerColumn: Company\n"
            "roleColumn: Title\n"
            "requisitionColumn: ReqId\n"
            "statusColumn: State\n"
            "lastUpdatedColumn: Updated\n"
            "fitColumn: Score\n"
            "appliedStatusPrefix: Done\n"
            "leadStatus: Waiting\n"
            "liveStatusWords: [Waiting, Done]\n"
            "unverifiedWord: Unknown\n")
        result = self.summarize(settings=settings)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["countsByStatus"], {"Done": 1, "Waiting": 1})
        self.assertEqual(out["countsByFit"], {"80%": 1, "Unknown": 1})
        self.assertEqual([row["employer"] for row in out["manualReview"]], ["Globex"])

    def testSyntheticOverdueDaysAndLiveWords(self):
        self.writeTrackerAt("docs/tracker.md", """# Tracker

| Company | Title | ReqId | State | Updated | Sent | Score |
| --- | --- | --- | --- | --- | --- | --- |
| Globex | PMO | R-2 | Waiting | 2026-12-01 | NotSent | Unknown |
| Acme | PM | R-1 | Paused | 2026-01-01 | NotSent | 80% |
""")
        settings = self.root / "settings.yaml"
        settings.write_text(
            "trackerPath: docs/tracker.md\n"
            "employerColumn: Company\n"
            "roleColumn: Title\n"
            "requisitionColumn: ReqId\n"
            "statusColumn: State\n"
            "lastUpdatedColumn: Updated\n"
            "fitColumn: Score\n"
            "appliedStatusPrefix: Done\n"
            "leadStatus: Waiting\n"
            "liveStatusWords: [Waiting, Done]\n"
            "unverifiedWord: Unknown\n"
            "overdueDays: 5\n")
        result = self.summarize(settings=settings)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual([row["employer"] for row in out["overdue"]], ["Globex"])

    def testMissingStatusColumnStopsNamingIt(self):
        self.writeTrackerAt("docs/tracker.md", """# Tracker

| Company | Title | ReqId | Updated | Sent | Score |
| --- | --- | --- | --- | --- | --- |
| Acme | PM | R-1 | 2026-12-13 | NotSent | 80% |
""")
        settings = self.root / "settings.yaml"
        settings.write_text(
            "trackerPath: docs/tracker.md\n"
            "employerColumn: Company\n"
            "roleColumn: Title\n"
            "requisitionColumn: ReqId\n"
            "statusColumn: State\n"
            "lastUpdatedColumn: Updated\n"
            "fitColumn: Score\n")
        result = self.summarize(settings=settings)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("State", result.stderr)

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
