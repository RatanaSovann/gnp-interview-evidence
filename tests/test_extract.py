"""Tests for stage 2 that need no API call: prompts, schemas, themes.json, and checking model proposals."""

import json

import pytest

from evidence.extract import (
    DISCOVER_PROMPT, EXTRACT_PROMPT, build_prompt, count_summary, extract_schema, headline,
    load_themes, verify_proposals,
)
from evidence.loader import load_interviews

INTERVIEWS = load_interviews()
INTERVIEW_TEXT = {i.file: i.text for i in INTERVIEWS}
CEO = "interview_1_President_and_CEO.txt"
COO = "interview_2_Chief_Operating_Officer.txt"
HOL = "interview_3_Head_of_Learning.txt"
THEMES = [
    {"id": "decision_bottleneck", "statement": "Too many decisions go to the top."},
    {"id": "silos", "statement": "Teams work in silos."},
]


def proposal(theme_id, file, text, reason="supports it"):
    return {"theme_id": theme_id, "file": file, "text": text, "reason": reason}


def records_for(*proposals):
    return verify_proposals({"extracts": list(proposals)}, INTERVIEWS, THEMES)


# ---------- prompts and schema ----------

def test_prompts_contain_every_file_and_the_fixed_themes():
    discover = build_prompt(DISCOVER_PROMPT, INTERVIEWS)
    extract = build_prompt(EXTRACT_PROMPT, INTERVIEWS, THEMES)
    for prompt in (discover, extract):
        assert "{{INTERVIEWS}}" not in prompt
        for interview in INTERVIEWS:
            assert interview.text.strip() in prompt
    assert "{{THEMES}}" not in extract
    assert "- decision_bottleneck: Too many decisions go to the top." in extract


def test_schema_limits_theme_and_file_to_the_fixed_lists():
    props = extract_schema(INTERVIEWS, THEMES)["properties"]["extracts"]["items"]["properties"]
    assert props["theme_id"]["enum"] == ["decision_bottleneck", "silos"]
    assert sorted(props["file"]["enum"]) == sorted(i.file for i in INTERVIEWS)
    assert "reason" in props


# ---------- themes.json ----------

def test_load_themes(tmp_path):
    path = tmp_path / "themes.json"
    path.write_text(json.dumps(THEMES), encoding="utf-8")
    assert load_themes(path) == THEMES


@pytest.mark.parametrize("content", [
    [],                                                   # empty
    [{"id": "a"}],                                        # no statement
    [{"id": "a", "statement": "x"}, {"id": "a", "statement": "y"}],  # duplicate id
])
def test_load_themes_rejects_bad_files(tmp_path, content):
    path = tmp_path / "themes.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ValueError):
        load_themes(path)


def test_load_themes_missing_file_says_run_discover(tmp_path):
    with pytest.raises(FileNotFoundError, match="--discover"):
        load_themes(tmp_path / "themes.json")


# ---------- checking proposals ----------

def test_fields_come_from_code_and_reason_from_model():
    [r] = records_for(proposal("decision_bottleneck", COO,
                               "CEO often has to sign off on something that has already been approved",
                               reason="Routine approvals go up to the CEO."))
    assert r["verified"] and r["quotes"] == []
    assert r["speaker"] == "Chief Operating Officer" and r["heading"] == "EXAMPLES"
    assert r["type"] == "interview_note"
    assert r["reason"] == "Routine approvals go up to the CEO."
    assert r["failure_reason"] is None


def test_failures_are_kept_with_a_failure_reason():
    invented, misattributed, wrong_theme = records_for(
        proposal("silos", CEO, "Everything goes to the CEO"),
        proposal("silos", CEO, "braided efforts to execute"),          # real, but the COO said it
        proposal("not_a_theme", CEO, "We just don't deliver well"),
    )
    assert not invented["verified"] and "not found" in invented["failure_reason"]
    assert "wrong attribution" in misattributed["failure_reason"] and COO in misattributed["failure_reason"]
    assert "unknown theme" in wrong_theme["failure_reason"]


