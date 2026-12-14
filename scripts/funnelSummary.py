"""Read-only funnel summary generated from the tracker on data-main.

Counts by status stem (text before any parenthetical) and Fit, overdue rows
(settings live statuses at least overdueDays before --run-date), and the
needs-your-check list (lead-status rows with the unverified fit word).
Writes and commits nothing.
"""

import argparse
import json
import sys
from datetime import date

from seekerSettings import loadSettings
from trackerPrecheck import parseTracker, readTrackerText, trackerHeader


def statusStem(status):
    return (status or "").split("(", 1)[0].strip()


def parseDate(text):
    try:
        year, month, day = (int(part) for part in text.strip().split("-"))
        return date(year, month, day)
    except (ValueError, AttributeError):
        return None


def summarize(rows, runDate, settings=None):
    settings = loadSettings() if settings is None else settings
    statusColumn = settings["statusColumn"]
    fitColumn = settings["fitColumn"]
    countsByStatus = {}
    countsByFit = {}
    overdue = []
    manualReview = []
    for row in rows:
        stem = statusStem(row.get(statusColumn))
        countsByStatus[stem] = countsByStatus.get(stem, 0) + 1
        fit = row.get(fitColumn) or settings["unverifiedWord"]
        countsByFit[fit] = countsByFit.get(fit, 0) + 1
        summary = {"employer": row.get(settings["employerColumn"]),
                   "role": row.get(settings["roleColumn"]),
                   "status": row.get(statusColumn),
                   "lastUpdated": row.get(settings["lastUpdatedColumn"]),
                   "fit": fit}
        updated = parseDate(row.get(settings["lastUpdatedColumn"]) or "")
        if (stem in settings["liveStatusWords"] and updated
                and (runDate - updated).days >= settings["overdueDays"]):
            overdue.append(summary)
        if stem == settings["leadStatus"] and fit == settings["unverifiedWord"]:
            manualReview.append(summary)
    return {"countsByStatus": countsByStatus, "countsByFit": countsByFit,
            "overdue": overdue, "manualReview": manualReview,
            "runDate": runDate.isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-date", required=True, help="YYYY-MM-DD reference date")
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    runDate = parseDate(args.run_date)
    if runDate is None:
        print(f"Invalid --run-date {args.run_date!r}: expected YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        settings = loadSettings(args.settings)
    except ValueError as error:
        print(f"Invalid settings input: {error}", file=sys.stderr)
        return 2
    text = readTrackerText(settings)
    header = None if text is None else trackerHeader(text, settings)
    if text is None or header is None:
        print("Tracker unreadable or missing on main: cannot summarize", file=sys.stderr)
        return 2
    if settings["statusColumn"] not in header:
        print(f"Tracker missing required column: {settings['statusColumn']}",
              file=sys.stderr)
        return 2
    rows = parseTracker(text, settings)
    print(json.dumps(summarize(rows, runDate, settings), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
