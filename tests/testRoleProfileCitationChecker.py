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

    def check(self, text, settingsText=None):
        target = self.root / "role-profile.md"
        target.write_text(text)
        args = [sys.executable, str(script), str(target)]
        if settingsText is not None:
            settingsPath = self.root / "settings.yaml"
            settingsPath.write_text(settingsText, encoding="utf-8")
            args += ["--settings", str(settingsPath)]
        return subprocess.run(args, capture_output=True, text=True)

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

    def testSyntheticMonthNamesAcceptedAndDefaultsRejected(self):
        settingsText = (
            "fullMonthNames: [Enero, Febrero, Marzo, Abril, Mayo, Junio, "
            "Julio, Agosto, Septiembre, Octubre, Noviembre, Diciembre]\n")
        spanish = COMPLETE.replace("December 2026", "Diciembre 2026")
        result = self.check(spanish, settingsText=settingsText)
        self.assertEqual(result.returncode, 0, result.stderr)
        rejected = self.check(COMPLETE, settingsText=settingsText)
        self.assertNotEqual(rejected.returncode, 0)

    def testNoSectionsFails(self):
        result = self.check("# Just a title\nSome text.\n")
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
