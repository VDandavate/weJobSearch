import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.shared import Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import checkPackage
import seekerSettings


def syntheticSettings(**overrides):
    settings = seekerSettings.loadSettings(None)
    settings.update(overrides)
    return settings


def writePdf(path, lines):
    content = "BT /F1 12 Tf 72 720 Td 16 TL " + " ".join(
        f"({line}) Tj T*" for line in lines) + " ET"
    stream = content.encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n"
        + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode()
    output += b"0000000000 65535 f \n"
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
               f"startxref\n{xref}\n%%EOF\n").encode()
    path.write_bytes(bytes(output))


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

    def testSyntheticLookValuesPassAndDefaultsFail(self):
        def fixture(directory, bold):
            path = Path(directory) / "Fixture.docx"
            document = Document()
            role = document.styles.add_style("Role", WD_STYLE_TYPE.PARAGRAPH)
            role.font.size = Pt(11)
            if bold is not None:
                role.font.bold = bold
            role.font.color.rgb = RGBColor(0x11, 0x22, 0x33)
            document.add_paragraph("Professional summary")
            paragraph = document.add_paragraph("Summary text here.")
            paragraph.paragraph_format.space_after = Pt(7)
            document.save(path)
            return path

        settings = syntheticSettings(roleFontSizePt=11, roleColourHex="112233",
                                     summarySpacingPt=7)
        with tempfile.TemporaryDirectory() as directory:
            path = fixture(directory, True)
            self.assertTrue(checkPackage.roleStyleOk(path, settings))
            self.assertFalse(checkPackage.roleStyleOk(path))
            self.assertTrue(checkPackage.summarySpacingOk(path, settings))
            self.assertFalse(checkPackage.summarySpacingOk(path))
            unset = fixture(directory, None)
            self.assertFalse(checkPackage.roleStyleOk(
                unset, syntheticSettings(roleFontSizePt=11,
                                         roleColourHex="112233", roleBold=False)))

    def testSyntheticMonthWords(self):
        spanish = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
                   "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre",
                   "Diciembre"]
        settings = syntheticSettings(fullMonthNames=spanish,
                                     abbreviatedMonthNames=["Abr"])
        self.assertEqual(
            checkPackage.dateOffenders(["Septiembre 2026 - Present"], settings), [])
        self.assertNotEqual(
            checkPackage.dateOffenders(["Abr 2026 - Present"], settings), [])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Fixture.docx"
            document = Document()
            document.styles.add_style("Role", WD_STYLE_TYPE.PARAGRAPH)
            document.add_paragraph("Org | Title | Septiembre 2026 - Present",
                                   style="Role")
            document.save(path)
            self.assertEqual(checkPackage.roleDateOffenders(path, settings), [])
            document = Document(path)
            document.paragraphs[0].text = "Org | Title | September 2026 - Present"
            document.save(path)
            self.assertNotEqual(checkPackage.roleDateOffenders(path, settings), [])

    def testSyntheticPackageMatchesSyntheticSettings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-qb", "main"], cwd=root, check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Fixture"],
                           check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email",
                            "fixture@example.invalid"], check=True)
            approved = root / "approved"
            approved.mkdir()
            (approved / "approved.txt").write_text("Approved fixture\n")
            subprocess.run(["git", "-C", str(root), "add", "--", "approved"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "Approved"],
                           check=True)
            revision = subprocess.check_output(
                ["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()

            package = root / "package"
            package.mkdir()
            document = Document()
            role = document.styles.add_style("Role", WD_STYLE_TYPE.PARAGRAPH)
            role.font.size = Pt(11)
            role.font.bold = True
            role.font.color.rgb = RGBColor(0x11, 0x22, 0x33)
            document.add_paragraph("Org | Title | Septiembre 2026 - Present",
                                   style="Role")
            document.add_paragraph("Professional summary")
            summary = document.add_paragraph("Summary text here.")
            summary.paragraph_format.space_after = Pt(7)
            try:
                document.styles.add_style("Section", WD_STYLE_TYPE.PARAGRAPH)
            except KeyError:
                pass
            document.add_paragraph("Experience", style="Section")
            document.add_paragraph("Delivered things", style="ListBullet")
            document.sections[0].footer.paragraphs[0].text = "Fixture Footer"
            document.save(package / "Resume.docx")
            writePdf(package / "Resume.pdf", [
                "Org | Title | Septiembre 2026 - Present",
                "Professional summary",
                "Summary text here.",
                "Experience",
                "- Delivered things",
                "Fixture Footer Page 1 of 1",
            ])
            (package / "changes.md").write_text(
                f"Baseline Revision: `{revision}`\n")
            settingsPath = root / "settings.yaml"
            settingsPath.write_text(
                "approvedDir: approved\n"
                "expectedPages: 1\n"
                "roleFontSizePt: 11\n"
                "roleColourHex: 112233\n"
                "summarySpacingPt: 7\n"
                "bulletChar: -\n"
                "fullMonthNames: [Enero, Febrero, Marzo, Abril, Mayo, Junio, "
                "Julio, Agosto, Septiembre, Octubre, Noviembre, Diciembre]\n"
                "abbreviatedMonthNames: [Abr]\n", encoding="utf-8")
            settings = seekerSettings.loadSettings(str(settingsPath))

            previous = os.getcwd()
            os.chdir(root)
            try:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    passed = checkPackage.check(package, settings=settings)
                self.assertTrue(passed, output.getvalue())

                wrong = dict(settings)
                wrong["roleColourHex"] = "999999"
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    passed = checkPackage.check(package, settings=wrong)
                self.assertFalse(passed)
                self.assertIn("#999999", output.getvalue())

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    passed = checkPackage.check(
                        package, expectedPages=3, settings=settings)
                self.assertFalse(passed)
                self.assertIn("page count is 1, expected 3", output.getvalue())

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    passed = checkPackage.check(
                        package, settings=seekerSettings.loadSettings(None))
                self.assertFalse(passed)
                self.assertIn("page count is 1, expected 3", output.getvalue())
            finally:
                os.chdir(previous)

    def testPageFooterIsRemovedBeforeComparison(self):
        text = "Body line\nTest Person  •  Page 1 of 3\nEnd\n"
        self.assertNotIn("Page", checkPackage.pageFooter.sub("", text))
        self.assertIn("Body line", checkPackage.pageFooter.sub("", text))


if __name__ == "__main__":
    unittest.main()
