# GNP Foundation — Interview Evidence Pipeline

## What this project is
A consulting take-home case. GNP Foundation (a grant-making foundation) is making a case for organisational change.
We have five interview note files (one per interviewee) and a quantitative fact pack.

This repo builds a **repeatable, verifiable evidence pipeline**, not a chat. It must run on the files end to end
and prove its own quotes. "Attach the files to a chatbot and ask for quotes" is explicitly NOT acceptable.

## Deliverables the tool must produce
- **A. Theme evidence matrix**: every major theme, with every supporting extract, verbatim, attributed to the
  speaker, traceable to its source file (file + heading + character position). Laid out so an engagement partner
  can scan a theme and see its evidence.
- **B. Verbatim verification report**: the code programmatically checks every extracted quote against its source
  file and reports the result, e.g. "41 extracted, 41 verified word for word, 0 failures". It lists any failures.
- **C. Grounded Q&A**: ask a question and get an answer backed by verified quotes, or exactly
  `Not in the interviews.` when the interviews don't contain the answer.

## Source files
- Interview files live in `data/interviews/` (plain text). Inspect them before assuming any format.
- **Nothing may be hard-coded to GNP.** Speakers, headings and themes all come from the input files (interview files
  and `themes.json`), never from code or prompts. The same code must run on another client's interviews.
  A test runs the loader on a made-up interview with a different speaker and no headings.
- Speaker comes from the file's header line (text after the last `|`), never from the model.
- Files may be split into sections by ALL-CAPS headings (e.g. `PAIN POINTS`). Record the heading for every line;
  lines with no heading above them get `heading: null`. Keep the heading on every extract for display.
- The fact pack (`data/fact_pack/`) is not used: stage 5 is cut.
- Never edit the source files.

## Core rule: the model is never the source of truth
- The LLM may *propose* themes and extracts (as JSON).
- **Code** decides whether an extract is real: it searches the source file and records pass/fail and start/end positions.
- Front-end highlighting uses the positions found by code, never text from the model.
- Any extract that fails verification is shown as failed in the report and is never shown as evidence.

## Two kinds of extract (tag every one)
- `direct_quote`: the text sits inside quotation marks (double, or single at a word boundary) in the source.
  These are the speaker's own words.
- `interview_note`: a bullet written by the interviewer (summary/paraphrase of what the speaker said).
- Determine the type **in code** (is the matched span inside quotation marks in the file?), not from the model.
- Both types must still match the file word for word.
- A quotation inside a verified note is found by code and stored in that record's `quotes` list with its own
  positions. It is highlighted inside its bullet, not listed or counted as a separate passage.

## Matching rule (state this rule in the verification report)
1. Normalise both the extract and the source the same way:
   - curly double quotes → `"`; curly single quotes / apostrophes → `'`
   - en/em dashes → `-`
   - collapse all whitespace and line breaks to a single space; trim ends
2. Then require an **exact, case-sensitive substring match**. No fuzzy matching.
3. Map the match back to **original** file character offsets (keep an offset map during normalisation) so highlighting is exact.
4. Ellipses (`...`) joining two separate passages are NOT allowed. The extractor must return one contiguous span per extract.
5. Nested quotes must work, e.g. CEO: `"Our current structure relies too much on 'one person at the top having the answer'"`.

## Extract record (JSON shape)
```json
{
  "theme_id": "decision_bottleneck",
  "text": "exact text from the file",
  "speaker": "President & CEO",
  "file": "ceo.txt",
  "heading": "STRUCTURE BARRIERS",
  "type": "direct_quote | interview_note",
  "verified": true,
  "start": 1234,
  "end": 1301,
  "source_text": "the file's own text at start:end",
  "reason": "one line from the model: why it supports the theme",
  "quotes": [{"text": "...", "start": 1250, "end": 1290, "type": "direct_quote"}],
  "short": false,
  "also_in": ["other_theme_id"],
  "failure_reason": null
}
```
Only `theme_id`, `text`, `file` and `reason` come from the model. Everything else is filled in by code.
`short` = under 4 words: never chosen as a theme's top extract. `also_in` = other themes citing the same passage.

## Theme rules
- Themes are proposed by the pipeline (`python run_pipeline.py --discover` writes `themes.json`), then reviewed
  and edited by a person. Normal runs only sort extracts into the fixed list in `themes.json`; they never invent themes.
- For each theme show: one-line statement, extract count, number of distinct speakers (e.g. "8 extracts, 4 of 5 speakers").
- A theme backed by only one speaker is flagged `single source`. Thin evidence should look thin.
- The matrix keeps ALL supporting extracts; the UI shows the top 1–2 first with "show all" to expand.

## Q&A rules
- Retrieve candidate extracts, answer only from them, and run every quoted extract through the same verifier.
- If no verified extract supports an answer, return exactly: `Not in the interviews.`
- Never use outside knowledge or the fact pack in Q&A answers (unless a later stage adds that explicitly).

## Stack (defaults; ask before changing)
- Python 3.11+
- Anthropic Python SDK for extraction and Q&A; API key from env var `ANTHROPIC_API_KEY` (never hard-code or commit it)
- `pytest` for tests
- Streamlit for the front end (matrix view, verification report, Q&A box), so it can be deployed as a shareable link
- Outputs written to `outputs/`: `extracts.json`, `verification_report.md` (and `.json`), `matrix.html`
- One command runs the whole pipeline end to end, e.g. `python run_pipeline.py`

## Submission requirements (design for these from the start)
- **Shareable link is ideal**; repo + video demo is acceptable. Target: Streamlit Community Cloud, with the API key in Streamlit secrets.
- The README must open with **one line** saying how to access and run it.
- The app must show the latest pipeline outputs on load, AND have a button to re-run the pipeline on the files live.
- The verification report headline uses this format:
  `N passages (X contain direct quotes) · N quotes and notes verified word-for-word · 0 failures`
  A passage is counted once however many themes cite it; a quote inside a bullet is not a new passage.
- `tests/must_find.json` (optional; the check is skipped if the file is missing) lists phrases every run must
  report as found or missing, with their themes.
- The full run should be fast enough to show in a 5-minute video demo. The demo shows: a pipeline run, the
  verification report, one question answered with quotes, and one question that returns `Not in the interviews.`

## Build in stages — STOP after each stage
Build only the current stage. When it's done, stop, summarise what was built and how to test it, and wait for me.

1. **Loader + verifier (no AI).** Load the five files, tag speaker/heading per line, write the normaliser and the
   verify function (pass/fail + original offsets + quote type). Tests first, starting with the CEO file and the nested-quote example above.
2. **Extraction.** LLM proposes themes + extracts as JSON; every extract is run through the verifier.
3. **Outputs.** Verification report + theme evidence matrix (HTML, highlighted quotes, links back to source position).
4. **Q&A.** Grounded answers with verified quotes, or `Not in the interviews.`
5. ~~Fact-pack link~~: **cut.**

## Working habits
- Save every prompt sent to the model in `prompts/` with a short note on why it changed (feeds the AI process log).
- Keep a short `NOTES.md` log of anything the AI got wrong and how it was caught.
- Prefer simple, readable code over clever code. I need to explain every part of it in a review.
- Don't add features outside the current stage.
