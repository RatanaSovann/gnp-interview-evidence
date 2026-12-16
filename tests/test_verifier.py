import pytest

from evidence.loader import INTERVIEWS_DIR, load_interview, load_interviews
from evidence.verifier import normalise, verify

CEO = load_interview(INTERVIEWS_DIR / "interview_1_President_and_CEO.txt")
COO = load_interview(INTERVIEWS_DIR / "interview_2_Chief_Operating_Officer.txt")


# ---------- normaliser ----------

def test_normalise_quotes_dashes_and_whitespace():
    text, _ = normalise("  “Hi” ‘you’ – a—b \n\t c  ")
    assert text == "\"Hi\" 'you' - a-b c"


def test_normalise_offsets_point_at_original_characters():
    original = "a —\n\n  b"
    text, offsets = normalise(original)
    assert text == "a - b"
    # A collapsed whitespace run points at the first whitespace character of the run.
    assert [original[i] for i in offsets] == ["a", " ", "—", "\n", "b"]


def test_normalise_expands_unicode_ellipsis():
    text, offsets = normalise("x…y")
    assert text == "x...y"
    assert offsets == [0, 1, 1, 1, 2]


# ---------- verify: the CEO nested-quote example ----------

NESTED = "Our current structure relies too much on 'one person at the top having the answer'"


@pytest.mark.parametrize("extract", [
    NESTED,
    f'"{NESTED}"',                                      # with the outer quote marks
    f"“{NESTED.replace(chr(39), chr(8217))}”",  # curly quotes from the model
])
def test_ceo_nested_quote_verifies_as_direct_quote(extract):
    result = verify(extract, CEO)
    assert result.verified, result.reason
    assert result.type == "direct_quote"
    assert result.heading == "STRUCTURE BARRIERS"
    assert result.speaker == "President & CEO"
    assert NESTED in CEO.text[result.start:result.end]


def test_offsets_slice_the_original_file_exactly():
    result = verify(NESTED, CEO)
    assert CEO.text[result.start:result.end] == NESTED


# ---------- verify: types ----------

def test_unquoted_bullet_is_interview_note():
    result = verify("Sometimes that person at the top is overriding what the community wants", CEO)
    assert result.verified
    assert result.type == "interview_note"
    assert result.heading == "STRUCTURE BARRIERS"


def test_words_in_single_quotes_are_direct_quotes():
    result = verify("'command and control'", CEO)
    assert result.verified and result.type == "direct_quote"
    assert verify("command and control", CEO).type == "direct_quote"


def test_single_quote_at_line_end_is_direct_quote():
    hol = load_interview(INTERVIEWS_DIR / "interview_3_Head_of_Learning.txt")
    assert verify("lean down", hol).type == "direct_quote"


def test_nested_single_quote_inside_double_quote_is_direct_quote():
    assert verify("one person at the top having the answer", CEO).type == "direct_quote"


def test_interviewer_text_around_single_quotes_is_interview_note():
    result = verify("moving away from 'command and control'", CEO)
    assert result.verified and result.type == "interview_note"


def test_apostrophes_do_not_open_quotes():
    # Two apostrophes on one line (don't ... I'm) must not be read as a quoted passage.
    assert verify("don't have an archaic workforce", CEO).type == "interview_note"
    assert verify("No one knows how to work faster", CEO).type == "interview_note"


def test_quote_inside_a_mixed_bullet_is_direct_quote():
    result = verify("The Community team won't speak to the Early Childhood Education Team", CEO)
    assert result.verified
    assert result.type == "direct_quote"
    assert result.heading == "CURRENT STATE CHALLENGES"


def test_span_running_past_the_quote_marks_is_interview_note():
    extract = ('We\'re getting better but people work within their departments. '
               '"The Community team won\'t speak to the Early Childhood Education Team"')
    result = verify(extract, CEO)
    assert result.verified
    assert result.type == "interview_note"


# ---------- verify: normalisation is applied to both sides ----------

def test_dash_and_whitespace_differences_still_match():
    # File has an em dash and single spaces; extract has an en dash and a line break.
    extract = "No one knows how to work faster –\n  I'm working to get rid of a lot of these approvals"
    result = verify(extract, CEO)
    assert result.verified
    assert CEO.text[result.start:result.end] == (
        "No one knows how to work faster — I'm working to get rid of a lot of these approvals")


def test_ellipsis_that_is_in_the_source_matches():
    result = verify("Complicated by lack of prioritizing... too many needs", COO)
    assert result.verified
    assert result.heading == "EXAMPLES"
    assert COO.text[result.start:result.end] == "Complicated by lack of prioritizing… too many needs"


# ---------- verify: failures ----------

def test_case_difference_fails():
    result = verify("we just don't deliver well", CEO)
    assert not result.verified
    assert result.start is None and result.type is None


def test_paraphrase_fails():
    result = verify("We do not deliver well", CEO)
    assert not result.verified
    assert "not found" in result.reason


def test_ellipsis_joining_two_passages_fails():
    result = verify("We just don't deliver well... get rid of a lot of these approvals", CEO)
    assert not result.verified
    assert "ellipsis" in result.reason


def test_span_across_two_bullets_fails():
    extract = "how to get approvals - No one knows how to work faster"
    result = verify(extract, CEO)
    assert not result.verified
    assert "more than one line" in result.reason


def test_empty_extract_fails():
    assert not verify("   ", CEO).verified


def test_quote_from_another_speaker_fails():
    result = verify("braided efforts to execute", CEO)
    assert not result.verified


# ---------- every bullet in every file verifies against its own file ----------

def test_every_bullet_verifies_against_its_own_file():
    for interview in load_interviews():
        for line in interview.lines:
            if not line.text.startswith("- "):
                continue
            body = line.text[2:]
            result = verify(body, interview)
            assert result.verified, (interview.file, line.number, result.reason)
            matched = interview.text[result.start:result.end]
            if result.type == "direct_quote":  # a whole-bullet quotation is stored without its marks
                assert matched == body.strip()[1:-1]
            else:
                assert matched == body.strip()
            assert result.heading == line.heading


# ---------- quoted_passages: quotations inside a span ----------

from evidence.verifier import quoted_passages  # noqa: E402


def test_quoted_passages_finds_the_quote_inside_a_bullet():
    line = next(l for l in CEO.lines if "Community team" in l.text)
    [(s, e)] = quoted_passages(CEO, line.start + 2, line.end)
    assert CEO.text[s:e] == "The Community team won't speak to the Early Childhood Education Team"


def test_quoted_passages_skips_nested_quotes_and_spans_that_are_quotes():
    line = next(l for l in CEO.lines if "one person at the top" in l.text)
    assert quoted_passages(CEO, line.start + 2, line.end) == []      # the whole bullet is one quotation
    assert quoted_passages(CEO, line.start + 3, line.end - 1) == []  # same, without its marks
