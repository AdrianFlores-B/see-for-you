"""Command 2 - "Read the date"

PURE LOGIC (no AWS calls): find the expiration date inside the text that was
read from a product photo, and build the sentence the app will say.

Why this is harder than it looks
--------------------------------
A package often shows TWO dates, and they come in many formats:

    LOTE 4521  ELAB 01 NOV 26  CAD 15 ENE 27
    BEST BEFORE 03/2027
    EXP 2027-01-15

So we:
  1. find every piece of text that looks like a date,
  2. look at the word just before it: "CAD", "EXP", "BEST BEFORE"... means
     expiration; "ELAB", "MFG", "FAB"... means manufacturing date,
  3. choose the best candidate.

Known limit: "03/04/2027" is read as day/month (3 April), the convention in
Mexico and most of the world. A product labelled in the US style
(month/day) would be read wrong.
"""

import calendar
import re
from datetime import date

# Month names and abbreviations, Spanish and English.
MONTHS = {
    "ENE": 1, "ENERO": 1, "JAN": 1, "JANUARY": 1,
    "FEB": 2, "FEBRERO": 2, "FEBRUARY": 2,
    "MAR": 3, "MARZO": 3, "MARCH": 3,
    "ABR": 4, "ABRIL": 4, "APR": 4, "APRIL": 4,
    "MAY": 5, "MAYO": 5,
    "JUN": 6, "JUNIO": 6, "JUNE": 6,
    "JUL": 7, "JULIO": 7, "JULY": 7,
    "AGO": 8, "AGOSTO": 8, "AUG": 8, "AUGUST": 8,
    "SEP": 9, "SEPT": 9, "SET": 9, "SEPTIEMBRE": 9, "SEPTEMBER": 9,
    "OCT": 10, "OCTUBRE": 10, "OCTOBER": 10,
    "NOV": 11, "NOVIEMBRE": 11, "NOVEMBER": 11,
    "DIC": 12, "DICIEMBRE": 12, "DEC": 12, "DECEMBER": 12,
}

# Longest names first, so "ENERO" is matched before "ENE".
_MONTH = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?(?![A-Z])"
_YEAR = r"(\d{4}|\d{2})(?!\d)"
# Inside a date we accept spaces and tabs but never a line break: a date
# does not continue on the next line.
_SEP = r"[ \t]*[-/.][ \t]*"
_SEP_OR_SPACE = r"(?:[ \t]*[-/.][ \t]*|[ \t]+)"

# Each pattern has a name that tells `_to_date` how to read its groups.
# Order matters: the most specific patterns go first.
PATTERNS = [
    # 2027-01-15, 2027.01.15, 2027 01 15
    ("ymd", re.compile(r"(?<!\d)(20\d{2})" + _SEP_OR_SPACE + r"(\d{1,2})" + _SEP_OR_SPACE + r"(\d{1,2})(?!\d)")),
    # 15/01/2027, 15-01-27, 15.01.27
    ("dmy", re.compile(r"(?<!\d)(\d{1,2})" + _SEP + r"(\d{1,2})" + _SEP + _YEAR)),
    # 15 01 2027 (spaces only: accepted only with a 4-digit year, because
    # three short numbers in a row are usually a lot code, not a date)
    ("dmy", re.compile(r"(?<!\d)(\d{1,2})[ \t]+(\d{1,2})[ \t]+(20\d{2})(?!\d)")),
    # 15 ENE 2027, 15ENE27, 15-ENE-27, 15 de enero de 2027
    ("d_mon_y", re.compile(
        r"(?<!\d)(\d{1,2})[-/. \t]*(?:DE[ \t]+|OF[ \t]+)?" + _MONTH
        + r"[-/., \t]*(?:DE[ \t]+|DEL[ \t]+)?" + _YEAR)),
    # JAN 15, 2027
    ("mon_d_y", re.compile(_MONTH + r"[ \t]*(\d{1,2})(?:ST|ND|RD|TH)?,?[ \t]+(\d{4})(?!\d)")),
    # ENE 2027 (no day: the product is good until the end of that month)
    ("mon_y", re.compile(_MONTH + r"[-/. \t]*(?:DE[ \t]+|DEL[ \t]+)?(\d{4})(?!\d)")),
    # 01/2027 or 01-27 (no day). A dot is not accepted here, because
    # "12.30" is far more likely to be a price or a weight than a date.
    ("m_y", re.compile(r"(?<!\d)(\d{1,2})[ \t]*[-/][ \t]*" + _YEAR)),
]

