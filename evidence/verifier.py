"""Check an extract against its source file, word for word.

The matching rule and the quote-type rule are in MATCHING_RULE below. The verification report
prints that same text, so the report always states the rule the code actually uses.
"""

from dataclasses import dataclass

from evidence.loader import Interview

MATCHING_RULE = [
    "Normalise the extract and the source file the same way: curly double quotes become \", curly single "
    "quotes and apostrophes become ', en and em dashes become -, the ellipsis character … becomes ..., and "
    "every run of whitespace (spaces, tabs, line breaks) becomes one space, with the ends trimmed.",
    "Require an exact, case-sensitive substring match. No fuzzy matching.",
    "Map the match back to the original file's character positions; highlighting uses those positions.",
    "The match must sit inside one line (one bullet). An extract that joins two passages, with \"...\" "
    "or by running across bullets, fails.",
    "Quote type is decided from the file, not by the model: direct_quote if the whole match sits inside one "
    "pair of quotation marks (double, or single at a word boundary, so apostrophes in don't or it's do not "
    "count); otherwise interview_note. A quotation inside a note is recorded with its own positions.",
]

REPLACEMENTS = {
    "“": '"', "”": '"', "„": '"', "‟": '"',  # “ ” „ ‟
    "‘": "'", "’": "'", "‚": "'", "‛": "'",  # ‘ ’ ‚ ‛
    "–": "-", "—": "-",                                # – —
    "…": "...",                                             # …
}
DOUBLE_QUOTE_MARKS = {'"', "“", "”", "„", "‟"}
SINGLE_QUOTE_MARKS = {"'", "‘", "’", "‚", "‛"}


def normalise(text: str) -> tuple[str, list[int]]:
    """Return the normalised text and, for each of its characters, the offset in `text` it came from."""
    chars: list[str] = []
    offsets: list[int] = []
    space_at = None  # offset of the first character in the current run of whitespace

    for i, ch in enumerate(text):
        if ch.isspace():
            if space_at is None:
                space_at = i
            continue
        if space_at is not None and chars:  # a whitespace run between words becomes one space
            chars.append(" ")
            offsets.append(space_at)
        space_at = None
        for out in REPLACEMENTS.get(ch, ch):
            chars.append(out)
            offsets.append(i)

    return "".join(chars), offsets  # leading/trailing whitespace never gets appended


@dataclass(frozen=True)
class Verification:
    verified: bool
    file: str
    speaker: str
    start: int | None = None    # offsets into the original file text; text[start:end] is the match
    end: int | None = None
    heading: str | None = None
    type: str | None = None     # "direct_quote" | "interview_note"
    reason: str | None = None   # why it failed


def verify(extract: str, interview: Interview) -> Verification:
    """Search `interview` for `extract` under the matching rule above."""
    def fail(reason: str) -> Verification:
        return Verification(False, interview.file, interview.speaker, reason=reason)

    needle, _ = normalise(extract)
    if not needle:
        return fail("empty extract")

    haystack, offsets = normalise(interview.text)
    at = haystack.find(needle)
    if at == -1:
        if "..." in needle:
            return fail("not found: contains an ellipsis; an extract must be one contiguous passage")
        return fail("not found in the file word for word")

    start = offsets[at]
    end = offsets[at + len(needle) - 1] + 1
    line = interview.line_at(start)
    if end > line.end:
        return fail("match runs across more than one line; an extract must come from one bullet")

    quote_type = _quote_type(interview.text, line.start, line.end, start, end)
    marks = DOUBLE_QUOTE_MARKS | SINGLE_QUOTE_MARKS
    if quote_type == "direct_quote" and end - start > 2 and interview.text[start] in marks \
            and interview.text[end - 1] in marks:
        start, end = start + 1, end - 1  # store a quotation as its words, so with/without marks is one passage

    return Verification(
        verified=True,
        file=interview.file,
        speaker=interview.speaker,
        start=start,
        end=end,
        heading=line.heading,
        type=quote_type,
    )


def _quoted_regions(text: str, line_start: int, line_end: int) -> list[tuple[int, int]]:
    """(open, close) offsets of every quoted passage on one line, double and single quotes."""
    doubles = [i for i in range(line_start, line_end) if text[i] in DOUBLE_QUOTE_MARKS]
    regions = list(zip(doubles[0::2], doubles[1::2]))  # pair marks in order: 1st-2nd, 3rd-4th...

    open_at = None
    for i in range(line_start, line_end):
        if text[i] not in SINGLE_QUOTE_MARKS:
            continue
        before = text[i - 1] if i > line_start else " "
        after = text[i + 1] if i + 1 < line_end else " "
        if open_at is None and not before.isalnum() and not after.isspace():
            open_at = i                               # e.g. the first ' in  'command and control'
        elif open_at is not None and not before.isspace() and not after.isalnum():
            regions.append((open_at, i))              # e.g. the last ' in  'command and control'
            open_at = None
        # otherwise it sits inside a word, like don't: an apostrophe, not a quotation mark
    return regions


def quoted_passages(interview: Interview, start: int, end: int) -> list[tuple[int, int]]:
    """Every quotation that sits inside the span [start, end), as (start, end) of the words between the marks.

    Only outermost quotations count: in "relies on 'one person at the top'" the single-quoted words are part
    of the double-quoted passage, not a second quotation. A span that is itself a quotation returns nothing.
    """
    line = interview.line_at(start)
    regions = _quoted_regions(interview.text, line.start, line.end)
    if any(o <= start and end <= c + 1 for o, c in regions):
        return []  # the span is already a quotation (with or without its marks)
    outermost = [
        (o, c) for o, c in regions
        if not any((o2, c2) != (o, c) and o2 <= o and c <= c2 for o2, c2 in regions)
    ]
    inner = [(o + 1, c) for o, c in outermost if c > o + 1]  # the words between the marks
    return [(s, e) for s, e in inner if start <= s and e <= end and (s, e) != (start, end)]


def _quote_type(text: str, line_start: int, line_end: int, start: int, end: int) -> str:
    """direct_quote if [start, end) lies inside one quoted passage on its line."""
    for open_at, close_at in _quoted_regions(text, line_start, line_end):
        if open_at <= start and end <= close_at + 1:
            return "direct_quote"
    return "interview_note"
