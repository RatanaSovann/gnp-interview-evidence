from evidence.extract import verify_proposals
from evidence.loader import load_interviews
from evidence.must_find import check_must_find, load_phrases

INTERVIEWS = load_interviews()
CEO = "interview_1_President_and_CEO.txt"
THEMES = [{"id": "a", "statement": "x"}, {"id": "b", "statement": "y"}]


def test_every_must_find_phrase_is_really_in_the_interviews():
    for result in check_must_find(load_phrases(), [], INTERVIEWS):
        assert result["in_files"], result["phrase"]


def test_reports_found_phrases_with_their_themes():
    bullet = ('Barriers to achieving the mission? We\'re getting better but people work within their departments. '
              '"The Community team won\'t speak to the Early Childhood Education Team"')
    records = verify_proposals({"extracts": [
        {"theme_id": "b", "file": CEO, "text": bullet, "reason": "r"},
        {"theme_id": "a", "file": CEO, "text": "The Community team won’t speak", "reason": "r"},
    ]}, INTERVIEWS, THEMES)
    [found, missing] = check_must_find(
        ["The Community team won't speak to the Early Childhood Education Team", "very resistant to change"],
        records, INTERVIEWS)
    assert found == {"phrase": "The Community team won't speak to the Early Childhood Education Team",
                     "in_files": True, "found": True, "themes": ["b"]}  # "a" only has part of the phrase
    assert missing["in_files"] and not missing["found"] and missing["themes"] == []


def test_phrase_not_in_any_file_is_flagged():
    [result] = check_must_find(["a phrase nobody said"], [], INTERVIEWS)
    assert not result["in_files"] and not result["found"]


def test_missing_must_find_file_means_skip(tmp_path):
    assert load_phrases(tmp_path / "must_find.json") is None
