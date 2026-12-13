"""Verify draft resume claims trace to approved sources.

v1 matching rule: normalize (lowercase, punctuation as separators); a
sentence fails if any number token, or any capitalized entity token that is
not the sentence's first token, is absent from the approved sources. Other
words are unconstrained, so paraphrase passes but invented metrics,
employers, or credentials refuse. EEO identity labels (date of birth,
gender, race, veteran status, …) always refuse. Known limit: traced entities
claimed in a wrong context can false-pass; owner visual review is the final
gate. Inputs may be .txt/.md, .docx drafts/sources, or .pdf via pdftotext.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

EEO_LABELS = {"date of birth", "dob", "gender", "race", "ethnicity",
              "veteran status", "disability", "marital status",
              "nationality", "age"}
WORD = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
CAPITALIZED = re.compile(r"[A-Za-z][A-Za-z']*")


def readText(path):
    suffix = Path(path).suffix.lower()
    if suffix == ".docx":
        from docx import Document
        document = Document(str(path))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.extend(cell.text for cell in row.cells)
        return "\n".join(parts)
    if suffix == ".pdf":
        try:
            result = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                    capture_output=True, text=True, check=True)
        except (OSError, subprocess.CalledProcessError) as error:
            raise ValueError(f"cannot extract text from {path} (pdftotext): {error}")
        return result.stdout
    return Path(path).read_text(encoding="utf-8", errors="replace")


def normalizedNumber(token):
    token = token.replace(",", "")
    return token[:-2] if token.endswith(".0") else token


def sourceTokens(text):
    words = set(WORD.findall(text.lower()))
    words.update(normalizedNumber(token) for token in NUMBER.findall(text))
    return words


def sentenceSegments(text):
    for line in text.splitlines():
        for segment in re.split(r"(?<=[.!?])\s+", line):
            if segment.strip():
                yield segment.strip()


def check(draftText, sourcesText):
    known = sourceTokens(sourcesText)
    failures = []
    checked = 0
    for line in draftText.splitlines():
        label = re.match(r"\s*([^:]{1,30}):", line)
        if label and label.group(1).strip().lower() in EEO_LABELS:
            failures.append(f"EEO identity field not allowed: {label.group(1).strip()}")
    for segment in sentenceSegments(draftText):
        checked += 1
        for token in NUMBER.findall(segment):
            if normalizedNumber(token) not in known:
                failures.append(f"untraced number {token} in: {segment}")
        words = list(CAPITALIZED.finditer(segment))
        for position, match in enumerate(words):
            token = match.group(0)
            if position == 0:
                continue
            if token[0].isupper() and token.lower() not in known:
                failures.append(f"untraced entity {token} in: {segment}")
    return checked, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft")
    parser.add_argument("sources", nargs="+", help="approved source files")
    args = parser.parse_args()
    try:
        draftText = readText(args.draft)
        sourcesText = "\n".join(readText(path) for path in args.sources)
    except (OSError, ValueError) as error:
        print(f"Cannot read input: {error}", file=sys.stderr)
        return 2
    checked, failures = check(draftText, sourcesText)
    if failures:
        for failure in failures:
            print(failure, file=sys.stderr)
        return 2
    print(json.dumps({"valid": True, "sentencesChecked": checked}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
