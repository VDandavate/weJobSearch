from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from docx import Document

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "claimGroundingCheck.py"

SOURCE = ("Jane Q. Candidate led portfolio governance at Acme. "
          "Delivered cloud migration for 40 teams. "
          "Managed budgets of 2 million dollars.\n")


class ClaimGroundingCheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "source.md").write_text(SOURCE)

    def check(self, draftText):
        draft = self.root / "draft.md"
        draft.write_text(draftText)
        return subprocess.run([sys.executable, str(script), str(draft),
                               str(self.root / "source.md")],
                              capture_output=True, text=True)

    def testTracedParaphrasePasses(self):
        result = self.check("Led portfolio governance initiatives at Acme across 40 teams.\n")
        self.assertEqual(result.returncode, 0, result.stderr)

    def testInventedNumberRefuses(self):
        result = self.check("Led portfolio governance at Acme for 400 teams.\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("400", result.stderr)

    def testInventedEmployerRefuses(self):
        result = self.check("Led portfolio governance at Globex.\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Globex", result.stderr)

    def testSentenceInitialCapitalizedWordIsNotEntity(self):
        result = self.check("Delivered cloud migration work.\n")
        self.assertEqual(result.returncode, 0, result.stderr)

    def testEeoIdentityLabelRefuses(self):
        result = self.check("Name: Jane Q. Candidate\nDate of birth: 1980-01-01\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Date of birth", result.stderr)

    def testCommaNumberInSourcePasses(self):
        (self.root / "source.md").write_text("Guided 1,000 teams.\n")
        result = self.check("Guided 1,000 teams.\n")
        self.assertEqual(result.returncode, 0, result.stderr)

    def testDocxDraftIsRead(self):
        draft = self.root / "draft.docx"
        doc = Document()
        doc.add_paragraph("Led portfolio governance at Acme for 40 teams.")
        doc.save(str(draft))
        result = subprocess.run([sys.executable, str(script), str(draft),
                                 str(self.root / "source.md")],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
