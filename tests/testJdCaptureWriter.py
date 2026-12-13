import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "jdCaptureWriter.py"


def capture(**overrides):
    base = {"organization": "Acme", "title": "Program Director",
            "sourceUrl": "https://example.invalid/jobs/1", "requisition": "R-100",
            "captureDate": "2026-12-13", "observedStatus": "live",
            "completeness": "complete", "authority": "employer",
            "unverifiable": [], "fullText": "Full posting text here."}
    base.update(overrides)
    return base


class JdCaptureWriterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write(self, payload):
        inputPath = self.root / "capture.json"
        outputPath = self.root / "job-description.md"
        inputPath.write_text(json.dumps(payload))
        result = subprocess.run([sys.executable, str(script), str(inputPath), str(outputPath)],
                                capture_output=True, text=True)
        return result, outputPath

    def testCompleteCaptureWritesPinnedHeader(self):
        result, output = self.write(capture())
        self.assertEqual(result.returncode, 0, result.stderr)
        text = output.read_text()
        for needle in ("Organization: Acme", "Title: Program Director",
                       "Source URL: https://example.invalid/jobs/1",
                       "Requisition: R-100", "Capture date: 2026-12-13",
                       "Observed status: live", "Completeness: complete",
                       "Authority: employer", "Full posting text here."):
            self.assertIn(needle, text)

    def testPartialCaptureLabelsMissingRequisitionAndStatus(self):
        result, output = self.write(capture(
            completeness="partial", authority="mirror", requisition=None,
            observedStatus=None, unverifiable=["salary band"]))
        self.assertEqual(result.returncode, 0, result.stderr)
        text = output.read_text()
        self.assertIn("Requisition: Unverified", text)
        self.assertIn("Observed status: Unverified", text)
        self.assertIn("salary band", text)
        self.assertIn("requisition", text.lower())

    def testMissingRequiredFieldRefusesAndWritesNothing(self):
        payload = capture()
        del payload["title"]
        result, output = self.write(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("title", result.stderr)
        self.assertFalse(output.exists())

    def testBadCompletenessEnumRefuses(self):
        result, output = self.write(capture(completeness="mostly"))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
