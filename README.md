**Live app:** https://gnp-interview-evidence.streamlit.app · **Run locally:** `pip install -r requirements.txt` then `streamlit run app.py` (set `ANTHROPIC_API_KEY` to ask questions or re-run the pipeline).

# Interview evidence pipeline

A repeatable, verifiable evidence pipeline over interview notes. It turns a folder of interview files into:

- **A. Theme evidence matrix**: every theme with every supporting extract, verbatim, attributed to its speaker,
  traceable to file, heading and character position.
- **B. Verification report**: code checks every extract against its source file, e.g.
  `76 passages (9 contain direct quotes) · 79 quotes and notes verified word-for-word · 0 failures`.
- **C. Grounded Q&A**: an answer backed by verified quotes, or exactly `Not in the interviews.`

**The model is never the source of truth.** It only *proposes* themes, extracts and answers as JSON. Code finds
each extract in the file, records its exact position, decides whether it is a direct quote or an interviewer's
note, and anything that doesn't match word for word is reported as a failure and never shown as evidence.

## Commands

| Command | API key? | What it does |
|---|---|---|
| `streamlit run app.py` | only to ask / re-run | The app: **Themes** tab (ask box, top 3 themes, heatmap, evidence) and **Proof** tab (verification report, coverage, source files). |
| `python run_pipeline.py --discover` | yes | The model proposes themes into `themes.json`, then stops so a person can review and edit them. Refuses to overwrite an existing `themes.json` without `--force`. |
| `python run_pipeline.py` | yes | Full run: sorts evidence into the fixed themes, verifies every extract, writes `outputs/`. About a minute. |
| `python run_pipeline.py --reuse-raw` | no | Re-verifies the last saved model answer (no model call). |
| `python run_pipeline.py --outputs-only` | no | Rebuilds the report and matrix from `outputs/extracts.json`. |
| `python ask.py "question"` | yes | One grounded answer in the terminal; logged to `outputs/qa_log.jsonl`. |
| `python -m pytest` | no | All tests. They use made-up interviews and fake model output; nothing calls the API. |

Set the key with `export ANTHROPIC_API_KEY=...` (PowerShell: `$env:ANTHROPIC_API_KEY="..."`), or in
`.streamlit/secrets.toml` when deployed. Never commit it.

## How an extract is verified

1. Normalise the extract and the file the same way: curly quotes → straight, en/em dashes → `-`, whitespace runs
   → one space.
2. Require an **exact, case-sensitive substring match** inside one line (one bullet). No fuzzy matching, and no
   `...` joining two passages.
3. Map the match back to the file's original character positions. All highlighting is cut from the file at those
   positions, never from model text.
4. The type is decided in code: `direct_quote` if the text sits inside quotation marks in the file, otherwise
   `interview_note`. Quotations inside a note are found by code and highlighted within it.

The report and the app re-check every stored extract against the files each time they are built or loaded.

## Inputs

- `data/interviews/*.txt`: one file per interviewee. Line 1 ends with `| Speaker`; ALL-CAPS lines are headings;
  notes are `- ` bullets. Nothing in the code is specific to one client.
- `themes.json`: the fixed theme list (`id`, `title`, `statement`), proposed by `--discover` and edited by hand.
- `prompts/`: every prompt sent to the model, with a log of why each version changed (`prompts/README.md`).
- `tests/must_find.json` (optional): phrases every run must report as found or missing.
- `data/speaker_labels.json` (optional): short speaker names for the app.

**Adding an interview:** drop the `.txt` file into `data/interviews/`. The app shows it on the next page load
(source files, coverage, Q&A). Run `python run_pipeline.py` to sort its evidence into the themes.

## Outputs (`outputs/`)

`extracts.json` (every verified record), `verification_report.md` / `.json`, `matrix.html` (standalone matrix),
`raw_model_response.json` and `raw_discover_response.json` (the model's untouched answers), `qa_log.jsonl`.

## Code

| File | Role |
|---|---|
| `evidence/loader.py` | Reads the files; tags every line with speaker, heading and character offsets. |
| `evidence/verifier.py` | Normaliser, exact matcher, offset mapping, quote detection. |
| `evidence/extract.py` | Prompts, model calls (Anthropic SDK, `claude-opus-5-5`), extract records. |
| `evidence/report.py` | Re-check, counts, coverage, verification report. |
| `evidence/matrix.py` | HTML matrix and highlighting. |
| `evidence/qa.py` | Grounded Q&A. |
| `evidence/must_find.py` | Must-find check. |

## Deploying (Streamlit Community Cloud)

Point a new app at this repo with `app.py` as the entry file (Python 3.12), and add `ANTHROPIC_API_KEY` under the
app's Secrets so the Ask box works. The committed `outputs/` are what the app shows on load.

The **Re-run** button starts a full model run on your key, so it is locked unless you set it up:

| Setting (environment or Streamlit secrets) | Re-run button |
|---|---|
| `ALLOW_RERUN = true` | Works for anyone with the app. Use locally (`.streamlit/secrets.toml`, git-ignored). |
| `RERUN_PASSCODE = "..."` | Works only with the passcode. Use on the public deployment; give the passcode to reviewers. |
| neither | Shown but locked. |

A re-run on the deployed app is lost when the app restarts. To update the results it shows on load, run
`python run_pipeline.py` locally and commit `outputs/`.

## Process log

`NOTES.md` records what the AI got wrong at each stage and how it was caught; `prompts/README.md` records every
prompt change and why.
