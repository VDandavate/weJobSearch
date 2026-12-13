"""Check researched role profiles carry a URL and parseable date per section.

Sections are level-2 headings. Under each heading, before the next heading,
there must be a URL and a date (YYYY-MM-DD or Month YYYY). Researched role
profiles are never vacancies; the labeling itself is workflow wording
(Unit 12), this script only verifies citations syntactically.
"""

import argparse
import re
import sys
from pathlib import Path

URL = re.compile(r"https?://[^\s)\]]+")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
MONTH_DATE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|"
    r"October|November|December) \d{4}\b", re.IGNORECASE)


def check(text):
    sections = []
    current = None
    for line in text.splitlines():
        match = re.match(r"##\s+(.+)", line)
        if match:
            current = {"heading": match.group(1).strip(), "lines": []}
            sections.append(current)
        elif current is not None:
            current["lines"].append(line)
    if not sections:
        return ["no level-2 sections found"]
    failures = []
    for section in sections:
        body = "\n".join(section["lines"])
        if not URL.search(body):
            failures.append(f"section {section['heading']!r}: missing URL citation")
        if not (ISO_DATE.search(body) or MONTH_DATE.search(body)):
            failures.append(f"section {section['heading']!r}: missing or unparseable date")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    args = parser.parse_args()
    try:
        text = Path(args.profile).read_text()
    except OSError as error:
        print(f"Cannot read profile: {error}", file=sys.stderr)
        return 2
    failures = check(text)
    if failures:
        for failure in failures:
            print(failure, file=sys.stderr)
        return 2
    print("All sections carry a URL and a parseable date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
