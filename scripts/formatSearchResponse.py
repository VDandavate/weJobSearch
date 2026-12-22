"""Render a deterministic Markdown job search response from JSON input.

Reads a JSON object with runDate, kept jobs, and skipped items, validates
every field, and prints the exact Markdown table, skipped list, 3-bullet
per-job summaries, and Need from you prompt so every agentic tool produces
identical output.
"""

import argparse
import datetime
import json
import os
import re
import sys

from seekerSettings import loadSettings


def requireNonEmptyString(obj, field, context):
    value = obj.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} field '{field}' must be a non-empty string")
    return value.strip()


def requireStringList(obj, field, context, minLen=0, maxLen=None):
    value = obj.get(field)
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(
            f"{context} field '{field}' must be a list of non-empty strings"
        )
    if len(value) < minLen:
        raise ValueError(
            f"{context} field '{field}' must have at least {minLen} item(s)"
        )
    if maxLen is not None and len(value) > maxLen:
        raise ValueError(
            f"{context} field '{field}' must have at most {maxLen} item(s)"
        )
    return [item.strip() for item in value]


def validateRunDate(rawDate):
    if not isinstance(rawDate, str):
        raise ValueError("top-level field 'runDate' must be a YYYY-MM-DD string")
    try:
        parsed = datetime.datetime.strptime(rawDate, "%Y-%m-%d").date()
    except ValueError as err:
        raise ValueError(
            f"top-level field 'runDate' must be a valid YYYY-MM-DD date, got {rawDate!r}"
        ) from err
    if parsed.strftime("%Y-%m-%d") != rawDate:
        raise ValueError(
            f"top-level field 'runDate' must be a valid YYYY-MM-DD date, got {rawDate!r}"
        )
    return rawDate


def validatePosting(item, index):
    context = f"kept[{index}]"
    if not isinstance(item, dict):
        raise ValueError(f"{context} must be an object")
    employer = requireNonEmptyString(item, "employer", context)
    title = requireNonEmptyString(item, "title", context)
    requisition = requireNonEmptyString(item, "requisition", context)
    status = requireNonEmptyString(item, "status", context)
    fit = requireNonEmptyString(item, "fit", context)
    rawUrl = item.get("url")
    if rawUrl is not None:
        if not isinstance(rawUrl, str) or not rawUrl.strip():
            raise ValueError(
                f"{context} field 'url' must be null or a non-empty string"
            )
        if "\n" in rawUrl or "\r" in rawUrl:
            raise ValueError(f"{context} field 'url' must not contain newlines")
        rawUrl = rawUrl.strip()
    custom = item.get("customizationRequired")
    if not isinstance(custom, bool):
        raise ValueError(
            f"{context} field 'customizationRequired' must be a boolean"
        )
    alignment = requireStringList(item, "alignment", context, minLen=1, maxLen=3)
    gaps = requireStringList(item, "gaps", context, minLen=0, maxLen=3)
    needsCheck = requireStringList(item, "needsCheck", context, minLen=0)
    return {
        "employer": employer,
        "title": title,
        "url": rawUrl,
        "requisition": requisition,
        "status": status,
        "fit": fit,
        "customizationRequired": custom,
        "alignment": alignment,
        "gaps": gaps,
        "needsCheck": needsCheck,
    }


def cleanCell(text):
    collapsed = re.sub(r"\s+", " ", text).strip()
    return collapsed.replace("\\", "\\\\").replace("|", "\\|")


def formatRoleCell(title, url):
    cleanedTitle = cleanCell(title)
    if url is None:
        return cleanedTitle
    safeText = cleanedTitle.replace("[", "\\[").replace("]", "\\]")
    safeUrl = (
        url.replace("\\", "%5C")
        .replace("(", "%28")
        .replace(")", "%29")
        .replace(" ", "%20")
        .replace("|", "%7C")
        .replace("\t", "%09")
    )
    return f"[{safeText}]({safeUrl})"


def renderSearchResponse(data, settings=None):
    settings = loadSettings() if settings is None else settings
    if not isinstance(data, dict):
        raise ValueError("input must be a JSON object")
    runDate = validateRunDate(data.get("runDate"))
    rawKept = data.get("kept")
    if not isinstance(rawKept, list):
        raise ValueError("top-level field 'kept' must be a list")
    kept = [validatePosting(item, idx) for idx, item in enumerate(rawKept)]
    skipped = requireStringList(data, "skipped", "top-level", minLen=0)

    lines = []
    if kept:
        headers = [
            settings["employerColumn"],
            settings["roleColumn"],
            settings["requisitionColumn"],
            settings["statusColumn"],
            settings["lastUpdatedColumn"],
            settings["fitColumn"],
            settings["customizeColumn"],
        ]
        lines.append("| " + " | ".join(cleanCell(h) for h in headers) + " |")
        lines.append("|" + "|".join(["---"] * len(headers)) + "|")
        for job in kept:
            row = [
                cleanCell(job["employer"]),
                formatRoleCell(job["title"], job["url"]),
                cleanCell(job["requisition"]),
                cleanCell(job["status"]),
                runDate,
                cleanCell(job["fit"]),
                "Yes" if job["customizationRequired"] else "No",
            ]
            lines.append("| " + " | ".join(row) + " |")
    else:
        lines.append("No verified-live openings met your criteria.")

    if skipped:
        lines.append("")
        lines.append("**Skipped or unresolved:**")
        for entry in skipped:
            lines.append(f"- {cleanCell(entry)}")

    noneWord = settings["sentNoneWord"]
    for job in kept:
        lines.append("")
        lines.append(
            f"**{cleanCell(job['employer'])} — {cleanCell(job['title'])} "
            f"({cleanCell(job['requisition'])})**"
        )
        lines.append(f"- **Alignment:** {'; '.join(cleanCell(i) for i in job['alignment'])}")
        gapsText = "; ".join(cleanCell(i) for i in job["gaps"]) if job["gaps"] else f"{noneWord} in top requirements"
        lines.append(f"- **Gaps:** {gapsText}")
        checkText = "; ".join(cleanCell(i) for i in job["needsCheck"]) if job["needsCheck"] else noneWord
        lines.append(f"- **Needs check:** {checkText}")

    lines.append("")
    lines.append(
        "Need from you: Which of these should I prepare a package for, or mark as Passed?"
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", help="JSON file with runDate, kept, and skipped")
    parser.add_argument(
        "--settings", help="path to seeker settings file (default: today's values)"
    )
    args = parser.parse_args()
    try:
        settings = loadSettings(args.settings)
        with open(args.response, encoding="utf-8") as handle:
            data = json.load(handle)
        rendered = renderSearchResponse(data, settings)
    except (OSError, ValueError, json.JSONDecodeError) as err:
        print(f"Invalid input: {err}", file=sys.stderr)
        return 2
    try:
        print(rendered, flush=True)
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
