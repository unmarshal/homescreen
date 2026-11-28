{{ABOUT}}

Task: suggest the owner's current goals for learning and understanding.

Inputs: theme_stats.json (weekly signal per theme, oldest first; weight the last 2-3 weeks), work/pick-input.json (recent questions, searches and recently edited Obsidian notes) and goals.json (the current goals). Use the dates in recent_notes to judge whether they describe current work.
Output goals.suggested.json: {"goals": [4-8 {"id","title" (at most 5 words),"statement" (first person),"themes": [theme ids],"evidence": [one short line per signal],"confidence": "high"|"moderate"|"low"}], "changes": [one line per goal added, dropped or reworded compared with goals.json]}.
Keep the ids of goals that still hold, so their shelves carry over.
