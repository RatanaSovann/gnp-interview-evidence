# Notes: what the AI got wrong, and how it was caught

## Stage 1: loader + verifier
- Source files were in the repo root, not `data/interviews/`. Copied (unchanged, byte-checked with `cmp`) into
  `data/interviews/` and `data/fact_pack/`. Originals left in place.
- The COO file contains a real ellipsis character (`prioritizing… too many`). The CLAUDE.md normalisation rules did not
  cover it, so a model writing `...` would have failed. Added `…` -> `...` to the normaliser.
- Single quotes in the notes are nested quotes or scare quotes (`'command and control'`), so only double quotes mark
  a `direct_quote`.

## Stage 2: extraction (first run, prompt `extraction_v1.md`, claude-opus-5-5, effort medium, 88 s)
- 148 extracted, 148 verified, 0 failures. Not because the checker is loose: the model copied whole bullets in
  146 of 148 cases, which makes exact copying easy. The verifier tests (stage 1) show it rejects case changes,
  paraphrase, ellipsis stitching, cross-bullet spans and wrong attribution.
- The model used 138 of the 163 bullets. "Every supporting extract" was read very broadly, so the big themes
  carry 16-24 extracts each.
- Bullets that mix interviewer text with a quotation (e.g. CEO: `... departments. "The Community team won't speak
  to the Early Childhood Education Team"`) were taken whole, so code tags them `interview_note`. The quoted words
  lose their `direct_quote` label. Open question for the prompt.
- Some extracts are one- or two-word bullets (`Writing`, `Smart people` under Head of Learning LIMITED SKILLS).
  They are real and verified, but thin.

## Stage 2, run 2 (prompt `extraction_v2.md`)
- Direct quotes were undercounted in run 1 for two reasons, both fixed:
  1. The verifier only counted double quotes. Now single-quoted passages also count ('command and control',
     'lean down'), with apostrophes inside words (don't, it's) ignored. Covered by new tests.
  2. The model took mixed bullets whole. v2 asks it to list the quoted passage as its own extract.
- Run 2: 159 extracted, 159 verified, 0 failures (15 direct quotes, 144 interview notes).

## Changes before stage 3 (review feedback)
1. Direct quotes are now pulled out by code: every quotation inside a verified extract becomes its own
   `direct_quote` record (`origin: "quote_in_extract"`), with positions from the file. Nested quotes inside a
   quotation are not split out a second time.
2. Each extract has a one-line `reason` (from the model) saying why it supports its theme. The verification
   failure message moved to `failure_reason`. Prompt `extraction_v3.md` asks for clearly supporting extracts only.
3. Refusal fallback removed. Model pinned to `claude-opus-5-5`; the model name returned by the API is recorded
   in `outputs/raw_model_response.json` (and `raw_discover_response.json`).
4. `heading` kept on every extract. Extracts under 4 words get `short: true` and must never be a theme's top extract.
5. Themes are fixed: `--discover` writes `themes.json` (id + statement) and stops; normal runs read it and
   can only use those ids (schema enum + code check). `--discover` will not overwrite an existing `themes.json`
   without `--force`, to protect hand edits.
6. A passage under more than one theme keeps a record in each, with `also_in` listing the other themes.
7. Counts: "N unique passages · N theme links · N failures (X direct quotes, Y interview notes)". X and Y count
   unique passages.
- Bug caught by a test while doing 6/7: the same quotation with and without its quote marks gave two spans
  (1135-1219 vs 1136-1218), so it counted as two passages and `also_in` missed the link. Fix: the verifier now
  stores every direct quote as the words between the marks.
