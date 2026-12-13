import sys
from pathlib import Path
import tempfile
import unittest

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.shared import Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import checkPackage


class PackageCheckTests(unittest.TestCase):
    def testDateOffendersFollowTheApprovedFormat(self):
        self.assertEqual(checkPackage.dateOffenders(["September 2026 - Present"]), [])
        self.assertEqual(checkPackage.dateOffenders(["2013 - 2022"]), [])
        self.assertNotEqual(checkPackage.dateOffenders(["Sep 2026 - Present"]), [])
        self.assertNotEqual(checkPackage.dateOffenders(["February–October 2025"]), [])
        self.assertNotEqual(checkPackage.dateOffenders(["2025–2026"]), [])
        self.assertNotEqual(checkPackage.dateOffenders(["February 2025–October 2025"]), [])

    def testDocxLinesAndBulletsExcludeFooterText(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Fixture.docx"
            document = Document()
            document.add_paragraph("Body")
            document.add_paragraph("Bulleted", style="ListBullet")
            document.sections[0].footer.paragraphs[0].text = "Footer"
            document.save(path)
            self.assertNotIn("Footer", checkPackage.docxLines(path))
            self.assertEqual(checkPackage.footerLines(path), ["Footer"])
            self.assertEqual(checkPackage.docxBullets(path), 1)

    def testPackageFileIgnoresAttachedJobDescription(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resume = root / "Resume - Fixture.pdf"
            resume.write_bytes(b"fixture")
            (root / "job-description.pdf").write_bytes(b"fixture")
            self.assertEqual(checkPackage.packageFile(root, ".pdf"), resume)

    def testWordCountsDetectDuplicatedText(self):
        duplicated = checkPackage.wordCounts("one two two")
        original = checkPackage.wordCounts("one two")
        self.assertNotEqual(duplicated, original)
        self.assertEqual(duplicated - original, {"two": 1})

    def testRoleDateOffendersRejectMonthlessDurations(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Fixture.docx"
            document = Document()
            document.styles.add_style("Role", WD_STYLE_TYPE.PARAGRAPH)
            document.add_paragraph("Org | Title | September 2026 - Present", style="Role")
            document.add_paragraph("Community | Service | 2013 - 2014, 2020 - 2022", style="Role")
            document.add_paragraph("Independent AI projects  |  2026 - Present")
            document.save(path)
            self.assertEqual(checkPackage.roleDateOffenders(path), [])
            document = Document(path)
            document.paragraphs[0].text = "Org | Title | 2026 - Present"
            document.save(path)
            self.assertEqual(checkPackage.roleDateOffenders(path), ["Org | Title | 2026 - Present"])

    def testRecordedRevisionIsReadFromChangesRecord(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            revision = "a" * 40
            (root / "changes.md").write_text(
                f"- **Starting Baseline Revision:** `{revision}` (`main`)\n")
            self.assertEqual(checkPackage.recordedRevision(root), revision)
            (root / "changes.md").write_text("No baseline recorded.\n")
            self.assertIsNone(checkPackage.recordedRevision(root))
            self.assertIsNone(checkPackage.recordedRevision(root / "missing"))

    def testRoleStyleAndSummarySpacingFollowTheGuardrails(self):
        def fixture(directory, spacing):
            path = Path(directory) / "Fixture.docx"
            document = Document()
            role = document.styles.add_style("Role", WD_STYLE_TYPE.PARAGRAPH)
            role.font.size = Pt(9.5)
            role.font.bold = True
            role.font.color.rgb = RGBColor(0x1A, 0x42, 0x5B)
            document.add_paragraph("Professional summary")
            for text in ("First summary paragraph.", "Second summary paragraph."):
                paragraph = document.add_paragraph(text)
                paragraph.paragraph_format.space_after = Pt(spacing)
            document.save(path)
            return path

        with tempfile.TemporaryDirectory() as directory:
            good = fixture(directory, 5.0)
            self.assertTrue(checkPackage.roleStyleOk(good))
            self.assertTrue(checkPackage.summarySpacingOk(good))
            badDirectory = Path(directory) / "bad"
            badDirectory.mkdir()
            bad = fixture(str(badDirectory), 6.0)
            self.assertTrue(checkPackage.roleStyleOk(bad))
            self.assertFalse(checkPackage.summarySpacingOk(bad))

    def testPageFooterIsRemovedBeforeComparison(self):
        text = "Body line\nTest Person  •  Page 1 of 3\nEnd\n"
        self.assertNotIn("Page", checkPackage.pageFooter.sub("", text))
        self.assertIn("Body line", checkPackage.pageFooter.sub("", text))


if __name__ == "__main__":
    unittest.main()
