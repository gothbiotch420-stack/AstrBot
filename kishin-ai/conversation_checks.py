"""Check short chat constraints without adding an inference pass."""
import re

COUNTS = "one two three four five six seven eight nine ten eleven twelve".split()
WORD_REQUEST = re.compile(
    r"\b(?:in |using |with |exactly )(?:exactly )?(" + "|".join(COUNTS) +
    r"|[1-9]|1[0-2]) words?\b(?! (?:or|per|each))", re.I
)
FORMAL = re.compile(
    r"\b(?:constitutional|sovereignty|pursuant|hereby|clause|jurisdiction|territories|quality control|conducting|"
    r"aforementioned|legally binding|herein|purrsuant|requisition|human,)\b", re.I
)
LIP = re.compile(r"\b(?:lips?|lipstick|lipgloss|mouth)\b", re.I)
EYE = re.compile(r"\b(?:eyes?|eyelids?|lids?|waterlines?|eyeliner|eyeshadow|lashes)\b", re.I)
MATERIAL = re.compile(
    r"\b(?:latex|super\s?glue|hot glue|craft (?:glue|glitter|paint)|acrylic paint|"
    r"nail (?:polish|glue)|spirit gum|collodion)\b", re.I
)


def requested_count(text):
    found = WORD_REQUEST.search(text)
    if found:
        token = found[1].lower()
        return int(token) if token.isdigit() else COUNTS.index(token) + 1


def dare_issue(text, reply):
    count = requested_count(text)
    if count and len(reply.split()) != count:
        return [f"use exactly {count} words, with no extra greeting"]
    if re.search(r"\b(?:sir|ma'am|master|mistress|sweetie|darling|babe|honey|princess|sweetheart)\b", reply, re.I) and not re.search(
        r"\bcall me (?:sir|ma'am|master|mistress|sweetie|darling|babe|honey|princess|sweetheart)\b", text, re.I
    ):
        return ["drop the stock pet name and turn their own wording back on them"]
    return []


def dare_recovery(text):
    if not re.search(r"\b(?:bet|dare|can't|cannot|make me)\b", text, re.I):
        return None
    return {
        3: "read that again.",
        4: "you paused. i win.",
        5: "you’re still reading, aren’t you?",
        6: "that was a very polite dare.",
    }.get(requested_count(text))


def makeup_issue(text, reply):
    if not MATERIAL.search(reply):
        return []
    if any(pattern.search(text + " " + reply) for pattern in (LIP, EYE)) and re.search(
        r"\b(?:sfx|makeup|cosmetics?|paint|liner|gloss|lipstick|lip|eyeshadow|lashes|eyeliner|prosthetic)\b",
        text + " " + reply, re.I
    ):
        return ["use only cosmetics labeled for that area, with no adhesives or craft materials"]
    return []


def plain_pet(text, reply):
    return bool(FORMAL.search(reply) and not re.search(
        r"\b(?:formal|court|judge|lawyer|attorney|legal|royal|shakespearean)\b", text, re.I
    ))
