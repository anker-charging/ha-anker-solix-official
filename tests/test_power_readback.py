"""Split the signed power register into a direction and an absolute setpoint."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import yaml

from custom_components.anker_solix_official import coordinator as coordinator_module
from custom_components.anker_solix_official.config_utils import parse_device_configuration
from custom_components.anker_solix_official.const import DOMAIN
from custom_components.anker_solix_official.coordinator import AnkerSolixOfficialCoordinator
from custom_components.anker_solix_official.device_logger import WriteResult
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.anker_solix_official.number import ModbusLocalDeviceNumber
from custom_components.anker_solix_official.select import ModbusLocalDeviceSelect
from tests._fakes import FakeCoordinator, attach_entity_hass, make_write_result

CONFIG_DIR = Path(__file__).resolve().parents[1] / "custom_components/anker_solix_official/config"
POWER_CONFIGS = [
    path for path in sorted(CONFIG_DIR.glob("*.yaml"))
    if "direction_entity:" in path.read_text(encoding="utf-8")
]


@pytest.fixture(params=POWER_CONFIGS, ids=lambda path: path.stem[:8])
def controls(request):
    config = yaml.safe_load(request.param.read_text(encoding="utf-8"))
    points, _ = parse_device_configuration(config)
    coordinator = FakeCoordinator(data={"operating_mode": 3})
    coordinator._full_config_cache = config
    direction = ModbusLocalDeviceSelect(coordinator, "battery_power_direction", points["battery_power_direction"])
    power = ModbusLocalDeviceNumber(coordinator, "battery_power_setpoint", points["battery_power_setpoint"])
    attach_entity_hass(direction, "select.direction")
    attach_entity_hass(power, "number.power")
    return coordinator, direction, power


def set_readback(coordinator, signed_power):
    coordinator.data = {
        "operating_mode": 3,
        "battery_power_direction": signed_power,
        "battery_power_setpoint": signed_power,
    }


@pytest.mark.parametrize(("signed", "expected_direction"), [
    (-99999, "charge"), (-2500, "charge"), (-1, "charge"),
    (0, "charge"), (1, "discharge"), (2500, "discharge"), (99999, "discharge"),
])
def test_should_split_direction_and_power_without_device_writes(controls, signed, expected_direction):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, signed)
    # Act
    actual_direction, actual_power = direction.current_option, power.native_value
    # Assert
    assert actual_direction == expected_direction
    assert actual_power == abs(signed)
    assert power.native_max_value == 99999
    coordinator.write_register.assert_not_called()
    coordinator.hass.services.async_call.assert_not_called()
    direction.hass.services.async_call.assert_not_called()


def test_should_show_charge_at_zero_even_after_discharge(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, 2500)
    assert direction.current_option == "discharge"
    set_readback(coordinator, 0)
    # Act
    actual_direction, actual_power = direction.current_option, power.native_value
    # Assert
    assert actual_direction == "charge"
    assert actual_power == 0
    coordinator.write_register.assert_not_called()


def test_should_follow_external_setpoint_changes_instead_of_stale_user_input(controls):
    # Arrange
    coordinator, direction, power = controls
    coordinator._user_selections = {"battery_power_direction": "charge", "battery_power_setpoint": 1000}
    set_readback(coordinator, 2000)
    # Act
    actual_direction, actual_power = direction.current_option, power.native_value
    # Assert
    assert actual_direction == "discharge"
    assert actual_power == 2000


def test_should_reconstruct_direction_and_power_after_restart(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, 2500)
    assert coordinator._user_selections == {}
    # Act
    actual_direction, actual_power = direction.current_option, power.native_value
    # Assert
    assert actual_direction == "discharge"
    assert actual_power == 2500
    coordinator.hass.services.async_call.assert_not_called()


def test_should_retain_protected_pair_until_write_protection_expires(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, -1000)
    coordinator.set_write_protection("battery_power_direction", "discharge", 10)
    coordinator.set_write_protection("battery_power_setpoint", 2500, 10)
    # Act
    pending = direction.current_option, power.native_value
    coordinator.clear_write_protection("battery_power_direction")
    coordinator.clear_write_protection("battery_power_setpoint")
    confirmed = direction.current_option, power.native_value
    # Assert
    assert pending == ("discharge", 2500)
    assert confirmed == ("charge", 1000)
    coordinator.write_register.assert_not_called()


@pytest.mark.parametrize("raw", [None, "invalid", float("nan"), float("inf"), True])
def test_should_not_turn_failed_power_reads_into_zero(controls, raw):
    # Arrange
    coordinator, direction, power = controls
    coordinator._user_selections["battery_power_direction"] = "discharge"
    set_readback(coordinator, raw)
    # Act
    actual_direction, actual_power = direction.current_option, power.native_value
    # Assert
    assert actual_direction == "discharge"
    assert actual_power is None


async def test_should_rewrite_polled_magnitude_when_user_changes_direction(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, -2500)
    # Act
    await direction.async_select_option("discharge")
    # Assert
    coordinator.write_register.assert_awaited_once_with(10071, 2500, "INT32")
    assert (direction.current_option, power.native_value) == ("discharge", 2500)
    coordinator.async_update_listeners.assert_called_once()


async def test_should_write_with_polled_direction_without_prior_select_evaluation(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, 1500)
    # Act
    await power.async_set_native_value(2500)
    # Assert
    coordinator.write_register.assert_awaited_once_with(10071, 2500, "INT32")
    assert (direction.current_option, power.native_value) == ("discharge", 2500)


async def test_should_restore_old_direction_if_rewrite_fails(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, -2500)
    coordinator.write_register.return_value = make_write_result(success=False, error_reason="busy")
    # Act
    await direction.async_select_option("discharge")
    # Assert
    coordinator.write_register.assert_awaited_once_with(10071, 2500, "INT32")
    assert (direction.current_option, power.native_value) == ("charge", 2500)
    assert "battery_power_direction" not in coordinator._protected
    coordinator.hass.services.async_call.assert_not_called()


async def test_should_keep_successful_rewrite_even_if_logbook_service_fails(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, -2500)
    coordinator.hass.services.async_call.side_effect = RuntimeError("logbook unavailable")
    # Act
    await direction.async_select_option("discharge")
    # Assert
    coordinator.write_register.assert_awaited_once_with(10071, 2500, "INT32")
    assert (direction.current_option, power.native_value) == ("discharge", 2500)


async def test_should_show_charge_zero_after_successful_zero_write(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, 2500)
    # Act
    await power.async_set_native_value(0)
    # Assert
    coordinator.write_register.assert_awaited_once_with(10071, 0, "INT32")
    assert (direction.current_option, power.native_value) == ("charge", 0)


async def test_should_keep_previous_successful_pair_when_next_direction_write_fails(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, -2500)
    coordinator.write_register.side_effect = [make_write_result(), make_write_result(success=False)]
    await direction.async_select_option("discharge")
    # Act
    await direction.async_select_option("charge")
    # Assert
    assert coordinator.write_register.await_count == 2
    assert (direction.current_option, power.native_value) == ("discharge", 2500)


async def test_should_clear_pending_direction_if_write_is_cancelled(controls):
    # Arrange
    coordinator, direction, power = controls
    set_readback(coordinator, -2500)
    coordinator.write_register.side_effect = asyncio.CancelledError()
    # Act
    with pytest.raises(asyncio.CancelledError):
        await direction.async_select_option("discharge")
    # Assert
    assert "battery_power_direction" not in coordinator._protected
    assert (direction.current_option, power.native_value) == ("charge", 2500)


@pytest.fixture
def timed_controls(hass, monkeypatch, controls):
    template, _, _ = controls
    entry = MockConfigEntry(domain=DOMAIN, data={"ip_address": "127.0.0.1"})
    entry.add_to_hass(hass)
    coordinator = AnkerSolixOfficialCoordinator(hass, entry)
    coordinator._full_config_cache = template._full_config_cache
    points, _ = parse_device_configuration(coordinator._full_config_cache)
    set_readback(coordinator, -2500)
    direction = ModbusLocalDeviceSelect(coordinator, "battery_power_direction", points["battery_power_direction"])
    power = ModbusLocalDeviceNumber(coordinator, "battery_power_setpoint", points["battery_power_setpoint"])
    attach_entity_hass(direction, "select.direction")
    attach_entity_hass(power, "number.power")
    clock = [100.0]
    monkeypatch.setattr(coordinator_module, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(type(hass.services), "async_call", AsyncMock())
    return coordinator, direction, power, clock


async def test_should_keep_direction_pending_for_long_io_then_expire_the_pair_together(timed_controls):
    # Arrange: production coordinator's timed protections, not a non-expiring fake.
    coordinator, direction, power, clock = timed_controls
    observed = []

    async def delayed_hardware_write(*args):
        clock[0] += 45
        observed.append(direction.current_option)
        return WriteResult(success=True)

    coordinator.modbus_manager.write_register = AsyncMock(side_effect=delayed_hardware_write)
    # Act
    await direction.async_select_option("discharge")
    pending_pair = direction.current_option, power.native_value
    clock[0] += 11
    expired_pair = direction.current_option, power.native_value
    # Assert
    assert observed == ["discharge"]
    assert pending_pair == ("discharge", 2500)
    assert expired_pair == ("charge", 2500)
    coordinator.modbus_manager.write_register.assert_awaited_once_with(10071, 2500, "INT32")


@pytest.mark.parametrize("failure_delay", [0, 3])
async def test_should_not_extend_successful_pair_deadline_after_failed_retry(timed_controls, failure_delay):
    # Arrange
    coordinator, direction, power, clock = timed_controls
    coordinator.modbus_manager.write_register = AsyncMock(return_value=WriteResult(success=True))
    await direction.async_select_option("discharge")
    clock[0] = 109.0

    async def failed_hardware_write(*args):
        clock[0] += failure_delay
        return WriteResult(success=False)

    coordinator.modbus_manager.write_register = AsyncMock(side_effect=failed_hardware_write)
    # Act
    await direction.async_select_option("charge")
    clock[0] = 113.0
    set_readback(coordinator, 0)
    # Assert
    assert (direction.current_option, power.native_value) == ("charge", 0)
    assert coordinator.get_write_protection_snapshot("battery_power_direction") is None
    assert coordinator.get_write_protection_snapshot("battery_power_setpoint") is None


async def test_should_remove_inflight_protection_on_cancellation_with_real_coordinator(timed_controls):
    # Arrange
    coordinator, direction, power, _ = timed_controls
    coordinator.modbus_manager.write_register = AsyncMock(side_effect=asyncio.CancelledError())
    # Act
    with pytest.raises(asyncio.CancelledError):
        await direction.async_select_option("discharge")
    # Assert
    assert coordinator.get_write_protection_snapshot("battery_power_direction") is None
    assert (direction.current_option, power.native_value) == ("charge", 2500)


async def test_should_not_rollback_a_newer_successful_write_during_failed_attempt(timed_controls):
    # Arrange
    coordinator, direction, power, _ = timed_controls

    async def failure_after_another_write_completed(*args):
        coordinator.set_user_selection("battery_power_direction", "discharge")
        coordinator.set_write_protection("battery_power_direction", "discharge", 10)
        coordinator.set_write_protection("battery_power_setpoint", 3000, 10)
        return WriteResult(success=False)

    coordinator.modbus_manager.write_register = AsyncMock(side_effect=failure_after_another_write_completed)
    # Act
    await direction.async_select_option("charge")
    # Assert
    assert (direction.current_option, power.native_value) == ("discharge", 3000)


async def test_should_serialize_two_failed_direction_actions_without_orphaned_pending_state(timed_controls):
    # Arrange
    coordinator, direction, power, _ = timed_controls
    started, release = asyncio.Event(), asyncio.Event()

    async def failed_hardware_write(*args):
        started.set()
        await release.wait()
        return WriteResult(success=False)

    coordinator.modbus_manager.write_register = AsyncMock(side_effect=failed_hardware_write)
    # Act
    first = asyncio.create_task(direction.async_select_option("discharge"))
    await started.wait()
    second = asyncio.create_task(direction.async_select_option("charge"))
    await asyncio.sleep(0)
    in_flight_count = coordinator.modbus_manager.write_register.await_count
    release.set()
    await asyncio.gather(first, second)
    set_readback(coordinator, 3000)
    # Assert
    assert in_flight_count == 1
    assert coordinator.modbus_manager.write_register.await_count == 2
    assert coordinator.get_write_protection_snapshot("battery_power_direction") is None
    assert (direction.current_option, power.native_value) == ("discharge", 3000)
