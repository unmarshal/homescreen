{{ABOUT}}

Task: {{MODE_TASK}}

work/sample.tsv is a sample of the owner's browsing: a header, then one row per page, search or AI-chat question, with role, kind, host, last_seen, engagement and title. Roles: item = an outside page; question = the owner's own question to an AI assistant (the strongest signal of what they care about); search = a term they typed; person = an X profile; work = their own project pages. Engagement is higher for pages they spent time on or came back to. The sample is deduplicated by title, so one row does not mean one visit. {{MODE_INPUT}}

Output taxonomy.proposed.json:
{
 "themes": [{"id", "name", "area", "description", "tags": [{"id", "name"}]}],
 "observations": [3-8 lines on the shape of these interests that a reader of the labels should know: bursts, one project that dominates, things that look alike but are not],
 "excluded_from_candidates": [theme ids never recommended: the owner's own work, and anything that is not reading material]
}
Rules:
- 15 to 35 themes. A theme is an interest someone would name ("home networking", "Rust", "local elections"), narrow enough that its weekly rise and fall means something, broad enough to hold at least about 1% of the sample. Merge anything smaller into its nearest theme.
- id: lowercase words joined by hyphens, at most 30 characters. name: at most 4 words. area: one of work, learning, hobby, faith, politics-civic, news-culture, life-admin, shopping, noise. The owner hides whole areas from the page, so an area must mean exactly this: life-admin is only the owner's own money, health, family, home and paperwork (concerts, travel plans or productivity tools are hobby or learning); shopping is buying things; noise is navigation and accounts.
- description: one to three sentences saying what belongs and, where two themes are close, what goes to the other one. A labeller sees only this.
- tags: 3 to 10 per theme, ids unique within the theme: the sub-topics that recur.
- These five themes must exist with exactly these ids, even if small, because the page hides them: noise (logins, settings, checkouts, bare profiles, navigation), shopping, household-finance (banking, bills, taxes, insurance, the owner's own money), health-habits (the owner's own health, fitness, diet), family-home (family, children, house and home).
- Nothing in names, descriptions or observations should be more personal than it needs to be to label well.
{{MODE_RULES}}
