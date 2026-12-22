import ast
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import seekerSettings

repository = Path(__file__).resolve().parents[1]
scriptsDir = repository / "scripts"
defaults = seekerSettings.loadSettings(None)

numericPatterns = [
    r"==\s*9\.5\b",
    r"==\s*5\.0\b",
    r">=\s*45\b",
    r"1A425B",
    r"--pages[^\n]*default\s*=\s*3\b",
    r"expectedPages\s*=\s*3\b",
]


def stringConstants(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstringIds = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                docstringIds.add(id(node.body[0].value))
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str) and id(node) not in docstringIds]


def flankedPattern(value, ignoreCase=False):
    flags = re.IGNORECASE if ignoreCase else 0
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(value)
                      + r"(?![A-Za-z0-9_])", flags)


def isException(path, const, key):
    if const in ("compensationFloor", "compensationTarget"):
        return True
    if path.name == "checkPackage.py" and key == "roleColumn":
        return True
    if path.name == "jdCaptureWriter.py" and const == "- Requisition: ":
        return True
    if path.name == "structuredPreferencesFitFilter.py" and const == "$":
        return True
    if path.name == "formatSearchResponse.py" and const == "None in top requirements":
        return True
    return False


def auditSource(path):
    hits = []
    for const in stringConstants(path):
        for key, value in defaults.items():
            if isinstance(value, str):
                values = [value]
            elif isinstance(value, list):
                values = value
            else:
                continue
            for item in values:
                if isException(path, const, key):
                    continue
                if key == "moneySymbol":
                    matched = const == item
                else:
                    matched = flankedPattern(
                        item, ignoreCase=key == "salaryLineWords").search(const)
                if matched:
                    hits.append(f"{path.name}: {key}={item!r} in {const[:60]!r}")
    return hits


def numericHits(path):
    source = path.read_text(encoding="utf-8")
    hits = []
    for pattern in numericPatterns:
        if re.search(pattern, source):
            hits.append(f"{path.name}: numeric pattern {pattern!r}")
    return hits


class SeekerSettingsAuditTests(unittest.TestCase):
    def testScriptsContainNoBuriedDefaults(self):
        hits = []
        for path in sorted(scriptsDir.glob("*.py")):
            if path.name == "seekerSettings.py":
                continue
            hits += auditSource(path)
            hits += numericHits(path)
        self.assertEqual(hits, [])

    def testDetectorCatchesSeededBuriedValues(self):
        with tempfile.TemporaryDirectory() as directory:
            seed = Path(directory) / "seeded.py"
            seed.write_text(
                f'TRACKER = "{defaults["trackerPath"]}"\n'
                'PATTERN = "salary|compensation"\n'
                'MONTHS = "January|February"\n'
                'PRICE = "$"\n', encoding="utf-8")
            hits = auditSource(seed)
            joined = " ".join(hits)
            self.assertIn("trackerPath", joined)
            self.assertIn("salaryLineWords", joined)
            self.assertIn("fullMonthNames", joined)

    def testDetectorSparesDocumentedExceptions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "checkPackage.py").write_text('STYLE = "Role"\n')
            (root / "jdCaptureWriter.py").write_text('LABEL = "- Requisition: "\n')
            (root / "structuredPreferencesFitFilter.py").write_text(
                'STRIP = "$"\nFIELD = "compensationFloor"\nCOUNT = "countsByStatus"\n')
            for path in root.glob("*.py"):
                self.assertEqual(auditSource(path), [], path.name)


if __name__ == "__main__":
    unittest.main()
