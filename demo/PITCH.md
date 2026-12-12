# Pitch + live demo: the "Decoded" page (owner: Z)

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

## Live turnout (15 s, on the "Today's runoff" tab: open with this)

Point at the **LIVE** badge: "This is Travis County's own turnout feed, refreshing every two minutes."
Read the big number, then the dots: "Out of every 100 registered voters, about 5 have voted. **About
1 in 21 people is deciding these seats for everyone.**" Hover the hour-by-hour chart: "and here's
today, hour by hour." Source: Travis County Elections' unofficial turnout widget
(updates.electionlink.net/widgets/travistx/2026-12-12/). It covers the whole county runoff, including
Pflugerville and Manor, so don't call it "Austin-only". If the county site is down, the panel shows the
last saved snapshot and says so.

## Decoded page, live (60 s): `Decoded` tab in the top nav

1. **"Why this is hard" box.** "We measured it: the official wording reads at **grade 20**. That's
   past a college degree. Our plain English reads at **grade 10**. The longest single sentence on
   the ballot is **101 words**."
2. **Tweet card on Prop B.** Read it out loud. It gets the laugh *and* says what the measure does. "If
   the ballot were written like a post, people would read it. The joke is only ever about the
   wording, never about the measure."
3. **Click Español, then العربية.** The whole page flips, including the ballot wording and YES/NO,
   and Arabic goes right-to-left. "Spanish, Chinese, Arabic, Vietnamese: the City's own top-priority
   languages. The county prints two."
4. **Toggle Personalize → pick "Parks, libraries".** Matching measures jump to the top with *why* they
   matter to you. "Tell it what you care about; it never tells you how to vote."
5. **Scroll to "What leaders are saying"** on **Prop I** (the audit measure, the most contested): Save
   Austin Now and Bill Aleshire for it; Council Member Fuentes, Greg Casar, Mayor Watson and the
   "Don't DOGE Our Austin" campaign against, each with their actual quote. "That's a count of on-record
   statements, both sides, not a poll. And a vote to put something on the ballot doesn't count as a
   position: on Props A and B the Mayor shows as *mixed*, because he praised the projects but
   questioned the timing."
6. **"In the news":** real headlines, a framing label, and each outlet's rating from Media Bias/Fact Check,
   linked. "We show you the lean; we don't pick a side."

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