# Words printed just before the date.
EXPIRY_WORDS = re.compile(
    r"CAD\w*|VENC\w*|VTO|EXP\w*|CONSUM\w*|PREF\w*|BEST\s*(?:BEFORE|BY)|USE\s*BY|\bBBE?\b"
)
# Manufacturing words must be precise: "PACKAGE", "PRODUCTO" and "ENVASE"
# are printed on almost every label and say nothing about a date.
MADE_WORDS = re.compile(
    r"ELAB\w*|FABRIC\w*|\bFAB\b|MFG|MFD|MANUF\w*"
    # PRODUCTION, or "PROD:" / "PRO " right before the date ($ = the end of
    # the text we look at, which is where the date starts).
    r"|PRODUC(?:TION|CI[OÓ]N)|\bPROD?[ .:]*$"
    r"|PACK(?:ED|ING)?[ .:]*(?:D|ON)|\bPKD\b"              # PACKED ON, PACK DATE
    r"|ENVASAD\w*|EMPACAD\w*"
)

# How many characters before a date we search for one of those words.
KEYWORD_WINDOW = 30


def _full_year(year):
    """27 -> 2027, 2027 -> 2027."""
    return year + 2000 if year < 100 else year


def _make(year, month, day):
    """A date, or None when the numbers are not a real date (31/02)."""
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _readings(kind, groups):
    """All the ways to read one regex match, most likely first.

    Returns a list of (date, has_day). The caller keeps the first one whose
    year is plausible. The list is empty when the numbers are not a date.
    """
    if kind == "ymd":
        options = [(_make(int(groups[0]), int(groups[1]), int(groups[2])), True)]

    elif kind == "dmy":
        first, second, last = int(groups[0]), int(groups[1]), int(groups[2])
        # Normally day/month. But 01/25/2027 can only be month/day.
        day, month = (second, first) if first <= 12 < second else (first, second)
        options = [(_make(_full_year(last), month, day), True)]
        if len(groups[2]) == 2:
            # "21.03.16" may also be year.month.day (the order used in Asia).
            # It is tried second, so it only wins when day-first gives an
            # impossible year.
            options.append((_make(_full_year(first), second, last), True))

    elif kind == "d_mon_y":
        options = [(_make(_full_year(int(groups[2])), MONTHS[groups[1]], int(groups[0])), True)]

    elif kind == "mon_d_y":
        options = [(_make(int(groups[2]), MONTHS[groups[0]], int(groups[1])), True)]

    else:
        # "mon_y" and "m_y" have no day: use the last day of the month.
        if kind == "mon_y":
            year, month = int(groups[1]), MONTHS[groups[0]]
        else:
            year, month = _full_year(int(groups[1])), int(groups[0])
        if not 1 <= month <= 12:
            return []
        options = [(_make(year, month, calendar.monthrange(year, month)[1]), False)]

    return [(found, has_day) for found, has_day in options if found is not None]


def _plausible(found, today):
    """Ignore impossible years: "12/99" is not an expiration date."""
    return date(today.year - 3, 1, 1) <= found <= date(today.year + 10, 12, 31)


def _keyword_score(text, start):
    """Look at the word just before the date.

    2 = an expiration word, 1 = no word, 0 = a manufacturing word.
    """
    window = text[max(0, start - KEYWORD_WINDOW):start]
    nearest_end, score = -1, 1
    for pattern, value in ((EXPIRY_WORDS, 2), (MADE_WORDS, 0)):
        for match in pattern.finditer(window):
            if match.end() > nearest_end:
                nearest_end, score = match.end(), value
    return score


def _all_dates(lines, today):
    """Every plausible date in the text, with the score of the word before it."""
    text = "\n".join(lines).upper()

    candidates = []
    used = []  # (start, end) of text already claimed by an earlier pattern
    for kind, pattern in PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < end and start < match.end() for start, end in used):
                continue
            # Claim this text even if it turns out to be invalid. Otherwise
            # the impossible date "31/02/2027" would be re-read by a later
            # pattern as the valid month "02/2027".
            used.append(match.span())
            readings = [r for r in _readings(kind, match.groups()) if _plausible(r[0], today)]
            if not readings:
                continue
            found, has_day = readings[0]
            candidates.append({
                "date": found,
                "has_day": has_day,
                "raw": match.group(0).strip(),
                "score": _keyword_score(text, match.start()),
            })

    return candidates


def latest_made_date(lines, today):
    """The latest date printed after "ELAB", "MFG", "PACK"... or None."""
    made = [item["date"] for item in _all_dates(lines, today) if item["score"] == 0]
    return max(made, default=None)


