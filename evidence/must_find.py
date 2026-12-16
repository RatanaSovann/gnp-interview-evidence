"""Optional must-find check: key passages a person knows are in the interviews and expects the pipeline to pick up.

For each phrase, report which themes carry a verified extract containing it. A phrase that is not in any
interview file at all is reported as such, so a typo in must_find.json can't look like a pipeline miss.
Matching uses the same normaliser as the verifier.
"""

import json
from pathlib import Path

from evidence.loader import PROJECT_ROOT, Interview
from evidence.verifier import normalise

MUST_FIND_FILE = PROJECT_ROOT / "tests" / "must_find.json"


def load_phrases(path: Path = MUST_FIND_FILE) -> list[str] | None:
    """The phrases to look for, or None if there is no must-find file (the check is optional)."""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def check_must_find(phrases: list[str], records: list[dict], interviews: list[Interview]) -> list[dict]:
    """One result per phrase: {"phrase", "in_files", "found", "themes"}."""
    results = []
    for phrase in phrases:
        needle = normalise(phrase)[0]
        themes = sorted({
            r["theme_id"] for r in records
            if r["verified"] and needle in normalise(r["source_text"])[0]
        })
        results.append({
            "phrase": phrase,
            "in_files": any(needle in normalise(i.text)[0] for i in interviews),
            "found": bool(themes),
            "themes": themes,
        })
    return results
