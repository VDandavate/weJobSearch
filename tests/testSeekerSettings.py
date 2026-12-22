import ast
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import seekerSettings


EXPECTED_DEFAULTS = {
    "baselineRegistryPath": "master/ApprovedBaselines.json",
    "trackerPath": "userProfile/JobApplicationTracker.md",
    "applicationsDir": "userProfile/applications",
    "profileDir": "userProfile",
    "profileFileName": "JobSearchProfile.md",
    "profileDraftsDir": "userProfile/drafts",
    "jobDescriptionsDir": "userProfile/jobDescriptions",
    "reusableAnswersPath": "userProfile/answers/reusable.md",
    "approvedDir": "master",
    "employerColumn": "Employer",
    "roleColumn": "Role",
    "requisitionColumn": "Requisition",
    "statusColumn": "Status",
    "lastUpdatedColumn": "Last updated",
    "fitColumn": "Fit",
    "customizeColumn": "Customize",
    "appliedStatusPrefix": "Applied",
    "leadStatus": "Lead",
    "liveStatusWords": ["Lead", "Applied"],
    "unverifiedWord": "Unverified",
    "sentNoneWord": "None",
    "expectedPages": 3,
    "overdueDays": 45,
    "roleFontSizePt": 9.5,
    "roleBold": True,
    "roleColourHex": "1A425B",
    "summarySpacingPt": 5.0,
    "bulletChar": "•",
    "fullMonthNames": ["January", "February", "March", "April", "May", "June",
                       "July", "August", "September", "October", "November",
                       "December"],
    "abbreviatedMonthNames": ["Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug",
                              "Sep", "Sept", "Oct", "Nov", "Dec"],
    "moneySymbol": "$",
    "salaryLineWords": ["salary", "compensation", "base pay"],
}


class SeekerSettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def load(self, text):
        path = self.root / "settings.yaml"
        path.write_text(text, encoding="utf-8")
        return seekerSettings.loadSettings(str(path))

    def testOmittedFlagReturnsAppendixDefaults(self):
        self.assertEqual(seekerSettings.loadSettings(None), EXPECTED_DEFAULTS)
        self.assertEqual(seekerSettings.loadSettings(), EXPECTED_DEFAULTS)

    def testReturnedDefaultsAreCopies(self):
        loaded = seekerSettings.loadSettings(None)
        loaded["liveStatusWords"].append("Changed")
        loaded["trackerPath"] = "elsewhere.md"
        self.assertEqual(seekerSettings.loadSettings(None), EXPECTED_DEFAULTS)

    def testRecognizedKeyOverridesOnlyItself(self):
        loaded = self.load("trackerPath: docs/my-tracker.md\noverdueDays: 10\n")
        self.assertEqual(loaded["trackerPath"], "docs/my-tracker.md")
        self.assertEqual(loaded["overdueDays"], 10)
        self.assertEqual(loaded["expectedPages"], 3)
        self.assertEqual(loaded["leadStatus"], "Lead")

    def testBlockAndInlineListsAndQuotedText(self):
        loaded = self.load(
            "liveStatusWords:\n- Lead\n- Applied\n"
            "lastUpdatedColumn: 'Last updated'\n"
            "moneySymbol: \"\"\n")
        self.assertEqual(loaded["liveStatusWords"], ["Lead", "Applied"])
        self.assertEqual(loaded["lastUpdatedColumn"], "Last updated")
        self.assertEqual(loaded["moneySymbol"], "")

    def testGivenMissingPathRefusesNamingPath(self):
        missing = self.root / "no-such-settings.yaml"
        with self.assertRaises(ValueError) as caught:
            seekerSettings.loadSettings(str(missing))
        self.assertIn(str(missing), str(caught.exception))

    def testRefusalsNameKeyOrLine(self):
        cases = [
            ("unknownKey: x\n", "unknownKey"),
            ("trackerPath: a.md\ntrackerPath: b.md\n", "trackerPath"),
            ("liveStatusWords: [Lead, lead, Applied]\n", "liveStatusWords"),
            ("no colon here\n", "line 1"),
            ("  indented: x\n", "line 1"),
            ("expectedPages: true\n", "expectedPages"),
            ("expectedPages: three\n", "expectedPages"),
            ("expectedPages: 2.5\n", "expectedPages"),
            ("trackerPath:\n", "trackerPath"),
            ("expectedPages: 0\n", "expectedPages"),
            ("overdueDays: -1\n", "overdueDays"),
            ("roleFontSizePt: 0\n", "roleFontSizePt"),
            ("summarySpacingPt: -1\n", "summarySpacingPt"),
            ("roleColourHex: blue\n", "roleColourHex"),
            ("roleColourHex: 12345\n", "roleColourHex"),
            ("bulletChar: --\n", "bulletChar"),
            ("fitColumn: Employer\n", "fitColumn"),
            ("leadStatus: Waiting\n", "leadStatus"),
            ("appliedStatusPrefix: Done\n", "appliedStatusPrefix"),
            ("trackerPath: ../outside.md\n", "trackerPath"),
            ("trackerPath: /abs/path.md\n", "trackerPath"),
            ("profileFileName: sub/Name.md\n", "profileFileName"),
            ("profileFileName: ..\n", "profileFileName"),
            ("profileFileName: .\n", "profileFileName"),
            ('salaryLineWords: ["base, pay", salary]\n', "salaryLineWords"),
            ("roleBold: yes\n", "roleBold"),
            ("liveStatusWords: []\n", "liveStatusWords"),
        ]
        for text, needle in cases:
            with self.subTest(text=text):
                with self.assertRaises(ValueError) as caught:
                    self.load(text)
                self.assertIn(needle, str(caught.exception))

    def testBomPrefixedFileLoads(self):
        path = self.root / "settings.yaml"
        path.write_bytes(b"\xef\xbb\xbf" + "overdueDays: 9\n".encode("utf-8"))
        self.assertEqual(seekerSettings.loadSettings(str(path))["overdueDays"], 9)

    def testColourNormalizedUpperCase(self):
        loaded = self.load("roleColourHex: 1a425b\n")
        self.assertEqual(loaded["roleColourHex"], "1A425B")

    def testReaderWritesNothing(self):
        path = self.root / "settings.yaml"
        path.write_text("overdueDays: 7\n", encoding="utf-8")
        before = sorted(p.name for p in self.root.iterdir())
        content = path.read_text(encoding="utf-8")
        seekerSettings.loadSettings(str(path))
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), before)
        self.assertEqual(path.read_text(encoding="utf-8"), content)

    def testWorkedExampleCoversEveryKeyAndYieldsDefaults(self):
        example = (Path(__file__).resolve().parents[1] / "docs"
                   / "jobSearchSettings.example.yaml")
        raw = seekerSettings.parseSettingsText(
            example.read_text(encoding="utf-8"))
        self.assertEqual(set(raw), set(EXPECTED_DEFAULTS))
        self.assertEqual(seekerSettings.loadSettings(str(example)),
                         EXPECTED_DEFAULTS)

    def testImportsStandardLibraryOnly(self):
        source = (Path(__file__).resolve().parents[1] / "scripts"
                  / "seekerSettings.py").read_text(encoding="utf-8")
        imported = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported, {"re"})


if __name__ == "__main__":
    unittest.main()