def find_expiration_date(lines, today):
    """Find the expiration date in the text lines read from the photo.

    Returns {"date", "has_day", "raw", "labelled", "certain"} or None.
    """
    everything = _all_dates(lines, today)

    # A date that follows "ELAB", "MFG"... is when the product was MADE.
    # A product cannot expire before it is made, so any other date that is
    # not later than a manufacturing date cannot be the expiration date.
    made = latest_made_date(lines, today)
    candidates = [
        item for item in everything
        if item["score"] > 0 and (made is None or item["date"] > made)
    ]
    if not candidates:
        return None

    # Best keyword first; if equal, the latest date (products expire after
    # they are made, so the later date is the expiration date).
    best = max(candidates, key=lambda item: (item["score"], item["date"]))
    labelled = best["score"] == 2
    return {
        "date": best["date"],
        "has_day": best["has_day"],
        "raw": best["raw"],
        "labelled": labelled,
        # We are certain when the label says "EXP", "CAD"..., or when it is
        # the only date in the photo. Several unlabelled dates = a guess.
        "certain": labelled or len({item["date"] for item in everything}) == 1,
    }


def parse_model_answer(answer, today, lines=()):
    """Read the answer of the vision model (the fallback when the rules fail).

    We asked the model to reply "YYYY-MM-DD", "YYYY-MM" or "NONE". A language
    model can still write anything, so we validate its answer like any other
    untrusted input.
    """
    match = re.search(r"(?<!\d)(20\d{2})-(\d{2})(?:-(\d{2}))?(?!\d)", answer or "")
    if not match:
        return None
    year, month, day = match.groups()
    readings = _readings("ymd", (year, month, day)) if day else _readings("m_y", (month, year))
    if not readings or not _plausible(readings[0][0], today):
        return None
    found, has_day = readings[0]
    # The model sometimes returns the manufacturing date. If our rules read a
    # manufacturing date on the label, the expiration date must be later.
    made = latest_made_date(lines, today)
    if made is not None and found <= made:
        return None
    return {"date": found, "has_day": has_day, "raw": match.group(0),
            "labelled": False, "certain": False}


# --------------------------------------------------------------------------
# Sentences
# --------------------------------------------------------------------------
# Dates and numbers are safety information, so we do NOT send them through a
# language model to translate: every sentence is written here in both languages.

MONTH_NAMES = {
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
           "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
}

NOT_FOUND = {
    "en": "I could not find an expiration date. Turn the product slowly and try again.",
    "es": "No pude encontrar una fecha de caducidad. Gira el producto lentamente e inténtalo de nuevo.",
}

NOT_SURE = {
    "en": " I am not completely sure, so ask someone to confirm if you can.",
    "es": " No estoy completamente seguro; si puedes, pide a alguien que lo confirme.",
}


def _when(found, has_day, language):
    """'on January 15, 2027' / 'el 15 de enero de 2027' (or 'at the end of ...')."""
    month = MONTH_NAMES[language][found.month - 1]
    if language == "en":
        if has_day:
            return f"on {month} {found.day}, {found.year}"
        return f"at the end of {month} {found.year}"
    if has_day:
        return f"el {found.day} de {month} de {found.year}"
    return f"a finales de {month} de {found.year}"


def build_sentence(found, has_day, today, language, sure=True):
    """Say when the product expires, relative to today."""
    days = (found - today).days
    when = _when(found, has_day, language)

    if language == "en":
        if days < -1:
            text = f"This product expired {-days} days ago, {when}. It is safer not to eat it."
        elif days == -1:
            text = f"This product expired yesterday, {when}. It is safer not to eat it."
        elif days == 0:
            text = "This product expires today."
        elif days == 1:
            text = "This product expires tomorrow."
        elif days <= 60:
            text = f"This product expires in {days} days, {when}."
        else:
            text = f"This product expires in about {round(days / 30)} months, {when}."
    else:
        if days < -1:
            text = f"Este producto caducó hace {-days} días, {when}. Es más seguro no comerlo."
        elif days == -1:
            text = f"Este producto caducó ayer, {when}. Es más seguro no comerlo."
        elif days == 0:
            text = "Este producto caduca hoy."
        elif days == 1:
            text = "Este producto caduca mañana."
        elif days <= 60:
            text = f"Este producto caduca en {days} días, {when}."
        else:
            text = f"Este producto caduca en aproximadamente {round(days / 30)} meses, {when}."

    if not sure:
        text += NOT_SURE[language]
    return text
