from pathlib import Path
import unittest

repository = Path(__file__).resolve().parents[1]
workflow = repository / "docs" / "AgentWorkflow.md"


class WorkflowDocumentTests(unittest.TestCase):
    def testDocumentExistsAndNamesEveryScript(self):
        self.assertTrue(workflow.is_file(), "docs/AgentWorkflow.md missing")
        text = workflow.read_text()
        for script in sorted((repository / "scripts").glob("*.py")):
            self.assertIn(script.name, text, f"{script.name} not named in workflow")

    def testDocumentCoversSequenceApprovalsPrivacyRefusals(self):
        text = workflow.read_text().lower()
        for needle in ("generic quer", "approval", "refus", "sent",
                       "trackerprecheck", "structuredpreferencesfitfilter",
                       "storedmatchrecord", "jdcapturewriter",
                       "locateapplication", "claimgroundingcheck",
                       "checkpackage", "archivepromoteguards"):
            self.assertIn(needle, text)

    def testSequenceOrderIsPrecheckFitMatchJdLocateClaimCheck(self):
        full = workflow.read_text().lower()
        text = full[full.index("## sequence"):]
        order = ["trackerprecheck", "structuredpreferencesfitfilter",
                 "storedmatchrecord", "jdcapturewriter", "locateapplication",
                 "claimgroundingcheck", "checkpackage"]
        positions = [text.index(step) for step in order]
        self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
