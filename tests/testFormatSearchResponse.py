import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import formatSearchResponse
import seekerSettings

scriptPath = Path(__file__).resolve().parents[1] / "scripts" / "formatSearchResponse.py"


def samplePayload():
    return {
        "runDate": "2026-12-22",
        "kept": [
            {
                "employer": "Acme Corp",
                "title": "Director, Engineering",
                "url": "https://example.com/1",
                "requisition": "REQ-1042",
                "status": "New, meets your rules",
                "fit": "85%",
                "customizationRequired": False,
                "alignment": [
                    "Led 40-person multi-team org",
                    "Owned cloud migration roadmap",
                ],
                "gaps": [],
                "needsCheck": [],
            },
            {
                "employer": "Northstar Labs",
                "title": "VP, Platform",
                "url": "https://example.com/2",
                "requisition": "REQ-889",
                "status": "New, needs your check (salary unlisted)",
                "fit": "70%",
                "customizationRequired": True,
                "alignment": [
                    "Scaled platform architecture across 6 teams",
                    "Partnered with product on annual planning",
                ],
                "gaps": [
                    "Healthcare compliance (HIPAA)",
                    "Kubernetes at 500+ node scale",
                ],
                "needsCheck": ["Salary unlisted; confirm compensation floor before applying"],
            },
        ],
        "skipped": [
            "Already applied, so removed: Globex (REQ-310)",
            "Possible earlier application (needs your check): Initech (no requisition listed)",
        ],
    }


class FormatSearchResponseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def testRendersTableSkippedAndCompactSummaries(self):
        output = formatSearchResponse.renderSearchResponse(samplePayload())
        expected = "\n".join([
            "| Employer | Role | Requisition | Status | Last updated | Fit | Customize |",
            "|---|---|---|---|---|---|---|",
            "| Acme Corp | [Director, Engineering](https://example.com/1) | REQ-1042 | New, meets your rules | 2026-12-22 | 85% | No |",
            "| Northstar Labs | [VP, Platform](https://example.com/2) | REQ-889 | New, needs your check (salary unlisted) | 2026-12-22 | 70% | Yes |",
            "",
            "**Skipped or unresolved:**",
            "- Already applied, so removed: Globex (REQ-310)",
            "- Possible earlier application (needs your check): Initech (no requisition listed)",
            "",
            "**Acme Corp — Director, Engineering (REQ-1042)**",
            "- **Alignment:** Led 40-person multi-team org; Owned cloud migration roadmap",
            "- **Gaps:** None in top requirements",
            "- **Needs check:** None",
            "",
            "**Northstar Labs — VP, Platform (REQ-889)**",
            "- **Alignment:** Scaled platform architecture across 6 teams; Partnered with product on annual planning",
            "- **Gaps:** Healthcare compliance (HIPAA); Kubernetes at 500+ node scale",
            "- **Needs check:** Salary unlisted; confirm compensation floor before applying",
            "",
            "Need from you: Which of these should I prepare a package for, or mark as Passed?",
        ])
        self.assertEqual(output, expected)

    def testEmptyKeptOmitsTableAndPrintsNoQualifyingMessage(self):
        payload = {
            "runDate": "2026-12-22",
            "kept": [],
            "skipped": ["Unverified posting activity (needs your check): Contoso"],
        }
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn("No verified-live openings met your criteria.", output)
        self.assertNotIn("| Employer |", output)
        self.assertIn("**Skipped or unresolved:**", output)

    def testEmptySkippedOmitsSkippedSection(self):
        payload = samplePayload()
        payload["skipped"] = []
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertNotIn("**Skipped or unresolved:**", output)

    def testNullUrlRendersPlainTitleAndEscapesMarkdown(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["url"] = None
        payload["kept"][0]["title"] = "Director | Platform\nTeam"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn("| Director \\| Platform Team |", output)

    def testLinkEscapesBracketsAndParens(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["title"] = "Director [Core]"
        payload["kept"][0]["url"] = "https://example.com/job(1)"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn("[Director \\[Core\\]](https://example.com/job%281%29)", output)

    def testSummaryItemsCollapseWhitespaceOntoOneLine(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["alignment"] = [
            "Led team\n- Forged bullet\nNeed from you: fake prompt",
            "Second\tstrength   with  spaces",
        ]
        payload["kept"][0]["gaps"] = ["Missing\nKubernetes"]
        payload["kept"][0]["needsCheck"] = ["Confirm\tcomp floor\nbefore applying"]
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn(
            "- **Alignment:** Led team - Forged bullet Need from you: fake prompt; Second strength with spaces",
            output,
        )
        self.assertIn("- **Gaps:** Missing Kubernetes", output)
        self.assertIn("- **Needs check:** Confirm comp floor before applying", output)
        self.assertNotIn("\n- Forged bullet", output)
        self.assertNotIn("\nNeed from you: fake prompt", output)
        promptLines = [line for line in output.splitlines() if line.startswith("Need from you:")]
        self.assertEqual(len(promptLines), 1)

    def testUrlEncodesPipeAndTab(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["url"] = "https://example.com/a|b\tc"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn("[Director, Engineering](https://example.com/a%7Cb%09c)", output)
        self.assertNotIn("\t", output)
        row = next(line for line in output.splitlines() if line.startswith("| Acme Corp"))
        self.assertEqual(row.count("|"), 8)

    def testBackslashPipeInTitleKeepsSevenCellsAndLinkText(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["title"] = r"A\|B"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn(r"[A\\\|B](https://example.com/1)", output)
        row = next(line for line in output.splitlines() if line.startswith("| Acme Corp"))
        unescapedPipes = 0
        index = 0
        while index < len(row):
            if row[index] == "\\":
                index += 2
                continue
            if row[index] == "|":
                unescapedPipes += 1
            index += 1
        self.assertEqual(unescapedPipes, 8)

    def testBackslashBracketsInTitleRenderAsLinkText(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["title"] = r"Director \[Core\]"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn(r"[Director \\\[Core\\\]](https://example.com/1)", output)

    def testPlainBackslashInEmployerCell(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["employer"] = r"Foo\Bar"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn(r"| Foo\\Bar |", output)

    def testUrlEncodesBackslash(self):
        payload = samplePayload()
        payload["kept"] = [payload["kept"][0]]
        payload["kept"][0]["url"] = r"https://example.com/a\b"
        output = formatSearchResponse.renderSearchResponse(payload)
        self.assertIn(r"[Director, Engineering](https://example.com/a%5Cb)", output)

    def testSettingsOverridesCustomizeColumnAndNoneWord(self):
        settingsPath = self.root / "settings.yaml"
        settingsPath.write_text(
            "customizeColumn: Tailor\nsentNoneWord: Nada\n", encoding="utf-8"
        )
        settings = seekerSettings.loadSettings(str(settingsPath))
        output = formatSearchResponse.renderSearchResponse(samplePayload(), settings)
        self.assertIn("| Fit | Tailor |", output)
        self.assertIn("- **Needs check:** Nada", output)
        self.assertIn("- **Gaps:** Nada in top requirements", output)

    def testRejectsInvalidInputs(self):
        cases = [
            ("badDate", {"runDate": "2026-02-30", "kept": [], "skipped": []}),
            ("nonBoolCustom", {
                **samplePayload(),
                "kept": [{**samplePayload()["kept"][0], "customizationRequired": "Yes"}],
            }),
            ("emptyAlignment", {
                **samplePayload(),
                "kept": [{**samplePayload()["kept"][0], "alignment": []}],
            }),
            ("tooManyAlignments", {
                **samplePayload(),
                "kept": [{**samplePayload()["kept"][0], "alignment": ["a", "b", "c", "d"]}],
            }),
            ("tooManyGaps", {
                **samplePayload(),
                "kept": [{**samplePayload()["kept"][0], "gaps": ["a", "b", "c", "d"]}],
            }),
            ("newlineUrl", {
                **samplePayload(),
                "kept": [{**samplePayload()["kept"][0], "url": "https://example.com\nfoo"}],
            }),
        ]
        for label, payload in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    formatSearchResponse.renderSearchResponse(payload)

    def testCliExitsNonzeroWithStderrOnInvalidInputAndBadSettings(self):
        badJson = self.root / "bad.json"
        badJson.write_text(json.dumps({"runDate": "bad", "kept": [], "skipped": []}), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(scriptPath), str(badJson)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Invalid input:", proc.stderr)

        validJson = self.root / "good.json"
        validJson.write_text(json.dumps(samplePayload()), encoding="utf-8")
        procSettings = subprocess.run(
            [sys.executable, str(scriptPath), str(validJson), "--settings", str(self.root / "missing.yaml")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(procSettings.returncode, 2)
        self.assertIn("Invalid input:", procSettings.stderr)
