"""Base entity for Anker Solix integration."""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, WRITE_CONDITION_REVERT_DELAY

if TYPE_CHECKING:
    from .coordinator import AnkerSolixOfficialCoordinator

_LOGGER = logging.getLogger(__name__)


class AnkerSolixBaseEntity(CoordinatorEntity):
    """Base class for Anker Solix entities."""

    def __init__(
        self,
        coordinator: AnkerSolixOfficialCoordinator,
        entity_key: str,
        entity_config: dict[str, Any],
    ) -> None:
        """Initialize base entity.

        Args:
            coordinator: Data coordinator instance
            entity_key: Unique entity key
            entity_config: Entity configuration dict
        """
        super().__init__(coordinator)

        self._entity_key = entity_key

        self._config = entity_config
        self._register_address = entity_config.get("address")

        # Set common attributes
        self._attr_has_entity_name = True
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{entity_key}"
        self._attr_translation_key = entity_config.get("translation_key", entity_key)
        self._attr_device_info = coordinator.device_info

        # Set icon if configured
        if "icon" in entity_config:
            self._attr_icon = entity_config["icon"]

    @property
    def available(self) -> bool:
        """Return if entity is available.

        Delegates to CoordinatorEntity, i.e. to `last_update_success`, so
        availability follows the outcome of the latest refresh instead of a
        separately tracked connection flag (issue #117).
        """
        if not super().available:
            return False

        self._log_unreadable_register(self._register_address)

        return True

    def _log_unreadable_register(self, address: int | None, role: str = "own") -> None:
        """Log a register read failure without hiding the entity.

        A read failure must NEVER hide an entity. Whether a feature is supported
        is decided ONLY by `_is_capability_supported`, and only when the mask was
        read successfully and the bit is confirmed unset. An address the firmware
        rejects tells us nothing about support -- it may be unimplemented on this
        build, or temporarily rejected -- so hiding on it would remove controls
        that a capable device is willing to write.
        """
        if address is None or self.coordinator.is_register_available(address):
            return
        _LOGGER.debug(
            "Entity %s: %s register %d (0x%04X) could not be read "
            "(device rejected the address, e.g. Illegal Data Address) - "
            "entity stays VISIBLE, support is decided by the capability mask only",
            self._entity_key,
            role,
            address,
            address,
        )

    def _is_capability_supported(self) -> bool:
        """Check capability_entity + capability_bit gate (parallel machine capability negotiation).

        Only hides an entity when the mask was READ SUCCESSFULLY and the bit is
        confirmed unset. Every "cannot tell yet" case fails open, because a
        mask that could not be read is indistinguishable from a mask of 0 once
        a default value has been substituted -- 0x8007 answers Illegal Data
        Address on some firmware, which previously hid Backup Reserve /
        Charging Limit on devices that do support them.
        """
        capability_entity = self._config.get("capability_entity")
        capability_bit = self._config.get("capability_bit")
        if not capability_entity or capability_bit is None:
            return True

        mask_address = self.coordinator.get_data_point_address(capability_entity)

        if not self.coordinator.data or capability_entity not in self.coordinator.data:
            _LOGGER.debug(
                "Capability gate: %s VISIBLE (fail-open) - mask '%s' (address %s) "
                "was not read this cycle, so support is unknown",
                self._entity_key,
                capability_entity,
                mask_address,
            )
            return True

        if mask_address is not None and not self.coordinator.is_register_available(
            mask_address
        ):
            _LOGGER.debug(
                "Capability gate: %s VISIBLE (fail-open) - mask '%s' register %d "
                "is marked unavailable (read failed, e.g. Illegal Data Address)",
                self._entity_key,
                capability_entity,
                mask_address,
            )
            return True

        mask_value = self.coordinator.data.get(capability_entity)
        try:
            mask = int(mask_value)
        except (ValueError, TypeError):
            _LOGGER.debug(
                "Capability gate: %s VISIBLE (fail-open) - mask '%s' value %r is "
                "not an integer",
                self._entity_key,
                capability_entity,
                mask_value,
            )
            return True

        result = bool(mask & (1 << capability_bit))
        _LOGGER.debug(
            "Capability gate: %s %s - mask '%s' (address %s) read successfully as "
            "0x%04X, bit %d is %s",
            self._entity_key,
            "VISIBLE" if result else "HIDDEN (device reports feature unsupported)",
            capability_entity,
            mask_address,
            mask,
            capability_bit,
            "set" if result else "unset",
        )
        return result

    def _get_raw_value(self, default: Any = None) -> Any:
        """Get raw value from coordinator data.

        If write protection is active for this entity, returns the protected value
        instead of the actual device value. This prevents UI "flash back" when
        device is still processing a write command.

        Args:
            default: Default value if not found

        Returns:
            Raw value from coordinator data (or protected value if active)
        """
        # Check if this entity has write protection active
        is_protected, protected_value = self.coordinator.get_protected_value(self._entity_key)
        if is_protected:
            _LOGGER.debug(
                "Entity %s using protected value: %s (device value: %s)",
                self._entity_key,
                protected_value,
                self.coordinator.data.get(self._entity_key) if self.coordinator.data else None,
            )
            return protected_value

        if not self.coordinator.data:
            return default
        return self.coordinator.data.get(self._entity_key, default)

    def _get_power_direction(self, entity_key: str) -> str:
        """Resolve the virtual direction from a signed power setpoint.

        A pending user write wins until protection expires. Otherwise negative
        values mean charge, positive values mean discharge, and zero means
        charge. Missing/invalid reads retain the last direction or default to
        charge; resolving a display value never writes to the device.
        """
        protected, value = self.coordinator.get_protected_value(entity_key)
        if protected and value in ("charge", "discharge"):
            return value

        raw = (self.coordinator.data or {}).get(entity_key)
        try:
            power = float(raw)
        except (ValueError, TypeError, OverflowError):
            power = math.nan
        if not isinstance(raw, bool) and math.isfinite(power):
            direction = "discharge" if power > 0 else "charge"
            self.coordinator.set_user_selection(entity_key, direction)
            return direction

        direction = self.coordinator.get_user_selection(entity_key)
        return direction if direction in ("charge", "discharge") else "charge"

    def _check_write_condition(
        self, for_write: bool = True
    ) -> tuple[bool, str | None]:
        """Check write_condition before writing.

        Args:
            for_write: True when a user action is being validated, so a blocked
                condition is worth a warning. False when called from a read-only
                property such as `native_value`, which Home Assistant evaluates
                on every state refresh -- warning there repeats forever on any
                device whose condition register is unreadable, burying real
                write failures.

        Returns:
            (passed, hint_translation_key)
        """
        condition = self._config.get("write_condition")
        if not condition:
            return True, None

        log = _LOGGER.warning if for_write else _LOGGER.debug

        if not self.coordinator.data:
            log(
                "Write condition check failed for %s: coordinator.data is None",
                self._entity_key,
            )
            return False, condition.get("hint")

        entity_key = condition.get("entity")
        if not entity_key:
            return True, None

        current_value = self.coordinator.data.get(entity_key)
        if current_value is None:
            log(
                "Write condition check failed for %s: entity '%s' not found in coordinator.data (available keys: %s)",
                self._entity_key,
                entity_key,
                list(self.coordinator.data.keys())[:10],
            )
            return False, condition.get("hint")

        try:
            current_value = float(current_value)
        except (ValueError, TypeError):
            log(
                "Write condition check failed for %s: cannot convert '%s' to float",
                self._entity_key,
                current_value,
            )
            return False, condition.get("hint")

        operator = condition.get("operator", "eq")
        target = condition.get("value")

        passed = self._evaluate_operator(current_value, operator, target)
        _LOGGER.debug(
            "Write condition check for %s: %s %s %s = %s (current_value=%s)",
            self._entity_key,
            current_value,
            operator,
            target,
            passed,
            current_value,
        )
        return passed, condition.get("hint") if not passed else None

    @staticmethod
    def _evaluate_operator(value: float, operator: str, target: Any) -> bool:
        """Evaluate a comparison operator with float tolerance."""
        # Defensive check: if target is None, treat as pass (no condition to check)
        if target is None:
            return True

        # For list-based operators, ensure target is iterable
        if operator in ("in", "not_in"):
            if not isinstance(target, (list, tuple, set)):
                target = [target]
            return (
                any(abs(value - float(t)) < 0.5 for t in target)
                if operator == "in"
                else not any(abs(value - float(t)) < 0.5 for t in target)
            )

        # For numeric comparisons, ensure target is numeric
        if not isinstance(target, (int, float)):
            try:
                target = float(target)
            except (ValueError, TypeError):
                return True

        if operator == "eq":
            if isinstance(target, int) or (isinstance(target, float) and target == int(target)):
                return abs(value - target) < 0.5
            return abs(value - target) < 1e-6
        elif operator == "ne":
            if isinstance(target, int) or (isinstance(target, float) and target == int(target)):
                return abs(value - target) >= 0.5
            return abs(value - target) >= 1e-6
        elif operator == "gt":
            return value > target
        elif operator == "gte":
            return value >= target
        elif operator == "lt":
            return value < target
        elif operator == "lte":
            return value <= target

        return True

    async def _revert_ui_state(self, user_value: Any) -> None:
        """Revert UI state to device value after validation failure.

        Forces a state change event so the frontend receives the revert update,
        then clears the user_selection after a delay to show the device value.

        Args:
            user_value: The user's attempted value (used to force state change).
        """
        self.coordinator.set_user_selection(self._entity_key, user_value)
        self.async_write_ha_state()

        async def _revert_state():
            await asyncio.sleep(WRITE_CONDITION_REVERT_DELAY)
            if self.hass and self.entity_id in self.hass.states.async_entity_ids():
                self.coordinator.clear_user_selection(self._entity_key)
                self.async_write_ha_state()

        self.hass.async_create_task(_revert_state())

    async def _raise_write_condition_error(
        self, hint_key: str | None, user_value: Any = None, persist_user_value: bool = False
    ) -> None:
        """Handle write_condition failure: persist UI state and raise error.

        This ensures the frontend correctly reverts to the device value instead
        of keeping an optimistic update after a failed write.

        Args:
            hint_key: Translation key for the error message.
            user_value: If provided, save to user_selections to force state change.
            persist_user_value: If True, keep user_selection (for select/switch).
                               If False, clear it after forcing state change (for number).
        """
        if user_value is not None:
            if persist_user_value:
                # select/switch: keep user_selection, just update UI
                self.coordinator.set_user_selection(self._entity_key, user_value)
                self.async_write_ha_state()
            else:
                # number: use revert mechanism to show device value
                await self._revert_ui_state(user_value)

        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key=hint_key or "write_condition_not_met",
        )



async def async_setup_entities_with_retry(
    hass: HomeAssistant,
    coordinator: AnkerSolixOfficialCoordinator,
    async_add_entities: AddEntitiesCallback,
    entity_filter: Callable[[str, dict], bool],
    entity_factory: Callable[[AnkerSolixOfficialCoordinator, str, dict], Any],
    platform_name: str,
) -> None:
    """Create this platform's entities from the coordinator's device config.

    The coordinator loads the device configuration during its first refresh, before
    `async_config_entry_first_refresh` returns and therefore before platforms are
    forwarded, so the configuration is always present here. There is deliberately
    no deferred/retry path: the previous one registered a coordinator listener
    that outlived unload and could add entities to a torn-down platform, which is
    what produced the duplicate unique_id errors in issue #117.
    """
    data_points = await coordinator.get_device_data_points()
    if not data_points:
        _LOGGER.warning(
            "No device configuration available for %s, no %s entities created",
            coordinator.ip_address,
            platform_name,
        )
        return

    entities = [
        entity_factory(coordinator, key, config)
        for key, config in data_points.items()
        if entity_filter(key, config)
    ]
    if entities:
        async_add_entities(entities)
        _LOGGER.debug("Added %d %s entities", len(entities), platform_name)
