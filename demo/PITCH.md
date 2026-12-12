# Pitch + live demo: language, "Decoded, for you" and live turnout (owner: Z)

Adds to `demo/DEMO.md`. Every number below has a source; say them exactly as written.

## The hook (say this first, 15 s)

> "Polls are open right now. Today is Austin's council runoff, and runoffs are where turnout goes
> to die. In the last one, **just 8,598 people voted, 73% fewer than in November.**
> And when you get there, this is what the ballot says…"
> *(show Prop C's official wording: one sentence, 101 words)*
> "…The Texas Supreme Court has ordered Austin to rewrite its own ballot language because it misled
> voters, and just last month Prop J's election was challenged in court *over its ballot language*. And if English isn't your first language? **About 1 in 10 Austinites likely
> prefers Spanish, the city speaks 80+ languages, and the county prints ballots in two.**"

Sources, if a judge asks:
| Claim | Source |
|---|---|
| 8,598 voted in the 2024 runoff, 73% fewer than in the general | [Austin Chronicle, Dec 20 2024](https://www.austinchronicle.com/news/2024-12-20/mike-siegel-prevails-over-gary-bledsoe-in-low-turnout-runoff/) |
| "a lot of people are unaware that there is a December runoff" | [Community Impact, 2020](https://communityimpact.com/central-austin/election/hand-to-hand-combat-campaigns-battling-in-austin-city-council-runoffs-switch-gears-as-december-election-nears/) |
| Texas Supreme Court ordered Austin's 2021 Prop A ballot language rewritten (and 2021 Prop B) | [KUT, Sep 1 2021](https://www.kut.org/crime-justice/2021-09-01/texas-supreme-court-orders-austin-city-council-to-change-ballot-language-for-police-staffing-measure) |
| Prop J election "challenged over ballot language" (Nov 2026) | [Austin American-Statesman, Nov 20 2026](https://www.statesman.com/news/courts/article/austin-proposition-j-election-lawsuit-22541861.php) |
| "a very packed, very wordy ballot" (Nov 2026) | [KUT, Oct 14 2026](https://www.kut.org/text/austin/2026-10-14/travis-county-tx-election-early-voting-guide) |
| "1 in 10 members of the public is likely to use Spanish"; "more than 80 languages" | [City of Austin Language Access Plan, 2024](https://services.austintexas.gov/edims/document.cfm?id=439733) |
| People who speak English "less than very well": Spanish 62,261 · Chinese 4,381 · Arabic 4,167 · Vietnamese 3,875 (ACS 2021) | same City plan |
| Travis County ballots are "furnished to voters in English and Spanish" | [Travis County election order](https://votetravis.gov/wp-content/uploads/Order-Regarding-Constitutional-Amendment-Election.pdf) |
| ~30% of Austinites speak a language other than English at home | Census QuickFacts (29.8%, ACS 2019-23). **Check live before quoting.** |

## Demo flow (90 s)

1. **Language, any page (10 s).** Top right of every page: click **Español**, then **العربية**. The
   whole app switches, including the ballot wording, YES/NO, and every candidate position, and Arabic
   goes right-to-left. "Spanish, Chinese, Arabic, Vietnamese: the City's own top-priority languages.
   The county prints two." Switch back to English.
2. **Your ballot (10 s).** It opens on today's runoff. Point at the blue box: "Looking for the
   propositions?" and click **Show the propositions**. Open Prop C: read the official wording (one
   101-word sentence), then the plain-English column next to it.
3. **For you (40 s).** Click **For you** in the top nav (or the "Make it about you" link on Home or Your
   ballot). Live turnout sits at the top; the propositions tab is open right under the summary. Fill in "About you" live, one click at a time, and point at the
   summary card right under it each time:
   - **District 5** → "On your ballot today: Alter vs. Weinberg."
   - **I own** ($450,000) → "Prop A costs this home up to **$36.63 a year**, Prop B **$4.95**." That's the
     City's own per-$100,000 figure, scaled, with the source linked.
   - **Taxes** → "3 of 10 propositions touch your topic": the tab now reads "Propositions on your
     topics (3 of 10)", each with what it does, YES/NO, and your cost. Click the **Your race today** tab:
     only each candidate's taxes position. "Tell it what you care about; it never tells you how to vote."
   - **"Stays on this page and is never saved."**
4. **What leaders are saying + In the news (15 s).** Still in District 5: four on-record backers per
   candidate, each with the quote, then real headlines with each outlet's MBFC/AllSides rating. "A
   count of statements, not a poll. We show you the lean; we don't pick a side." On Prop I (the audit
   measure) both sides are on record; on Props A and B the Mayor shows as *mixed*, because a vote to put
   something on the ballot doesn't count as a position.
5. **Tweet card (5 s).** Read Prop A's out loud. It gets the laugh *and* says what the measure does. "The
   joke is only ever about the wording, never about the measure."
6. **Live turnout (15 s, end on this).** Scroll back to the top of For you. Point at the **LIVE**
   badge: "Travis County's own turnout feed, refreshing every two minutes." Read the big number, then the
   dots: "Out of every 100 registered voters, about 5 have voted. **About 1 in 21 people is deciding
   these seats for everyone.** Polls close at 7."

Turnout notes: it's Travis County Elections' unofficial widget
(updates.electionlink.net/widgets/travistx/2026-12-12/), read directly by our code, not by Tavily or
Claude. It covers the whole county runoff, including Pflugerville and Manor, so don't call it
"Austin-only". If the county site is down, the panel shows the last saved snapshot and says so.

## The live Claude + Tavily moment (10 s, required)

In a terminal next to the app:
```bash
uv run python -m demo.decoder_extras --headlines-only --only prop-b
```
It takes about 7 seconds. Tavily searches 13 local outlets, Claude reads each headline's framing, and the
page updates on refresh. Fallback: the cached version is already on screen.

Full rebuild for one measure (about 70 s, too slow for stage, but good for Q&A):
`uv run python -m demo.decoder_extras --only prop-b`

## Judge Q&A for this page

- **"What is Tavily actually doing?"** Finding and reading the sources: the City's fiscal notes (where the
  $8.14 per $100,000 comes from), ordinances, candidate questionnaires, campaign sites and local news,
  76+ pages so far. It returns each page's full text, which is what lets our code check every quote word
  for word. Open "How we decoded this" on any item to see every search, page and quote check.
- **"Is the turnout from Tavily?"** No: it's the county's official live feed, read directly. Tavily and
  Claude do the decoding; the feed shows how few people are deciding today.
- **"What happens to my address?"** It goes to the U.S. Census geocoder to get map coordinates, which we
  match against the City's council district map. We don't store it anywhere (only in memory, for the session).

- **"Is the humor neutral?"** The prompt allows jokes only about the *wording*. Facts come only from the
  already-verified record. No hints about which vote is better, no results.
- **"Where do the outlet leanings come from?"** Media Bias/Fact Check, one rater for every outlet that
  has a page (AllSides only where MBFC has none), saved in `demo/outlet_ratings.json` with links.
  Never inferred by AI.
- **"Isn't 'sentiment' editorializing?"** Stance is what the person said on the record, with the quote
  and a link. Framing labels are Claude's read of the headline wording and are labeled that way.
  Most come out "neutral", which is honest.
- **"Are the translations official?"** No. They're labeled courtesy translations that point to votetravis.gov.
  Claude translates only the verified English, keeping every number and name.
- **"How do you know the quotes are real?"** Code checks every leader quote and fine-print quote against
  the page Tavily fetched. Anything that doesn't match is dropped before it reaches the page.
  (0 dropped across all 10 props this run.)
