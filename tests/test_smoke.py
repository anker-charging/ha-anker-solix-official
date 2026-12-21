"""Sanity check that the pytest-homeassistant-custom-component plugin and
custom component package import cleanly under the configured test harness."""

import json
from pathlib import Path

from custom_components.anker_solix_official.const import DOMAIN


def test_domain_constant() -> None:
    """DOMAIN must match the manifest.json domain (enforced by HA at load time)."""
    assert DOMAIN == "anker_solix_official"


def test_should_declare_logbook_as_an_optional_dependency() -> None:
    """Logbook must load first when it is available to the integration."""
    # Arrange
    manifest_path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "anker_solix_official"
        / "manifest.json"
    )

    # Act
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Assert
    assert "logbook" in manifest["after_dependencies"]


async def test_hass_fixture_available(hass) -> None:  # noqa: ANN001 - fixture type from plugin
    """The pytest-homeassistant-custom-component `hass` fixture must be usable."""
    assert hass is not None
    assert hass.config.components is not None
