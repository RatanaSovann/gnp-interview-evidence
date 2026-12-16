"""Stage 3: the verification report (outputs/verification_report.md and .json).

The report does not take the run's word for anything. recheck() runs every verified record through the
verifier again, against the source files as they are now, and confirms the stored positions, text, type and
inner quotes. A record that no longer matches (e.g. a source file was edited after the run) becomes a failure.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from evidence.extract import count_summary, headline
from evidence.loader import Interview
from evidence.verifier import MATCHING_RULE, quoted_passages, verify


def _recheck_problem(record: dict, interview: Interview | None) -> str | None:
    """Why a stored record no longer matches its source file, or None if it does."""
    if interview is None:
        return f"source file {record['file']!r} not found"
    result = verify(record["text"], interview)
    if not result.verified:
        return f"text no longer found: {result.reason}"
    if (result.start, result.end) != (record["start"], record["end"]):
        return "stored positions no longer match the file"
    if interview.text[record["start"]:record["end"]] != record["source_text"]:
        return "stored source text differs from the file"
    if result.type != record["type"]:
        return f"type is now {result.type}, stored as {record['type']}"
    stored_quotes = [(q["start"], q["end"]) for q in record["quotes"]]
    if stored_quotes != quoted_passages(interview, record["start"], record["end"]):
        return "quotations inside the passage no longer match"
    if any(interview.text[q["start"]:q["end"]] != q["text"] for q in record["quotes"]):
        return "stored quote text differs from the file"
    return None


def recheck(records: list[dict], interviews: list[Interview]) -> list[dict]:
    """Return copies of the records, with any verified record that fails the re-check marked as failed."""
    by_file = {i.file: i for i in interviews}
    checked = []
    for record in records:
        record = dict(record)
        if record["verified"]:
            problem = _recheck_problem(record, by_file.get(record["file"]))
            if problem:
                record.update(verified=False, failure_reason=f"re-check failed: {problem}")
        checked.append(record)
    return checked


def _pct(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "–"


def coverage(records: list[dict], interviews: list[Interview]) -> dict:
    """How much of each source file the themes use. Totals are counted from the files, never from the model.

    Bullet: a line starting with "- " (not the header line, not a heading). Used: a verified extract in any
    theme lies on it. Quotation: the words inside one outermost pair of quotation marks (found by the verifier's
    own quotation finder). Used: a verified extract contains the whole quotation.
    """
    verified = [r for r in records if r["verified"]]
    rows, unused = [], []
    for interview in interviews:
        mine = [r for r in verified if r["file"] == interview.file]
        bullets = [l for l in interview.lines if l.number > 1 and l.text.strip().startswith("- ")]
        bullets_used = sum(any(r["start"] < l.end and l.start < r["end"] for r in mine) for l in bullets)
        quotations = [(q, l) for l in bullets for q in quoted_passages(interview, l.start, l.end)]
        quotations_used = 0
        for (qs, qe), line in quotations:
            if any(r["start"] <= qs and qe <= r["end"] for r in mine):
                quotations_used += 1
            else:
                unused.append({"speaker": interview.speaker, "file": interview.file, "line": line.number,
                               "text": interview.text[qs:qe]})
        rows.append({"speaker": interview.speaker, "file": interview.file,
                     "bullets": len(bullets), "bullets_used": bullets_used,
                     "quotations": len(quotations), "quotations_used": quotations_used})
    total = {k: sum(r[k] for r in rows) for k in ("bullets", "bullets_used", "quotations", "quotations_used")}
    return {"by_speaker": rows, "total": total, "unused_quotations": unused}


def build_report(payload: dict, records: list[dict], interviews: list[Interview]) -> dict:
    """All the numbers and lists the report shows. `records` must already be re-checked."""
    counts = count_summary(records)
    verified = [r for r in records if r["verified"]]
    passages = {(r["file"], r["start"], r["end"]): r for r in verified}
    stored_verified = sum(r["verified"] for r in payload["extracts"])

    by_speaker = []
    for interview in interviews:
        mine = [p for p in passages.values() if p["file"] == interview.file]
        by_speaker.append({
            "speaker": interview.speaker, "file": interview.file, "passages": len(mine),
            "with_direct_quotes": sum(p["type"] == "direct_quote" or bool(p["quotes"]) for p in mine),
        })

    return {
        "headline": headline(counts),
        "counts": {
            **counts,
            "passages_that_are_direct_quotes": sum(p["type"] == "direct_quote" for p in passages.values()),
            "notes_containing_quotes": sum(p["type"] == "interview_note" and bool(p["quotes"]) for p in passages.values()),
            "quotes_inside_notes": sum(len(p["quotes"]) for p in passages.values()),
            "passages_in_more_than_one_theme": sum(bool(p["also_in"]) for p in passages.values()),
            "rechecked": stored_verified,
            "recheck_failures": stored_verified - counts["theme_links"],
        },
        "run": {
            "model": payload["model"], "prompt": payload["prompt"], "extracted_at": payload["generated_at"],
            "report_built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "sources": [{"file": i.file, "speaker": i.speaker} for i in interviews],
        "matching_rule": MATCHING_RULE,
        "by_speaker": by_speaker,
        "coverage": coverage(records, interviews),
        "failures": [
            {"theme_id": r["theme_id"], "file": r["file"], "speaker": r["speaker"], "text": r["text"],
             "reason": r["failure_reason"]}
            for r in records if not r["verified"]
        ],
        "must_find": payload.get("must_find"),
    }


def _cell(text: str) -> str:
    """Make text safe inside a markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def coverage_markdown(cov: dict) -> list[str]:
    """The coverage table and the list of unused quotations, as markdown lines."""
    def row(name, r):
        return (f"| {name} | {r['bullets']} | {r['bullets_used']} | {_pct(r['bullets_used'], r['bullets'])} "
                f"| {r['quotations']} | {r['quotations_used']} | {_pct(r['quotations_used'], r['quotations'])} |")
    lines = [
        "## Coverage",
        "",
        "How much of each file the themes use. The file totals are counted by code from the source files, so they "
        "are the same on every run. A bullet is a line starting with \"- \"; it is used if a verified extract in "
        "any theme lies on it. A quotation is the text inside one pair of quotation marks; it is used if a "
        "verified extract contains all of it.",
        "",
        "| Speaker | Bullets in file | Used as evidence | % used | Quotations in file | Quotations used | % used |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *[row(_cell(r["speaker"]), r) for r in cov["by_speaker"]],
        row("**Total**", cov["total"]),
        "",
        "### Quotations not used in any theme",
        "",
    ]
    if cov["unused_quotations"]:
        lines += ["| Speaker | Line | Quotation |", "|---|---:|---|"]
        lines += [f"| {_cell(q['speaker'])} | {q['line']} | {_cell(q['text'])} |" for q in cov["unused_quotations"]]
    else:
        lines.append("None. Every quotation in the files is used in at least one theme.")
    return lines


