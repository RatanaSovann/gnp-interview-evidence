"""Streamlit front end:  streamlit run app.py

Two tabs:
  Themes  ask box, the three best-supported themes as cards, a heatmap of the rest, then one theme's evidence.
  Proof   run details, the verification report, and the full source files with cited lines and quotations marked.
Shows the latest saved outputs on load, has a button to re-run the pipeline, and answers questions from the notes.
The API key comes from the ANTHROPIC_API_KEY environment variable, or from Streamlit secrets when deployed.

Display-only inputs (none is specific to one client, and both are optional):
  themes.json               a "title" per theme; without one the statement is shown. Ids are never shown.
  data/speaker_labels.json  short names for the speakers in the heatmap; without it, the full names are used.
"""

import hmac
import json
import os
import subprocess
import sys
from html import escape

import pandas as pd
import streamlit as st

from evidence.loader import PROJECT_ROOT, Interview, load_interviews
from evidence.matrix import pick_top, quote_spans, render_text
from evidence.qa import NOT_IN_INTERVIEWS, ask_question, log_answer
from evidence.report import coverage, recheck
from evidence.verifier import quoted_passages

OUTPUTS = PROJECT_ROOT / "outputs"
EXTRACTS = OUTPUTS / "extracts.json"
REPORT_JSON = OUTPUTS / "verification_report.json"
REPORT_MD = OUTPUTS / "verification_report.md"
QA_LOG = OUTPUTS / "qa_log.jsonl"
THEMES_FILE = PROJECT_ROOT / "themes.json"
LABELS_FILE = PROJECT_ROOT / "data" / "speaker_labels.json"

TOP_CARDS = 3
TOP_ROW = "background-color:#eef3f8;font-weight:600"  # heatmap Theme cell for the themes shown as cards
# Heatmap: one blue hue, lighter to darker (sequential, colour-blind safe). Index = extract count, capped.
HEAT = ["", "#deebf7", "#9ecae1", "#4292c6", "#08519c"]
# Strength label colours; the word itself always carries the meaning too.
STRENGTH = {"Strong": ("#08519c", "#ffffff"), "Moderate": ("#9ecae1", "#0b2a45"), "Thin": ("#ecebe6", "#3a3c40")}

CSS = """<style>
.ev{border-left:3px solid #c9d3dc;padding:2px 0 2px 14px;margin:6px 0 4px;font-size:16px;line-height:1.5}
.ev mark,.src mark,.legend mark,.card-quote mark{background:#f6e7b8;color:inherit;padding:0 2px;border-radius:2px}
.section{font-size:18px;font-weight:650;margin:4px 0 2px}
.section-note{font-size:16px;color:#4a4d52;margin-bottom:8px}
.keyline{font-size:16px;line-height:1.5;margin:0 0 8px;white-space:nowrap;overflow-x:auto}
.keyline mark{background:#f6e7b8;color:inherit;padding:0 4px;border-radius:2px;margin-right:6px}
.keyline .sep{margin:0 12px;color:#8a8d92}
.card-title{font-size:20px;font-weight:650;line-height:1.3;margin:0 0 6px}
.card-meta{font-size:14px;color:#4a4d52;margin-bottom:10px}
.pill{display:inline-block;font-size:12px;font-weight:650;letter-spacing:.04em;text-transform:uppercase;
      padding:2px 8px;border-radius:999px;margin-left:6px}
.card-quote{font-size:16px;line-height:1.5;border-left:3px solid #c9d3dc;padding-left:12px}
.card-who{font-size:13px;color:#4a4d52;margin-top:6px}
.src{font-size:14px;line-height:1.5}
.src .l{display:grid;grid-template-columns:3em 1fr;padding:2px 8px}
.src .l.cited,.src .cited,.legend .cited{background:#e4eef0}
.src .l.h{font-weight:650;margin-top:10px}
.src .n{color:#5d6067;font-size:12px;padding-top:2px}
.src .t{white-space:pre-wrap}
.src .tags{margin-left:10px;font-size:11px;color:#6b7280;white-space:normal}
.legend{border:1px solid #c9d3dc;border-radius:6px;background:#ffffff;padding:14px 18px;margin:8px 0 16px;
        font-size:16px;line-height:1.5}
.legend .k{font-weight:650;margin-bottom:6px}
.legend .row{display:grid;grid-template-columns:12em 1fr;gap:12px;align-items:center;padding:3px 0}
.legend .sw{padding:2px 8px;border-radius:2px}
.legend .plain{border:1px dashed #c9d3dc}
</style>"""


