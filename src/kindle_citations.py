"""Conservative handling of parenthesized author–year citations in reading copies."""

import re
from html import escape

# Match a whole author list and year suffix. Leave prose, numerical claims,
# bare dates and mixed parentheticals intact when any part is ambiguous.
YEAR = r"(?:1[5-9]|20)\d{2}[a-z]?(?:/\d{4})?"
ENTRY = re.compile(
    rf"(?:(?:see also|see|cf\.|e\.g\.,) )?(.+?), {YEAR}(?:, {YEAR})*"
    r"(?:, pp?\. \d+(?:[–-]\d+)?)?"
)
PARTICLES = {"de", "del", "der", "di", "du", "la", "van", "von", "den", "da"}
MONTHS = {
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
}
GROUP = re.compile(r" ?\(([^()]{1,1000})\)")


def is_citation(entry: str) -> bool:
    match = ENTRY.fullmatch(entry.strip())
    if not match:
        return False
    names = match[1].removesuffix(" et al.")
    if names.lower().rstrip(".") in MONTHS:
        return False
    for author in re.split(r",? (?:&|and) |, ", names):
        words = author.split()
        if not words or len(words) > 5 or not words[-1][0].isupper():
            return False
        if any(
            word not in PARTICLES
            and (not word[0].isupper() or not re.fullmatch(r"(?:[^\W\d_]|[’'.-])+", word))
            for word in words
        ):
            return False
    return True


def render_paragraph(text: str, mode: str, citations: list[str]) -> str:
    """Escape source text before inserting trusted, numbered XHTML links."""
    if mode == "keep":
        return escape(text)
    pieces = []
    start = 0
    depth = cursor = 0
    for match in GROUP.finditer(text):
        for char in text[cursor : match.start()]:
            if char == "(":
                depth += 1
            elif char == ")":
                depth = max(0, depth - 1)
        cursor = match.end()
        if depth:
            continue
        if not all(is_citation(entry) for entry in match[1].split(";")):
            continue
        pieces.append(escape(text[start : match.start()]))
        citations.append(match[1])
        if mode == "notes":
            n = len(citations)
            pieces.append(f'<a id="ref{n}" href="#note{n}" epub:type="noteref"><sup>{n}</sup></a>')
        start = match.end()
    pieces.append(escape(text[start:]))
    return "".join(pieces).strip()
