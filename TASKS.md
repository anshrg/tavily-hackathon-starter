# Round 2: tasks from the judging-sheet audit (X, Y, Z)

Judging (1–5 each): **Local impact** (tie-breaker) · **It works** · **Real Claude + Tavily** ("both doing
meaningful work, not bolted on?") · **Demo clarity** ("could a stranger explain it after watching?").

**Audit summary.** Local impact and the core pipeline are strong. The biggest risk is that **Claude and Tavily never
run in the app**: the UI only reads cached JSON, so on stage the "Claude + Tavily" work is invisible. Next come a few
data problems the demo script walks straight into. The candidate pipeline (A, `pipeline/candidates.py`) is
still in progress and is not covered here.

Same team rules as `AGENTS.md`: stay in your files, don't edit `pipeline/schema.py` without team agreement, and don't
touch `pyproject.toml`/`uv.lock`. Where a task crosses into another owner's file, tell that owner first.

---

## X: Live Claude + Tavily in the UI (criterion: Real Claude + Tavily)

**Files:** new `app_pages/ask.py`, plus one line in `app.py` to register the page (coordinate with C).

1. **"Ask your ballot" page (main task).** A chat box that answers questions about the selected election
   **only from the cached, cited records** (propositions plus candidates once A's data lands).
   - Load the election's records through `pipeline.schema`. Pass them to Claude as numbered sources and require
     it to cite the record, and the quote, behind every sentence. If they don't cover the question, it says so.
   - Follow the neutrality rules in `PLAN.md`: no recommendations, no rankings. A question like "who should I
     vote for?" gets a polite refusal that points to the side-by-side view.
   - Model: `claude-opus-5-5` (same as `pipeline/propositions.py`). Stream the answer so it feels live.
2. **"What's new since this was generated?" button** (stretch goal, on each proposition or race). Run a live Tavily
   `search` with `time_range="week"` (or a `start_date` equal to `generated_at`) on the news domains from
   `pipeline/propositions.py`. Have Claude summarize **only** what's new, with links. This makes Tavily
   visibly live on stage.
3. Show a small "Live · Claude + Tavily" status line while either one runs, so judges can see real calls
   happening.
4. **Done when:** the D5 race and Prop B each answer a demo question live in under ~20 s, with a cached
   fallback answer ready if the network fails.

## Y: Proposition data and provenance (criteria: It works, Real Claude + Tavily)

**Files:** `pipeline/propositions.py`, `cache/2026-11-03-general/` (tell D before regenerating).

1. **Prop A is missing "A NO vote".** `no_means` is `not_found`, and the demo script reads YES/NO on Prop A.
   Re-run `uv run python -m pipeline.propositions --only prop-a` and check the result. If it's still missing, tell
   Z so the demo switches to Prop B, which has all 6 fields.
2. **Neutrality spot check on supporters and opponents for all 10 props.** Example: Prop B's "opponents" is
   *city staff recommended waiting, and the mayor agreed*. That's a timing recommendation, not opposition on
   record. Fix the prompt or the data so that only parties who actually support or oppose the measure on the
   record are listed. Judges will probe this.
3. **Provenance sidecar (shows the work).** For each proposition, write `cache/<eid>/provenance/<pid>.json` with
   the Tavily queries run, URLs returned, pages read (chars), quotes proposed by Claude, quotes **verified vs
   dropped**, and claims removed by the fact-check pass. Put it in a separate dir so the schema doesn't change.
   Hand the format to C, who renders it as a "How we decoded this" expander on each proposition. That
   expander mirrors the candidates' "How we researched" one.
4. **Use more of Tavily, or tone down the claim.** Right now we only call `search` (with raw content). The
   pitch says "search/extract" and "list → entity → research." Cheapest real upgrade: call `tavily.extract`
   on the official election-order/notice URL found during discovery, so the official wording and fiscal table
   come from a direct extraction. Confirm with A that the candidate pipeline uses `extract` on campaign sites
   and VOTE411 pages.
5. **Done when:** all 10 props have been regenerated or verified, the provenance files exist, and the field counts
   are reported to Z.

**Status (Y, done):** all 10 props regenerated with the stricter supporters/opponents rule and Tavily extract.
- Prop A now has YES **and** NO, so Prop A stays the demo prop (Cost: "$8.14 a year on a $100k home"). Prop B now has 4/6
  fields: its old supporters/opponents were praise and a staff timing recommendation, so they were removed.
- Supporters/opponents remain only where on the record: C (Alter), H (Fuentes), I (Save Austin Now; Fuentes, Casar and
  council members). Coverage: A/B 4/6, C/H 4/6, I 5/6, D–G/J 3/6. All 10 have verified official wording.
- Provenance: `cache/2026-11-03-general/provenance/<pid>.json` with keys `tavily_calls`, `sources` (`via`: search or
  extract), `fields.<name>` (`claude_draft`, `quotes[].verified`, `fact_check`: unchanged/trimmed/removed), and
  `summary` (e.g. Prop A: 10 quotes proposed, 9 verified, 1 dropped; the fact-check trimmed 4 fields). **C:** render it.

## Z: Demo, data fixes, and pitch accuracy (criteria: Demo clarity, It works)

**Files:** `demo/`, `cache/2026-12-12-runoff/` (D's area; coordinate with D). UI copy changes go through C.

1. **Fix the race citations.** `demo/build_runoff_index.py` gives every race the *District 1* quote from the notice, so
   D3 and D5 show "...District 1 a City Council Member for District 1." Give each district its own sentence
   from the notice, then re-run `uv run python -m demo.build_runoff_index`. Re-run only after A's candidate files
   are in place, or check that it doesn't clobber them (it only writes `election.json`).
2. **Update `demo/DEMO.md`:**
   - Use Prop B as the demo proposition, unless Y confirms Prop A now has YES and NO. Prop B's cost line is
     "$1.10 a year on a $100k home".
   - Make the live moment **required**: X's "Ask your ballot" (or the CLI run) is how judges see Claude + Tavily working.
   - Make the Tavily claims match what the code actually calls (see Y-4).
   - Add judge Q&A answers for "Why decode the November election, which already happened?" (it works on any ballot,
     and the pipeline is told never to mention results) and "Which Tavily endpoints, exactly?".
3. **"Cost: Not found" on charter amendments D–J.** Ask C for a neutral label (e.g. "No cost estimate
   published") instead of a gray "Not found", so measures with no bond cost don't look broken. Also steer
   the demo toward the bond props (A, B), which have the most fields filled.
4. **End-to-end smoke test at ~2:15:** a fresh `git pull` and `uv run streamlit run app.py`. Check the three demo
   addresses in `DEMO.md`, then click every Sources and Quotes popover on the demo path.
5. **Rehearse twice with a timer** once X's live feature is merged. One person talks, one drives.

---

## Priority order if time runs short
1. Y-1 / Z-2 (Prop A NO vote, or switch to Prop B) and Z-1 (race citations): minutes each, and they fix visible errors.
2. X-1 (live "Ask your ballot"): biggest gain on the Claude + Tavily score.
3. Y-3 + C's expander (provenance): makes the quote-verification step visible.
4. Everything else.