# ---------- loading ----------

def load_api_key() -> bool:
    """Use ANTHROPIC_API_KEY from the environment, or copy it from Streamlit secrets (never shown or logged)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        try:
            os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
        except Exception:  # no secrets file, or no key in it
            return False
    return True


def setting(name: str) -> str | None:
    """A setting from the environment, else from Streamlit secrets; None if neither has it."""
    value = os.environ.get(name)
    if value is None:
        try:
            value = st.secrets.get(name)
        except Exception:  # no secrets file
            value = None
    return None if value is None else str(value)


def rerun_mode() -> str:
    """Who may press Re-run. Each click is a full model run on the owner's key, so it is locked unless set up:
      open      ALLOW_RERUN is true (local use; set in the git-ignored .streamlit/secrets.toml)
      passcode  RERUN_PASSCODE is set (the public deployment): the right passcode is needed to start a run
      locked    neither is set: the button shows but can't be used
    """
    if (setting("ALLOW_RERUN") or "").strip().lower() in ("1", "true", "yes"):
        return "open"
    return "passcode" if (setting("RERUN_PASSCODE") or "").strip() else "locked"


def speaker_labels(interviews: list[Interview]) -> dict[str, str]:
    """Short display name per speaker, from data/speaker_labels.json; full names if missing or not unique."""
    labels = json.loads(LABELS_FILE.read_text(encoding="utf-8")) if LABELS_FILE.exists() else {}
    short = {i.speaker: labels.get(i.speaker, i.speaker) for i in interviews}
    return short if len(set(short.values())) == len(short) else {i.speaker: i.speaker for i in interviews}


def theme_titles(themes: list[dict]) -> dict[str, str]:
    """Display title per theme id, from themes.json; falls back to the statement, never the id."""
    saved = json.loads(THEMES_FILE.read_text(encoding="utf-8")) if THEMES_FILE.exists() else []
    titles = {t["id"]: t.get("title") for t in saved}
    return {t["id"]: titles.get(t["id"]) or t["statement"] for t in themes}


def run_pipeline() -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "run_pipeline.py"], cwd=PROJECT_ROOT, capture_output=True,
                          text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})


# ---------- ranking ----------

def rank_themes(themes: list[dict], records: list[dict]) -> list[dict]:
    """Themes with their evidence, best supported first: most speakers, then most extracts."""
    ranked = []
    for t in themes:
        mine = [r for r in records if r["theme_id"] == t["id"]]
        ranked.append({**t, "records": mine, "speakers": {r["speaker"] for r in mine}})
    return sorted(ranked, key=lambda t: (-len(t["speakers"]), -len(t["records"])))  # stable: keeps file order


def strength(n_speakers: int, n_interviews: int) -> str:
    """Strong = every speaker, Moderate = 3 or more, Thin = 1-2 (or none)."""
    if n_speakers == n_interviews:
        return "Strong"
    return "Moderate" if n_speakers >= 3 else "Thin"


def pill(label: str) -> str:
    bg, fg = STRENGTH[label]
    return f'<span class="pill" style="background:{bg};color:{fg}">{label}</span>'


# ---------- themes tab ----------

def ask_box(has_key: bool) -> None:
    with st.form("ask", border=False):
        question = st.text_input("Ask the interviews", placeholder="e.g. Why are decisions slow?")
        submitted = st.form_submit_button("Ask", disabled=not has_key)
    if not has_key:
        st.caption("Set ANTHROPIC_API_KEY (environment or Streamlit secrets) to ask questions.")
    if not (submitted and question.strip()):
        return

    interviews = load_interviews()
    with st.spinner("Asking the model, then checking every quote against the files..."):
        result = ask_question(question, interviews)
    log_answer(QA_LOG, result)

    if result["answer"] == NOT_IN_INTERVIEWS:
        st.markdown(f"#### {NOT_IN_INTERVIEWS}")
        return
    by_file = {i.file: i for i in interviews}
    for n, point in enumerate(result["points"], start=1):
        st.markdown(f"**{n}. {point['text']}**")
        for q in point["quotes"]:
            interview = by_file[q["file"]]
            spans = ([(q["start"], q["end"])] if q["type"] == "direct_quote"
                     else [(i["start"], i["end"]) for i in q["quotes"]])
            st.markdown(f'<div class="ev">{render_text(interview.text, q["start"], q["end"], spans)}</div>',
                        unsafe_allow_html=True)
            heading = f" · {q['heading']}" if q["heading"] else ""
            st.caption(f"**{q['speaker']}**{heading}")
    if result["dropped"]:
        with st.expander(f"{len(result['dropped'])} point(s) dropped because a quote did not match the files"):
            for d in result["dropped"]:
                st.markdown(f"- {d['text']}  \n  " + "; ".join(d["problems"]))


def pick(title: str) -> None:
    st.session_state["theme_pick"] = title


def toggle_card(theme_id: str) -> None:
    """Open this card's evidence panel; clicking the open card again closes it."""
    open_now = st.session_state.get("open_card")
    st.session_state["open_card"] = None if open_now == theme_id else theme_id


