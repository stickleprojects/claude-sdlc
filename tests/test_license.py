from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_synced_license_matches_the_repo_license():
    """.sdlc/LICENSE carries the notice into consumer repos, so it must not drift."""
    assert (ROOT / ".sdlc/LICENSE").read_text() == (ROOT / "LICENSE").read_text()
