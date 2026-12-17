"""Security notes operators rely on. The sentences are the contract these pages make."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_cuda_visible_devices_is_paired_with_pci_bus_order() -> None:
    text = (ROOT / "docs" / "compatibility.md").read_text()
    assert "CUDA_DEVICE_ORDER=PCI_BUS_ID" in text
    assert "CUDA_VISIBLE_DEVICES" in text


def test_the_docker_socket_is_described_as_root_equivalent() -> None:
    text = (ROOT / "docs" / "compatibility.md").read_text()
    assert "host-root-equivalent" in text
    assert "The allowlist is not a security boundary." in text
    assert "rootless Podman" in text


def test_the_home_assistant_guide_says_the_token_needs_a_trusted_link() -> None:
    text = (ROOT / "docs" / "home-assistant.md").read_text()
    assert "TLS" in text
    assert "Plain HTTP" in text
