"""Compute stored match numbers from agent-supplied requirement evidence.

The agent already judged counted/uncounted requirements against the approved
profile; this script does only the recountable arithmetic: match % (nearest
5), the customization verdict (headline mismatch, or any top-3 must-have
uncounted), and the Fit cell value. It never edits the tracker.
"""

import argparse
import json
import math
import sys

from seekerSettings import loadSettings

REQUIRED_FIELDS = ("counted", "uncounted", "mustHavesOrdered")


def evaluate(posting, settings=None):
    settings = loadSettings() if settings is None else settings
    for field in REQUIRED_FIELDS:
        if not isinstance(posting.get(field), list):
            raise ValueError(f"posting field {field!r} must be a list")
    counted = [str(item) for item in posting["counted"]]
    uncounted = [str(item) for item in posting["uncounted"]]
    mustHaves = [str(item) for item in posting["mustHavesOrdered"]]
    for mustHave in mustHaves:
        inCounted, inUncounted = mustHave in counted, mustHave in uncounted
        if inCounted and inUncounted:
            raise ValueError(f"must-have in both counted and uncounted: {mustHave}")
        if not inCounted and not inUncounted:
            raise ValueError(f"must-have in neither counted nor uncounted: {mustHave}")

    total = len(counted) + len(uncounted)
    if total == 0:
        matchPct = None
    else:
        matchPct = int(math.floor((len(counted) / total * 100) / 5 + 0.5) * 5)

    mismatch = posting.get("headlineMismatch")
    if isinstance(mismatch, dict):
        mismatchFlag = bool(mismatch.get("mismatch"))
        mismatchReason = str(mismatch.get("reason", ""))
    else:
        mismatchFlag = bool(mismatch)
        mismatchReason = str(posting.get("headlineMismatchReason", ""))

    uncountedSet = set(uncounted)
    topThreeGap = any(item in uncountedSet for item in mustHaves[:3])
    required = bool(mismatchFlag or topThreeGap)

    return {
        "employer": posting.get("employer"),
        "title": posting.get("title"),
        "counted": counted,
        "uncounted": uncounted,
        "mustHavesOrdered": mustHaves,
        "headlineMismatch": mismatchFlag,
        "headlineMismatchReason": mismatchReason,
        "matchPct": matchPct,
        "fit": settings["unverifiedWord"] if matchPct is None else f"{matchPct}%",
        "customizationRequired": required,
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
    except (OSError, ValueError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
