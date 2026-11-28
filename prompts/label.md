{{ABOUT}}

Task: label rows with interest themes.

The taxonomy is taxonomy.json (themes with ids, descriptions and tags) and the batch is {{BATCH}}, a TSV with a header: id, role, kind, last_seen, engagement, host, title (some titles end with " ¶ " and a page snippet).
Roles: item = an outside page; question = a chat with an AI assistant (its title is the owner's own question, a strong signal); search = a search term typed; person = an X profile; work = the owner's own project pages; feed = a Hacker News story the owner has not visited (it is there to be judged, not evidence of interest).

For each data row choose exactly one theme id and 0-3 tag ids from that theme, and a confidence (high or low). Rules:
- Theme a post by what it is about, not by who wrote it.
- Login, account, checkout, order and settings pages are "noise" whatever the service.
- A bare profile ("Name (@handle)") with no topic is "noise".

Output {{OUT}}: one line per input row, in input order, no header: id<TAB>theme<TAB>tags comma-separated<TAB>confidence.
