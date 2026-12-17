import copy
import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
script = repository / "scripts" / "storedMatchRecord.py"


def item(text, kind="required", status="counted", evidence="documented", **extra):
    row = {"text": text, "kind": kind, "status": status, "evidence": evidence}
    row.update(extra)
    return row


def posting(**overrides):
    base = {"employer": "Acme", "title": "Program Director",
            "headlineMismatch": False, "headlineMismatchReason": "",
            "mustHavesOrdered": [], "items": []}
    base.update(overrides)
    return base


def marriott_shape():
    confirmed = {"confirmationDate": "2026-01-15",
                 "confirmationSource": "owner chat (fictional fixture)",
                 "confirmationWording": "fictional confirmed wording"}
    items = [
        item("r1 degree and experience"),
        item("r2 senior people leadership", status="partial"),
        item("r3 portfolio governance"),
        item("p1", kind="preferred"),
        item("p2", kind="preferred"),
        item("p3", kind="preferred", evidence="ownerConfirmed", **confirmed),
        item("p4", kind="preferred"),
        item("p5", kind="preferred"),
        item("p6", kind="preferred", status="partial"),
        item("p7", kind="preferred", status="notEvidenced", evidence="none"),
        item("p8", kind="preferred", status="partial", evidence="none"),
        item("c1", kind="core"),
        item("c2", kind="core", status="partial"),
        item("c3", kind="core", status="notEvidenced", evidence="none"),
    ]
    return posting(items=items,
                   mustHavesOrdered=["r1 degree and experience",
                                     "r2 senior people leadership",
                                     "r3 portfolio governance"])


class StoredMatchRecordTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def evaluate(self, rows, settingsText=None):
        path = self.root / "postings.json"
        path.write_text(json.dumps(rows))
        args = [sys.executable, str(script), str(path)]
        if settingsText is not None:
            settingsPath = self.root / "settings.yaml"
            settingsPath.write_text(settingsText)
            args += ["--settings", str(settingsPath)]
        return subprocess.run(args, capture_output=True, text=True)

    def records(self, rows):
        result = self.evaluate(rows)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def assertRefuses(self, rows, needle):
        result = self.evaluate(rows)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn(needle, result.stderr)

    def testMarriottShapeRequiredOnlyFitAndLegacy(self):
        out = self.records([marriott_shape()])[0]
        self.assertEqual(out["requiredPct"], 65)
        self.assertEqual(out["fit"], "65%")
        self.assertEqual(out["requiredCounted"], 2)
        self.assertEqual(out["requiredTotal"], 3)
        self.assertEqual(out["preferredCounted"], 5)
        self.assertEqual(out["preferredTotal"], 8)
        self.assertEqual(out["coreCounted"], 1)
        self.assertEqual(out["coreTotal"], 3)
        self.assertEqual(out["coreNotCounted"], ["c2", "c3"])
        self.assertEqual(out["legacyBlendedPct"], 55)
        self.assertTrue(out["customizationRequired"])
        self.assertEqual(out["mustHavesOrdered"],
                         ["r1 degree and experience",
                          "r2 senior people leadership",
                          "r3 portfolio governance"])
        for echoed in out["items"]:
            self.assertEqual(set(echoed), {"text", "kind", "status", "evidence"})

    def testOwnerConfirmedSwitchMovesRequiredTo100(self):
        rows = posting(items=[item("a"), item("b"), item("c"),
                              item("d", status="notEvidenced", evidence="none")],
                       mustHavesOrdered=["a", "b", "c"])
        out = self.records([rows])[0]
        self.assertEqual(out["requiredPct"], 75)
        confirmed = copy.deepcopy(rows)
        confirmed["items"][3] = item(
            "d", evidence="ownerConfirmed",
            confirmationDate="2026-01-15",
            confirmationSource="owner chat (fictional fixture)",
            confirmationWording="fictional confirmed wording")
        out = self.records([confirmed])[0]
        self.assertEqual(out["requiredPct"], 100)
        self.assertEqual(out["fit"], "100%")
        for echoed in out["items"]:
            self.assertEqual(set(echoed), {"text", "kind", "status", "evidence"})
        broken = copy.deepcopy(confirmed)
        del broken["items"][3]["confirmationDate"]
        self.assertRefuses([broken], "confirmationDate")

    def testPositiveControls(self):
        rows = posting(items=[item("a"),
                              item("b", confirmationDate=None,
                                   confirmationSource=None,
                                   confirmationWording=None),
                              item("c"),
                              item("d", status="partial", evidence="none"),
                              item("a2", status="partial")],
                       mustHavesOrdered=["a", "b", "c", "a2"])
        out = self.records([rows])[0]
        self.assertEqual(out["requiredCounted"], 3)
        self.assertFalse(out["customizationRequired"])

    def testZeroRequiredStoresNullAndUnverified(self):
        rows = posting(items=[item("p1", kind="preferred"),
                              item("p2", kind="preferred",
                                   status="notEvidenced", evidence="none")])
        out = self.records([rows])[0]
        self.assertIsNone(out["requiredPct"])
        self.assertEqual(out["fit"], "Unverified")
        self.assertEqual(out["legacyBlendedPct"], 50)
        self.assertFalse(out["customizationRequired"])

    def testZeroItemsStoresNullLegacy(self):
        out = self.records([posting()])[0]
        self.assertIsNone(out["legacyBlendedPct"])
        self.assertIsNone(out["requiredPct"])
        self.assertEqual(out["fit"], "Unverified")

    def testSyntheticUnverifiedWord(self):
        result = self.evaluate([posting()],
                               settingsText="unverifiedWord: UnknownZ\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)[0]["fit"], "UnknownZ")

    def testNearestFiveTieRoundsHalfUp(self):
        rows = posting(items=[item(f"r{i}") for i in range(5)] +
                       [item(f"n{i}", status="notEvidenced", evidence="none")
                        for i in range(3)],
                       mustHavesOrdered=["r0", "r1", "r2"])
        out = self.records([rows])[0]
        self.assertEqual(out["requiredPct"], 65)

    def testNearestFiveTiesAtRealisticCounts(self):
        for countedCount, totalCount in ((23, 40), (46, 80)):
            rows = posting(
                items=[item(f"r{i}") for i in range(countedCount)] +
                [item(f"n{i}", status="notEvidenced", evidence="none")
                 for i in range(totalCount - countedCount)],
                mustHavesOrdered=["r0", "r1", "r2"])
            with self.subTest(counted=countedCount, total=totalCount):
                out = self.records([rows])[0]
                self.assertEqual(out["requiredPct"], 60)

    def testRefusalMatrix(self):
        future = (datetime.date.today() +
                  datetime.timedelta(days=30)).isoformat()
        good = posting(items=[item("a")], mustHavesOrdered=["a"])

        def mutated(fn):
            rows = copy.deepcopy(good)
            fn(rows)
            return rows

        confirmed_item = {"confirmationDate": "2026-01-15",
                          "confirmationSource": "owner chat (fictional)",
                          "confirmationWording": "fictional wording"}
        cases = [
            (mutated(lambda r: r.update(counted=["a"])), "counted"),
            (mutated(lambda r: r.pop("items")), "items"),
            (mutated(lambda r: r.update(items="a")), "items"),
            (mutated(lambda r: r.update(items=["a"])), "items"),
            (mutated(lambda r: r["items"][0].update(text="  ")), "text"),
            (mutated(lambda r: r["items"][0].update(kind="corex")), "kind"),
            (mutated(lambda r: r["items"][0].update(status="shown")), "status"),
            (mutated(lambda r: r["items"][0].update(evidence="guessed")), "evidence"),
            (mutated(lambda r: r["items"][0].update(evidence="none")), "evidence"),
            (mutated(lambda r: r["items"][0].update(
                status="notEvidenced")), "evidence"),
            (mutated(lambda r: r["items"][0].update(
                status="notEvidenced", evidence="ownerConfirmed",
                **confirmed_item)), "evidence"),
            (mutated(lambda r: r["items"][0].update(
                evidence="ownerConfirmed",
                **{**confirmed_item, "confirmationDate": "2026-13-40"})),
             "confirmationDate"),
            (mutated(lambda r: r["items"][0].update(
                evidence="ownerConfirmed",
                **{**confirmed_item, "confirmationDate": future})),
             "confirmationDate"),
            (mutated(lambda r: r["items"][0].update(
                evidence="ownerConfirmed",
                **{**confirmed_item, "confirmationSource": "  "})),
             "confirmationSource"),
            (mutated(lambda r: r["items"][0].update(
                evidence="ownerConfirmed",
                **{**confirmed_item, "confirmationWording": ""})),
             "confirmationWording"),
            (mutated(lambda r: r["items"][0].update(**confirmed_item)),
             "confirmationDate"),
            (mutated(lambda r: r["items"][0].update(
                evidence="ownerConfirmed",
                **{**confirmed_item, "confirmationDate": 20260115})),
             "confirmationDate"),
            (mutated(lambda r: r["items"].append(
                item("a", kind="preferred"))), "a"),
            (mutated(lambda r: r.update(mustHavesOrdered=["ghost"])), "ghost"),
            (mutated(lambda r: r.update(mustHavesOrdered=["a", "a"])), "a"),
            (mutated(lambda r: r["items"][0].update(kind="preferred")),
             "mustHavesOrdered"),
            (mutated(lambda r: r.update(
                headlineMismatch={"mismatch": True})), "headlineMismatch"),
            (mutated(lambda r: r.pop("mustHavesOrdered")), "mustHavesOrdered"),
            (mutated(lambda r: r.update(mustHavesOrdered="a")),
             "mustHavesOrdered"),
            (mutated(lambda r: r.update(mustHavesOrdered=[7])),
             "mustHavesOrdered"),
            (mutated(lambda r: r.pop("headlineMismatchReason")),
             "headlineMismatchReason"),
            (mutated(lambda r: r.update(headlineMismatchReason=5)),
             "headlineMismatchReason"),
            (mutated(lambda r: r["items"][0].pop("kind")), "kind"),
            (mutated(lambda r: r["items"][0].pop("status")), "status"),
            (mutated(lambda r: r["items"][0].pop("evidence")), "evidence"),
            (mutated(lambda r: r.pop("employer")), "employer"),
            (mutated(lambda r: r.update(title=7)), "title"),
            (mutated(lambda r: r.update(employer="   ")), "employer"),
            (mutated(lambda r: r.update(title="")), "title"),
            (mutated(lambda r: r.update(
                headlineMismatch=True, headlineMismatchReason="  ")),
             "headlineMismatchReason"),
            (mutated(lambda r: r.update(mustHavesOrdered=[])),
             "mustHavesOrdered"),
        ]
        for rows, needle in cases:
            with self.subTest(needle=needle):
                self.assertRefuses([rows], needle)


if __name__ == "__main__":
    unittest.main()
