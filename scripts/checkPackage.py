"""Check a tailored application package against the formatting guardrails."""

import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys

from docx import Document

from resolveBaseline import git
from seekerSettings import loadSettings

monthlessPresent = re.compile(r"\b\d{4}\s+-\s+Present\b")


def resolvedSettings(settings):
    return loadSettings() if settings is None else settings


def monthPattern(settings, key):
    return "|".join(re.escape(name) for name in settings[key])


def datePatterns(settings):
    abbreviated = re.compile(
        rf"\b(?:{monthPattern(settings, 'abbreviatedMonthNames')})\b")
    badDuration = re.compile(
        rf"\d{{4}}[–—-]\d{{4}}|\d{{4}}\s*[–—]\s*"
        rf"|(?:{monthPattern(settings, 'fullMonthNames')})\s*[–—]")
    return abbreviated, badDuration
pageFooter = re.compile(r"(?m)^.*\bPage \d+ of \d+\s*$")
tokenPattern = re.compile(r"[A-Za-z0-9]+")
revisionPatterns = (
    r"Starting Baseline Revision.{0,30}?([0-9a-f]{40})",
    r"Baseline Revision.{0,30}?([0-9a-f]{40})",
    r"pinned revision `([0-9a-f]{40})`",
    r"revision at start `([0-9a-f]{40})`",
    r"approved main baseline `([0-9a-f]{40})`",
    r"Baseline on `main` at `([0-9a-f]{40})`",
)


def packageFile(directory, suffix):
    """Return the one resume file, ignoring an attached job-description PDF."""
    files = sorted(
        path for path in directory.glob(f"*{suffix}")
        if not path.name.startswith("job-description")
    )
    if len(files) != 1:
        raise ValueError(f"Expected one resume {suffix} file in {directory}, found {len(files)}")
    return files[0]


def recordedRevision(package):
    """Return the baseline revision recorded in the package change record, if any."""
    changes = package / "changes.md"
    if not changes.is_file():
        return None
    text = changes.read_text(encoding="utf-8", errors="ignore")
    for pattern in revisionPatterns:
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1)
    return None


def docxLines(path):
    return [paragraph.text for paragraph in Document(path).paragraphs]


def footerLines(path):
    return [
        paragraph.text
        for section in Document(path).sections
        for paragraph in section.footer.paragraphs
        if paragraph.text.strip()
    ]


def docxBullets(path):
    return sum(
        1 for paragraph in Document(path).paragraphs
        if paragraph.style.name.startswith("List") and paragraph.text.strip()
    )


def roleStyleOk(path, settings=None):
    settings = resolvedSettings(settings)
    try:
        font = Document(path).styles["Role"].font
    except KeyError:
        return False
    color = font.color.rgb if font.color is not None and font.color.type is not None else None
    return bool(font.size and font.size.pt == settings["roleFontSizePt"]
                and font.bold is settings["roleBold"]
                and str(color) == settings["roleColourHex"])


def summarySpacingOk(path, settings=None):
    settings = resolvedSettings(settings)
    spacings = []
    inSummary = False
    for paragraph in Document(path).paragraphs:
        if paragraph.text.strip() == "Professional summary":
            inSummary = True
            continue
        if inSummary and paragraph.style.name == "Section":
            break
        if inSummary and paragraph.text.strip():
            spacings.append(paragraph.paragraph_format.space_after)
    return bool(spacings) and all(
        spacing is not None and spacing.pt == settings["summarySpacingPt"]
        for spacing in spacings)


def dateOffenders(lines, settings=None):
    settings = resolvedSettings(settings)
    abbreviatedMonth, badDuration = datePatterns(settings)
    return [line for line in lines
            if abbreviatedMonth.search(line) or badDuration.search(line)]


