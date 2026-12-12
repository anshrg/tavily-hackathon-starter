"""Shared UI constants for the app pages (owner: C)."""

# Official voting-day facts, per election (votetravis.gov / votetexas.gov). Shown on or before election day.
VOTING_INFO = {
    "2026-12-12-runoff": {
        "hours": "7 AM – 7 PM",
        "where": "any polling site in Travis County",
        "links": [
            ("Polling places & election info", "https://votetravis.gov/current-election-information/current-election"),
            ("Check your registration & personal sample ballot", "https://votetravis.gov/voter-lookup/#VoterEligibilitySearch"),
            ("Full sample ballot (PDF)", "https://votetravis.gov/wp-content/uploads/GR26-Bedsheet-Ballot_FINAL_UPDATED.pdf"),
            ("What ID to bring", "https://www.votetexas.gov/voting/need-id.html"),
        ],
        "phone": "(512) 238-8683",
    },
}

PHOTO_CREDIT = (
    "Photo: Lady Bird Lake and the Austin skyline by Michael Barera, "
    "[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), via "
    "[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Austin_August_2019_28_(skyline_and_Lady_Bird_Lake).jpg)"
)
