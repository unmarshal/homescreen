{{ABOUT}}

Task: review and fix today's page before it is published.

digest.json is the editor's page and work/pick-input.json what it chose from. Check every entry in today, shelves, unfinished and hn:
- Would the owner be glad to be sent to this today, or is it filler, stale, already finished, already read, or from an interest that has ended?
- Is the why_now or hook true of the candidate named by its id, with the right goal and dates? Is the item deep or solid, and are the minutes sane?
- Is anything about health, money, family or home, or a login or tool page?
Check from_saved against saved_notes. Keep only notes relevant to the goal and copy their page, title, saved and url exactly.
Replace what fails with a better candidate from pick-input.json (its candidates, or its hn list for the hn section), and output the whole corrected digest.json. For today, shelves, unfinished and hn, copy the exact candidate id and keep the editorial fields. Omit title, url, kind, theme, points, comments and hn_url from those picks. Homescreen fills in those fields from the selected ids.
