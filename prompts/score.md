{{ABOUT}}

Task: judge candidate pages for whether they are worth going back to.

Candidates with role "feed" are stories on today's Hacker News front page that the owner has not visited: judge whether they are worth reading now, not whether they are worth returning to. For those, "finished" is "unknown".

Goals are in goals.json. Candidates are in {{BATCH}} (JSON lines: id, title, url, kind, theme, tags, first/last seen as unix seconds, visits, fg_s = foreground seconds where 0 often means unknown, eng, and for some a text extract, word count, author).

Output {{OUT}}: one JSON line per candidate:
{"id", "substance": "deep"|"solid"|"thin"|"ephemeral", "return": "read"|"watch"|"try"|"reference"|"follow"|"none", "goal": a goal id or null, "novelty": "new"|"known"|"unchecked", "known_page": the matching Obsidian page path or null, "finished": "likely"|"unlikely"|"unknown", "hook": one line of at most 20 words on what going back would give}
- substance: deep = idea-dense, worth an unhurried hour (a long essay, a talk, a paper, a substantial repo or doc); solid = a useful explainer or reference; thin = a short post or take, a product page, a listing; ephemeral = news, feed, drama, a tool or login page. X posts are thin unless the text shows a real argument.
- return: what going back means; none for thin or ephemeral.
- goal: only when it would clearly move that goal forward.
- novelty: for deep or solid items, compare the candidate with its note_matches from Obsidian. Mark it "known" only if a match covers the same work or idea, and copy its page path into known_page. Use "new" for broad overlap or no matches. Use "unchecked" for thin or ephemeral items and null for known_page unless known.
- finished: a page of N words takes about N/230 minutes; a talk usually 30-60. "unlikely" if the time spent is far below what the item needs.
