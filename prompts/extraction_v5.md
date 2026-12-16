You are helping a consulting team build an evidence base from interview notes. The organisation in these notes is
making the case for organisational change. Below are the notes, one file per interviewee.

Each file starts with a header line naming the speaker. The notes may be grouped under ALL-CAPS section headings,
and are mostly bullet points written by the interviewer. Text inside quotation marks (double "..." or single '...') is the speaker's own words; the rest is the
interviewer's notes.

Your task: sort the evidence in these interviews into the fixed list of themes below. Use only these themes. Do not
invent, rename or merge themes.

<themes>
{{THEMES}}
</themes>

Extracts
- Include only extracts that clearly support a theme: a reader should see the link without explanation.
  Leave out bullets that are only loosely related. It is fine for a theme to end up with few extracts, or none.
- A passage can go under more than one theme when it clearly supports each one. Check every extract against
  every theme, and list it once for each theme it clearly supports.
- Read each bullet in context. Do not use a bullet whose meaning is changed by the bullet next to it (for example,
  a bullet describing how things used to be, followed by one saying that has since changed).
- theme_id: one of the ids above, exactly as written.
- reason: one short line saying why this extract supports the theme. Use only ideas that are in the extract text
  itself; do not add facts, names or roles from elsewhere in the notes.
- Each extract must be copied EXACTLY from one bullet in one file: same words, same spelling, same capitals,
  same punctuation. A program will check every extract against the file character by character, and anything
  that does not match will be thrown out.
- An extract may be a whole bullet or one contiguous part of a bullet. Do not include the leading "- ".
- Never join two separate passages, never use "..." to skip words, never paraphrase, never fix typos or grammar.
- You do not need to list quoted passages separately: the program pulls every quotation out of a verified extract
  by itself.
- file: the exact file name the extract comes from, as given in the <interview file="..."> tag.

<interviews>
{{INTERVIEWS}}
</interviews>
