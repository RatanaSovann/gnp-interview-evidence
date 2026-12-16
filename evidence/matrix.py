"""Stage 3: the theme evidence matrix (outputs/matrix.html), one self-contained HTML file.

Rules it follows:
  - Only verified records are shown. Failed extracts never appear as evidence.
  - Every piece of highlighted text is cut from the source file by its stored positions, never taken from
    model output. Quotations are highlighted inside their bullet.
  - Each theme shows its statement, extract count and "N of M speakers"; one speaker is flagged single source.
  - The top 1-2 extracts are shown first (never a `short` one); "Show all" expands the rest.
  - Every extract links to its line in the source section at the bottom of the page.
"""

from html import escape
from pathlib import Path

from evidence.loader import Interview

TOP_N = 2


# ---------- choosing and rendering extracts ----------

def pick_top(records: list[dict], n: int = TOP_N) -> list[dict]:
    """Top extracts for a theme card. Never `short` ones. Prefer extracts containing the speaker's own words,
    then the model's order, and take each next one from a new speaker where possible."""
    candidates = [r for r in records if not r["short"]]
    candidates.sort(key=lambda r: not (r["type"] == "direct_quote" or r["quotes"]))  # stable: keeps model order
    top: list[dict] = []
    for r in candidates:
        if len(top) == n:
            break
        if all(r["speaker"] != t["speaker"] for t in top):
            top.append(r)
    for r in candidates:  # not enough distinct speakers: fill with the best remaining
        if len(top) == n:
            break
        if r not in top:
            top.append(r)
    return top


def quote_spans(record: dict) -> list[tuple[int, int]]:
    """The speaker's own words inside a record, as file positions."""
    if record["type"] == "direct_quote":
        return [(record["start"], record["end"])]
    return [(q["start"], q["end"]) for q in record["quotes"]]


def render_text(text: str, start: int, end: int, quotes: list[tuple[int, int]],
                cited: list[tuple[int, int]] = ()) -> str:
    """HTML for text[start:end], with quotation spans in <mark> and cited spans in <span class="cited">.
    All spans are file positions; only the parts inside [start, end) are used."""
    points = {start, end}
    for s, e in [*quotes, *cited]:
        points.update(p for p in (s, e) if start < p < end)
    edges = sorted(points)
    html = []
    for a, b in zip(edges, edges[1:]):
        piece = escape(text[a:b])
        if any(s <= a and b <= e for s, e in quotes):
            html.append(f"<mark>{piece}</mark>")
        elif any(s <= a and b <= e for s, e in cited):
            html.append(f'<span class="cited">{piece}</span>')
        else:
            html.append(piece)
    return "".join(html)


def _line_anchor(file_index: dict[str, int], interview: Interview, offset: int) -> str:
    return f"src-{file_index[interview.file]}-L{interview.line_at(offset).number}"


def render_extract(r: dict, by_file: dict[str, Interview], file_index: dict[str, int],
                   theme_names: dict[str, str]) -> str:
    interview = by_file[r["file"]]
    line = interview.line_at(r["start"])
    body = render_text(interview.text, r["start"], r["end"], quote_spans(r))
    kind = "Direct quote" if r["type"] == "direct_quote" else (
        "Interview note with quote" if r["quotes"] else "Interview note")
    heading = f" · {escape(r['heading'])}" if r["heading"] else ""
    also = ""
    if r["also_in"]:
        links = ", ".join(f'<a href="#theme-{escape(t)}">{escape(theme_names.get(t, t))}</a>' for t in r["also_in"])
        also = f'<p class="also">Also evidence for: {links}</p>'
    short = ' <span class="tag">short</span>' if r["short"] else ""
    return (
        '<figure class="extract">'
        f'<blockquote class="{"is-quote" if r["type"] == "direct_quote" else ""}">{body}</blockquote>'
        '<figcaption>'
        f'<span class="who">{escape(r["speaker"])}</span>{heading}'
        f' · <span class="kind">{kind}</span>{short}'
        f' · <a class="src" href="#{_line_anchor(file_index, interview, r["start"])}">'
        f'{escape(r["file"])}, line {line.number}, chars {r["start"]}–{r["end"]}</a>'
        '</figcaption>'
        f'<p class="why"><span class="label">Why it fits</span> {escape(r["reason"])}</p>'
        f'{also}</figure>'
    )


