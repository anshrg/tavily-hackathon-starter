# Austin Ballot Decoder: pitch & demo (owner: D)

Judging: **local impact (tie-breaker) · it works · real Claude + Tavily · demo clarity**, each scored 1–5.

## Submission blurb (paste into the form)

> **Austin Ballot Decoder** (City Hall Decoded track) turns any Austin ballot into plain English,
> with every claim cited and its source quote checked word for word. Today is Austin's council
> runoff in Districts 1, 3 and 5. Runoffs get little coverage, and many voters don't know they have
> one. Pick an election and the app shows each race with the candidates' positions side by side
> on the same five Austin issues, plus every proposition: the official ballot wording, a
> plain-English version, and what a YES or NO vote actually does. Tavily finds and reads official
> City and County documents and local reporting. Claude explains them using only those sources and
> quotes them; we then verify each quote against the fetched page and drop anything that doesn't
> match. If no source says it, the app says "not found" rather than guessing. It never ranks or
> recommends.
> Built with Claude (Opus 5.5) + Tavily search/extract, Python, Streamlit.

## 2-minute demo script

**0:00 – Problem (15s)**
"Polls are open right now: today is Austin's council runoff in Districts 1, 3 and 5. Runoffs get
little coverage and many people don't know they have one. And the ballot itself reads like this:"
→ show Prop A's official wording ("THIS IS A TAX INCREASE; the issuance of bonds in the amount of $260,000,000…").

**0:15 – Today's ballot (45s)**
- Start on the **landing page** (Lady Bird Lake photo): "Today: City of Austin Council Runoff · polls open".
- Type `5800 Manchaca Rd, Austin, TX 78745` → **Show my ballot** → straight to your District 5 race.
  Point at the green "Voting today?" box: hours, any polling site, and what ID to bring.
- On the ballot page, change the address: Then try City Hall, `301 W 2nd St, Austin, TX 78701` → "District 9 has no council
  race on this ballot" (useful: most Austinites don't have a runoff today).
  Other demo addresses: D1 `1100 E 7th St, Austin, TX 78702` · D3 `2400 E Cesar Chavez St, Austin, TX 78702`.
- Scroll one race (D3 or D5): two candidates side by side on the *same* five issues. Point at one
  "Not found in public sources" cell: "If we can't source it, we say so. We never guess."
- Click a **Sources** link, then the **Quotes** button: "Every claim links to the exact sentence it came from."

**1:00 – A proposition, decoded (30s)**
- Switch to **Nov 3, 2026 General**: the "On this ballot" contents box lists all 10. Click Prop A: official wording on the left, plain English on the right.
- Read **YES means / NO means** and **Cost** ("about $8.14 a year on a $100k home"), and open the
  Quotes: "That's quoted from the City's own election order."

**1:30 – How it works, and why you can trust it (25s)**
- "Tavily searches official City and County sites and local news, and reads the full pages.
  Claude explains them using only those pages and has to quote them. Then our code checks every
  quote against the page we fetched and drops anything that doesn't match. Finally, a second Claude
  pass acts as a fact-checker and removes any sentence its own quotes don't back up."
- (Optional, if there's time) run `uv run python -m pipeline.propositions --only prop-b` live:
  the terminal shows the sources it searches, and in about 30 seconds the field counts come back.

**1:55 – Close (5s)**
"It works for any Austin election: next May's ballot is one command away. Neutral, cited, plain English."

## Before going on stage (checklist)
- [ ] `git pull`, then `uv run streamlit run app.py`. Open it **before** the demo and leave the tab ready.
- [ ] The runoff races show candidate records (needs A's data in `cache/2026-12-12-runoff/candidates/`).
- [ ] Browser zoom at 125–150% so the judges can read it; close other tabs.
- [ ] No API keys visible anywhere (terminal, `.env`, screen share).
- [ ] Backup: if the live run hangs, skip it. All demo data is already saved and loads offline.
- [ ] Rehearse twice with a timer. One person talks, one person drives the screen.

## Likely judge questions
- **"How do you stay neutral?"** Every candidate gets the same questions, the same source types and
  the same output format. There is no field for scores or recommendations. Candidates are listed
  alphabetically. A claim without a source shows "not found".
- **"What about hallucinations?"** Claude may only use the pages we fetched, and must quote them.
  Code (not the model) then checks each quote against the page and throws out anything that doesn't match,
  and a second fact-checking pass strips any sentence the quotes don't support. We also had an
  independent agent audit all 10 propositions against the sources, and fixed what it found.
- **"Why are some endorsements missing?"** We deliberately leave out newspaper editorial endorsements
  and voter-guide picks. Their coverage is uneven, so including them would make some measures look
  one-sided. Supporters and opponents list only organizations, campaigns and officials on record.
- **"Why not just ask a chatbot?"** It doesn't know about today's runoff, it can't cite official documents, and
  nothing checks its quotes. Tavily gives live, official sources; the verification step makes the output trustworthy.
- **"Does it scale beyond today?"** Yes: one command per election (`--election-id … --name … --date …`),
  about 30 seconds per proposition.
- **"Data sources?"** votetravis.gov, austintexas.gov (election orders), and local reporting:
  Community Impact, KUT, the Statesman, Austin Monitor, Ballotpedia and others.
