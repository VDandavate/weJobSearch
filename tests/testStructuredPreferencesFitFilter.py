import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "structuredPreferencesFitFilter.py"

PREFS = """compensationFloor: 220000
compensationTarget: 240000
clearanceHeld: none
allowedLocationTypes: [remote, hybrid]
maxDistanceMiles: 25
staffingExcluded: true
customRules:
  - no-clearance-sponsorship
"""


def facts(**overrides):
    base = {"salaryMax": 300000, "clearanceRequired": "none",
            "locationType": "remote", "distanceMiles": None,
            "employerType": "direct", "customFlags": []}
    base.update(overrides)
    return base


class FitFilterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.prefs = self.root / "jobPreferences.yaml"
        self.prefs.write_text(PREFS)

    def evaluate(self, rows, prefsText=None):
        if prefsText is not None:
            self.prefs.write_text(prefsText)
        factsPath = self.root / "facts.json"
        factsPath.write_text(json.dumps(rows))
        return subprocess.run([sys.executable, str(script), str(self.prefs), str(factsPath)],
                              capture_output=True, text=True)

    def bands(self, rows, prefsText=None):
        result = self.evaluate(rows, prefsText)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def testEligibleRemote(self):
        out = self.bands([facts()])
        self.assertEqual(out[0]["band"], "eligible")

    def testClearanceAboveHeldRejectsByDefault(self):
        out = self.bands([facts(clearanceRequired="interim")])
        self.assertEqual(out[0]["band"], "rejected")
        self.assertTrue(any("clearance" in r for r in out[0]["reasons"]))

    def testClearanceAboveHeldSoftManualReviews(self):
        prefs = PREFS.replace("clearanceHeld: none\n",
                              "clearanceHeld: none\nclearanceTreatment: soft\n")
        out = self.bands([facts(clearanceRequired="interim")], prefs)
        self.assertEqual(out[0]["band"], "manualReview")
        self.assertTrue(any("clearance" in r for r in out[0]["reasons"]))

    def testMalformedClearanceTreatmentRefusesNamingIt(self):
        prefs = PREFS.replace("clearanceHeld: none\n",
                              "clearanceHeld: none\nclearanceTreatment: sometimes\n")
        result = self.evaluate([facts()], prefs)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("clearanceTreatment", result.stderr)

    def testRejectedWinsOverManualReviewWithBothReasons(self):
        out = self.bands([facts(clearanceRequired="active", locationType="onsite", distanceMiles=10)])
        self.assertEqual(out[0]["band"], "rejected")
        self.assertTrue(any("clearance" in r for r in out[0]["reasons"]))
        self.assertTrue(any("locationType" in r for r in out[0]["reasons"]))

    def testLocationNotAllowedRejects(self):
        out = self.bands([facts(locationType="onsite", distanceMiles=10)])
        self.assertEqual(out[0]["band"], "rejected")

    def testDistanceOverMaxRejectsHybrid(self):
        out = self.bands([facts(locationType="hybrid", distanceMiles=40)])
        self.assertEqual(out[0]["band"], "rejected")

    def testStaffingEmployerRejectsWhenExcluded(self):
        out = self.bands([facts(employerType="Staffing")])
        self.assertEqual(out[0]["band"], "rejected")

    def testUnknownClearanceManualReviews(self):
        out = self.bands([facts(clearanceRequired=None)])
        self.assertEqual(out[0]["band"], "manualReview")

    def testUnknownSalaryStaysEligible(self):
        out = self.bands([facts(salaryMax=None)])
        self.assertEqual(out[0]["band"], "eligible")

    def testBelowFloorSalaryManualReviewsNeverRejects(self):
        out = self.bands([facts(salaryMax=180000)])
        self.assertEqual(out[0]["band"], "manualReview")
        self.assertTrue(any("salary" in r.lower() for r in out[0]["reasons"]))

    def testCustomFlagManualReviews(self):
        out = self.bands([facts(customFlags=["no-clearance-sponsorship"])])
        self.assertEqual(out[0]["band"], "manualReview")

    def testExpiredClearanceHeldCountsAsNone(self):
        prefs = PREFS.replace("clearanceHeld: none", "clearanceHeld: expired")
        out = self.bands([facts(clearanceRequired="none")], prefs)
        self.assertEqual(out[0]["band"], "eligible")

    def testMalformedPrefsMissingFieldRefusesNamingIt(self):
        prefs = PREFS.replace("clearanceHeld: none\n", "")
        result = self.evaluate([facts()], prefs)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("clearanceHeld", result.stderr)

    def testMalformedPrefsSyntaxRefusesNonzero(self):
        result = self.evaluate([facts()], "compensationFloor: [unclosed\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip())


if __name__ == "__main__":
    unittest.main()
