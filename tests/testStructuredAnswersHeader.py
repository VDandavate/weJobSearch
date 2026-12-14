import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "structuredAnswersHeader.py"

PREFS = {"compensationFloor": 100000, "compensationTarget": 120000}
POSTING = "Base salary range $110,000 - $130,000 depending on experience.\n"


def answers(state="confirmed", salary="$120,000", date="2026-12-13"):
    return (f"State: {state}\nState date: {date}\n\n"
            f"Question: Expected base salary?\nAnswer: {salary} base.\n")


class StructuredAnswersHeaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "posting.md").write_text(POSTING)
        (self.root / "prefs.json").write_text(json.dumps(PREFS))

    def validate(self, text, fromState, settingsText=None, postingText=None):
        target = self.root / "answers.md"
        target.write_text(text, encoding="utf-8")
        postingPath = self.root / "posting.md"
        if postingText is not None:
            postingPath.write_text(postingText, encoding="utf-8")
        args = [sys.executable, str(script), str(target),
                str(postingPath), str(self.root / "prefs.json"),
                "--from", fromState]
        if settingsText is not None:
            settingsPath = self.root / "settings.yaml"
            settingsPath.write_text(settingsText, encoding="utf-8")
            args += ["--settings", str(settingsPath)]
        return subprocess.run(args, capture_output=True, text=True)

    def testExactNextStateWithGroundedSalaryPasses(self):
        result = self.validate(answers(), "prepared")
        self.assertEqual(result.returncode, 0, result.stderr)

    def testBackwardTransitionRefuses(self):
        result = self.validate(answers(state="prepared"), "confirmed")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("prepared", result.stderr)

    def testJumpPreparedToReusableRefuses(self):
        result = self.validate(answers(state="reusable"), "prepared")
        self.assertNotEqual(result.returncode, 0)

    def testInventedSalaryRefusesNamingFigure(self):
        result = self.validate(answers(salary="$999,000"), "prepared")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("999000", result.stderr.replace(",", ""))

    def testSyntheticSalaryWordAndMoneySymbol(self):
        posting = "Vergütung bis £130,000 je nach Erfahrung.\n"
        settingsText = (
            "salaryLineWords: [Vergütung]\n"
            "moneySymbol: £\n")
        grounded = self.validate(
            "State: confirmed\nState date: 2026-12-13\n\nVergütung: £120,000.\n",
            "prepared", settingsText=settingsText, postingText=posting)
        self.assertEqual(grounded.returncode, 0, grounded.stderr)
        invented = self.validate(
            "State: confirmed\nState date: 2026-12-13\n\nVergütung: £999,000.\n",
            "prepared", settingsText=settingsText, postingText=posting)
        self.assertNotEqual(invented.returncode, 0)
        self.assertIn("999000", invented.stderr.replace(",", ""))

    def testEmptyMoneySymbolStillChecksSalaryWordLines(self):
        settingsText = (
            "salaryLineWords: [Vergütung]\n"
            "moneySymbol: \"\"\n")
        invented = self.validate(
            "State: confirmed\nState date: 2026-12-13\n\nVergütung: £999,000.\n",
            "prepared", settingsText=settingsText,
            postingText="Vergütung bis £130,000.\n")
        self.assertNotEqual(invented.returncode, 0)

    def testMissingStateDateRefuses(self):
        text = "State: confirmed\n\nAnswer: $120,000 base.\n"
        result = self.validate(text, "prepared")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("State date", result.stderr)


if __name__ == "__main__":
    unittest.main()