# ---------- theme cards ----------

def speaker_dots(present: set[str], interviews: list[Interview]) -> str:
    dots = "".join(
        f'<span class="dot{" on" if i.speaker in present else ""}" title="{escape(i.speaker)}"></span>'
        for i in interviews
    )
    names = ", ".join(i.speaker for i in interviews if i.speaker in present)
    return f'<span class="dots" role="img" aria-label="Speakers: {escape(names)}">{dots}</span>'


def render_theme(n: int, theme: dict, records: list[dict], interviews: list[Interview],
                 by_file: dict, file_index: dict, theme_names: dict) -> str:
    mine = [r for r in records if r["theme_id"] == theme["id"]]
    speakers = {r["speaker"] for r in mine}
    flag = ""
    if not mine:
        flag = '<span class="flag">No evidence</span>'
    elif len(speakers) == 1:
        flag = '<span class="flag">Single source</span>'

    top = pick_top(mine)
    rest = [r for r in mine if r not in top]
    parts = [render_extract(r, by_file, file_index, theme_names) for r in top]
    if mine and not top:
        parts.append('<p class="empty">Only short extracts support this theme. See all below.</p>')
    if rest:
        rest_html = "".join(render_extract(r, by_file, file_index, theme_names) for r in rest)
        parts.append(f'<details><summary>Show all {len(mine)} extracts</summary>{rest_html}</details>')

    return (
        f'<section class="theme" id="theme-{escape(theme["id"])}">'
        f'<header><span class="num">{n:02d}</span>'
        f'<h2>{escape(theme["statement"])}</h2>'
        f'<p class="meta"><code>{escape(theme["id"])}</code>'
        f'<span class="count">{len(mine)} extract{"s" if len(mine) != 1 else ""} · '
        f'{len(speakers)} of {len(interviews)} speakers</span>'
        f'{speaker_dots(speakers, interviews)}{flag}</p></header>'
        + "".join(parts) + "</section>"
    )


def render_index(themes: list[dict], records: list[dict], interviews: list[Interview]) -> str:
    rows = []
    for n, theme in enumerate(themes, start=1):
        mine = [r for r in records if r["theme_id"] == theme["id"]]
        speakers = {r["speaker"] for r in mine}
        flag = " · single source" if len(speakers) == 1 else (" · no evidence" if not mine else "")
        rows.append(
            f'<tr><td class="n">{n:02d}</td>'
            f'<td><a href="#theme-{escape(theme["id"])}">{escape(theme["statement"])}</a></td>'
            f'<td class="r">{len(mine)}</td>'
            f'<td class="spk">{speaker_dots(speakers, interviews)} <span class="sr">{len(speakers)} of {len(interviews)}{flag}</span></td></tr>'
        )
    return (
        '<table class="index"><thead><tr><th class="n"></th><th>Theme</th><th class="r">Extracts</th>'
        '<th>Speakers</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>"
    )


# ---------- source files ----------