def test_quotation_inside_an_extract_is_stored_inside_it_with_its_own_positions():
    bullet = ('Barriers to achieving the mission? We\'re getting better but people work within their departments. '
              '"The Community team won\'t speak to the Early Childhood Education Team"')
    [note] = records_for(proposal("silos", CEO, bullet, reason="Teams don't talk."))
    assert note["type"] == "interview_note"
    [quote] = note["quotes"]
    assert quote["type"] == "direct_quote"
    assert quote["text"] == "The Community team won't speak to the Early Childhood Education Team"
    assert note["start"] < quote["start"] and quote["end"] < note["end"]
    assert INTERVIEW_TEXT[CEO][quote["start"]:quote["end"]] == quote["text"]


def test_single_quoted_words_inside_an_extract_are_pulled_out():
    [record] = records_for(proposal("decision_bottleneck", CEO,
                                    "All of our leaders have a coach, moving away from 'command and control'"))
    assert [q["text"] for q in record["quotes"]] == ["command and control"]


def test_an_extract_that_is_already_a_quotation_is_not_duplicated():
    # Quoted passage with its marks, and the nested 'one person ...' inside it: still one record.
    records = records_for(proposal("decision_bottleneck", CEO,
                                   "\"Our current structure relies too much on 'one person at the top having the answer'\""))
    assert len(records) == 1 and records[0]["type"] == "direct_quote" and records[0]["quotes"] == []


def test_same_passage_twice_under_one_theme_counts_once():
    # Once without and once with its quote marks: the same passage.
    text = "Our current structure relies too much on 'one person at the top having the answer'"
    records = records_for(proposal("decision_bottleneck", CEO, text),
                          proposal("decision_bottleneck", CEO, f'"{text}"'))
    assert len([r for r in records if r["verified"]]) == 1


def test_quote_with_and_without_marks_under_two_themes_is_one_shared_passage():
    text = "Our current structure relies too much on 'one person at the top having the answer'"
    a, b = records_for(proposal("decision_bottleneck", CEO, text), proposal("silos", CEO, f'"{text}"'))
    assert (a["start"], a["end"]) == (b["start"], b["end"])
    assert a["also_in"] == ["silos"]
    assert count_summary([a, b])["passages"] == 1


def test_short_extracts_are_flagged():
    long_one, short_one = records_for(
        proposal("silos", CEO, "Sometimes that person at the top is overriding what the community wants"),
        proposal("silos", HOL, "Writing"),
    )
    assert not long_one["short"]
    assert short_one["verified"] and short_one["short"]


def test_passage_under_two_themes_links_both_ways():
    text = "Sometimes that person at the top is overriding what the community wants"
    a, b = records_for(proposal("decision_bottleneck", CEO, text), proposal("silos", CEO, text))
    assert a["also_in"] == ["silos"] and b["also_in"] == ["decision_bottleneck"]


def test_counts_a_quote_inside_a_bullet_as_part_of_that_passage():
    text = "Sometimes that person at the top is overriding what the community wants"
    records = records_for(
        proposal("decision_bottleneck", CEO, text),
        proposal("silos", CEO, text),                                  # same passage, second theme
        proposal("silos", CEO, "'command and control'"),               # a passage that is a direct quote
        proposal("silos", CEO, "All of our leaders have a coach, moving away from 'command and control'"),
        proposal("silos", CEO, "Everything goes to the CEO"),          # fails
    )
    counts = count_summary(records)
    # Passages: "Sometimes...", "command and control" (alone), the coach bullet = 3.
    # The quote inside the coach bullet is the same span as the standalone quote, so verified pieces = 3.
    assert counts == {"passages": 3, "passages_with_quotes": 2, "quotes_and_notes_verified": 3,
                      "theme_links": 4, "failures": 1}
    assert headline(counts) == ("3 passages (2 contain direct quotes) · "
                                "3 quotes and notes verified word-for-word · 1 failures")


def test_quote_inside_a_note_adds_a_verified_piece_but_not_a_passage():
    bullet = ('Barriers to achieving the mission? We\'re getting better but people work within their departments. '
              '"The Community team won\'t speak to the Early Childhood Education Team"')
    counts = count_summary(records_for(proposal("silos", CEO, bullet)))
    assert counts["passages"] == 1 and counts["passages_with_quotes"] == 1
    assert counts["quotes_and_notes_verified"] == 2
