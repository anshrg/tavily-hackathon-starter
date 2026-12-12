# Agent guide

This repo is a starter pack for building agents that use the web through Tavily.

## Web access for your coding agent

Use Tavily whenever a task needs live information:

- **Recent or changing information** (news, prices, releases, anything newer than your training data): search.
- **Documentation and code examples** (API docs, library usage): search, then read the page.
- **A specific URL**: extract it instead of guessing its contents.

How to reach Tavily, in order of preference:

1. Tavily MCP tools (`tavily_search`, `tavily_extract`, `tavily_map`, `tavily_crawl`, `tavily_research`) if your tool list has them. The server is configured in `.mcp.json`.
2. The `tvly` CLI, as described in the skills under `.agents/skills/`.

Start with the `tavily-search` skill.

## Building in this repo

- **Read `.agents/skills/tavily-sdk/SKILL.md` first** (and its `references/` files) whenever writing code that calls `tavily-python`, `@tavily/core`, or `langchain-tavily`.
- **Pick the right starting point:**
  - `quickstart/claude.py` — minimal tool-calling loop with the official `anthropic` SDK + `TavilyClient` (no agent framework). **Start here.** Best base for Claude apps, FastAPI routes, or bots. Needs only `ANTHROPIC_API_KEY` + `TAVILY_API_KEY`.
  - `langchain-deepagents/` — `create_deep_agent` + `langchain-tavily`, on Claude by default (`tavily_agent.ipynb` for interactive notebooks, `agent.py` for CLI/apps). Best base for multi-step planning and sub-agents.
  - `quickstart/agent.py` — the same loop with the standard `openai` SDK on Nebius Token Factory. Use only if the builder has a `NEBIUS_API_KEY`.
- **Default to Claude.** Do not pick a Nebius path unless `NEBIUS_API_KEY` is set in `.env`.
- **Claude setup:** uses `ANTHROPIC_API_KEY`; tested models are `claude-sonnet-5-5` (default) and `claude-opus-5-5`.
- **Nebius Token Factory setup (optional, `--provider nebius`):** always pass `base_url="https://api.tokenfactory.nebius.com/v1/"` explicitly to `OpenAI(...)` and `ChatNebius(...)` (`langchain-nebius` otherwise defaults to the legacy studio URL).
- **Tested Nebius tool-calling models:** `meta-models/muse-spark-open` (default), `reflection/beam` (fallback).
- **Environment & tooling:** Python is managed with `uv`. Run `uv sync` once, then `uv run <command>`. Secrets live in `.env` (see `.env.example`) — never commit or print their values.
- **Style:** keep examples short and hackable. One notebook or script should show one clear idea.
- **Build Day projects:** the ideas in `IDEAS.md` under "More ideas" and the demo questions in the scripts are illustrations only. Do not propose them as the builder's project. Ask which track and problem area they picked, then help them build that.

## Build Day team rules (Austin Ballot Decoder) — read PLAN.md first

Four people, each with their own coding agent, push to `main`. To avoid stepping on each other:

- **The project is chosen.** It is the Austin Ballot Decoder in `PLAN.md`; do not propose a different project.
- **Stay in your files.** A: `pipeline/candidates.py` · B: `pipeline/propositions.py` · C: `app.py` (entry/navigation), `app_pages/` (home + ballot), `ui_shared.py`, `geo.py` (address → council district), `data/`, `static/`, `.streamlit/` · D: `cache/<election_id>/` and demo material. Create new files only inside your own area.
- **`pipeline/schema.py` is the data contract.** Do not edit it unless your human explicitly says the team agreed to the change. Write and read data only through its models and helpers (`save`, `load_*`, `candidate_path`, ...).
- **Do not touch shared files** (`pyproject.toml`, `uv.lock`, `AGENTS.md`, `PLAN.md`) and do not run `uv add`. Ask your human, who will coordinate with the team.
- **Do not reformat or "clean up" code you do not own.**
- **Neutrality:** never add fields or text that score, rank, or recommend candidates. A claim without a source is `CitedText(status="not_found")`, never a guess.
- **Git:** commit small and often, but let your human push. Never commit `.env` or print API keys.
- **Save Tavily/Claude results to `cache/`** while developing instead of re-running the same searches.
