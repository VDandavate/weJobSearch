import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "structuredAnswersHeader.py"

PREFS = {"compensationFloor": 220000, "compensationTarget": 240000}
POSTING = "Base salary range $230,000 - $260,000 depending on experience.\n"


def answers(state="confirmed", salary="$240,000", date="2026-12-13"):
    return (f"State: {state}\nState date: {date}\n\n"
            f"Question: Expected base salary?\nAnswer: {salary} base.\n")


class StructuredAnswersHeaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "posting.md").write_text(POSTING)
        (self.root / "prefs.json").write_text(json.dumps(PREFS))

    def validate(self, text, fromState):
        target = self.root / "answers.md"
        target.write_text(text)
        return subprocess.run(
            [sys.executable, str(script), str(target),
             str(self.root / "posting.md"), str(self.root / "prefs.json"),
             "--from", fromState],
            capture_output=True, text=True)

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

    def testMissingStateDateRefuses(self):
        text = "State: confirmed\n\nAnswer: $240,000 base.\n"
        result = self.validate(text, "prepared")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("State date", result.stderr)


if __name__ == "__main__":
    unittest.main()