- Run-2 outputs moved to `outputs/archive/` (old format; `--reuse-raw` can't read them).

## Stage 2, run 3: first normal run on the reviewed themes.json (extraction_v3.md, 41 s)
- `themes.json` replaced with the 10 reviewed themes (the discovered version is kept in `outputs/archive/themes_discovered_v1.json`).
- 70 unique passages · 70 theme links · 0 failures (8 direct quotes, 62 interview notes). Down from 147 passages
  in run 2: "clearly supporting only" worked. Every theme has 2+ speakers; no single-source themes.
- 0 passages in more than one theme. The model listed each passage once, even where a second theme clearly fits
  (e.g. COO "fail to make and communicate decisions" also fits slow decisions). Possible under-linking.
- Weak fits found by reading every extract (to review, not yet changed):
  - unclear_roles_and_handoffs: COO "until we know what shifting roles and duties looks like, people won't be
    aligned" is about the future change, not today's unclear roles.
  - skill_and_leadership_gaps: COO "We used to hire program experts with deep knowledge (Academia model)" is
    misleading alone; the next bullet says they shifted to generalists.
  - slow_centralised_decisions: COO "Our bureaucracy is a major time suck" is about bureaucracy in general, not
    decisions going up.
  - silos_and_weak_collaboration: HoOE "There are cliques — some by tenure, some by programs" is social, not structural.
  - networked_team_design_risks: CEO "Could lose the connection to our grantees" is a risk of the change in general,
    not of matrixed teams specifically.

## Stage 2, run 4 (extraction_v4.md, edited themes.json, 74 s)
- Themes: reworded slow_centralised_decisions and silos_and_weak_collaboration; networked_team_design_risks renamed
  to change_risks. Added must-find check (`tests/must_find.json`, `evidence/must_find.py`), reported every run and
  saved in `extracts.json`. A test confirms every must-find phrase really is in the files.
- 74 unique passages · 77 theme links · 0 failures (9 direct quotes, 65 interview notes). 3 passages in two themes
  (was 0). Must-find: 6 of 6 found.
- v4 fixed the run-3 weak fits: the "Academia model" bullet, the COO "until we know ... roles" bullet and the
  "Competing VPs" reason are gone; "cliques" and "lose connection to grantees" now fit the reworded themes.
- Still weak against the theme *statement* (to review):
  - slow_centralised_decisions: COO "Our bureaucracy is a major time suck" (bureaucracy in general, not escalation).
  - skill_and_leadership_gaps: statement is "hired and promoted for expertise", but 5 of 10 extracts are general
    skill gaps (CEO "NOT good at knowing how to move things", COO resource-planning quote, HoL coaching and
    diplomacy). The theme id fits them; the statement is narrower than the evidence.
  - grantee_experience: HoL "asking for more strategy support" and HoOE "Hard to build relationships" are grantee
    complaints but not "slow / inconsistent / one face".
- Not picked up anywhere: forward-looking communication bullets (CEO "Need to bring people along and communicate
  effectively", HoOE "How we communicate this — this is so crucial", PM "Not communicating well with staff —
  change management is going to be critical"). poor_internal_communication's statement is about current failures.
- Counting note: a code-pulled quote and the bullet it came from count as two extracts and two passages
  (e.g. CEO "Community team" bullet + its quote). Stage 3 should show the quote inside its bullet, not as extra evidence.

## Last theme round: run 5 (extraction_v5.md, 68 s)
- Reworded skill_and_leadership_gaps, poor_internal_communication and grantee_experience in themes.json.
- Counting: a quote inside a bullet is no longer its own record. It sits in the bullet's `quotes` list with its own
  positions, for highlighting in place. Headline is now
  "N passages (X contain direct quotes) · N quotes and notes verified word-for-word · N failures".
- Nothing hard-coded to GNP: the prompts named "GNP Foundation" and "five interviews" (now discover_themes_v2 /
  extraction_v5, generic), and the loader required "INTERVIEW NOTES" in the header (now only "... | speaker").
  New test runs the loader and verifier on a made-up interview with another speaker and no headings.
- must_find.json is optional (skipped, `must_find: null` in extracts.json, if missing). Stage 5 cut. CLAUDE.md updated.
- Result: 76 passages (9 contain direct quotes) · 79 quotes and notes verified word-for-word · 0 failures.
  Must-find 6/6. The rewording worked: all three forward-looking communication bullets are now picked up.
- Run-to-run variation with the same themes and prompt: overlap went 3 -> 1, and call_for_networked_teams lost
  HoOE "National should be working with Geographic", dropping from 3 to 2 speakers. Extraction is not deterministic;
  the saved raw response plus `--reuse-raw` is what makes a given result reproducible.

## Stage 3: outputs
- `evidence/report.py` writes `verification_report.md` / `.json`. It does not trust the run: `recheck()` runs every
  stored record through the verifier again against the current files and confirms positions, text, type and inner
  quotes. A test shows tampered positions or text are caught. Current run: 77 re-checked, 77 still match.
- The matching rule is one constant (`MATCHING_RULE` in `verifier.py`) printed in the report, so the report can't
  drift from the code.
- `evidence/matrix.py` writes `matrix.html` (self-contained). Only verified records; every highlight cut from the
  file by stored positions; top 1-2 per theme never `short`, quotes first, different speakers where possible;
  "show all" expands; every extract links to its line in a source section at the bottom.
- Looked at it in headless Chrome at 1280px and 375px. First 375px screenshot looked cut off; it was Chrome's
  minimum headless window width, not the page. Measured in a 375px iframe: scrollWidth 360, no sideways scroll.
  Did fix one real issue on the way: long source links and the index table were too wide on phones.
- `python run_pipeline.py --outputs-only` rebuilds the report and matrix from `outputs/extracts.json` (no model call).

## Stage 4: Q&A + Streamlit app
- `evidence/qa.py`: every note line is a candidate passage (163 lines; small enough to send all, so retrieval is
  "take every line"; a bigger corpus would rank and keep the top K). The model answers as points, each with quotes
  (passage id + exact text). Code verifies every quote with the same verifier; a point survives only if all its
  quotes verify. Nothing left, or `answerable: false` -> exactly "Not in the interviews."
- Tested live (`ask.py`): "Why are decisions slow?" -> 5 points, 10 quotes, all verified (16 s).
  "Annual grant budget?", "Capital of France?", and the near-miss "How many staff will be made redundant?"
  (notes mention 'lean down' and people being let go) -> "Not in the interviews." (~9 s each).
- Limitation to state in the review: the point sentences are written by the model. Only the quotes under them are
  verified. Example: "The CEO linked responsive funding to her own discretionary fund" is a fair reading of the
  quote, but the wording is the model's.
- `app.py` (Streamlit): saved outputs on load (matrix, report), re-run button (runs `run_pipeline.py`), Q&A tab.
  API key from env or Streamlit secrets. Checked in Chrome: loads, and a Q&A answer renders with highlighted quotes.
  The re-run button was not clicked in the browser (it would replace the reviewed run-5 outputs); it runs the same
  `python run_pipeline.py` that was tested from the command line.
- Headless Chrome screenshots of Streamlit came out blank (its live connection hadn't rendered); used a real
  Chrome tab instead. First page load took ~10 s.

## App: native Streamlit theme matrix
- "Theme matrix" tab rebuilt in native Streamlit (matrix.html stays a file output only). Grid = st.dataframe:
  theme titles × speakers, a dot where a speaker has an extract, "X of 5". Click a row or use the selectbox below
  to show one theme: statement, top 2 extracts (pick_top: never short, quotes first, different speakers), each
  with speaker, heading and a "Source" popover (file, line, chars, the line in context), then "Show all N extracts".
- Full interview text moved to a "Source files" tab (one sub-tab per speaker): cited lines shaded, every
  quotation highlighted. Streamlit tabs can't be linked to, so "Source" is a popover, not a jump link.
- Theme titles added to themes.json ("title"); the pipeline ignores the field, so no pipeline change.
  Short speaker names (CEO, COO, ...) live in data/speaker_labels.json, an optional display input, because
  hard-coding them in app.py would break the no-GNP-hard-coding rule. Missing file -> full names.
- The app re-checks extracts.json against the files on load (same recheck as the report) and shows only what passes.
- Headline appears once, at the top. The report tab drops the report file's own headline line when displayed.
- Bug caught in the browser: the popover said "Shaded = this extract" but the app CSS didn't style the shaded
  span. Fixed.

## App redesign: two tabs (Themes, Proof)
- Header is one line: "N themes from N interviews · every quote checked against the files · N failures".
  Failures = extracts that fail the load-time re-check (stored failures included). Headline counts, model name and
  timestamps moved to Proof.
- Themes tab: ask box first; the 3 best-supported themes as cards (ranked by speakers, then extracts; strength
  label Strong = all speakers, Moderate = 3-4, Thin = 1-2; best extract by pick_top, so never short); a heatmap of
  the other themes (one blue scale, count in cell, blank if 0, themes with no extracts dropped; click a row to
  open it); theme detail (selectbox, also set by a card's "See evidence" or a heatmap row click).
- Proof tab: verification report, then a boxed legend with real swatches, then the source files.
- Checked in Chrome: cards, heatmap, row click, card button, Proof legend and source shading all render.

## App: card evidence panel + theme tags on source lines
- "See evidence" on a top-3 card now opens a full-width panel directly under the cards (statement, top 2,
  "Show all N"). Same card again closes it (button reads "Hide evidence" while open); another card swaps it.
  Before, it set the theme detail far below, off screen, so the button looked broken.
- The lower theme detail now lists only the heatmap themes. Card themes and panel share one function (theme_evidence).
- Proof > source files: every cited line has a hover tooltip ("Supports: ...") and a small muted tag at the end
  of the line with the theme title(s), in themes.json order.
- Clicking a tag to jump to the Themes tab was skipped: Streamlit can't switch tabs from code, and HTML in
  st.markdown can't call Python.
- First browser click landed while the page was still loading and did nothing. That's a Streamlit load-time
  effect, not a bug; the second click opened the panel as expected.

- Themes tab: one-line key above the top 3 cards (yellow "Highlighted" sample = speaker's own words; plain text = interviewer's note). Shown once; the Proof tab keeps its own boxed legend.
- Themes tab: section label "Top 3 themes · ranked by how many people raised them" above the cards. The heatmap
  now shows all themes in the same ranked order, labelled "All themes · quotes per speaker" / "Darker = more
  quotes from that person."; top-3 rows carry "★ Top 3" and a light tint. Theme detail below covers every
  heatmap theme again (it defaults to the top-ranked one). Card-panel test now compares against that baseline.
- Wording note: heatmap counts are extracts (quotes and interviewer notes), labelled "quotes" at the user's request.

## Coverage table (report + Proof tab + header)
- evidence/report.py coverage(): per speaker, bullets in file / used / %, quotations in file / used / %, a total
  row, and the list of unused quotations (speaker, line). Totals come from the files by code (bullet = a "- "
  line after the header; quotation = the verifier's own outermost-quotation finder), so they don't change between
  runs. Used bullet = a verified extract lies on it; used quotation = a verified extract contains all of it.
- Header: "76 of 163 bullets used". The app computes it from the re-checked records with the same function.
- Current: 76 of 163 bullets (47%), 9 of 15 quotations (60%). 6 unused quotations, including the CEO's
  "command and control" and "I started 30 years ago as a controller..." - worth a look as possible missed evidence.
- Report rebuilt with `run_pipeline.py --outputs-only` (no model call). Test on a made-up interview checks totals
  don't depend on extracts.

## Re-run on the deployed app: passcode
- Hiding Re-run on the cloud app broke the CLAUDE.md requirement ("a button to re-run the pipeline on the files live"). Now: ALLOW_RERUN=true -> open (local); RERUN_PASSCODE set -> passcode needed (deployment, checked with hmac.compare_digest); neither -> shown but locked. Safe default: forgetting the passcode never opens it to everyone.
