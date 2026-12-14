import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "trackerPrecheck.py"
trackerRel = "userProfile/JobApplicationTracker.md"

HEADER7 = "| Employer | Role | Requisition | Status | Last updated | Sent | Fit |\n"
HEADER6 = "| Employer | Role | Requisition | Status | Last updated | Sent |\n"
SEP7 = "| --- | --- | --- | --- | --- | --- | --- |\n"
SEP6 = "| --- | --- | --- | --- | --- | --- | --- |\n"

APPLIED7 = ("| Capital One | [Director, TPM](https://example.invalid/jobs/1) "
            "| R1006121-1 | Applied | 2026-12-10 | None | 80% |\n")
ALT7 = ("| Acme | [Program Director](https://example.invalid/jobs/2) "
        "| R1005955 (Workday R1005955-1) | Applied (owner reported) | 2026-12-10 | None | Unverified |\n")
LEAD6_UNVERIFIED = ("| Globex | [PMO Director](https://example.invalid/jobs/3) "
                    "| Unverified | Lead | 2026-12-10 | None |\n")


def candidate(employer="Capital One", requisition="R1006121-1", title="Changed Title",
              url="https://example.invalid/changed"):
    return {"employer": employer, "title": title, "url": url,
            "requisition": requisition, "source": "fixture"}


class TrackerPrecheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-qb", "main")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True,
                              text=True, check=True)

    def writeTracker(self, text):
        path = self.root / trackerRel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.git("add", "--", trackerRel)
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Fixture tracker")

    def runPrecheck(self, rows):
        candidates = self.root / "candidates.json"
        candidates.write_text(json.dumps(rows))
        return subprocess.run([sys.executable, str(script), str(candidates)],
                              cwd=self.root, capture_output=True, text=True)

    def precheck(self, trackerText, rows):
        self.writeTracker(trackerText)
        result = self.runPrecheck(rows)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def testSameRequisitionChangedTitleAndUrlDrops(self):
        out = self.precheck(HEADER7 + SEP7 + APPLIED7, [candidate()])
        self.assertFalse(out["provisional"])
        self.assertEqual(out["counts"], {"input": 1, "kept": 0, "dropped": 1, "flagged": 0})
        self.assertEqual(out["dropped"][0]["tracker"]["Requisition"], "R1006121-1")

    def testDifferentRequisitionStaysKept(self):
        out = self.precheck(HEADER7 + SEP7 + APPLIED7, [candidate(requisition="R9999999")])
        self.assertEqual([row["requisition"] for row in out["kept"]], ["R9999999"])

    def testParenthesizedAlternateIdMatches(self):
        out = self.precheck(HEADER7 + SEP7 + ALT7,
                            [candidate(employer="Acme", requisition="R1005955-1")])
        self.assertEqual(out["counts"]["dropped"], 1)

    def testSameNumberDifferentEmployerStaysKept(self):
        out = self.precheck(HEADER7 + SEP7 + APPLIED7,
                            [candidate(employer="Other Corp")])
        self.assertEqual(out["counts"]["kept"], 1)
        self.assertEqual(out["counts"]["dropped"], 0)

    def testLegacySixColumnAndMixedRowsParse(self):
        legacy = HEADER6 + SEP6 + LEAD6_UNVERIFIED.replace("| Lead |", "| Applied |")
        out = self.precheck(legacy, [candidate(employer="Globex", requisition="ABC-1")])
        self.assertEqual(out["counts"]["kept"], 1)
        # Mixed: 7-column header, one 6-cell row (no Fit cell).
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        mixedRoot = Path(other.name)
        mixedTracker = HEADER7 + SEP7 + APPLIED7 + (
            "| Globex | [PMO Director](https://example.invalid/jobs/3) "
            "| Unverified | Lead | 2026-12-10 | None |\n")
        path = mixedRoot / trackerRel
        path.parent.mkdir(parents=True)
        path.write_text(mixedTracker)
        subprocess.run(["git", "init", "-qb", "main"], cwd=mixedRoot, check=True, capture_output=True)
        subprocess.run(["git", "add", "--", trackerRel], cwd=mixedRoot, check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=Fixture", "-c",
                        "user.email=fixture@example.invalid", "commit", "-qm", "Fixture"],
                       cwd=mixedRoot, check=True, capture_output=True)
        candidates = mixedRoot / "candidates.json"
        candidates.write_text(json.dumps([candidate()]))
        result = subprocess.run([sys.executable, str(script), str(candidates)],
                                cwd=mixedRoot, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["counts"]["dropped"], 1)

    def testMissingTrackerIsProvisionalWithZeroDrops(self):
        result = self.runPrecheck([candidate()])
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertTrue(out["provisional"])
        self.assertEqual(out["counts"]["dropped"], 0)
        self.assertEqual(len(out["kept"]), 1)

    def testNullRequisitionEmployerMatchIsFlaggedAndKept(self):
        out = self.precheck(HEADER7 + SEP7 + APPLIED7,
                            [candidate(employer="capital  one.", requisition=None)])
        self.assertEqual(out["counts"]["flagged"], 1)
        self.assertEqual(out["counts"]["kept"], 1)
        self.assertEqual(out["counts"]["dropped"], 0)

    def testSyntheticColumnsPathAndStatusWords(self):
        tracker_rel = "docs/my-tracker.md"
        tracker = (
            "| Company | Title | ReqId | State | Updated | Sent | Score |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| Capital One | Director | R1006121-1 | Done | 2026-12-10 | NotSent | 80% |\n")
        path = self.root / tracker_rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tracker)
        self.git("add", "--", tracker_rel)
        self.git("-c", "user.name=Fixture", "-c",
                 "user.email=fixture@example.invalid", "commit", "-qm",
                 "Synthetic tracker")
        settings = self.root / "settings.yaml"
        settings.write_text(
            "trackerPath: docs/my-tracker.md\n"
            "employerColumn: Company\n"
            "requisitionColumn: ReqId\n"
            "statusColumn: State\n"
            "appliedStatusPrefix: Done\n"
            "leadStatus: Waiting\n"
            "liveStatusWords: [Waiting, Done]\n"
            "unverifiedWord: Unknown\n")
        candidates = self.root / "candidates.json"
        candidates.write_text(json.dumps([
            candidate(),
            candidate(employer="Capital One", requisition="Unknown"),
        ]))
        result = subprocess.run(
            [sys.executable, str(script), str(candidates),
             "--settings", str(settings)],
            cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["counts"]["dropped"], 1)
        self.assertEqual(out["counts"]["flagged"], 1)
        self.assertEqual(out["dropped"][0]["tracker"]["ReqId"], "R1006121-1")

    def testMalformedCandidateJsonRefusesNonzero(self):
        bad = self.root / "candidates.json"
        bad.write_text("{not json")
        result = subprocess.run([sys.executable, str(script), str(bad)],
                                cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("candidates", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
