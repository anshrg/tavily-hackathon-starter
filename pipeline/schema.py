"""Shared data format for the Austin Ballot Decoder.

THIS FILE IS THE TEAM CONTRACT. Do not change it without telling the team first, and commit
schema changes on their own. The pipeline writes these models to cache/ as JSON; the UI reads them.

Cache layout (one folder per election):
    cache/<election_id>/election.json                 -> Election
    cache/<election_id>/candidates/<candidate_id>.json -> Candidate
    cache/<election_id>/propositions/<prop_id>.json   -> Proposition
`cache/sample/` holds hand-written placeholder data (fake names) for building the UI.

Neutrality rules baked into the format:
  * Every fact is a CitedText: text + citations. No citation -> status "not_found", text None.
  * Every candidate gets exactly one Stance per issue in ISSUES, in the same order.
  * There is no field for scores, rankings, or recommendations, and there must never be.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"

# The fixed issue list every candidate is asked about. Keep ids stable; labels are for display.
ISSUES: dict[str, str] = {
    "housing": "Housing & zoning",
    "homelessness": "Homelessness",
    "transit": "Transit & Project Connect",
    "public_safety": "Public safety & policing",
    "affordability": "Taxes, budget & affordability",
}
IssueId = Literal["housing", "homelessness", "transit", "public_safety", "affordability"]


class Citation(BaseModel):
    url: str
    title: str = ""
    quote: str = Field("", description="Short verbatim excerpt from the page supporting the claim.")


class CitedText(BaseModel):
    """A plain-English statement plus its sources. status='not_found' means text is None."""

    status: Literal["found", "not_found"] = "not_found"
    text: str | None = None
    citations: list[Citation] = []


class Stance(BaseModel):
    issue: IssueId
    position: CitedText


class Candidate(BaseModel):
    id: str = Field(description="slug(name), unique within the election")
    name: str
    race_id: str
    website: str | None = None
    background: CitedText = CitedText()
    stances: list[Stance] = Field(description="Exactly one per ISSUES key, in ISSUES order.")
    endorsements: CitedText = CitedText()
    sources_searched: list[str] = Field([], description="Queries/URLs used, shown in the UI.")
    generated_at: str = ""


class Race(BaseModel):
    id: str = Field(description="e.g. 'council-d7', 'mayor'")
    office: str = Field(description="e.g. 'Austin City Council, District 7'")
    candidate_ids: list[str]
    candidate_names: list[str] = Field([], description="Display names, same order as candidate_ids "
                                       "(so the UI can show the matchup before candidate records exist)")
    source: Citation | None = None


class Proposition(BaseModel):
    id: str = Field(description="e.g. 'prop-a'")
    election_id: str
    title: str = Field(description="e.g. 'Proposition A: Parks bond'")
    official_text: str = Field(description="Ballot wording, verbatim.")
    plain_english: CitedText
    yes_means: CitedText
    no_means: CitedText
    fiscal_impact: CitedText = CitedText()
    supporters: CitedText = CitedText()
    opponents: CitedText = CitedText()
    generated_at: str = ""


class Election(BaseModel):
    id: str = Field(description="e.g. '2026-12-12-runoff'")
    name: str
    date: str = Field(description="ISO date")
    official_url: str
    races: list[Race] = []
    proposition_ids: list[str] = []


# ---------- helpers (safe to use everywhere) ----------

def slug(text: str) -> str:
    """'José Velásquez' -> 'jose-velasquez' (accents folded, so ids are stable ASCII)."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(model: BaseModel, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(model.model_dump_json(indent=2) + "\n")
    return path


def candidate_path(election_id: str, candidate_id: str) -> Path:
    return CACHE_DIR / election_id / "candidates" / f"{candidate_id}.json"


def proposition_path(election_id: str, prop_id: str) -> Path:
    return CACHE_DIR / election_id / "propositions" / f"{prop_id}.json"


def load_election(election_id: str) -> Election:
    return Election.model_validate_json((CACHE_DIR / election_id / "election.json").read_text())


def load_candidate(election_id: str, candidate_id: str) -> Candidate | None:
    p = candidate_path(election_id, candidate_id)
    return Candidate.model_validate_json(p.read_text()) if p.exists() else None


def load_proposition(election_id: str, prop_id: str) -> Proposition | None:
    p = proposition_path(election_id, prop_id)
    return Proposition.model_validate_json(p.read_text()) if p.exists() else None


def list_elections() -> list[str]:
    return sorted(p.parent.name for p in CACHE_DIR.glob("*/election.json"))
