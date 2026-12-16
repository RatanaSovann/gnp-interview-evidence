"""Smoke tests for the Streamlit app: it loads the saved outputs without an API key and without errors."""

import json

import pytest

from evidence.loader import PROJECT_ROOT

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = str(PROJECT_ROOT / "app.py")
SPEAKERS = ["CEO", "COO", "Learning", "Org Eff.", "PM"]


@pytest.fixture
def app(monkeypatch):
    if not (PROJECT_ROOT / "outputs" / "verification_report.json").exists():
        pytest.skip("no saved outputs; run the pipeline first")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_RERUN", "true")
    return AppTest.from_file(APP, default_timeout=30).run()


def themes():
    return json.loads((PROJECT_ROOT / "themes.json").read_text(encoding="utf-8"))


def test_two_tabs_and_one_line_header(app):
    assert not app.exception
    assert app.title[0].value == "Interview evidence"
    labels = [t.label for t in app.tabs]  # flat list: Proof's speaker sub-tabs are in it too
    assert [l for l in labels if l in ("Themes", "Proof", "Theme matrix", "Source files",
                                       "Verification report", "Ask the interviews")] == ["Themes", "Proof"]
    assert any(m.value.startswith(f"{len(themes())} themes from 5 interviews · ")
               for m in app.markdown)
    assert app.sidebar.button[0].disabled  # re-run needs a key


def test_ask_box_first_then_cards_heatmap_and_detail(app):
    assert app.text_input[0].label == "Ask the interviews"
    see = [b for b in app.button if b.label == "See evidence"]
    assert len(see) == 3
    heat = app.dataframe[0].value
    assert list(heat.columns) == ["Theme", *SPEAKERS]
    names = [n.replace("   ★ Top 3", "") for n in heat["Theme"]]
    assert set(names) <= {t["title"] for t in themes()}            # titles, never ids
    assert sum(n.endswith("★ Top 3") for n in heat["Theme"]) == 3  # same three as the cards
    assert all(n.endswith("★ Top 3") for n in heat["Theme"][:3])   # ranked order: they come first
    assert app.selectbox(key="theme_pick") is not None


def test_card_button_opens_panel_swaps_and_closes(app):
    by_title = {t["title"]: t for t in themes()}

    def cards():
        return [b for b in app.button if b.key and b.key.startswith("card-")]

    def count(theme_id):
        statement = next(t["statement"] for t in themes() if t["id"] == theme_id)
        return sum(m.value == statement for m in app.markdown)

    first, second = cards()[0], cards()[1]
    first_id, second_id = first.key[5:], second.key[5:]
    base = {first_id: count(first_id), second_id: count(second_id)}  # the detail below may show one already

    def panel(theme_id):  # one more copy of the statement than on load = the card panel is showing it
        return count(theme_id) == base[theme_id] + 1

    assert not panel(first_id) and not panel(second_id)          # closed on load

    first.click().run()
    assert not app.exception
    assert panel(first_id) and cards()[0].label == "Hide evidence"
    assert any(e.label.startswith("Show all") for e in app.expander)

    cards()[1].click().run()                                    # another card swaps the panel
    assert panel(second_id) and not panel(first_id)

    cards()[1].click().run()                                    # same card again closes it
    assert not panel(second_id)
    assert all(b.label == "See evidence" for b in cards())


def test_section_labels(app):
    text = " ".join(m.value for m in app.markdown)
    assert "Top 3 themes · ranked by how many people raised them" in text
    assert "All themes · quotes per speaker" in text and "Darker = more quotes from that person." in text


def test_cited_lines_name_their_themes(app):
    html = "".join(m.value for m in app.markdown if 'class="src"' in m.value)
    assert 'title="Supports: ' in html and 'class="tags"' in html


def test_ranking_and_strength():
    src = open(APP, encoding="utf-8").read().replace("\nmain()\n", "\n")  # load the functions, don't run the page
    ns: dict = {}
    exec(compile(src, APP, "exec"), ns)
    recs = [{"theme_id": "a", "speaker": "X"}, {"theme_id": "b", "speaker": "X"}, {"theme_id": "b", "speaker": "Y"},
            {"theme_id": "c", "speaker": "X"}, {"theme_id": "c", "speaker": "Y"}, {"theme_id": "c", "speaker": "Y"}]
    ranked = ns["rank_themes"]([{"id": "a"}, {"id": "b"}, {"id": "c"}], recs)
    assert [t["id"] for t in ranked] == ["c", "b", "a"]  # speakers first, then extracts
    assert [ns["strength"](n, 5) for n in (5, 4, 3, 2, 1, 0)] == ["Strong", "Moderate", "Moderate", "Thin", "Thin", "Thin"]


def test_proof_has_run_details_report_and_legend(app):
    report = json.loads((PROJECT_ROOT / "outputs" / "verification_report.json").read_text(encoding="utf-8"))
    assert sum(report["headline"] in m.value for m in app.markdown) == 1  # only on Proof
    assert any("Used as evidence in a theme" in m.value for m in app.markdown)
    assert set(SPEAKERS) <= {t.label for t in app.tabs}


def test_themes_tab_key_line_appears_once(app):
    assert sum("Plain text = interviewer's note" in m.value for m in app.markdown) == 1


def test_header_and_proof_show_bullet_coverage(app):
    cov = json.loads((PROJECT_ROOT / "outputs" / "verification_report.json").read_text(encoding="utf-8"))["coverage"]
    t = cov["total"]
    assert any(f"{t['bullets_used']} of {t['bullets']} bullets used" in m.value for m in app.markdown)
    assert any("## Coverage" in m.value and "Quotations not used in any theme" in m.value for m in app.markdown)


def _app_with(monkeypatch, **env):
    if not (PROJECT_ROOT / "outputs" / "verification_report.json").exists():
        pytest.skip("no saved outputs")
    for name in ("ANTHROPIC_API_KEY", "ALLOW_RERUN", "RERUN_PASSCODE"):
        monkeypatch.setenv(name, env.get(name, ""))  # set even when empty, so a local secrets file can't leak in
    return AppTest.from_file(APP, default_timeout=30).run()


def _rerun(app):
    return next(b for b in app.sidebar.button if b.label == "Re-run pipeline on the files")


def test_rerun_locked_when_nothing_is_set(monkeypatch):
    app = _app_with(monkeypatch, ANTHROPIC_API_KEY="test-not-a-real-key")
    assert not app.exception
    assert _rerun(app).disabled                      # button is visible but can't be used
    assert not app.sidebar.text_input                # no passcode box


def test_rerun_needs_the_right_passcode(monkeypatch):
    app = _app_with(monkeypatch, ANTHROPIC_API_KEY="test-not-a-real-key", RERUN_PASSCODE="open-sesame")
    assert not _rerun(app).disabled
    app.sidebar.text_input(key="rerun_code").input("wrong")
    _rerun(app).click().run()
    assert not app.exception
    assert any("Wrong passcode" in e.value for e in app.sidebar.error)   # and the pipeline did not start


def test_rerun_open_locally(monkeypatch):
    app = _app_with(monkeypatch, ANTHROPIC_API_KEY="test-not-a-real-key", ALLOW_RERUN="true")
    assert not _rerun(app).disabled and not app.sidebar.text_input
