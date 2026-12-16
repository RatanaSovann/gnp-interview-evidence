"""Load interview note files and tag every line with its speaker and section heading.

File format (nothing here is specific to one client):
    line 1:  a header ending in "| <speaker>", e.g. "ACME TRUST — INTERVIEW NOTES (1 of 3) | Head of Finance"
    then, optionally, ALL-CAPS heading lines (e.g. PAIN POINTS, HOPES & FEARS)
    and the notes, usually bullet lines starting with "- ".
Lines before the first heading (or in a file with no headings) have heading None.

The speaker is read from the header line (the text after the last "|"), never guessed.
"""

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INTERVIEWS_DIR = PROJECT_ROOT / "data" / "interviews"


@dataclass(frozen=True)
class Line:
    number: int          # 1-based line number in the file
    start: int           # character offset of the first character of the line
    end: int             # character offset just after the last character (newline excluded)
    text: str            # the line exactly as in the file, without its newline
    heading: str | None  # the ALL-CAPS heading this line sits under (None before the first heading)


@dataclass(frozen=True)
class Interview:
    file: str            # file name, e.g. "interview_1_President_and_CEO.txt"
    speaker: str         # from the header line
    text: str            # the whole file, unchanged; all offsets index into this
    lines: tuple[Line, ...]

    def line_at(self, offset: int) -> Line:
        """The line containing a character offset."""
        for line in self.lines:
            if line.start <= offset <= line.end:
                return line
        raise ValueError(f"offset {offset} is outside {self.file}")

    def headings(self) -> list[str]:
        return [line.text.strip() for line in self.lines if _is_heading(line.text, line.number)]


def _is_heading(text: str, number: int) -> bool:
    """A heading is a non-bullet line written entirely in capitals (the header line is excluded)."""
    stripped = text.strip()
    return (
        number > 1
        and stripped != ""
        and not stripped.startswith("-")
        and any(ch.isalpha() for ch in stripped)
        and stripped == stripped.upper()
    )


def _speaker_from_header(header: str, file_name: str) -> str:
    if "|" not in header:
        raise ValueError(f"{file_name}: first line must name the speaker after '|': {header!r}")
    speaker = header.rsplit("|", 1)[1].strip()
    if not speaker:
        raise ValueError(f"{file_name}: header has no speaker after '|'")
    return speaker


def load_interview(path: Path) -> Interview:
    # newline="" keeps the file's characters exactly as they are, so offsets match the file.
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()

    lines = []
    heading = None
    offset = 0
    for number, raw in enumerate(text.splitlines(keepends=True), start=1):
        content = raw.rstrip("\r\n")
        if _is_heading(content, number):
            heading = content.strip()
        lines.append(Line(number, offset, offset + len(content), content, heading))
        offset += len(raw)

    if not lines:
        raise ValueError(f"{path.name} is empty")
    speaker = _speaker_from_header(lines[0].text, path.name)
    return Interview(path.name, speaker, text, tuple(lines))


def load_interviews(directory: Path = INTERVIEWS_DIR) -> list[Interview]:
    paths = sorted(directory.glob("*.txt"))
    if not paths:
        raise FileNotFoundError(f"no .txt interview files in {directory}")
    return [load_interview(p) for p in paths]
