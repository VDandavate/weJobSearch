import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "storedMatchRecord.py"


def posting(**overrides):
    base = {"employer": "Acme", "title": "Program Director",
            "counted": ["portfolio governance", "agile delivery", "stakeholder management"],
            "uncounted": ["cloud migration"],
            "mustHavesOrdered": ["portfolio governance", "cloud migration", "agile delivery"],
            "headlineMismatch": False, "headlineMismatchReason": ""}
    base.update(overrides)
    return base


class StoredMatchRecordTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def evaluate(self, rows):
        path = self.root / "postings.json"
        path.write_text(json.dumps(rows))
        return subprocess.run([sys.executable, str(script), str(path)],
                              capture_output=True, text=True)

    def records(self, rows):
        result = self.evaluate(rows)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def testMatchPercentAndVerdictFromTopThree(self):
        out = self.records([posting()])
        self.assertEqual(out[0]["matchPct"], 75)
        self.assertEqual(out[0]["fit"], "75%")
        self.assertTrue(out[0]["customizationRequired"])

    def testNoCustomizationWhenTopThreeAllCounted(self):
        out = self.records([posting(
            counted=["a", "b", "c", "d"], uncounted=["e"],
            mustHavesOrdered=["a", "b", "c"])])
        self.assertEqual(out[0]["matchPct"], 80)
        self.assertFalse(out[0]["customizationRequired"])

    def testHeadlineMismatchForcesCustomization(self):
        out = self.records([posting(
            counted=["a", "b"], uncounted=[], mustHavesOrdered=["a", "b"],
            headlineMismatch=True, headlineMismatchReason="title mismatch")])
        self.assertTrue(out[0]["customizationRequired"])
        self.assertEqual(out[0]["matchPct"], 100)

    def testZeroRequirementsStoresNullAndUnverified(self):
        out = self.records([posting(counted=[], uncounted=[], mustHavesOrdered=[])])
        self.assertIsNone(out[0]["matchPct"])
        self.assertEqual(out[0]["fit"], "Unverified")
        self.assertFalse(out[0]["customizationRequired"])

    def testNearestFiveRounding(self):
        out = self.records([posting(counted=["a", "b"], uncounted=["c"],
                                     mustHavesOrdered=["a", "b", "c"])])
        self.assertEqual(out[0]["matchPct"], 65)

    def testMustHaveInNeitherListRefuses(self):
        result = self.evaluate([posting(mustHavesOrdered=["ghost requirement"])])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ghost requirement", result.stderr)

    def testMustHaveInBothListsRefuses(self):
        result = self.evaluate([posting(
            counted=["a"], uncounted=["a"], mustHavesOrdered=["a"])])
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
