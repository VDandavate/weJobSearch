"""Load and validate one seeker's settings, with today's values as defaults.

Reads a flat ``key: value`` file (same plain subset style as the job
preferences reader). A missing key keeps its default. Anything unknown,
duplicated, malformed, or of the wrong kind refuses naming the key or
line. This module only reads; it never writes.
"""

import re

defaultSettings = {
    "baselineRegistryPath": "master/ApprovedBaselines.json",
    "trackerPath": "userProfile/JobApplicationTracker.md",
    "applicationsDir": "userProfile/applications",
    "profileDir": "userProfile",
    "profileFileName": "JobSearchProfile.md",
    "profileDraftsDir": "userProfile/drafts",
    "jobDescriptionsDir": "userProfile/jobDescriptions",
    "reusableAnswersPath": "userProfile/answers/reusable.md",
    "approvedDir": "master",
    "employerColumn": "Employer",
    "roleColumn": "Role",
    "requisitionColumn": "Requisition",
    "statusColumn": "Status",
    "lastUpdatedColumn": "Last updated",
    "fitColumn": "Fit",
    "customizeColumn": "Customize",
    "appliedStatusPrefix": "Applied",
    "leadStatus": "Lead",
    "liveStatusWords": ["Lead", "Applied"],
    "unverifiedWord": "Unverified",
    "sentNoneWord": "None",
    "expectedPages": 3,
    "overdueDays": 45,
    "roleFontSizePt": 9.5,
    "roleBold": True,
    "roleColourHex": "1A425B",
    "summarySpacingPt": 5.0,
    "bulletChar": "•",
    "fullMonthNames": ["January", "February", "March", "April", "May", "June",
                       "July", "August", "September", "October", "November",
                       "December"],
    "abbreviatedMonthNames": ["Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug",
                              "Sep", "Sept", "Oct", "Nov", "Dec"],
    "moneySymbol": "$",
    "salaryLineWords": ["salary", "compensation", "base pay"],
}

keyKinds = {
    "baselineRegistryPath": "text", "trackerPath": "text",
    "applicationsDir": "text", "profileDir": "text", "profileFileName": "text",
    "profileDraftsDir": "text", "jobDescriptionsDir": "text",
    "reusableAnswersPath": "text", "approvedDir": "text",
    "employerColumn": "text", "roleColumn": "text", "requisitionColumn": "text",
    "statusColumn": "text", "lastUpdatedColumn": "text", "fitColumn": "text",
    "customizeColumn": "text",
    "appliedStatusPrefix": "text", "leadStatus": "text",
    "unverifiedWord": "text", "sentNoneWord": "text", "roleColourHex": "text",
    "bulletChar": "text", "moneySymbol": "text",
    "liveStatusWords": "list", "fullMonthNames": "list",
    "abbreviatedMonthNames": "list", "salaryLineWords": "list",
    "expectedPages": "whole", "overdueDays": "whole",
    "roleFontSizePt": "number", "summarySpacingPt": "number",
    "roleBold": "bool",
}

pathKeys = {
    "baselineRegistryPath", "trackerPath", "applicationsDir", "profileDir",
    "profileDraftsDir", "jobDescriptionsDir", "reusableAnswersPath",
    "approvedDir",
}

columnKeys = (
    "employerColumn", "roleColumn", "requisitionColumn", "statusColumn",
    "lastUpdatedColumn", "fitColumn", "customizeColumn",
)

wholePattern = re.compile(r"-?\d+$")
numberPattern = re.compile(r"-?\d+(?:\.\d+)?$")
colourPattern = re.compile(r"[0-9A-Fa-f]{6}$")


