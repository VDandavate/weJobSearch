"""Write a JD capture file with a pinned header from agent-supplied fields.

The script formats and writes; it never fetches. Required capture-act fields
(organization, title, source URL, capture date) must be supplied — absence
refuses and writes nothing. Requisition and observed status may be missing;
they are recorded as Unverified and named on the unverifiable list.
"""

import argparse
import json
import sys
from pathlib import Path

from seekerSettings import loadSettings

REQUIRED = ("organization", "title", "sourceUrl", "captureDate")
COMPLETENESS = {"complete", "partial"}
AUTHORITY = {"employer", "authorized", "mirror", "unknown"}


def renderCapture(fields, settings=None):
    settings = loadSettings() if settings is None else settings
    unverifiedWord = settings["unverifiedWord"]
    for field in REQUIRED:
        if not fields.get(field):
            raise ValueError(f"missing required capture field: {field}")
    if fields.get("completeness") not in COMPLETENESS:
        raise ValueError("completeness must be complete|partial")
    if fields.get("authority") not in AUTHORITY:
        raise ValueError("authority must be employer|authorized|mirror|unknown")
    if not fields.get("fullText"):
        raise ValueError("missing required capture field: fullText")

    unverifiable = [str(item) for item in fields.get("unverifiable") or []]
    requisition = fields.get("requisition")
    if not requisition:
        requisition = unverifiedWord
        if "requisition" not in unverifiable:
            unverifiable.append("requisition")
    status = fields.get("observedStatus")
    if not status:
        status = unverifiedWord
        if "observed status" not in unverifiable:
            unverifiable.append("observed status")

    lines = [
        f"# Job Description — {fields['title']}",
        "",
        f"- Organization: {fields['organization']}",
        f"- Title: {fields['title']}",
        f"- Source URL: {fields['sourceUrl']}",
        f"- Requisition: {requisition}",
        f"- Capture date: {fields['captureDate']}",
        f"- Observed status: {status}",
        f"- Completeness: {fields['completeness']}",
        f"- Authority: {fields['authority']}",
        f"- Unverifiable: {'; '.join(unverifiable) if unverifiable else settings['sentNoneWord']}",
        "",
        str(fields["fullText"]).rstrip(),
        "",
    ]
    return "\n".join(lines)


def writeCapture(fields, outputPath, settings=None):
    text = renderCapture(fields, settings)
    Path(outputPath).parent.mkdir(parents=True, exist_ok=True)
    Path(outputPath).write_text(text)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON file of capture fields")
    parser.add_argument("output", help="job-description.md output path")
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    try:
        settings = loadSettings(args.settings)
        with open(args.input) as handle:
            fields = json.load(handle)
        if not isinstance(fields, dict):
            raise ValueError("capture input must be a JSON object")
        writeCapture(fields, args.output, settings)
    except (OSError, ValueError) as error:
        print(f"Invalid capture input: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