def report_markdown(report: dict) -> str:
    c = report["counts"]
    lines = [
        "# Verification report",
        "",
        f"**{report['headline']}**",
        "",
        f"Model `{report['run']['model']}` · prompt `{report['run']['prompt']}` · "
        f"extracted {report['run']['extracted_at']} · report built {report['run']['report_built_at']}",
        "",
        "## How every extract is checked",
        "",
        *[f"{n}. {rule}" for n, rule in enumerate(report["matching_rule"], start=1)],
        "",
        f"When this report was built, every stored extract was checked again against the source files: "
        f"{c['rechecked']} re-checked, {c['rechecked'] - c['recheck_failures']} still match, "
        f"{c['recheck_failures']} no longer match.",
        "",
        "## Counts",
        "",
        "| What | Count |",
        "|---|---:|",
        f"| Passages (each counted once, however many themes cite it) | {c['passages']} |",
        f"| &nbsp;&nbsp;that are direct quotes | {c['passages_that_are_direct_quotes']} |",
        f"| &nbsp;&nbsp;interview notes containing a quotation | {c['notes_containing_quotes']} |",
        f"| Quotations inside notes (highlighted in their bullet, not separate passages) | {c['quotes_inside_notes']} |",
        f"| Quotes and notes verified word for word | {c['quotes_and_notes_verified']} |",
        f"| Theme links (passage × theme) | {c['theme_links']} |",
        f"| Passages in more than one theme | {c['passages_in_more_than_one_theme']} |",
        f"| Failures | {c['failures']} |",
        "",
        "## By speaker",
        "",
        "| Speaker | File | Passages | Contain direct quotes |",
        "|---|---|---:|---:|",
        *[f"| {_cell(s['speaker'])} | `{s['file']}` | {s['passages']} | {s['with_direct_quotes']} |"
          for s in report["by_speaker"]],
        "",
        *coverage_markdown(report["coverage"]),
        "",
        "## Failures",
        "",
    ]
    if report["failures"]:
        lines += ["Failed extracts are never shown as evidence.", "",
                  "| Theme | File | Extract as proposed | Why it failed |", "|---|---|---|---|"]
        lines += [f"| {f['theme_id']} | `{f['file']}` | {_cell(f['text'])} | {_cell(f['reason'])} |"
                  for f in report["failures"]]
    else:
        lines.append("None. Every proposed extract matched its source file word for word.")

    lines += ["", "## Must-find check", ""]
    must_find = report["must_find"]
    if must_find is None:
        lines.append("Skipped: no `tests/must_find.json`.")
    else:
        found = sum(m["found"] for m in must_find)
        lines += [f"{found} of {len(must_find)} found.", "", "| Phrase | Result | Themes |", "|---|---|---|"]
        for m in must_find:
            result = "found" if m["found"] else ("missing" if m["in_files"] else "missing (not in any source file)")
            lines.append(f"| {_cell(m['phrase'])} | {result} | {', '.join(m['themes']) or '–'} |")
    return "\n".join(lines) + "\n"


def write_report(md_path: Path, json_path: Path, report: dict) -> None:
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(report_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
