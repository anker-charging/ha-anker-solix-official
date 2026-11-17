"""Automatic mode writes record actual successful transitions, never defaults."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.const import EVENT_LOGBOOK_ENTRY
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anker_solix_official.const import DOMAIN
from custom_components.anker_solix_official.coordinator import AnkerSolixOfficialCoordinator
from custom_components.anker_solix_official.device_logger import WriteResult


@pytest.fixture
def auto_mode(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={"device_name": "Solarbank", "ip_address": "127.0.0.1"})
    entry.add_to_hass(hass)
    coordinator = AnkerSolixOfficialCoordinator(hass, entry)
    coordinator._full_config_cache = {
        "product_info": {"auto_mode_on_connect": 3},
        "write_quantities": {"enumeration_selection": {
            "operating_mode": {"address": 10064, "data_type": "UINT16", "options": {
                "0": "self_consumption", "3": "third_party_control",
            }},
        }},
    }
    coordinator.modbus_manager.write_register = AsyncMock(return_value=WriteResult(success=True))
    return coordinator


async def test_should_emit_real_logbook_event_after_successful_initial_mode_write(hass, auto_mode):
    # Arrange
    events = []
    hass.bus.async_listen(EVENT_LOGBOOK_ENTRY, events.append)
    data = {"operating_mode": 0}
    # Act
    await auto_mode._auto_set_mode_on_connect(data)
    await hass.async_block_till_done()
    # Assert
    auto_mode.modbus_manager.write_register.assert_awaited_once_with(10064, 3, "UINT16")
    assert len(events) == 1
    assert events[0].data["domain"] == DOMAIN
    assert events[0].data["name"] == "Solarbank"
    assert "Self Consumption → Third Party Control" in events[0].data["message"]
    assert "initialization" in events[0].data["message"]
    assert auto_mode.entry.options["initial_mode_sent"] is True


async def test_should_not_log_a_transition_when_device_already_in_target_mode(auto_mode, monkeypatch):
    # Arrange
    log = MagicMock()
    monkeypatch.setattr("custom_components.anker_solix_official.coordinator.async_log_entry", log)
    # Act
    await auto_mode._auto_set_mode_on_connect({"operating_mode": 3})
    # Assert
    log.assert_not_called()
    auto_mode.modbus_manager.write_register.assert_not_called()
    assert auto_mode.entry.options["initial_mode_sent"] is True


async def test_should_not_log_success_when_mode_write_fails(auto_mode, monkeypatch):
    # Arrange
    log = MagicMock()
    monkeypatch.setattr("custom_components.anker_solix_official.coordinator.async_log_entry", log)
    auto_mode.modbus_manager.write_register.return_value = WriteResult(success=False)
    # Act
    await auto_mode._auto_set_mode_on_connect({"operating_mode": 0})
    # Assert
    log.assert_not_called()
    assert "initial_mode_sent" not in auto_mode.entry.options


async def test_should_not_repeat_write_or_log_after_success_or_coordinator_restart(hass, auto_mode, monkeypatch):
    # Arrange
    log = MagicMock()
    monkeypatch.setattr("custom_components.anker_solix_official.coordinator.async_log_entry", log)
    await auto_mode._auto_set_mode_on_connect({"operating_mode": 0})
    restarted = AnkerSolixOfficialCoordinator(hass, auto_mode.entry)
    restarted._full_config_cache = auto_mode._full_config_cache
    restarted.modbus_manager.write_register = AsyncMock(return_value=WriteResult(success=True))
    # Act
    await auto_mode._auto_set_mode_on_connect({"operating_mode": 0})
    await restarted._auto_set_mode_on_connect({"operating_mode": 0})
    # Assert
    log.assert_called_once()
    auto_mode.modbus_manager.write_register.assert_awaited_once()
    restarted.modbus_manager.write_register.assert_not_called()


async def test_should_keep_persisted_success_if_logbook_emission_raises(auto_mode, monkeypatch):
    # Arrange
    log = MagicMock(side_effect=RuntimeError("logbook unavailable"))
    monkeypatch.setattr("custom_components.anker_solix_official.coordinator.async_log_entry", log)
    data = {"operating_mode": 0}
    # Act
    await auto_mode._auto_set_mode_on_connect(data)
    await auto_mode._auto_set_mode_on_connect({"operating_mode": 0})
    # Assert
    log.assert_called_once()
    assert auto_mode.entry.options["initial_mode_sent"] is True
    assert data["operating_mode"] == 3
    auto_mode.modbus_manager.write_register.assert_awaited_once()


async def test_should_record_unknown_old_mode_without_fabricating_a_source_mode(auto_mode, monkeypatch):
    # Arrange
    log = MagicMock()
    monkeypatch.setattr("custom_components.anker_solix_official.coordinator.async_log_entry", log)
    # Act
    await auto_mode._auto_set_mode_on_connect({})
    # Assert
    log.assert_called_once()
    assert "Unknown → Third Party Control" in log.call_args.args[2]