def stripQuotes(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def copies(source):
    return {key: list(value) if isinstance(value, list) else value
            for key, value in source.items()}


def parseSettingsText(text):
    # shortcut: same flat subset as the preferences reader (scalars,
    # inline/block string lists, bools); anything else refuses by line.
    raw = {}
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line[0] in " \t" or ":" not in line:
            raise ValueError(f"settings line {index}: expected 'key: value', got {line!r}")
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if key in raw:
            raise ValueError(f"settings line {index}: duplicate key {key!r}")
        if value == "":
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                items.append(stripQuotes(lines[index].strip()[2:]))
                index += 1
            raw[key] = items
        elif value.startswith("["):
            if not value.endswith("]"):
                raise ValueError(f"settings line {index}: unclosed inline list for {key!r}")
            inner = value[1:-1].strip()
            raw[key] = [stripQuotes(item) for item in inner.split(",")] if inner else []
        elif value.lower() in ("true", "false") and stripQuotes(value) == value:
            raw[key] = value.lower() == "true"
        else:
            raw[key] = stripQuotes(value)
    return raw


def convert(key, value):
    kind = keyKinds[key]
    if kind == "text":
        if not isinstance(value, str) or (value == "" and key != "moneySymbol"):
            raise ValueError(f"settings key {key!r} must be text")
        return value
    if kind == "whole":
        if isinstance(value, bool) or not wholePattern.fullmatch(str(value).strip()):
            raise ValueError(f"settings key {key!r} must be a whole number")
        return int(str(value).strip())
    if kind == "number":
        if isinstance(value, bool) or not numberPattern.fullmatch(str(value).strip()):
            raise ValueError(f"settings key {key!r} must be a number")
        return float(str(value).strip())
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in ("true", "false"):
            return value.strip().lower() == "true"
        raise ValueError(f"settings key {key!r} must be true or false")
    if not isinstance(value, list) or not value or any(
            not isinstance(item, str) or item == "" for item in value):
        raise ValueError(f"settings key {key!r} must be a non-empty list of texts")
    if any('"' in item for item in value):
        raise ValueError(
            f"settings key {key!r} has an entry with an unbalanced quote "
            "(quoted commas are not supported in inline lists)")
    folded = [item.casefold() for item in value]
    if len(set(folded)) != len(folded):
        raise ValueError(f"settings key {key!r} has duplicate entries")
    return list(value)


def validateSettings(raw):
    for key in raw:
        if key not in keyKinds:
            raise ValueError(f"settings unknown key {key!r}")
    settings = copies(defaultSettings)
    for key, value in raw.items():
        settings[key] = convert(key, value)

    if settings["expectedPages"] < 1:
        raise ValueError("settings key 'expectedPages' must be at least 1")
    if settings["overdueDays"] < 0:
        raise ValueError("settings key 'overdueDays' must be at least 0")
    if settings["roleFontSizePt"] <= 0:
        raise ValueError("settings key 'roleFontSizePt' must be above 0")
    if settings["summarySpacingPt"] < 0:
        raise ValueError("settings key 'summarySpacingPt' must be at least 0")
    if not colourPattern.fullmatch(settings["roleColourHex"]):
        raise ValueError("settings key 'roleColourHex' must be six hex digits")
    settings["roleColourHex"] = settings["roleColourHex"].upper()
    if len(settings["bulletChar"]) != 1:
        raise ValueError("settings key 'bulletChar' must be exactly one character")
    for key in pathKeys:
        value = settings[key]
        if value.startswith("/") or ".." in value.split("/"):
            raise ValueError(f"settings key {key!r} must be a relative path inside the documents repo")
    if "/" in settings["profileFileName"] or settings["profileFileName"] in (".", ".."):
        raise ValueError("settings key 'profileFileName' must be a single file name")
    seen = {}
    for key in columnKeys:
        value = settings[key]
        if value in seen:
            raise ValueError(f"settings key {key!r} duplicates {seen[value]!r} tracker column")
        seen[value] = key
    if settings["leadStatus"] not in settings["liveStatusWords"]:
        raise ValueError("settings key 'leadStatus' must be one of 'liveStatusWords'")
    if not any(word.startswith(settings["appliedStatusPrefix"])
               for word in settings["liveStatusWords"]):
        raise ValueError("settings key 'appliedStatusPrefix' must prefix a 'liveStatusWords' entry")
    return settings


def loadSettings(path=None):
    if path is None:
        return validateSettings({})
    try:
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
    except OSError as error:
        raise ValueError(f"settings file not found or unreadable: {path}") from error
    try:
        return validateSettings(parseSettingsText(text))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