def roleDateOffenders(path, settings=None):
    """Role headings must carry Month Year; year-only section headers are exempt."""
    settings = resolvedSettings(settings)
    monthYear = re.compile(rf"\b(?:{monthPattern(settings, 'fullMonthNames')})\s+\d{{4}}")
    offenders = []
    for paragraph in Document(path).paragraphs:
        if paragraph.style.name != "Role" or not paragraph.text.strip():
            continue
        stripped = monthYear.sub("", paragraph.text)
        if monthlessPresent.search(stripped):
            offenders.append(paragraph.text)
    return offenders


def wordCounts(text):
    return Counter(tokenPattern.findall(text))


def pdfDetails(path):
    info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=True).stdout
    pages = int(next(line.split()[1] for line in info.splitlines() if line.startswith("Pages:")))
    text = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                          capture_output=True, text=True, check=True).stdout
    return pages, text


def check(package, expectedPages=None, revision=None, settings=None):
    settings = resolvedSettings(settings)
    if expectedPages is None:
        expectedPages = settings["expectedPages"]
    abbreviatedMonth, _badDuration = datePatterns(settings)
    approvedDir = settings["approvedDir"]
    word, pdf = packageFile(package, ".docx"), packageFile(package, ".pdf")
    lines = docxLines(word)
    pages, pdfText = pdfDetails(pdf)
    body = pageFooter.sub("", pdfText)
    expected, actual = wordCounts(" ".join(lines)), wordCounts(body)
    missing, extra = expected - actual, actual - expected
    offenders = dateOffenders(lines, settings)
    roleOffenders = roleDateOffenders(word, settings)
    bullets = docxBullets(word)
    pdfBullets = len(re.findall(
        rf"(?m)^\s*{re.escape(settings['bulletChar'])}", pdfText))
    footers = footerLines(word)
    pdfTokens = Counter(tokenPattern.findall(pdfText))
    baseline = revision or recordedRevision(package)
    masterMatches = bool(baseline) and subprocess.run(
        ["git", "diff", "--quiet", baseline, "--", f"{approvedDir}/"]).returncode == 0
    summary = [
        (pages == expectedPages, f"page count is {pages}, expected {expectedPages}"),
        (not abbreviatedMonth.search(pdfText), f"PDF abbreviated months: {abbreviatedMonth.findall(pdfText)}"),
        (not offenders and not roleOffenders,
         f"date format offenders: {offenders[:5]} role heading offenders: {roleOffenders[:5]}"),
        (bullets == pdfBullets, f"bulleted lines docx={bullets} pdf={pdfBullets}"),
        (not missing and not extra,
         f"word counts docx={sum(expected.values())} pdf={sum(actual.values())} "
         f"missing={dict(missing.most_common(5))} extra={dict(extra.most_common(5))}"),
        (all(not wordCounts(footer) - pdfTokens for footer in footers),
         f"footer text missing from PDF: {[footer for footer in footers if wordCounts(footer) - pdfTokens][:2]}"),
        (roleStyleOk(word, settings),
         f"Role style is {settings['roleFontSizePt']:g}pt, bold={settings['roleBold']}, #{settings['roleColourHex']}"),
        (summarySpacingOk(word, settings),
         f"summary paragraph spacing is {settings['summarySpacingPt']:g}pt"),
        (not git("status", "--porcelain", "--", f"{approvedDir}/").strip(), f"{approvedDir}/ has no uncommitted changes"),
        (masterMatches, f"{approvedDir}/ matches recorded baseline {baseline[:12]}" if baseline
         else "no recorded baseline revision in changes.md; pass --revision"),
    ]
    for passed, detail in summary:
        print(f"{'PASS' if passed else 'FAIL'} {detail}")
    return all(passed for passed, _ in summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--pages", type=int, default=None,
                        help="approved page count; use only when the owner approved a different length; default: settings or 3")
    parser.add_argument("--revision",
                        help="baseline revision the package was built from; "
                             "default: read the recorded revision from the package changes.md")
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    try:
        passed = check(args.package, args.pages, args.revision,
                       loadSettings(args.settings))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Package check failed: {error}\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
