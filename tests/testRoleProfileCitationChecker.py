from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "roleProfileCitationChecker.py"

COMPLETE = """# Researched role profile — sample (not a vacancy)

## Responsibilities
See https://example.invalid/r1 — 2026-12-01

## Qualifications
See https://example.invalid/q1 — December 2026
"""


class RoleProfileCitationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def check(self, text):
        target = self.root / "role-profile.md"
        target.write_text(text)
        return subprocess.run([sys.executable, str(script), str(target)],
                              capture_output=True, text=True)

    def testCompleteProfilePasses(self):
        result = self.check(COMPLETE)
        self.assertEqual(result.returncode, 0, result.stderr)

    def testMissingUrlNamesSection(self):
        result = self.check(COMPLETE.replace("https://example.invalid/q1 — ", ""))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Qualifications", result.stderr)

    def testMissingDateNamesSection(self):
        result = self.check(COMPLETE.replace(" — December 2026", ""))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Qualifications", result.stderr)

    def testUnparseableDateFails(self):
        result = self.check(COMPLETE.replace("December 2026", "sometime soon"))
        self.assertNotEqual(result.returncode, 0)

    def testNoSectionsFails(self):
        result = self.check("# Just a title\nSome text.\n")
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