def top_cards(top: list[dict], by_file: dict, n_interviews: int, titles: dict) -> None:
    open_id = st.session_state.get("open_card")
    for col, t in zip(st.columns(len(top)), top):
        title = titles[t["id"]]
        label = strength(len(t["speakers"]), n_interviews)
        best = pick_top(t["records"], n=1)  # never short; extracts with the speaker's own words first
        with col.container(border=True):
            st.markdown(f'<div class="card-title">{escape(title)}</div>'
                        f'<div class="card-meta">{len(t["speakers"])} of {n_interviews} speakers{pill(label)}</div>',
                        unsafe_allow_html=True)
            if best:
                r = best[0]
                body = render_text(by_file[r["file"]].text, r["start"], r["end"], quote_spans(r))
                st.markdown(f'<div class="card-quote">{body}</div>'
                            f'<div class="card-who">{escape(r["speaker"])}</div>', unsafe_allow_html=True)
            st.button("Hide evidence" if open_id == t["id"] else "See evidence", key=f"card-{t['id']}",
                      on_click=toggle_card, args=(t["id"],), type="primary" if open_id == t["id"] else "secondary")

    opened = next((t for t in top if t["id"] == open_id), None)
    if opened:
        with st.container(border=True):
            theme_evidence(opened, by_file, n_interviews, titles[opened["id"]])


def heat_counts(ranked: list[dict], interviews: list[Interview], labels: dict, titles: dict) -> pd.DataFrame:
    """Extracts per theme per speaker, in ranked order. Themes with no extracts are left out."""
    ranked = [t for t in ranked if t["records"]]
    return pd.DataFrame(
        [[sum(r["speaker"] == i.speaker for r in t["records"]) for i in interviews] for t in ranked],
        columns=[labels[i.speaker] for i in interviews], index=[titles[t["id"]] for t in ranked],
    )


def heat_cell(v: int) -> str:
    if not v:
        return ""
    fg = "#ffffff" if v >= 3 else "#0b2a45"
    return f"background-color:{HEAT[min(v, len(HEAT) - 1)]};color:{fg};font-weight:600"


def heatmap(counts: pd.DataFrame, top_titles: list[str]) -> None:
    """All themes x speakers. The top-3 rows get a "Top 3" tag and a light tint so they match the cards."""
    if counts.empty:
        return
    speakers = list(counts.columns)
    shown = counts.reset_index(names="Theme")
    is_top = shown["Theme"].isin(top_titles)
    shown["Theme"] = [f"{t}   ★ Top 3" if top else t for t, top in zip(shown["Theme"], is_top)]
    styled = (shown.style
              .format(lambda v: str(v) if v else "", subset=speakers)
              .map(heat_cell, subset=speakers)
              .apply(lambda col: [TOP_ROW if top else "" for top in is_top], subset=["Theme"]))

    def pick_from_grid() -> None:
        rows = st.session_state["heat"].selection.rows
        if rows:
            pick(counts.index[rows[0]])

    st.markdown('<div class="section">All themes · quotes per speaker</div>'
                '<div class="section-note">Darker = more quotes from that person.</div>', unsafe_allow_html=True)
    st.dataframe(styled, hide_index=True, use_container_width=True, key="heat", on_select=pick_from_grid,
                 selection_mode="single-row", height=35 * (len(counts) + 1) + 3,
                 column_config={"Theme": st.column_config.TextColumn(width="large")})


