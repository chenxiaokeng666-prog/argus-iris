"""The README's network-exposure claim must name which setup it covers."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_readme_scopes_loopback_to_standalone_and_names_the_lan_agent() -> None:
    # "Everything listens on 127.0.0.1 only" is false once a reader turns on Docker Desktop host
    # networking or follows the multi-host setup, whose agent is published on HOST_IP and holds
    # the Docker socket.
    text = (ROOT / "README.md").read_text()
    assert "Everything listens on 127.0.0.1 only" not in text
    assert "The standalone compose file listens on 127.0.0.1 only" in text
    assert "does not publish these ports on the LAN" in text
    assert "The multi-host agent listens on the LAN and holds the Docker socket" in text
