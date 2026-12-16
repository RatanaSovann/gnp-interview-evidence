# Verification report

**76 passages (9 contain direct quotes) · 79 quotes and notes verified word-for-word · 0 failures**

Model `claude-opus-5-5` · prompt `extraction_v5.md` · extracted 2026-12-16T13:20:01+00:00 · report built 2026-12-16T21:34:08+00:00

## How every extract is checked

1. Normalise the extract and the source file the same way: curly double quotes become ", curly single quotes and apostrophes become ', en and em dashes become -, the ellipsis character … becomes ..., and every run of whitespace (spaces, tabs, line breaks) becomes one space, with the ends trimmed.
2. Require an exact, case-sensitive substring match. No fuzzy matching.
3. Map the match back to the original file's character positions; highlighting uses those positions.
4. The match must sit inside one line (one bullet). An extract that joins two passages, with "..." or by running across bullets, fails.
5. Quote type is decided from the file, not by the model: direct_quote if the whole match sits inside one pair of quotation marks (double, or single at a word boundary, so apostrophes in don't or it's do not count); otherwise interview_note. A quotation inside a note is recorded with its own positions.

When this report was built, every stored extract was checked again against the source files: 77 re-checked, 77 still match, 0 no longer match.

## Counts

| What | Count |
|---|---:|
| Passages (each counted once, however many themes cite it) | 76 |
| &nbsp;&nbsp;that are direct quotes | 6 |
| &nbsp;&nbsp;interview notes containing a quotation | 3 |
| Quotations inside notes (highlighted in their bullet, not separate passages) | 3 |
| Quotes and notes verified word for word | 79 |
| Theme links (passage × theme) | 77 |
| Passages in more than one theme | 1 |
| Failures | 0 |

## By speaker

| Speaker | File | Passages | Contain direct quotes |
|---|---|---:|---:|
| President & CEO | `interview_1_President_and_CEO.txt` | 18 | 3 |
| Chief Operating Officer | `interview_2_Chief_Operating_Officer.txt` | 13 | 2 |
| Head of Learning | `interview_3_Head_of_Learning.txt` | 16 | 2 |
| Head of Org Effectiveness | `interview_4_Head_of_Org_Effectiveness.txt` | 11 | 0 |
| Project Manager | `interview_5_Project_Manager.txt` | 18 | 2 |

## Coverage

How much of each file the themes use. The file totals are counted by code from the source files, so they are the same on every run. A bullet is a line starting with "- "; it is used if a verified extract in any theme lies on it. A quotation is the text inside one pair of quotation marks; it is used if a verified extract contains all of it.

| Speaker | Bullets in file | Used as evidence | % used | Quotations in file | Quotations used | % used |
|---|---:|---:|---:|---:|---:|---:|
| President & CEO | 35 | 18 | 51% | 6 | 3 | 50% |
| Chief Operating Officer | 30 | 13 | 43% | 4 | 2 | 50% |
| Head of Learning | 36 | 16 | 44% | 3 | 2 | 67% |
| Head of Org Effectiveness | 29 | 11 | 38% | 0 | 0 | – |
| Project Manager | 33 | 18 | 55% | 2 | 2 | 100% |
| **Total** | 163 | 76 | 47% | 15 | 9 | 60% |

### Quotations not used in any theme

| Speaker | Line | Quotation |
|---|---:|---|
| President & CEO | 7 | I started 30 years ago as a controller, so a lot of the bureaucracy is my responsibility |
| President & CEO | 14 | My President's Discretionary Fund |
| President & CEO | 22 | command and control |
| Chief Operating Officer | 10 | braided efforts to execute |
| Chief Operating Officer | 14 | How do we show up to our grantees to drive systemic change? |
| Head of Learning | 28 | How does the Foundation show up in these communities? |

## Failures

None. Every proposed extract matched its source file word for word.

## Must-find check

6 of 6 found.

| Phrase | Result | Themes |
|---|---|---|
| one person at the top having the answer | found | slow_centralised_decisions |
| The Community team won't speak to the Early Childhood Education Team | found | silos_and_weak_collaboration |
| very resistant to change | found | resistance_and_change_readiness |
| a lot of back and forth before we can make a decision | found | slow_centralised_decisions |
| the rumor mill starts | found | poor_internal_communication |
| Health would show up in New Mexico | found | silos_and_weak_collaboration |
