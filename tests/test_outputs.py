"""Stage 3 tests: re-check, verification report, matrix. No API calls."""

import re

from evidence.extract import verify_proposals
from evidence.loader import load_interviews
from evidence.matrix import build_matrix, pick_top, render_text
from evidence.report import build_report, recheck, report_markdown
from evidence.verifier import MATCHING_RULE

INTERVIEWS = load_interviews()
CEO, COO, HOL = (i.file for i in INTERVIEWS[:3])
THEMES = [
    {"id": "silos", "statement": "Teams work in silos."},
    {"id": "solo", "statement": "Only one person says this."},
    {"id": "empty", "statement": "Nobody says this."},
]
COMMUNITY_BULLET = ('Barriers to achieving the mission? We\'re getting better but people work within their departments. '
                    '"The Community team won\'t speak to the Early Childhood Education Team"')


def proposal(theme_id, file, text):
    return {"theme_id": theme_id, "file": file, "text": text, "reason": "fits"}


RECORDS = verify_proposals({"extracts": [
    proposal("silos", CEO, COMMUNITY_BULLET),
    proposal("silos", COO, "The concept of cross-functional ways of working isn't new to us"),
    proposal("silos", HOL, "Writing"),                                   # short
    proposal("solo", CEO, "Networked teams should be always fluid"),
    proposal("silos", CEO, "The Community team never talks to anyone"),  # invented: fails
]}, INTERVIEWS, THEMES)
PAYLOAD = {"model": "claude-opus-5-5", "prompt": "extraction_v5.md", "generated_at": "2026-01-01T00:00:00+00:00",
           "themes": THEMES, "extracts": RECORDS, "must_find": None}


# ---------- re-check ----------

def test_recheck_passes_untouched_records():
    assert [r["verified"] for r in recheck(RECORDS, INTERVIEWS)] == [r["verified"] for r in RECORDS]


def test_recheck_catches_records_that_no_longer_match_the_file():
    tampered = [dict(r) for r in RECORDS[:2]]
    tampered[0]["start"] += 1                                    # positions moved
    tampered[1]["source_text"] = "something else"                # stored text differs from the file
    checked = recheck(tampered, INTERVIEWS)
    assert not any(r["verified"] for r in checked)
    assert all(r["failure_reason"].startswith("re-check failed") for r in checked)
    assert RECORDS[0]["verified"]  # the originals are not modified


# ---------- report ----------

def test_report_counts_failures_and_states_the_matching_rule():
    report = build_report(PAYLOAD, recheck(RECORDS, INTERVIEWS), INTERVIEWS)
    assert report["headline"] == ("4 passages (1 contain direct quotes) · "
                                  "5 quotes and notes verified word-for-word · 1 failures")
    assert report["counts"]["quotes_inside_notes"] == 1
    assert report["counts"]["recheck_failures"] == 0
    [failure] = report["failures"]
    assert failure["text"] == "The Community team never talks to anyone"

    md = report_markdown(report)
    assert md.startswith("# Verification report")
    assert report["headline"] in md
    for rule in MATCHING_RULE:
        assert rule in md
    assert "The Community team never talks to anyone" in md
    assert "Skipped: no `tests/must_find.json`." in md


# ---------- matrix ----------

def test_render_text_highlights_by_position():
    ceo = INTERVIEWS[0]
    record = RECORDS[0]
    [quote] = record["quotes"]
    html = render_text(ceo.text, record["start"], record["end"], [(quote["start"], quote["end"])])
    assert "<mark>The Community team won&#x27;t speak to the Early Childhood Education Team</mark>" in html
    assert html.startswith("Barriers to achieving the mission?")


def test_pick_top_never_picks_short_and_prefers_quotes_and_new_speakers():
    silos = [r for r in RECORDS if r["verified"] and r["theme_id"] == "silos"]
    top = pick_top(silos)
    assert [r["speaker"] for r in top] == ["President & CEO", "Chief Operating Officer"]
    assert not any(r["short"] for r in top)
    shorts_only = [r for r in silos if r["short"]]
    assert pick_top(shorts_only) == []


def test_matrix_shows_only_verified_evidence_with_working_links():
    records = recheck(RECORDS, INTERVIEWS)
    html = build_matrix(THEMES, records, INTERVIEWS, build_report(PAYLOAD, records, INTERVIEWS))
    assert "never talks to anyone" not in html                       # failed extract is not evidence
    assert "3 extracts · 3 of 5 speakers" in html
    assert "Single source" in html and "No evidence" in html
    assert "Show all 3 extracts" in html
    # Every in-page link points at an element that exists.
    ids = set(re.findall(r'id="([^"]+)"', html))
    for target in re.findall(r'href="#([^"]+)"', html):
        assert target in ids, target


def test_matrix_needs_nothing_client_specific(tmp_path):
    (tmp_path / "a.txt").write_text("NOTES | Head of Finance\n- \"We approve everything twice\"\n", encoding="utf-8")
    interviews = load_interviews(tmp_path)
    themes = [{"id": "approvals", "statement": "Approvals are duplicated."}]
    records = verify_proposals({"extracts": [proposal("approvals", "a.txt", "We approve everything twice")]},
                               interviews, themes)
    payload = {**PAYLOAD, "themes": themes, "extracts": records}
    html = build_matrix(themes, records, interviews, build_report(payload, records, interviews))
    assert "<mark>We approve everything twice</mark>" in html
    assert "1 extract · 1 of 1 speakers" in html


def test_coverage_counts_from_the_file_not_the_model(tmp_path):
    from evidence.loader import load_interviews
    from evidence.report import coverage
    from evidence.verifier import verify
    (tmp_path / "x.txt").write_text(
        "NOTES | Ops Lead\n\nTOPIC\n"
        "- Plain bullet one\n"
        '- She said "we are too slow" and \'nobody owns it\'\n'
        "- Plain bullet three\n", encoding="utf-8")
    interview = load_interviews(tmp_path)[0]

    def rec(text):
        v = verify(text, interview)
        return {"file": "x.txt", "verified": v.verified, "start": v.start, "end": v.end}

    cov = coverage([rec("Plain bullet one"), rec("we are too slow"), {**rec("Plain bullet three"), "verified": False}],
                   [interview])
    assert cov["total"] == {"bullets": 3, "bullets_used": 2, "quotations": 2, "quotations_used": 1}
    assert [(q["line"], q["text"]) for q in cov["unused_quotations"]] == [(5, "nobody owns it")]
    assert coverage([], [interview])["total"]["bullets"] == 3   # totals don't depend on any extract