def render_sources(records: list[dict], interviews: list[Interview], file_index: dict) -> str:
    sections = []
    for interview in interviews:
        mine = [r for r in records if r["file"] == interview.file]
        cited = [(r["start"], r["end"]) for r in mine]
        quotes = [span for r in mine for span in quote_spans(r)]
        items = []
        for line in interview.lines:
            if not line.text.strip():
                continue
            has_cite = any(s < line.end and line.start < e for s, e in cited)
            is_heading = line.heading is not None and line.text.strip() == line.heading
            classes = " ".join(c for c in ("cited-line" if has_cite else "", "h" if is_heading else "") if c)
            body = render_text(interview.text, line.start, line.end, quotes, cited)
            items.append(
                f'<li id="src-{file_index[interview.file]}-L{line.number}" class="{classes}">'
                f'<span class="ln">{line.number}</span><span class="tx">{body}</span></li>'
            )
        sections.append(
            f'<section class="source"><h3>{escape(interview.speaker)}</h3>'
            f'<p class="file">{escape(interview.file)} · {len(mine)} theme links</p>'
            f'<ol>{"".join(items)}</ol></section>'
        )
    return "".join(sections)


# ---------- page ----------

CSS = """
:root{--bg:#f6f5f2;--surface:#fff;--text:#1d1e20;--muted:#5d6067;--line:rgba(29,30,32,.12);
--accent:#1f4f5c;--quote:#f6e7b8;--cite:#e4eef0;--flag:#8a3b12;
--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:32px;--s7:48px;--s8:64px}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 Inter,"Segoe UI",system-ui,-apple-system,sans-serif;font-variant-numeric:tabular-nums}
.wrap{max-width:880px;margin:0 auto;padding:var(--s7) var(--s5) var(--s8)}
a{color:var(--accent)}
a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.label,.eyebrow,th{font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600}
h1{font-size:34px;line-height:1.15;letter-spacing:-.02em;margin:var(--s2) 0 var(--s4)}
.headline{font-size:17px;font-weight:600;margin:0 0 var(--s2)}
.run{color:var(--muted);font-size:13px;margin:0}
.index{width:100%;border-collapse:collapse;margin:var(--s6) 0 var(--s7);background:var(--surface);
border:1px solid var(--line);border-radius:6px}
.index th,.index td{padding:var(--s2) var(--s3);border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}
.index tr:last-child td{border-bottom:0}
.index .n{color:var(--muted);width:2.5em}.r{text-align:right}
.index a{color:var(--text);text-decoration:none}.index a:hover{text-decoration:underline}
.sr{color:var(--muted);font-size:13px;margin-left:var(--s1)}
.index .spk{white-space:nowrap}
.theme{background:var(--surface);border:1px solid var(--line);border-radius:6px;
padding:var(--s6);margin:0 0 var(--s5)}
.theme header{display:grid;grid-template-columns:3em 1fr;column-gap:var(--s3);margin-bottom:var(--s5)}
.num{font-size:28px;font-weight:300;color:var(--accent);line-height:1.1}
.theme h2{font-size:21px;line-height:1.3;letter-spacing:-.01em;margin:0;font-weight:650}
.meta{grid-column:2;display:flex;flex-wrap:wrap;align-items:center;gap:var(--s3);margin:var(--s2) 0 0;
color:var(--muted);font-size:13.5px}
code{font:12px/1 ui-monospace,"Cascadia Code",Consolas,monospace;color:var(--muted)}
.count{color:var(--text);font-weight:600}
.dots{display:inline-flex;gap:3px;vertical-align:middle}
.dot{width:9px;height:9px;border-radius:50%;border:1.5px solid var(--accent);opacity:.35}
.dot.on{background:var(--accent);opacity:1}
.flag{color:var(--flag);border:1px solid currentColor;border-radius:3px;padding:0 var(--s1);font-size:12px;font-weight:600}
.extract{margin:0 0 var(--s5) 3.75em;padding-left:var(--s4);border-left:2px solid var(--line)}
.extract blockquote{margin:0;font-size:16px;line-height:1.5}
.extract blockquote.is-quote{border-left:0}
mark{background:var(--quote);color:inherit;padding:0 2px;border-radius:2px}
figcaption{margin-top:var(--s2);font-size:13px;color:var(--muted);overflow-wrap:anywhere}
.who{color:var(--text);font-weight:600}
.src{overflow-wrap:anywhere}
.tag{font-size:11px;border:1px solid var(--line);border-radius:3px;padding:0 var(--s1)}
.why{margin:var(--s1) 0 0;font-size:13px;color:var(--muted)}
.why .label{margin-right:var(--s1);font-size:10.5px}
.also{margin:var(--s1) 0 0;font-size:13px}
details{margin-left:3.75em}
details .extract{margin-left:0}
summary{cursor:pointer;color:var(--accent);font-weight:600;font-size:14px}
details[open] summary{margin-bottom:var(--s4)}
.empty{margin-left:3.75em;color:var(--muted)}
.legend{display:flex;gap:var(--s5);flex-wrap:wrap;font-size:13px;color:var(--muted);margin:var(--s4) 0 0}
.sources{margin-top:var(--s8)}
.source{margin-bottom:var(--s7)}
.source h3{font-size:17px;margin:0}
.file{color:var(--muted);font-size:13px;margin:0 0 var(--s3)}
.source ol{list-style:none;margin:0;padding:0;font-size:14px;background:var(--surface);
border:1px solid var(--line);border-radius:6px}
.source li{display:grid;grid-template-columns:3em 1fr;padding:3px var(--s3)}
.source li.h{font-weight:650;margin-top:var(--s3);letter-spacing:.02em}
.ln{color:var(--muted);font-size:12px;padding-top:2px}
.tx{white-space:pre-wrap}
.cited{background:var(--cite)}
.source li:target{outline:2px solid var(--accent);outline-offset:-2px;background:#fbfaf6}
footer{color:var(--muted);font-size:12.5px;border-top:1px solid var(--line);padding-top:var(--s4);margin-top:var(--s7)}
@media (max-width:600px){.wrap{padding:var(--s6) var(--s4)}h1{font-size:28px}
.theme{padding:var(--s5) var(--s4)}.theme header{grid-template-columns:1fr}.num{font-size:18px}
.meta{grid-column:1}.extract,details,.empty{margin-left:0}.index .n,.index .dots{display:none}
.index th,.index td{padding:var(--s2)}}
@media print{body{background:#fff}details{display:block}.theme{break-inside:avoid-page}}
"""


