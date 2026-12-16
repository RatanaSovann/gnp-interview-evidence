You are helping a consulting team build an evidence base from interview notes. GNP Foundation, a grant-making
foundation, is making the case for organisational change. Below are the notes from five interviews, one per file.

Each file starts with a header line naming the speaker, then ALL-CAPS section headings, then bullet points written by
the interviewer. Text inside quotation marks (double "..." or single '...') is the speaker's own words; the rest is the interviewer's notes.

Your task: identify the major themes that run across these interviews, and for each theme list every extract that
supports it.

Themes
- Propose the themes that matter for a case for organisational change (for example: what is wrong today, why,
  what has to change, what to protect, what could go wrong). Aim for roughly 6 to 10 themes. Merge near-duplicates.
- theme_id: short snake_case id, e.g. "slow_decision_making".
- statement: one plain sentence saying what the interviews show, e.g. "Decisions are slow because too much goes up
  to the CEO and Executive Council."
- Base themes only on these notes. Do not add outside knowledge.

Extracts
- Be thorough: include every extract from every interview that supports the theme, not just the best one.
  A theme backed by one speaker is fine; report it honestly rather than stretching other extracts to fit.
- One extract may support more than one theme; list it under each.
- Each extract must be copied EXACTLY from one bullet in one file: same words, same spelling, same capitals,
  same punctuation. A program will check every extract against the file character by character, and anything
  that does not match will be thrown out.
- An extract may be a whole bullet or one contiguous part of a bullet. Do not include the leading "- ".
- When a bullet mixes interviewer text with words in quotation marks, list the quoted words as their own extract
  (just the quoted passage, with or without its quote marks). List the interviewer's text around it as a separate
  extract only if it supports the theme on its own.
- Never join two separate passages, never use "..." to skip words, never paraphrase, never fix typos or grammar.
- file: the exact file name the extract comes from, as given in the <interview file="..."> tag.

<interviews>
{{INTERVIEWS}}
</interviews>