def show_extract(r: dict, interview: Interview) -> None:
    body = render_text(interview.text, r["start"], r["end"], quote_spans(r))
    st.markdown(f'<div class="ev">{body}</div>', unsafe_allow_html=True)
    heading = f" · {r['heading']}" if r["heading"] else ""
    st.caption(f"**{r['speaker']}**{heading}")


def theme_detail(ranked: list[dict], by_file: dict, n_interviews: int, titles: dict) -> None:
    """Detail for any theme in the heatmap. Set by the selectbox or a heatmap row click."""
    order = [titles[t["id"]] for t in ranked]
    title = st.selectbox("Theme detail", order, key="theme_pick")
    theme_evidence(ranked[order.index(title)], by_file, n_interviews, title)


def theme_evidence(t: dict, by_file: dict, n_interviews: int, title: str) -> None:
    """Title, counts and strength, statement, top 2 extracts, then all of them in an expander."""
    label = strength(len(t["speakers"]), n_interviews)
    st.markdown(f'<div class="card-title">{escape(title)}</div>'
                f'<div class="card-meta">{len(t["records"])} extracts · '
                f'{len(t["speakers"])} of {n_interviews} speakers{pill(label)}</div>', unsafe_allow_html=True)
    st.markdown(t["statement"])
    if not t["records"]:
        st.info("No verified extracts for this theme.")
        return
    for r in pick_top(t["records"]):
        show_extract(r, by_file[r["file"]])
    with st.expander(f"Show all {len(t['records'])} extracts"):
        for r in t["records"]:
            show_extract(r, by_file[r["file"]])


KEY_LINE = ('<div class="keyline"><mark>Highlighted</mark> Speaker\'s own words (in quotation marks)'
            '<span class="sep">·</span>Plain text = interviewer\'s note</div>')


def themes_tab(themes, records, interviews, labels, titles, has_key) -> None:
    by_file = {i.file: i for i in interviews}
    ranked = rank_themes(themes, records)
    ask_box(has_key)
    st.divider()
    top = ranked[:TOP_CARDS]
    st.markdown(f'<div class="section">Top {len(top)} themes · ranked by how many people raised them</div>',
                unsafe_allow_html=True)
    st.markdown(KEY_LINE, unsafe_allow_html=True)
    top_cards(top, by_file, len(interviews), titles)
    st.write("")
    heatmap(heat_counts(ranked, interviews, labels, titles), [titles[t["id"]] for t in top])
    st.divider()
    theme_detail(ranked, by_file, len(interviews), titles)


# ---------- proof tab ----------

LEGEND = """<div class="legend"><div class="k">How to read the source files</div>
<div class="row"><span><span class="sw cited">Shaded line</span></span><span>Used as evidence in a theme
 (the theme is named at the end of the line, and on hover)</span></div>
<div class="row"><span><mark>Highlighted</mark></span><span>Speaker's own words (in quotation marks)</span></div>
<div class="row"><span><span class="sw plain">Plain text</span></span><span>Interviewer's note, not used</span></div>
</div>"""


