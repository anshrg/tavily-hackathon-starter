"""Write cache/2026-12-12-runoff/election.json: today's Austin council runoff races (owner: D).

Races come from the City's official runoff ordinance; the candidate pairs from the Nov 17 canvass as
reported by local news (the notice itself names no candidates). Candidates are listed alphabetically
by last name, so the order says nothing about who is ahead or who is the incumbent.
Run: uv run python -m demo.build_runoff_index
"""

from pipeline.schema import CACHE_DIR, Citation, Election, Race, save, slug

NOTICE = Citation(
    url="https://votetravis.gov/wp-content/uploads/CoA_Notice-of-Election.pdf",
    title="City of Austin Notice of Runoff Election (Ordinance 20261117-004)",
    quote="At the election there shall be elected by majority vote of the qualified voters of District 1 a City Council Member for District 1.",
)
RACES = {  # district -> candidates (verified against Community Impact, Statesman, Porch Herald, Austin Chronicle)
    "1": ["Amber K. Goodwin", "Misael Ramos"],
    "3": ["Neha Shah", "José Velásquez"],
    "5": ["Ryan Alter", "David Weinberg"],
}


def main() -> None:
    e = Election(
        id="2026-12-12-runoff",
        name="City of Austin Council Runoff Election, December 12, 2026",
        date="2026-12-12",
        official_url="https://votetravis.gov/current-election-information/current-election",
        races=[
            Race(id=f"council-d{d}", office=f"Austin City Council, District {d}",
                 candidate_ids=[slug(n) for n in sorted(names, key=lambda n: n.split()[-1])],
                 candidate_names=sorted(names, key=lambda n: n.split()[-1]),
                 source=NOTICE)
            for d, names in RACES.items()
        ],
    )
    print("wrote", save(e, CACHE_DIR / e.id / "election.json"))


if __name__ == "__main__":
    main()
