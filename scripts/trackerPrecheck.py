"""Tracker-first precheck: drop candidates already applied for, by requisition identity.

Reads userProfile/JobApplicationTracker.md from local main in the data repo
(cwd must be inside that working tree). Candidate rows arrive as a JSON array
file; the result is JSON on stdout. A missing/unreadable tracker yields
provisional output with zero drops, never a silent pass.
"""

import argparse
import json
import re
import subprocess
import sys

TRACKER_PATH = "userProfile/JobApplicationTracker.md"
VENDOR_WORDS = {"workday", "greenhouse", "ashby", "lever", "adp"}


def normalizeEmployer(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (text or "").lower())).strip()


def requisitionTokens(text):
    if text is None or str(text).strip().lower() == "unverified":
        return []
    tokens = []
    for token in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", str(text)):
        if token.lower() not in VENDOR_WORDS and token.lower() != "unverified":
            tokens.append(token.upper())
    return tokens


def identityKeys(employer, requisition):
    employerNorm = normalizeEmployer(employer)
    return {f"{employerNorm}|{token}" for token in requisitionTokens(requisition)}


def splitRow(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parseTracker(text):
    lines = text.splitlines()
    headerIndex = next((i for i, line in enumerate(lines)
                        if line.strip().startswith("|") and "Employer" in line
                        and "Requisition" in line), None)
    if headerIndex is None:
        return None
    header = splitRow(lines[headerIndex])
    rows = []
    for line in lines[headerIndex + 1:]:
        if not line.strip().startswith("|"):
            continue
        cells = splitRow(line)
        if cells and all(re.fullmatch(r":?-{2,}:?", cell or "-") for cell in cells):
            continue
        cells += [""] * (len(header) - len(cells))
        rows.append({name: cells[i] for i, name in enumerate(header)})
    return rows


def readTrackerRows():
    try:
        result = subprocess.run(["git", "show", f"main:{TRACKER_PATH}"],
                                capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return parseTracker(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", help="JSON array file of candidate rows")
    args = parser.parse_args()
    try:
        with open(args.candidates) as handle:
            candidates = json.load(handle)
        if not isinstance(candidates, list) or not all(isinstance(c, dict) for c in candidates):
            raise ValueError("candidates must be a JSON array of objects")
    except (OSError, ValueError) as error:
        print(f"Invalid candidates input: {error}", file=sys.stderr)
        return 2

    rows = readTrackerRows()
    provisional = rows is None
    applied = [r for r in (rows or []) if r.get("Status", "").startswith("Applied")]
    appliedKeys = {}
    appliedEmployers = set()
    for row in applied:
        employerNorm = normalizeEmployer(row.get("Employer"))
        appliedEmployers.add(employerNorm)
        for key in identityKeys(row.get("Employer"), row.get("Requisition")):
            appliedKeys[key] = row

    kept, dropped, flagged = [], [], []
    for candidate in candidates:
        keys = identityKeys(candidate.get("employer"), candidate.get("requisition"))
        match = next((appliedKeys[key] for key in keys if key in appliedKeys), None)
        if match is not None and not provisional:
            dropped.append({"candidate": candidate, "tracker": match})
            continue
        kept.append(candidate)
        if (not provisional and not requisitionTokens(candidate.get("requisition"))
                and normalizeEmployer(candidate.get("employer")) in appliedEmployers):
            flagged.append(candidate)

    output = {
        "kept": kept,
        "dropped": dropped,
        "flagged": flagged,
        "provisional": provisional,
        "counts": {"input": len(candidates), "kept": len(kept),
                   "dropped": len(dropped), "flagged": len(flagged)},
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