def source_html(interview: Interview, records: list[dict], titles: dict) -> str:
    """The whole file as written. Every quotation highlighted. Lines with cited evidence are shaded, with the
    titles of the themes they support in a hover tooltip and a muted tag at the end of the line."""
    order = list(titles)  # theme order from themes.json
    rows = []
    for line in interview.lines:
        if not line.text.strip():
            continue
        cited_by = {r["theme_id"] for r in records
                    if r["file"] == interview.file and r["start"] < line.end and line.start < r["end"]}
        names = [titles[t] for t in sorted(cited_by, key=order.index)]
        is_cited = bool(names)
        is_heading = line.heading is not None and line.text.strip() == line.heading
        css = " ".join(c for c in ("l", "cited" if is_cited else "", "h" if is_heading else "") if c)
        body = render_text(interview.text, line.start, line.end, quoted_passages(interview, line.start, line.end))
        tip = f' title="{escape("Supports: " + "; ".join(names))}"' if names else ""
        tags = f'<span class="tags">{escape(" · ".join(names))}</span>' if names else ""
        rows.append(f'<div class="{css}"{tip}><span class="n">{line.number}</span>'
                    f'<span class="t">{body}{tags}</span></div>')
    return f'<div class="src">{"".join(rows)}</div>'


def proof_tab(report: dict, records: list[dict], interviews: list[Interview], labels: dict, titles: dict) -> None:
    st.markdown(f"**{report['headline']}**")
    # The report file opens with the headline, shown just above, so drop it here. Its next line has the model
    # name and timestamps.
    st.markdown(REPORT_MD.read_text(encoding="utf-8").replace(f"**{report['headline']}**\n", "", 1),
                unsafe_allow_html=True)

    st.divider()
    st.subheader("Source files")
    st.markdown(LEGEND, unsafe_allow_html=True)
    for tab, interview in zip(st.tabs([labels[i.speaker] for i in interviews]), interviews):
        with tab:
            st.markdown(f"**{interview.speaker}** · {interview.file}")
            st.markdown(source_html(interview, records, titles), unsafe_allow_html=True)


# ---------- page ----------

def main() -> None:
    st.set_page_config(page_title="Interview evidence", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    has_key = load_api_key()

    with st.sidebar:
        st.header("Pipeline")
        st.caption("Re-run reads the interview files, asks the model to sort evidence into the themes in "
                   "themes.json, verifies every extract, and rebuilds the report and matrix (about a minute).")
        mode = rerun_mode()
        code = st.text_input("Passcode", type="password", key="rerun_code") if mode == "passcode" else ""
        clicked = st.button("Re-run pipeline on the files", type="primary",
                            disabled=not has_key or mode == "locked")
        if mode == "locked":
            st.caption("Re-running is locked on this deployment. Run `python run_pipeline.py` locally.")
        if clicked and mode == "passcode" and not hmac.compare_digest(code.strip(), setting("RERUN_PASSCODE").strip()):
            st.error("Wrong passcode. Nothing was run.")
        elif clicked:
            with st.spinner("Running the pipeline..."):
                proc = run_pipeline()
            (st.success if proc.returncode == 0 else st.error)(
                "Pipeline finished." if proc.returncode == 0 else "Pipeline failed.")
            with st.expander("Run log", expanded=proc.returncode != 0):
                st.code(proc.stdout + proc.stderr)
        if not has_key:
            st.warning("No ANTHROPIC_API_KEY: showing saved outputs only.")

    st.title("Interview evidence")
    if not (EXTRACTS.exists() and REPORT_JSON.exists()):
        st.info("No outputs yet. Run the pipeline from the sidebar, or `python run_pipeline.py`.")
        return

    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    interviews = load_interviews()
    payload = json.loads(EXTRACTS.read_text(encoding="utf-8"))
    # Same re-check as the report: anything that no longer matches its file is not shown as evidence.
    checked = recheck(payload["extracts"], interviews)
    records = [r for r in checked if r["verified"]]
    failures = len(checked) - len(records)
    labels = speaker_labels(interviews)
    titles = theme_titles(payload["themes"])

    used = coverage(records, interviews)["total"]  # counted from the files by code, as in the report
    st.markdown(f"{len(payload['themes'])} themes from {len(interviews)} interviews · "
                f"{used['bullets_used']} of {used['bullets']} bullets used · every quote checked against the files · {failures} failure{'' if failures == 1 else 's'}")

    themes, proof = st.tabs(["Themes", "Proof"])
    with themes:
        themes_tab(payload["themes"], records, interviews, labels, titles, has_key)
    with proof:
        proof_tab(report, records, interviews, labels, titles)


main()
