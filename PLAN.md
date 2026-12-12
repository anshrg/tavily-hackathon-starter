# Austin Ballot Decoder — Build Day plan

**Track:** City Hall Decoded (local government) · **Deadline:** submissions 3:00 PM, demos 3–5 PM.

**One-liner:** Pick an Austin election, see every race and proposition in plain English, with each
candidate's positions on the same local issues, every claim cited to a source.

**Why now:** Today (Sat Dec 12, 2026) is the City of Austin council runoff / Travis County joint
runoff. Polls are open during our demo. Sources:
- https://votetravis.gov/current-election-information/current-election
- https://votetravis.gov/wp-content/uploads/CoA_Notice-of-Election.pdf

## Scope

### Must have (MVP: this is what we demo)
1. **Ballot view:** pick an election and see its races. Start with today's runoff, and use the
   Nov 3, 2026 city propositions (10 props) as the proposition example.
2. **Candidate cards:** for each candidate, a structured record with these fields:
   background, and a stance on a *fixed* set of Austin issues (housing & zoning, homelessness,
   transit/Project Connect, public safety, taxes & affordability), plus endorsements. Each field
   carries `source_url` + a short supporting quote, or `"not found"`. Nothing is inferred.
3. **Side-by-side comparison** of candidates in the same race, on the same issues.
4. **Proposition explainer:** the official ballot wording next to a plain-English version, then
   "a YES vote means / a NO vote means", fiscal impact, and who supports or opposes it, all cited.

### Nice to have (only after the MVP works end to end)
- Address → council district (City of Austin ArcGIS district lookup) → "your ballot".
- Chat with the ballot ("which candidates support more housing near transit?"), answered only
  from the cited records.
- Spanish toggle (Claude translation of the plain-English text).

### Out of scope
- Social-media sentiment analysis (APIs are expensive or restricted, and the samples are too
  small to defend). Who's-winning framing, predictions, or recommendations.

## Neutrality rules (judges will probe this)
- Same questions, same source types, same output schema for every candidate.
- Every claim gets a citation and a quote. If there is no source, write "not found"; never guess.
- No ranking, scoring, or recommendation of candidates. A footer links to the official
  votetravis.gov ballot.

## Data format (agreed; see `pipeline/schema.py`)
- `Election` → `races[]` (`Race` with `candidate_ids`) + `proposition_ids[]`
- `Candidate`: `background`, `stances[]` (exactly one `Stance` per issue in `ISSUES`), `endorsements`, `sources_searched`
- `Proposition`: `official_text`, `plain_english`, `yes_means`, `no_means`, `fiscal_impact`, `supporters`, `opponents`
- Every fact is a `CitedText` = `{status: found|not_found, text, citations: [{url, title, quote}]}`
- On disk: `cache/<election_id>/election.json`, `.../candidates/<id>.json`, `.../propositions/<id>.json`
- Placeholder data (fake names) is in `cache/sample/` (regenerate with `uv run python -m pipeline.make_samples`).
- Run the UI: `uv run streamlit run app.py`

## Architecture
```
Streamlit (or FastAPI + one HTML page) UI
        │
pipeline/ (Python, reuses quickstart/claude.py's ask()/run_tool loop)
  1. discover  races & candidates   Tavily search (include_domains=votetravis.gov, austintexas.gov)
                                    + extract on the official notice      → tavily-list pattern
  2. enrich    one candidate record  Tavily search + extract on candidate site, KUT, Austin Monitor,
                                    Statesman, Community Impact, VOTE411 questionnaires
                                    → Claude structured output (JSON schema)  → tavily-entity pattern
  3. explain   one proposition       Tavily search/extract (or research) → plain-English JSON
                                                                             → tavily-research pattern
  4. verify    (stretch) check each quote really appears in its extracted source
        │
cache/*.json  (pre-generate the demo data, so the demo never waits on the network)
```
Model: `claude-sonnet-5-5` (the starter's default). Keys: `ANTHROPIC_API_KEY`, `TAVILY_API_KEY` in
`.env` (see `.env.example`; never commit it).

## How we win (judging: local impact [tie-breaker] · it works · real Claude + Tavily · demo clarity)
- **Local impact:** demo on *today's real* Austin runoff. Runoffs have low turnout and little
  coverage, which is exactly the gap we fill.
- **It works:** cache the demo races ahead of time, then do one *live* generation on stage, with
  the cached version as a fallback.
- **Real Claude + Tavily:** show the pipeline: the sources searched, the pages extracted, and the
  citations behind every claim. We stack three Tavily patterns (list → entity → research).
- **Demo clarity:** a 2-minute script: problem (10s) → live ballot (60s) → proposition decoded
  (30s) → neutrality and citations (20s).

## Team split (4 people)
| Who | Owns |
|---|---|
| A | `pipeline/candidates.py`: discover + enrich, JSON schema |
| B | `pipeline/propositions.py`: plain-English explainer |
| C | UI (`app.py`): ballot view, cards, comparison, proposition page |
| D | Demo data cache, spot-checking accuracy and neutrality, pitch and demo script |

## Timeline
- **~1:00** one candidate record and one proposition produce good JSON from the CLI
- **~1:45** UI renders the cached JSON for the full runoff ballot
- **~2:30** feature freeze; regenerate the cache; rehearse the demo twice
- **3:00** submit
