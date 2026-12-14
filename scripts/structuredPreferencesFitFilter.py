"""Evaluate agent-extracted posting facts against structured job preferences.

Reads jobPreferences.yaml (owner-approved edits only; this script never
writes it) and a JSON array of posting-fact objects, and emits band + reasons
per candidate as JSON on stdout. Salary is a soft signal: below-floor or
unknown salary never rejects. Clearance above the clearance held follows
the prefs clearanceTreatment setting (soft routes to manualReview for
owner check; hard, the default when unset, rejects). Rejected wins over
manualReview; both reason sets are listed.
"""

import argparse
import json
import sys

CLEARANCE_LEVELS = {"none": 0, "interim": 1, "active": 2}
LOCATION_TYPES = {"remote", "hybrid", "onsite"}
REQUIRED_PREFS = ("compensationFloor", "clearanceHeld", "allowedLocationTypes")


def parsePrefs(text):
    # shortcut: subset YAML only (flat scalars, inline/block string lists, bools),
    # extend when prefs need nesting. Anything else refuses naming the line.
    prefs = {}
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line[0] in " \t" or ":" not in line:
            raise ValueError(f"prefs line {index}: expected 'key: value', got {line!r}")
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if key in prefs:
            raise ValueError(f"prefs line {index}: duplicate key {key!r}")
        if value == "":
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                items.append(lines[index].strip()[2:].strip().strip("'\""))
                index += 1
            prefs[key] = items
        elif value.startswith("["):
            if not value.endswith("]"):
                raise ValueError(f"prefs line {index}: unclosed inline list for {key!r}")
            inner = value[1:-1].strip()
            prefs[key] = [item.strip().strip("'\"") for item in inner.split(",")] if inner else []
        elif value.lower() in ("true", "false"):
            prefs[key] = value.lower() == "true"
        else:
            try:
                prefs[key] = int(value.replace(",", "").replace("$", ""))
            except ValueError:
                try:
                    prefs[key] = float(value.replace(",", "").replace("$", ""))
                except ValueError:
                    prefs[key] = value.strip("'\"")
    return prefs


def validatePrefs(prefs):
    for field in REQUIRED_PREFS:
        if field not in prefs:
            raise ValueError(f"prefs missing required field {field!r}: add it to jobPreferences.yaml")
    if not isinstance(prefs["compensationFloor"], (int, float)):
        raise ValueError("prefs field 'compensationFloor' must be a number")
    if prefs["clearanceHeld"] not in (*CLEARANCE_LEVELS, "expired"):
        raise ValueError("prefs field 'clearanceHeld' must be none|interim|active|expired")
    if not isinstance(prefs["allowedLocationTypes"], list):
        raise ValueError("prefs field 'allowedLocationTypes' must be a list")
    prefs.setdefault("compensationTarget", None)
    prefs.setdefault("maxDistanceMiles", None)
    prefs.setdefault("staffingExcluded", False)
    prefs.setdefault("customRules", [])
    prefs.setdefault("clearanceTreatment", "hard")
    if prefs["clearanceTreatment"] not in ("soft", "hard"):
        raise ValueError("prefs field 'clearanceTreatment' must be soft|hard")
    return prefs


def evaluate(facts, prefs):
    held = 0 if prefs["clearanceHeld"] == "expired" else CLEARANCE_LEVELS[prefs["clearanceHeld"]]
    rejected, manual = [], []

    required = facts.get("clearanceRequired")
    if required is None:
        manual.append("clearanceRequired unknown")
    elif required not in CLEARANCE_LEVELS:
        raise ValueError(f"facts clearanceRequired must be none|interim|active or null, got {required!r}")
    elif CLEARANCE_LEVELS[required] > held:
        reason = f"clearanceRequired {required} exceeds held {prefs['clearanceHeld']}"
        if prefs.get("clearanceTreatment", "hard") == "soft":
            manual.append(f"{reason} (soft signal)")
        else:
            rejected.append(reason)

    location = facts.get("locationType")
    if location is None:
        manual.append("locationType unknown")
    elif location not in LOCATION_TYPES:
        raise ValueError(f"facts locationType must be remote|hybrid|onsite or null, got {location!r}")
    elif location not in prefs["allowedLocationTypes"]:
        rejected.append(f"locationType {location} not in allowedLocationTypes")

    distance = facts.get("distanceMiles")
    maximum = prefs["maxDistanceMiles"]
    if distance is not None and maximum is not None and distance > maximum:
        rejected.append(f"distanceMiles {distance} exceeds maxDistanceMiles {maximum}")
    elif (distance is None and maximum is not None and location is not None
          and location != "remote"):
        manual.append("distanceMiles unknown for present location rule")

    if prefs["staffingExcluded"] and str(facts.get("employerType") or "").lower() == "staffing":
        rejected.append("employerType staffing excluded by staffingExcluded")

    salaryMax = facts.get("salaryMax")
    if salaryMax is not None and salaryMax < prefs["compensationFloor"]:
        manual.append(f"salaryMax {salaryMax} below floor {prefs['compensationFloor']} (soft signal)")

    if facts.get("customFlags"):
        manual.append(f"custom flag present: {facts['customFlags']}")

    if rejected:
        band = "rejected"
    elif manual:
        band = "manualReview"
    else:
        band = "eligible"
    return {"input": facts, "band": band, "reasons": rejected + manual}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefs", help="path to jobPreferences.yaml (read-only)")
    parser.add_argument("facts", help="JSON array file of posting-fact objects")
    args = parser.parse_args()
    try:
        with open(args.prefs) as handle:
            prefs = validatePrefs(parsePrefs(handle.read()))
        with open(args.facts) as handle:
            rows = json.load(handle)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("facts must be a JSON array of objects")
        output = [evaluate(row, prefs) for row in rows]
    except (OSError, ValueError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
