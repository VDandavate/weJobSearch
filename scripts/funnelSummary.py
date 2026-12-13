"""Read-only funnel summary generated from the tracker on data-main.

Counts by status stem (text before any parenthetical) and Fit, overdue live
rows (Lead/Applied at least 45 days before --run-date), and the manual-review
list (Lead rows with Fit Unverified). Writes and commits nothing.
"""

import argparse
import json
import sys
from datetime import date

from trackerPrecheck import readTrackerRows


def statusStem(status):
    return (status or "").split("(", 1)[0].strip()


def parseDate(text):
    try:
        year, month, day = (int(part) for part in text.strip().split("-"))
        return date(year, month, day)
    except (ValueError, AttributeError):
        return None


def summarize(rows, runDate):
    countsByStatus = {}
    countsByFit = {}
    overdue = []
    manualReview = []
    for row in rows:
        stem = statusStem(row.get("Status"))
        countsByStatus[stem] = countsByStatus.get(stem, 0) + 1
        fit = row.get("Fit") or "Unverified"
        countsByFit[fit] = countsByFit.get(fit, 0) + 1
        summary = {"employer": row.get("Employer"), "role": row.get("Role"),
                   "status": row.get("Status"), "lastUpdated": row.get("Last updated"),
                   "fit": fit}
        updated = parseDate(row.get("Last updated") or "")
        if stem in ("Lead", "Applied") and updated and (runDate - updated).days >= 45:
            overdue.append(summary)
        if stem == "Lead" and fit == "Unverified":
            manualReview.append(summary)
    return {"countsByStatus": countsByStatus, "countsByFit": countsByFit,
            "overdue": overdue, "manualReview": manualReview,
            "runDate": runDate.isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-date", required=True, help="YYYY-MM-DD reference date")
    args = parser.parse_args()
    runDate = parseDate(args.run_date)
    if runDate is None:
        print(f"Invalid --run-date {args.run_date!r}: expected YYYY-MM-DD", file=sys.stderr)
        return 2
    rows = readTrackerRows()
    if rows is None:
        print("Tracker unreadable or missing on main: cannot summarize", file=sys.stderr)
        return 2
    print(json.dumps(summarize(rows, runDate), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