def build_matrix(themes: list[dict], records: list[dict], interviews: list[Interview],
                 report: dict) -> str:
    """The full page. `records` must already be re-checked; only verified ones are used."""
    verified = [r for r in records if r["verified"]]
    by_file = {i.file: i for i in interviews}
    file_index = {i.file: n for n, i in enumerate(interviews, start=1)}
    theme_names = {t["id"]: t["statement"] for t in themes}
    run = report["run"]
    cards = "".join(
        render_theme(n, t, verified, interviews, by_file, file_index, theme_names)
        for n, t in enumerate(themes, start=1)
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Theme evidence matrix</title><style>{CSS}</style></head>
<body><main class="wrap">
<p class="eyebrow">Interview evidence · {len(interviews)} interviews</p>
<h1>Theme evidence matrix</h1>
<p class="headline">{escape(report["headline"])}</p>
<p class="run">Every extract below was found word for word in its source file by code; highlighting uses the
positions code found. <a href="verification_report.md">Verification report</a> ·
model {escape(run["model"])} · extracted {escape(run["extracted_at"])}</p>
<p class="legend"><span><mark>Highlighted</mark> = the speaker's own words (in quotation marks in the notes)</span>
<span>Plain text = interviewer's note</span></p>
{render_index(themes, verified, interviews)}
{cards}
<section class="sources" id="sources">
<p class="eyebrow">Source files</p>
<h2>Interview notes, as written</h2>
<p class="run"><span class="cited">Shaded</span> text is cited as evidence; <mark>highlighted</mark> text is a direct quote.</p>
{render_sources(verified, interviews, file_index)}
</section>
<footer>Built by run_pipeline.py from {escape(", ".join(i.file for i in interviews))}. Report built {escape(run["report_built_at"])}.</footer>
</main></body></html>
"""


def write_matrix(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
