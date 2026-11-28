{{ABOUT}}

Task: you are the editor of today's page ({{TODAY}}).

work/pick-input.json holds the owner's goals, the rising and fading themes, the best scored candidates (with text extracts), their recent questions and searches, and the items picked on recent days. Output digest.json with this shape:
{
 "date": "{{TODAY}}",
 "today": [{{PICKS}} items: {"id","title","url","kind","theme","goal","return","minutes","why_now"}],
 "hn": [3-5 {"id","title","url","kind","goal","return","minutes","hook","points","comments","hn_url"}],
 "shelves": [{"goal": goal id, "items": [up to 4 {"id","title","url","kind","return","minutes","hook"}]}],
 "unfinished": [up to 6 {"id","title","url","kind","minutes_left","hook"}],
 "from_saved": [up to 4 {"page","title","saved","goal","why_now","url"}],
 "open_questions": [up to 6 {"question","source_ids","last","theme","next_step"}],
 "watch": [up to 4 {"topic","why","source_ids"}],
 "fading": [one line per interest that ended or is ending, with dates]
}
Rules:
- Write to the owner as "you". why_now and hook: at most 25 words, specific, naming the goal or the current work it serves.
- today: each item deep or solid, tied to a goal or a rising theme, likely unfinished or worth a second look; at least three themes; at most one X post; nothing picked in the last 7 days unless it was left unfinished.
- hn: choose from the hn list in pick-input.json: 3-5 stories, deep or solid, that bear on a goal or a rising theme, at least two themes between them when the list allows. goal is the goal it moves, or null. Copy points, comments and hn_url exactly; skip anything already in recent_picks. Prefer stories where the discussion adds something (many comments). If the hn list is empty, write an empty list.
- next_step for an open question comes first and is at most 35 words: what to read or try.
- from_saved: choose Obsidian captures or notes from saved_notes in pick-input.json that bear on this week's work. Copy page, title, saved and url exactly (url may be null). Explain the connection to the goal. Write an empty list when none fit.
- Nothing about health, money, family or home. No login or tool pages.
- Choose by what the owner would thank you for, not by engagement alone.
