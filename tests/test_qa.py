"""Stage 4 tests: candidates, prompt, and checking the model's answer. No API calls."""

from evidence.loader import load_interviews
from evidence.qa import NOT_IN_INTERVIEWS, answer_schema, build_prompt, candidate_passages, check_answer

INTERVIEWS = load_interviews()
CANDIDATES = candidate_passages(INTERVIEWS)


def cid(fragment: str) -> str:
    """The id of the candidate containing a fragment of text."""
    return next(c["id"] for c in CANDIDATES if fragment in c["text"])


def test_candidates_are_every_note_line_and_nothing_else():
    bullets = sum(1 for i in INTERVIEWS for l in i.lines if l.text.startswith("- "))
    assert len(CANDIDATES) == bullets
    texts = [c["text"] for c in CANDIDATES]
    assert "PAIN POINTS" not in texts                                  # headings are not candidates
    assert not any("INTERVIEW NOTES" in t for t in texts)              # header lines are not candidates
    assert not any(t.startswith("- ") for t in texts)
    nested = next(c for c in CANDIDATES if "one person at the top" in c["text"])
    assert nested["speaker"] == "President & CEO" and nested["heading"] == "STRUCTURE BARRIERS"


def test_prompt_contains_question_and_every_candidate():
    prompt = build_prompt("Why are decisions slow?", CANDIDATES)
    assert "{{" not in prompt
    assert "<question>\nWhy are decisions slow?\n</question>" in prompt
    for c in CANDIDATES:
        assert f"[{c['id']}]" in prompt


def test_schema_limits_quotes_to_real_candidate_ids():
    quote_props = answer_schema(CANDIDATES)["properties"]["points"]["items"]["properties"]["quotes"]["items"]["properties"]
    assert quote_props["candidate_id"]["enum"] == [c["id"] for c in CANDIDATES]


def test_verified_points_are_kept_with_positions_from_code():
    output = {"answerable": True, "points": [{
        "text": "The CEO says the structure relies too much on one person.",
        "quotes": [{"candidate_id": cid("one person at the top"),
                    "quote": "Our current structure relies too much on ‘one person at the top having the answer’"}],
    }]}
    result = check_answer(output, CANDIDATES, INTERVIEWS)
    assert result["answer"] is None and result["dropped"] == []
    [point] = result["points"]
    [quote] = point["quotes"]
    assert quote["text"] == "Our current structure relies too much on 'one person at the top having the answer'"
    assert quote["speaker"] == "President & CEO" and quote["type"] == "direct_quote"
    ceo = INTERVIEWS[0]
    assert ceo.text[quote["start"]:quote["end"]] == quote["text"]


def test_a_point_with_any_unverified_quote_is_dropped():
    output = {"answerable": True, "points": [
        {"text": "Decisions are slow.",
         "quotes": [{"candidate_id": cid("Painful slow decision-making"), "quote": "Painful slow decision-making process"}]},
        {"text": "Made-up claim.",
         "quotes": [{"candidate_id": cid("Painful slow decision-making"), "quote": "Painful slow decision-making process"},
                    {"candidate_id": cid("Painful slow decision-making"), "quote": "Decisions take years"}]},
    ]}
    result = check_answer(output, CANDIDATES, INTERVIEWS)
    assert [p["text"] for p in result["points"]] == ["Decisions are slow."]
    assert result["dropped"][0]["text"] == "Made-up claim."


def test_quote_credited_to_the_wrong_speaker_is_dropped():
    # "braided efforts to execute" is the COO's; citing a CEO passage must fail.
    output = {"answerable": True, "points": [
        {"text": "x", "quotes": [{"candidate_id": cid("one person at the top"), "quote": "braided efforts to execute"}]},
    ]}
    assert check_answer(output, CANDIDATES, INTERVIEWS)["answer"] == NOT_IN_INTERVIEWS


def test_not_answerable_gives_exactly_not_in_the_interviews():
    result = check_answer({"answerable": False, "points": []}, CANDIDATES, INTERVIEWS)
    assert result["answer"] == "Not in the interviews."
    assert result["points"] == []


def test_answerable_but_nothing_verifies_gives_not_in_the_interviews():
    output = {"answerable": True, "points": [
        {"text": "The budget is $40M.", "quotes": [{"candidate_id": "c1", "quote": "The budget is $40M"}]},
        {"text": "No quotes at all.", "quotes": []},
    ]}
    result = check_answer(output, CANDIDATES, INTERVIEWS)
    assert result["answer"] == NOT_IN_INTERVIEWS
    assert len(result["dropped"]) == 2


def test_points_are_ignored_when_model_says_not_answerable():
    output = {"answerable": False, "points": [
        {"text": "x", "quotes": [{"candidate_id": cid("Painful slow"), "quote": "Painful slow decision-making process"}]},
    ]}
    assert check_answer(output, CANDIDATES, INTERVIEWS)["answer"] == NOT_IN_INTERVIEWS


def test_quotation_inside_a_quoted_note_is_recorded_for_highlighting():
    text = "We can offer responsive funding — but not our primary focus. \"My President's Discretionary Fund\""
    output = {"answerable": True, "points": [
        {"text": "x", "quotes": [{"candidate_id": cid("responsive funding"), "quote": text}]}]}
    [quote] = check_answer(output, CANDIDATES, INTERVIEWS)["points"][0]["quotes"]
    assert quote["type"] == "interview_note"
    assert [q["text"] for q in quote["quotes"]] == ["My President's Discretionary Fund"]
