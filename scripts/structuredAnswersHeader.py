"""Validate an answers file header and salary grounding.

The agent writes answers files; the owner confirms state changes. This
validator checks the State/State date header, enforces exact-next-state
transitions from the owner-supplied current state, and refuses any salary
figure in a salary-context line that traces to neither the posting nor the
prefs (fabrication check — hard fail, unlike Unit 3's soft fit signal).
Prefs may be the Unit 3 YAML file or JSON with the same numeric fields.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from seekerSettings import loadSettings
from structuredPreferencesFitFilter import parsePrefs

STATES = ("prepared", "confirmed", "reusable")


def amountsIn(text, settings=None):
    settings = loadSettings() if settings is None else settings
    symbol = settings["moneySymbol"]
    amount = re.compile(
        rf"{re.escape(symbol)}\s*(\d[\d,]*(?:\.\d+)?)" if symbol
        else r"(\d[\d,]*(?:\.\d+)?)")
    return {float(match.replace(",", "")) for match in amount.findall(text)}


def loadPrefs(path):
    text = Path(path).read_text()
    if str(path).lower().endswith(".json"):
        prefs = json.loads(text)
        if not isinstance(prefs, dict):
            raise ValueError("prefs JSON must be an object")
        return prefs
    return parsePrefs(text)


def validate(answersText, postingText, prefs, fromState, settings=None):
    settings = loadSettings() if settings is None else settings
    salaryPattern = re.compile(
        "|".join(re.escape(word) for word in settings["salaryLineWords"]),
        re.IGNORECASE)
    lines = answersText.splitlines()
    header = {}
    for line in lines[:10]:
        match = re.match(r"(State|State date):\s*(.+)", line)
        if match:
            header[match.group(1)] = match.group(2).strip()
    if "State" not in header:
        raise ValueError("answers header missing State line")
    if "State date" not in header:
        raise ValueError("answers header missing State date line")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", header["State date"]):
        raise ValueError(f"State date must be YYYY-MM-DD, got {header['State date']!r}")
    if fromState not in STATES:
        raise ValueError(f"--from must be one of {STATES}, got {fromState!r}")
    expectedIndex = STATES.index(fromState) + 1
    if expectedIndex >= len(STATES) or header["State"] != STATES[expectedIndex]:
        expected = STATES[expectedIndex] if expectedIndex < len(STATES) else "none (reusable is terminal)"
        raise ValueError(
            f"state transition {fromState} -> {header['State']} refused: "
            f"expected exactly {expected}")

    allowed = amountsIn(postingText, settings)
    for field in ("compensationFloor", "compensationTarget"):
        value = prefs.get(field)
        if isinstance(value, (int, float)):
            allowed.add(float(value))
    moneySymbol = settings["moneySymbol"]
    for line in lines:
        if salaryPattern.search(line) or (moneySymbol and moneySymbol in line):
            for amount in sorted(amountsIn(line, settings)):
                if amount not in allowed:
                    raise ValueError(
                        f"ungrounded figure {int(amount)} in line: {line.strip()}")
    return header


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answers")
    parser.add_argument("posting")
    parser.add_argument("prefs")
    parser.add_argument("--from", dest="fromState", required=True,
                        help="current state the owner is promoting from")
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    try:
        settings = loadSettings(args.settings)
        header = validate(Path(args.answers).read_text(),
                          Path(args.posting).read_text(),
                          loadPrefs(args.prefs), args.fromState, settings)
    except (OSError, ValueError) as error:
        print(f"Invalid answers file: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"valid": True, "state": header["State"],
                      "stateDate": header["State date"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
