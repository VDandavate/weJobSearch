"""Compute stored match numbers from agent-supplied requirement evidence.

The agent already judged each item's kind (required, preferred, core),
status (counted, partial, notEvidenced), and evidence provenance
(documented, ownerConfirmed, none) against the approved profile; this
script does only the recountable arithmetic: the required-only Fit %
(nearest 5), preferred and core counts, the legacy blended % over
all items, and the customization verdict (headline mismatch, or any
of the first three must-haves not counted). It never edits the tracker
and never echoes confirmation fields to stdout.
"""

import argparse
import datetime
import json
import os
import sys

from seekerSettings import loadSettings

KINDS = ("required", "preferred", "core")
STATUSES = ("counted", "partial", "notEvidenced")
EVIDENCES = ("documented", "ownerConfirmed", "none")
ALLOWED = {
    "counted": {"documented", "ownerConfirmed"},
    "partial": {"documented", "ownerConfirmed", "none"},
    "notEvidenced": {"none"},
}
CONFIRMATION_FIELDS = ("confirmationDate", "confirmationSource",
                       "confirmationWording")


def _nearestFive(counted, total):
    if total == 0:
        return None
    # Exact integer arithmetic: binary floats misround ties like 23/40.
    return ((40 * counted + total) // (2 * total)) * 5


def _validateItem(item):
    if not isinstance(item, dict):
        raise ValueError("items entries must be objects with text, kind, "
                         "status, and evidence fields")
    text = item.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("item field 'text' must be a non-empty string")
    for field, allowed in (("kind", KINDS), ("status", STATUSES),
                           ("evidence", EVIDENCES)):
        if item.get(field) not in allowed:
            raise ValueError(
                f"item {text!r} field '{field}' must be one of "
                f"{'|'.join(allowed)}, got {item.get(field)!r}")
    status, evidence = item["status"], item["evidence"]
    if evidence not in ALLOWED[status]:
        raise ValueError(f"item {text!r} status {status} does not allow "
                         f"evidence {evidence}")
    present = {}
    for field in CONFIRMATION_FIELDS:
        value = item.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError(f"item {text!r} field '{field}' must be a string")
        present[field] = value
    if evidence == "ownerConfirmed":
        for field in CONFIRMATION_FIELDS:
            if field not in present or not present[field].strip():
                raise ValueError(
                    f"item {text!r} ownerConfirmed evidence requires "
                    f"field '{field}'")
        rawDate = present["confirmationDate"]
        try:
            parsed = datetime.datetime.strptime(rawDate, "%Y-%m-%d").date()
        except ValueError:
            parsed = None
        if parsed is None or parsed.strftime("%Y-%m-%d") != rawDate:
            raise ValueError(f"item {text!r} field 'confirmationDate' must "
                             f"be a valid YYYY-MM-DD date, got {rawDate!r}")
        if parsed > datetime.date.today():
            raise ValueError(f"item {text!r} field 'confirmationDate' must "
                             f"not be in the future, got {rawDate!r}")
    elif present:
        field = next(name for name in CONFIRMATION_FIELDS if name in present)
        raise ValueError(f"item {text!r} field '{field}' is only allowed "
                         f"with ownerConfirmed evidence")
    return {"text": text, "kind": item["kind"], "status": status,
            "evidence": evidence}


def evaluate(posting, settings=None):
    settings = loadSettings() if settings is None else settings
    for legacy in ("counted", "uncounted"):
        if legacy in posting:
            raise ValueError(f"posting field '{legacy}' is the retired "
                             f"list shape; supply 'items' objects instead")
    for field in ("employer", "title"):
        if not isinstance(posting.get(field), str) \
                or not posting[field].strip():
            raise ValueError(f"posting field '{field}' must be a "
                             f"non-empty string")
    mismatch = posting.get("headlineMismatch")
    if not isinstance(mismatch, bool):
        raise ValueError("posting field 'headlineMismatch' must be a boolean")
    if not isinstance(posting.get("headlineMismatchReason"), str):
        raise ValueError("posting field 'headlineMismatchReason' must be "
                         "a string")
    if mismatch and not posting["headlineMismatchReason"].strip():
        raise ValueError("posting field 'headlineMismatchReason' must be "
                         "non-empty when headlineMismatch is true")
    mustHaves = posting.get("mustHavesOrdered")
    if (not isinstance(mustHaves, list)
            or not all(isinstance(text, str) for text in mustHaves)):
        raise ValueError("posting field 'mustHavesOrdered' must be a list "
                         "of strings")
    seenMustHaves = set()
    for text in mustHaves:
        if text in seenMustHaves:
            raise ValueError(f"mustHavesOrdered duplicates item {text!r}")
        seenMustHaves.add(text)
    rawItems = posting.get("items")
    if not isinstance(rawItems, list):
        raise ValueError("posting field 'items' must be a list")
    items = [_validateItem(item) for item in rawItems]
    seenTexts = set()
    for item in items:
        if item["text"] in seenTexts:
            raise ValueError(f"duplicate item text {item['text']!r} in items")
        seenTexts.add(item["text"])
    byText = {item["text"]: item for item in items}
    for mustHave in mustHaves:
        if mustHave not in byText:
            raise ValueError(f"mustHavesOrdered item {mustHave!r} is absent "
                             f"from items")
        if byText[mustHave]["kind"] != "required":
            raise ValueError(f"mustHavesOrdered item {mustHave!r} must be "
                             f"kind 'required'")
    if not mustHaves and any(item["kind"] == "required" for item in items):
        raise ValueError("posting field 'mustHavesOrdered' must be "
                         "non-empty when required items exist")

    def counted(kind):
        return sum(1 for item in items
                   if item["kind"] == kind and item["status"] == "counted")

    def total(kind):
        return sum(1 for item in items if item["kind"] == kind)

    requiredTotal = total("required")
    requiredCounted = counted("required")
    requiredPct = _nearestFive(requiredCounted, requiredTotal)
    allCounted = sum(1 for item in items if item["status"] == "counted")
    topThreeGap = any(byText[text]["status"] != "counted"
                        for text in mustHaves[:3])

    return {
        "employer": posting["employer"],
        "title": posting["title"],
        "items": items,
        "mustHavesOrdered": list(mustHaves),
        "requiredCounted": requiredCounted,
        "requiredTotal": requiredTotal,
        "requiredPct": requiredPct,
        "preferredCounted": counted("preferred"),
        "preferredTotal": total("preferred"),
        "coreCounted": counted("core"),
        "coreTotal": total("core"),
        "coreNotCounted": [item["text"] for item in items
                           if item["kind"] == "core"
                           and item["status"] != "counted"],
        "legacyBlendedPct": _nearestFive(allCounted, len(items)),
        "headlineMismatch": mismatch,
        "headlineMismatchReason": posting["headlineMismatchReason"],
        "fit": (settings["unverifiedWord"] if requiredPct is None
                else f"{requiredPct}%"),
        "customizationRequired": bool(mismatch or topThreeGap),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("postings", help="JSON array file of agent-supplied posting evidence")
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    try:
        settings = loadSettings(args.settings)
        with open(args.postings) as handle:
            rows = json.load(handle)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("postings must be a JSON array of objects")
        output = [evaluate(row, settings) for row in rows]
    except (OSError, ValueError, RecursionError) as e:
        print(f"Invalid input: {e}", file=sys.stderr)
        return 2
    try:
        print(json.dumps(output, indent=2), flush=True)
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
