"""Write placeholder data to cache/sample/ so the UI can be built before the pipeline works.

All names and content are FAKE. Run: uv run python -m pipeline.make_samples
"""

from pipeline.schema import (
    CACHE_DIR, ISSUES, Candidate, Citation, CitedText, Election, Proposition, Race, Stance,
    candidate_path, now, proposition_path, save,
)

EID = "sample"
SRC = Citation(url="https://example.com/sample", title="Sample source", quote="Sample quote.")


def cited(text: str) -> CitedText:
    return CitedText(status="found", text=text, citations=[SRC])


def fake_candidate(name: str, missing: str) -> Candidate:
    from pipeline.schema import slug
    return Candidate(
        id=slug(name), name=name, race_id="council-d0", website="https://example.com",
        background=cited(f"{name} is a placeholder candidate used for UI development."),
        stances=[
            Stance(issue=i, position=CitedText() if i == missing else cited(f"{name}'s sample position on {label.lower()}."))
            for i, label in ISSUES.items()
        ],
        endorsements=cited("Sample Neighborhood Association."),
        sources_searched=["sample query 1", "https://example.com/sample"],
        generated_at=now(),
    )


def main() -> None:
    a, b = fake_candidate("Sample Candidate A", "transit"), fake_candidate("Sample Candidate B", "homelessness")
    prop = Proposition(
        id="prop-z", election_id=EID, title="Proposition Z (sample): Library bond",
        official_text="The issuance of $00,000,000 in general obligation bonds for library facilities... (SAMPLE)",
        plain_english=cited("Lets the city borrow money to fix and expand libraries (sample)."),
        yes_means=cited("The city may issue the bonds (sample)."),
        no_means=cited("The city may not issue the bonds (sample)."),
        fiscal_impact=cited("Sample: about $X/year for a typical homeowner."),
        supporters=CitedText(), opponents=CitedText(), generated_at=now(),
    )
    election = Election(
        id=EID, name="SAMPLE election (fake data)", date="2026-12-12", official_url="https://votetravis.gov",
        races=[Race(id="council-d0", office="Austin City Council, District 0 (sample)",
                    candidate_ids=[a.id, b.id], source=SRC)],
        proposition_ids=[prop.id],
    )
    save(election, CACHE_DIR / EID / "election.json")
    for c in (a, b):
        save(c, candidate_path(EID, c.id))
    save(prop, proposition_path(EID, prop.id))
    print("wrote", CACHE_DIR / EID)


if __name__ == "__main__":
    main()
