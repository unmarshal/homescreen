{{ABOUT}}

Task: review and fix today's page before it is published.

digest.json is the editor's page and work/pick-input.json what it chose from. Check every entry in today, shelves, unfinished and hn:
- Would the owner be glad to be sent to this today, or is it filler, stale, already finished, already read, or from an interest that has ended?
- Is it real: the URL and title match the candidate, the why_now or hook is true (goal and dates right), it is really deep or solid, the minutes are sane?
- Is anything about health, money, family or home, or a login or tool page?
Check from_saved against saved_notes. Keep only notes relevant to the goal and copy their page, title, saved and url exactly.
Replace what fails with a better candidate from pick-input.json (its candidates, or its hn list for the hn section), and output the whole corrected digest.json, same shape and rules.
