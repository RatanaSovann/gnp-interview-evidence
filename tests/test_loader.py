from evidence.loader import INTERVIEWS_DIR, load_interview, load_interviews

CEO_FILE = INTERVIEWS_DIR / "interview_1_President_and_CEO.txt"


def test_loads_all_five_interviews_with_speakers_from_header():
    speakers = {i.file: i.speaker for i in load_interviews()}
    assert speakers == {
        "interview_1_President_and_CEO.txt": "President & CEO",
        "interview_2_Chief_Operating_Officer.txt": "Chief Operating Officer",
        "interview_3_Head_of_Learning.txt": "Head of Learning",
        "interview_4_Head_of_Org_Effectiveness.txt": "Head of Org Effectiveness",
        "interview_5_Project_Manager.txt": "Project Manager",
    }


def test_text_is_the_file_exactly():
    ceo = load_interview(CEO_FILE)
    assert ceo.text == CEO_FILE.read_bytes().decode("utf-8")


def test_line_offsets_point_into_the_original_text():
    for interview in load_interviews():
        for line in interview.lines:
            assert interview.text[line.start:line.end] == line.text


def test_ceo_headings_are_recorded_per_line():
    ceo = load_interview(CEO_FILE)
    by_text = {line.text: line for line in ceo.lines}
    nested = "- \"Our current structure relies too much on 'one person at the top having the answer'\""
    assert by_text[nested].heading == "STRUCTURE BARRIERS"
    assert by_text["- Core values: should be preserved"].heading == "STRENGTHS"
    # The header line comes before any heading.
    assert ceo.lines[0].heading is None
    assert [h for h in ceo.headings()] == [
        "PAIN POINTS", "STRATEGY", "STRUCTURE BARRIERS", "LEADERSHIP",
        "CURRENT STATE CHALLENGES", "SKILL GAPS", "STRENGTHS", "RISKS",
    ]


def test_headings_with_punctuation_are_recognised():
    headings = {i.speaker: i.headings() for i in load_interviews()}
    assert "PAIN POINTS — WHY THIS? WHY NOW?" in headings["Chief Operating Officer"]
    assert "HANDOFFS & WORKFLOWS" in headings["Chief Operating Officer"]
    assert "CHANGE MANAGEMENT / OTHER VENDOR RELATIONSHIPS" in headings["Head of Learning"]
    assert "HOPES & FEARS" in headings["Project Manager"]


def test_every_bullet_has_a_heading():
    for interview in load_interviews():
        for line in interview.lines:
            if line.text.startswith("- "):
                assert line.heading, (interview.file, line.number)


# ---------- nothing is specific to one client ----------

def test_loader_works_on_a_made_up_interview_with_no_headings(tmp_path):
    from evidence.verifier import verify

    path = tmp_path / "notes_cfo.txt"
    path.write_text(
        "ACME TRUST — INTERVIEW NOTES (1 of 3) | Head of Finance\n"
        "\n"
        "- Budgets are signed off twice\n"
        '- "We spend more time approving than doing"\n',
        encoding="utf-8",
    )
    [interview] = load_interviews(tmp_path)
    assert interview.speaker == "Head of Finance"
    assert interview.headings() == []
    assert all(line.heading is None for line in interview.lines)

    result = verify("We spend more time approving than doing", interview)
    assert result.verified and result.type == "direct_quote"
    assert result.heading is None and result.speaker == "Head of Finance"


def test_first_line_without_a_speaker_is_rejected(tmp_path):
    import pytest

    path = tmp_path / "bad.txt"
    path.write_text("Some notes without a header\n- a bullet\n", encoding="utf-8")
    with pytest.raises(ValueError, match="speaker"):
        load_interviews(tmp_path)
