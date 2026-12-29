"""Implementation of climate zones within the Remeha Modbus integration."""

import logging
from collections.abc import Callable
from datetime import datetime, tzinfo
from enum import IntEnum
from typing import TYPE_CHECKING, Any, cast

from dateutil import relativedelta
from modbus_connection import ModbusUnit
from modbus_connection.model import boolean, enum, repeating_group, string

from aio_remeha_modbus.gtw08.const import (
    MAX_CH_FLOW_TEMPERATURE_SETPOINT,
    MAX_DHW_FLOW_TEMPERATURE_SETPOINT,
    MIN_FLOW_TEMPERATURE_SETPOINT,
    REMEHA_MAX_SPAN,
    REMEHA_TIME_PROGRAM_RESERVED_REGISTERS,
    REMEHA_ZONE_RESERVED_REGISTERS,
    ClimateZoneScheduleId,
    Limits,
    Weekday,
)
from aio_remeha_modbus.gtw08.errors import RemehaApiError
from aio_remeha_modbus.gtw08.model import RemehaComponent
from aio_remeha_modbus.gtw08.time_program import (
    DaySchedule,
    TimeProgram,
    TimeslotActivity,
    TimeslotSetpointType,
)
from aio_remeha_modbus.helpers.fields import float10_range, int16, nullable_binary, uint8, uint16
from aio_remeha_modbus.helpers.gtw08 import (
    TimeOfDay,
    day_schedule_start_address,
    get_current_timeslot,
)
from aio_remeha_modbus.helpers.validation import in_range

if TYPE_CHECKING:
    from aio_remeha_modbus.gtw08.time_program import Timeslot

_LOGGER = logging.getLogger(__name__)


class ClimateZoneType(IntEnum):
    """Enumerates the available zone types."""

    NOT_PRESENT = 0
    CH_ONLY = 1
    CH_AND_COOLING = 2
    DHW = 3
    PROCESS_HEAT = 4
    SWIMMING_POOL = 5
    OTHER = 254


class ClimateZoneFunction(IntEnum):
    """Enumerates the available zone functions."""

    DISABLED = 0
    DIRECT = 1
    MIXING_CIRCUIT = 2
    SWIMMING_POOL = 3
    HIGH_TEMPERATURE = 4
    FAN_CONVECTOR = 5
    DHW_TANK = 6
    ELECTRICAL_DHW_TANK = 7
    TIME_PROGRAM = 8
    PROCESS_HEAT = 9
    DHW_LAYERED = 10
    DHW_BIC = 11
    DHW_COMMERCIAL_TANK = 12
    DHW_PRIMARY = 254

    def is_supported(self) -> bool:
        """Return whether this `ClimateZoneFunction` is currently supported within this integration."""
        return self in {
            ClimateZoneFunction.MIXING_CIRCUIT,
            ClimateZoneFunction.DHW_PRIMARY,
        }

    def has_cooling_capability(self) -> bool:
        """Return whether this `ClimateZoneFunction` supports cooling."""
        return self in {
            ClimateZoneFunction.MIXING_CIRCUIT,
            ClimateZoneFunction.FAN_CONVECTOR,
        }


class ClimateZoneMode(IntEnum):
    """Enumerates the modes a zone can be in."""

    SCHEDULING = 0
    MANUAL = 1
    ANTI_FROST = 2


class ClimateZoneActivity(IntEnum):
    """Enumerates the available zone activities."""

    ANTI_FROST = 0

    REDUCED = 1

    COMFORT = 2

    LEGIONNEL = 3


class ClimateZoneHeatingMode(IntEnum):
    """The mode the zone is currently functioning in."""

    STANDBY = 0
    HEATING = 1
    COOLING = 2


class ClimateZoneRunningMode(IntEnum):
    """The current running mode on the zone."""

    SCHEDULING = 0
    MANUAL = 1
    ANTI_FROST = 2
    TEMPORARY = 3
    HOLIDAY = 4


def _writable_schedule_id() -> Callable[[Any], Any]:
    """Validate the given `ClimateZoneScheduleId` for writing."""

    def _validate(value: ClimateZoneScheduleId) -> ClimateZoneScheduleId:
        if value == ClimateZoneScheduleId.SCHEDULE_4:
            raise TypeError(f"Schedule {ClimateZoneScheduleId.SCHEDULE_4.name} is not writable")

        return value

    return _validate


def _map_selected_schedule_for_read(
    zone_mode: ClimateZoneMode,
    zone_function: ClimateZoneFunction,
    appliance_requires_cooling: bool,
    selected_schedule: int | None,
) -> ClimateZoneScheduleId | None:
    """Map `selected_schedule` to the correct `ClimateZoneScheduleId` for reading.

    Remeha stores the cooling schedule in schedule 4, but writing that to
    `selected_schedule` raises an exception since it only allows the values
    of schedule 1 through 3.
    """
    return (
        ClimateZoneScheduleId.SCHEDULE_4
        if zone_mode is ClimateZoneMode.SCHEDULING
        and zone_function.has_cooling_capability()
        and appliance_requires_cooling
        else (ClimateZoneScheduleId(selected_schedule) if selected_schedule is not None else None)
    )


def _map_selected_schedule_for_write(
    selected_schedule: ClimateZoneScheduleId,
) -> ClimateZoneScheduleId:
    """Map `selected_schedule` to the correct `ClimateZoneScheduleId` for writing.

    Remeha stores the cooling schedule in schedule 4, but writing that to
    `selected_schedule` raises an exception since it only allows the values
    of schedule 1 through 3.
    """
    return (
        ClimateZoneScheduleId.SCHEDULE_1
        if selected_schedule is ClimateZoneScheduleId.SCHEDULE_4
        else selected_schedule
    )


def is_domestic_hot_water(type: ClimateZoneType, function: ClimateZoneFunction) -> bool:
    """Return whether the given type and function resolve to a DHW zone type."""

    return type == ClimateZoneType.DHW or (
        type == ClimateZoneType.OTHER
        and function
        in {
            ClimateZoneFunction.DHW_BIC,
            ClimateZoneFunction.DHW_COMMERCIAL_TANK,
            ClimateZoneFunction.DHW_LAYERED,
            ClimateZoneFunction.DHW_PRIMARY,
            ClimateZoneFunction.DHW_TANK,
            ClimateZoneFunction.ELECTRICAL_DHW_TANK,
        }
    )


def is_central_heating(type: ClimateZoneType, function: ClimateZoneFunction) -> bool:
    """Return whether the given type and function resolve to a CH zone type.

    This method is meant to be used by the API, in situations where no `ClimateZone`
    is available (yet).
    """

    return type in {
        ClimateZoneType.CH_ONLY,
        ClimateZoneType.CH_AND_COOLING,
    } or (type == ClimateZoneType.OTHER and function == ClimateZoneFunction.MIXING_CIRCUIT)


# Moving this to time_program.py (its preferred location) results in a cyclic dependency.
def get_default_timeslot_activity(
    zone_type: ClimateZoneType, zone_function: ClimateZoneFunction
) -> TimeslotActivity:
    """Determine the default time slot activity for the given climate zone data.

    Args:
        zone_type (ClimateZoneType): The zone type.
        zone_function (ClimateZoneFunction): The zone function.

    """

    if is_domestic_hot_water(zone_type, zone_function):
        match zone_function:
            case ClimateZoneFunction.DHW_PRIMARY:
                return TimeslotActivity.DHW_PRIMARY
            case _:
                return TimeslotActivity.DHW

    return TimeslotActivity.HEAT_COOL


class ClimateZone(RemehaComponent):  # ruff: ignore[too-many-public-methods]
    """Defines a climate zone following the GTW-08 parameter list.

    In the GTW-08 parameter list, a climate zone contains all fields for all zone types.
    The API must stay as close as possible to the original mapping and therefore a
    `ClimateZone` does not differentiate between zone types.
    However, the entities created from `ClimateZone` instances have distinct types for all supported zone types.
    """

    max_span = REMEHA_MAX_SPAN
    register_ranges = ((640, 646), (648, 968), (971, 976), (978, 981), (1100, 1120))

    type = enum(address=640, enum_type=ClimateZoneType, nan=0xFF)
    """The type of climate zone"""

    function = enum(address=641, enum_type=ClimateZoneFunction, nan=0xFF)
    """The climate zone function"""

    short_name = string(address=642, length=3)
    """The climate zone short name"""

    owning_device = uint8(address=646)
    """The id of the device owning the zone."""

    mode = enum(address=649, enum_type=ClimateZoneMode, nan=0xFF, writable=True)
    """The current mode the zone is in."""

    room_setpoint_1 = uint16(address=650, scale=0.1, writable=in_range(range(5, 31)), unit="°C")
    """Room setpoint in ECO mode"""

    room_setpoint_2 = uint16(address=651, scale=0.1, writable=in_range(range(5, 31)), unit="°C")
    """Room setpoint in COMFORT mode"""

    room_setpoint_3 = uint16(address=652, scale=0.1, writable=in_range(range(5, 31)), unit="°C")
    """Room setpoint in AWAY mode"""

    room_setpoint_4 = uint16(address=653, scale=0.1, writable=in_range(range(5, 31)), unit="°C")
    """Room setpoint in MORNING mode"""

    room_setpoint_5 = uint16(address=654, scale=0.1, writable=in_range(range(5, 31)), unit="°C")
    """Room setpoint in EVENING mode"""

    room_cooling_setpoint_1 = uint16(address=656, scale=0.1, writable=True, unit="°C")
    """Cooling setpoint in ECO mode"""

    room_cooling_setpoint_2 = uint16(address=657, scale=0.1, writable=True, unit="°C")
    """Cooling setpoint in COMFORT mode"""

    room_cooling_setpoint_3 = uint16(address=658, scale=0.1, writable=True, unit="°C")
    """Cooling setpoint in AWAY mode"""

    room_cooling_setpoint_4 = uint16(address=659, scale=0.1, writable=True, unit="°C")
    """Cooling setpoint in MORNING mode"""

    room_cooling_setpoint_5 = uint16(address=660, scale=0.1, writable=True, unit="°C")
    """Cooling setpoint in EVENING mode"""

    room_holiday_setpoint = uint16(address=661, scale=0.1, writable=True, unit="°C")
    """The setpoint for holiday mode"""

    temporary_room_setpoint = uint16(address=663, scale=0.1, writable=True, unit="°C")
    """Temporary room setpoint override. Only available when mode is SCHEDULING.

    Do not write to this field directly, instead call `await zone.async_set_current_setpoint()`
    """

    room_manual_setpoint = uint16(address=664, scale=0.1, writable=True, unit="°C")
    """The current room temperature setpoint"""

    dhw_comfort_setpoint = uint16(address=665, scale=0.01, writable=True, unit="°C")
    """The setpoint for DHW in comfort mode"""

    dhw_reduced_setpoint = uint16(address=666, scale=0.01, writable=True, unit="°C")
    """The setpoint for DHW in reduced (eco) mode"""

    dhw_holiday_setpoint = uint16(address=667, scale=0.01, writable=True, unit="°C")
    """The setpoint for DHW in holiday mode"""

    flow_max_setpoint = uint16(address=672, scale=0.01, writable=True, unit="°C")
    """The maximum flow temperature setpoint.
    Validation requires more context than a ``WriteValidator`` provides,
    so validation is done in ``ClimateZone.async_set_flow_max_setpoint()``.
    """

    heating_curve_slope = uint8(address=674, scale=0.1, writable=True)
    """The slope of the heating curve of the zone"""

    heating_curve_base_comfort = uint16(
        address=675, scale=0.1, writable=float10_range(15.0, 75.0), unit="°C"
    )
    """The heating curve base temperature in comfort mode. 15 °C means off."""

    heating_curve_base_reduced = uint16(
        address=676, scale=0.1, writable=float10_range(15.0, 75.0), unit="°C"
    )
    """The heating curve base temperature in reduced mode. 15 °C means off."""

    dhw_calorifier_hysteresis = uint16(address=686, scale=0.01, writable=True, unit="°C")
    """Hysteresis to start DHW tank load"""

    _selected_schedule = enum(
        address=688, enum_type=ClimateZoneScheduleId, nan=0xFF, writable=_writable_schedule_id()
    )
    """The currently selected schedule id.

    Although this property is optional, it needn't be `None` if `mode != ClimateZoneMode.SCHEDULING`.
    """

    available_schedules = repeating_group(
        4, TimeProgram, stride=REMEHA_TIME_PROGRAM_RESERVED_REGISTERS
    )

    _holiday_mode_start_time = nullable_binary(address=971, count=3, writable=True)
    """Start time of holiday mode"""

    _holiday_mode_end_time = nullable_binary(address=974, count=3, writable=True)
    """End time of holiday mode"""

    _temporary_room_setpoint_end_time = nullable_binary(address=978, count=3, writable=True)
    """End time of temporary room setpoint override"""

    flow_temperature = int16(address=1100, scale=0.01, unit="°C")
    """The current flow water temperature of the zone.

    For a domestic hot water zone this is the outgoing DHW temperature.
    """

    room_temperature = int16(address=1104, scale=0.1, unit="°C")
    """The current room temperature"""

    activity = enum(address=1107, enum_type=ClimateZoneActivity, nan=0xFF)
    """The current zone activity"""

    running_mode = enum(address=1108, enum_type=ClimateZoneRunningMode, nan=0xFF)
    """The manner in which the zone is currently controlled."""

    heating_mode = enum(address=1109, enum_type=ClimateZoneHeatingMode, nan=0xFF)
    """The current heating mode of the climate zone"""

    pump_running = boolean(address=1110)
    """Whether the zone pump is currently running"""

    dhw_tank_temperature = int16(address=1119, scale=0.01, unit="°C")
    """The current DHW tank temperature (bottom sensor)"""

    dhw_tank_temperature_top = int16(address=1120, scale=0.01, unit="°C")
    """The current DHW tank temperature (top sensor)"""

    id: int
    """The one-based sequence id of this zone."""

    time_zone: tzinfo | None
    """The time zone of the related appliance"""

    appliance_requires_cooling: Callable[[], bool]
    """Whether the related appliance requires cooling"""

    def __init__(
        self,
        unit: ModbusUnit,
        *,
        sequence_id: int = 1,
        time_zone: tzinfo | None = None,
        appliance_requires_cooling: Callable[[], bool] = lambda: False,
    ) -> None:
        """Create a new ClimateZone component."""

        super().__init__(
            unit, index=1, base_offset=(sequence_id - 1) * REMEHA_ZONE_RESERVED_REGISTERS
        )

        self.id = sequence_id
        self.time_zone = time_zone
        self.appliance_requires_cooling = appliance_requires_cooling

    @property
    def selected_schedule(self) -> ClimateZoneScheduleId | None:
        """The mapped selected schedule.

        Remeha stores the cooling schedule in schedule 4, but writing that to
        `selected_schedule` raises an exception since it only allows the values
        of schedule 1 through 3.

        The API transparently maps this so that users can r/w the selected
        schedule intuitively.
        """

        return (
            _map_selected_schedule_for_read(
                zone_mode=self.mode,
                zone_function=self.function,
                appliance_requires_cooling=self.appliance_requires_cooling(),
                selected_schedule=self._selected_schedule,
            )
            if self._selected_schedule is not None
            and self.mode is not None
            and self.function is not None
            else None
        )

    @property
    def current_schedule(self) -> dict[Weekday, list[Timeslot] | None]:
        """The selected schedule.

        If no schedule was selected, this method returns the dict with all
        time slots set to `None`.
        """

        selected = self.selected_schedule
        if selected is None:
            return dict.fromkeys(Weekday)

        time_program = self.available_schedules[selected]
        return {day: time_program.day_schedules[day].slots for day in Weekday}

    @property
    def holiday_mode_start_time(self) -> datetime | None:
        """The start time of the holiday mode.

        The returned `datetime` is in the configured time zone of `self.time_zone`.

        Returns:
            datetime | None: The start time, or `None` if it has not been set.

        """

        if self._holiday_mode_start_time is None:
            return None

        return TimeOfDay.from_bytes(data=self._holiday_mode_start_time, time_zone=self.time_zone)

    @property
    def holiday_mode_end_time(self) -> datetime | None:
        """The end time of the holiday mode.

        The returned `datetime` is in the configured time zone of `self.time_zone`.

        Returns:
            datetime | None: The end time, or `None` if it has not been set.

        """

        if self._holiday_mode_end_time is None:
            return None

        return TimeOfDay.from_bytes(data=self._holiday_mode_end_time, time_zone=self.time_zone)

    @property
    def temporary_room_setpoint_end_time(self) -> datetime | None:
        """The end time of the temporary room setpoint override.

        The returned `datetime` is in the configured time zone of `self.time_zone`.

        Returns:
            datetime | None: The end time, or `None` if it has not been set.

        """

        if self._temporary_room_setpoint_end_time is None:
            return None

        return TimeOfDay.from_bytes(
            data=self._temporary_room_setpoint_end_time, time_zone=self.time_zone
        )

    def _get_cooling_scheduling_setpoint(self, time_slot: Timeslot) -> float | None:
        match time_slot.setpoint_type:
            case TimeslotSetpointType.ECO:
                return self.room_cooling_setpoint_1
            case TimeslotSetpointType.COMFORT:
                return self.room_cooling_setpoint_2
            case TimeslotSetpointType.AWAY:
                return self.room_cooling_setpoint_3
            case TimeslotSetpointType.MORNING:
                return self.room_cooling_setpoint_4
            case TimeslotSetpointType.EVENING:
                return self.room_cooling_setpoint_5
            case TimeslotSetpointType.CUSTOM:
                return float(time_slot.activity)

        return None

    def _get_heating_scheduling_setpoint(self, time_slot: Timeslot) -> float | None:
        match time_slot.setpoint_type:
            case TimeslotSetpointType.ECO:
                return self.room_setpoint_1
            case TimeslotSetpointType.COMFORT:
                return self.room_setpoint_2
            case TimeslotSetpointType.AWAY:
                return self.room_setpoint_3
            case TimeslotSetpointType.MORNING:
                return self.room_setpoint_4
            case TimeslotSetpointType.EVENING:
                return self.room_setpoint_5
            case TimeslotSetpointType.CUSTOM:
                return float(time_slot.activity)

        return None

    def _get_current_ch_scheduling_setpoint(self) -> float | None:
        if self.temporary_room_setpoint_end_time is not None:
            if (
                self.temporary_room_setpoint_end_time is not None
                and self.temporary_room_setpoint_end_time >= datetime.now(tz=self.time_zone)
            ):
                # A setpoint override is currently active.
                return self.temporary_room_setpoint

        schedule = self.current_schedule
        current_timeslot: Timeslot | None = get_current_timeslot(
            schedule=schedule, time_zone=self.time_zone
        )

        if current_timeslot is None:
            _LOGGER.warning(
                "Cannot determine current CH setpoint because current timeslot failed to resolve."
            )
            return None

        if self.selected_schedule is None:
            _LOGGER.warning(
                "Cannot determine current CH setpoint because it's in scheduling mode but no schedule has been selected."
            )
            return None

        if self.selected_schedule.is_cooling_schedule():
            return self._get_cooling_scheduling_setpoint(current_timeslot)

        return self._get_heating_scheduling_setpoint(current_timeslot)

    def _get_current_dhw_scheduling_setpoint(self) -> float | None:
        if self.temporary_room_setpoint_end_time is not None:
            if (
                self.temporary_room_setpoint_end_time is not None
                and self.temporary_room_setpoint_end_time >= datetime.now(tz=self.time_zone)
            ):
                # A setpoint override is currently active.
                return self.temporary_room_setpoint

        current_timeslot: Timeslot | None = get_current_timeslot(
            schedule=self.current_schedule, time_zone=self.time_zone
        )
        if current_timeslot is not None:
            match current_timeslot.setpoint_type:
                case TimeslotSetpointType.ECO:
                    return self.dhw_reduced_setpoint
                case TimeslotSetpointType.COMFORT:
                    return self.dhw_comfort_setpoint

        return None

    async def _async_temporary_room_setpoint_override(
        self, setpoint: float, hours: int = 2
    ) -> None:
        """Override the current scheduling setpoint for 2 hours.

        Args:
            setpoint (float): The temporary setpoint.
            hours (int): The  override duration in hours

        """
        await self.write("temporary_room_setpoint", setpoint)

        now: datetime = datetime.now(tz=self.time_zone)
        override_end_time: datetime = now + relativedelta.relativedelta(hours=hours)
        await self.write("_temporary_room_setpoint_end_time", TimeOfDay.to_bytes(override_end_time))

    def _current_setpoint_ch(self) -> float | None:
        if self.running_mode is ClimateZoneRunningMode.HOLIDAY:
            return self.room_holiday_setpoint

        match self.mode:
            case ClimateZoneMode.SCHEDULING:
                return self._get_current_ch_scheduling_setpoint()
            case ClimateZoneMode.MANUAL:
                return self.room_manual_setpoint
            case ClimateZoneMode.ANTI_FROST:
                return self.min_temp

        return None

    def _current_setpoint_dhw(self) -> float | None:
        if self.running_mode is ClimateZoneRunningMode.HOLIDAY:
            return self.dhw_holiday_setpoint

        match self.mode:
            case ClimateZoneMode.SCHEDULING:
                return self._get_current_dhw_scheduling_setpoint()
            case ClimateZoneMode.MANUAL:
                return self.dhw_comfort_setpoint
            case ClimateZoneMode.ANTI_FROST:
                return self.dhw_reduced_setpoint

        return None

    @property
    def current_setpoint(self) -> float | None:
        """The current setpoint of this zone.

        The actual returned setpoint field depends on the type of zone and
        the current zone mode.

        Returns:
            `float`: The current zone setpoint, or `None` if zone type or mode does not support a current setpoint.

        """

        if self.is_central_heating():
            return self._current_setpoint_ch()
        if self.is_domestic_hot_water():
            return self._current_setpoint_dhw()

        _LOGGER.warning("Current setpoint not supported for climate zones of type %s", self.type)
        return None

    @property
    def current_temparature(self) -> float:
        """The current temperature of this zone.

        The actual returned temperature field depends on the type of zone.
        """

        if self.is_central_heating():
            return cast(float, self.room_temperature)

        if self.is_domestic_hot_water():
            return cast(
                float,
                self.dhw_tank_temperature_top
                if self.dhw_tank_temperature_top is not None
                else self.dhw_tank_temperature,
            )

        _LOGGER.warning("Current temperature not supported for climate zones of type %s", self.type)
        return -1

    @property
    def max_temp(self) -> float:
        """The highest allowed setpoint for this zone.

        The maximum temperature differs per zone type:
        * For DHW (Domestinc Hot Water) it's 65 degrees C
        * For CH (Central Heating) or mixing circuits it's 30 degrees C
        * For all others it's the lowest value of the above.
        This is to ensure unknown zone types won't get a flow temperature they can't handle.
        """

        if self.is_central_heating():
            return Limits.CH_MAX_TEMP

        if self.is_domestic_hot_water():
            return Limits.DHW_MAX_TEMP

        return min(Limits.CH_MAX_TEMP, Limits.DHW_MAX_TEMP)

    @property
    def min_temp(self) -> float:
        """The lowest allowed setpoint for this zone.

        The minimum temperature differs per zone type:
        * For DHW (Domestinc Hot Water) it's 6 degrees C
        * For CH (Central Heating) or mixing circuits it's 10 degrees C
        * For all others it's the highest value of the above.
        This is to ensure unknown zone types won't get a flow temperature they can't handle.
        """

        if self.is_central_heating():
            return Limits.CH_MIN_TEMP

        if self.is_domestic_hot_water():
            return Limits.DHW_MIN_TEMP

        return max(Limits.CH_MIN_TEMP, Limits.DHW_MIN_TEMP)

    def has_cooling_capability(self) -> bool:
        """Whether this type of climate zone is capable of cooling."""

        return cast(ClimateZoneFunction, self.function).has_cooling_capability()

    def is_central_heating(self) -> bool:
        """Determine if this zone is a CH (central heating) zone."""

        return is_central_heating(
            cast(ClimateZoneType, self.type), cast(ClimateZoneFunction, self.function)
        )

    def is_domestic_hot_water(self) -> bool:
        """Determine if this zone is a DHW (domestic hot water) zone."""

        return is_domestic_hot_water(
            cast(ClimateZoneType, self.type), cast(ClimateZoneFunction, self.function)
        )

    async def async_set_mode(self, mode: ClimateZoneMode) -> None:
        """Set the mode of this zone."""

        await self.write("mode", mode)

    async def _async_set_current_setpoint_ch(self, setpoint: float) -> None:
        if self.running_mode is ClimateZoneRunningMode.HOLIDAY:
            await self.write("room_holiday_setpoint", setpoint)
            return

        match self.mode:
            case ClimateZoneMode.SCHEDULING:
                await self._async_temporary_room_setpoint_override(
                    setpoint, hours=cast(int, Limits.SCHEDULING_SETPOINT_OVERRIDE_DURATION)
                )
            case ClimateZoneMode.MANUAL:
                await self.write("room_manual_setpoint", setpoint)

    async def _async_set_current_setpoint_dhw(self, setpoint: float) -> None:
        if self.running_mode is ClimateZoneRunningMode.HOLIDAY:
            await self.write("dhw_holiday_setpoint", setpoint)
            return

        match self.mode:
            case ClimateZoneMode.SCHEDULING:
                # DHW does not support a temporary setpoint override, at least
                # through modbus the and Remeha Home app.
                # Update schedule instead.
                _LOGGER.warning(
                    "Overriding DHW climate scheduling setpoint not supported; adjust schedule to do this."
                )
            case ClimateZoneMode.MANUAL:
                await self.write("dhw_comfort_setpoint", setpoint)
            case ClimateZoneMode.ANTI_FROST:
                await self.write("dhw_reduced_setpoint", setpoint)

    async def async_set_current_setpoint(self, setpoint: float) -> None:
        """Set the current setpoint of this zone.

        Args:
            setpoint (float): The target temperature in °C.

        """

        # Check requested setpoint against min/max
        if setpoint < self.min_temp or setpoint > self.max_temp:
            _LOGGER.warning(
                "Ignoring requested setpoint of %0.2f since it is outside allowed range (%0.2f, %0.2f)",
                setpoint,
                self.min_temp,
                self.max_temp,
            )
            return

        if self.is_central_heating():
            await self._async_set_current_setpoint_ch(setpoint)

        elif self.is_domestic_hot_water():
            await self._async_set_current_setpoint_dhw(setpoint)

        else:
            _LOGGER.warning(
                "Setting setpoint not supported for climate zones of type %s", self.type
            )

    async def async_set_room_setpoint_1(self, value: float) -> None:
        """Write the `ECO` room setpoint for heating."""

        await self.write("room_setpoint_1", value)

    async def async_set_room_setpoint_2(self, value: float) -> None:
        """Write the `COMFORT` room setpoint for heating."""

        await self.write("room_setpoint_2", value)

    async def async_set_room_setpoint_3(self, value: float) -> None:
        """Write the `AWAY` room setpoint for heating."""

        await self.write("room_setpoint_3", value)

    async def async_set_room_setpoint_4(self, value: float) -> None:
        """Write the `MORNING` room setpoint for heating."""

        await self.write("room_setpoint_4", value)

    async def async_set_room_setpoint_5(self, value: float) -> None:
        """Write the `EVENING` room setpoint for heating."""

        await self.write("room_setpoint_5", value)

    async def async_set_room_cooling_setpoint_1(self, value: float) -> None:
        """Write the `ECO` room setpoint."""

        await self.write("room_cooling_setpoint_1", value)

    async def async_set_room_cooling_setpoint_2(self, value: float) -> None:
        """Write the `COMFORT` room setpoint."""

        await self.write("room_cooling_setpoint_2", value)

    async def async_set_room_cooling_setpoint_3(self, value: float) -> None:
        """Write the `AWAY` room setpoint."""

        await self.write("room_cooling_setpoint_3", value)

    async def async_set_room_cooling_setpoint_4(self, value: float) -> None:
        """Write the `MORNING` room setpoint."""

        await self.write("room_cooling_setpoint_4", value)

    async def async_set_room_cooling_setpoint_5(self, value: float) -> None:
        """Write the `EVENING` room setpoint."""

        await self.write("room_cooling_setpoint_5", value)

    async def async_set_flow_max_setpoint(self, value: float) -> None:
        """Write the maximum setpoint of the flow temperature.

        Args:
            value (float): The maximum flow temperature setpoint.

        Raises:
            `ValueError`: If the given value exceeds the hard maximum for this zone type,
                or if it falls below the hard minimum.

        """

        if value < MIN_FLOW_TEMPERATURE_SETPOINT:
            raise ValueError(
                f"Provided maximum flow temperature {value} falls below its hard minimum of {MIN_FLOW_TEMPERATURE_SETPOINT}."
            )

        if self.is_central_heating() and value > MAX_CH_FLOW_TEMPERATURE_SETPOINT:
            raise ValueError(
                f"Provided maximum flow temperature {value} exceeds its hard maximum of {MAX_CH_FLOW_TEMPERATURE_SETPOINT}."
            )

        if self.is_domestic_hot_water() and value > MAX_DHW_FLOW_TEMPERATURE_SETPOINT:
            raise ValueError(
                f"Provided maximum flow temperature {value} exceeds its hard maximum of {MAX_DHW_FLOW_TEMPERATURE_SETPOINT}."
            )

        await self.write("flow_max_setpoint", value)

    async def async_set_heating_curve_slope(self, value: float) -> None:
        """Write the slope of the heating curve (parameter CP230)."""

        await self.write("heating_curve_slope", value)

    async def async_set_heating_curve_base_comfort(self, value: float) -> None:
        """Write the heating curve base temperature in comfort mode (parameter CP210).

        Args:
            value (float): The base temperature in degrees C. 15 °C means off.

        """

        await self.write("heating_curve_base_comfort", value)

    async def async_set_heating_curve_base_reduced(self, value: float) -> None:
        """Write the heating curve base temperature in reduced mode (parameter CP220).

        Args:
            value (float): The base temperature in degrees C. 15 °C means off.

        """

        await self.write("heating_curve_base_reduced", value)

    async def async_set_dhw_calorifier_hysteresis(self, value: float) -> None:
        """Write the DHW Calorifier Hysteresis.

        Args:
            value (float): The hysteresis in degrees C.

        """

        await self.write("dhw_calorifier_hysteresis", value)

    async def async_set_selected_schedule(self, value: ClimateZoneScheduleId) -> None:
        """Write the selected schedule.

        Only schedules 1-3 can be written. If schedule 4 is provided,
        it is transparently mapped to schedule 1 before writing.

        Args:
            value (ClimateZoneScheduleId): The schedule to select.

        """

        await self.write(
            "_selected_schedule",
            _map_selected_schedule_for_write(
                selected_schedule=value,
            ),
        )

    async def async_set_current_schedule(
        self, schedule_id: ClimateZoneScheduleId, schedule: dict[Weekday, list[Timeslot] | None]
    ) -> None:
        """Write a full schedule.

        Setting the current schedule also updates `selected_schedule` to `schedule_id`.

        Raises:
            RemehaApiError(`translation_key="schedule_write_not_supported"`):
                If this zone is neither a DHW zone nor a cooling schedule (`schedule_4`).

            RemehaApiError(`translation_key="invalid_schedule"`): If `schedule` doesn't contain
                a value for each `Weekday`.

        """

        # All week days must be assigned a schedule.
        if len(schedule) != len(Weekday):
            raise RemehaApiError("invalid_schedule")

        # Writing a schedule is only supported for DHW schedules and CH cooling schedules
        if self.is_domestic_hot_water() or schedule_id.is_cooling_schedule():
            # Select the current schedule if required
            if self.selected_schedule is not schedule_id:
                await self.async_set_selected_schedule(schedule_id)

            # Sequentially write all schedules.
            for day in Weekday:
                day_schedule_start = day_schedule_start_address(
                    self.id, schedule_id=schedule_id, day=day
                )
                day_schedule = DaySchedule(
                    unit=self._unit,
                    base_offset=day_schedule_start,
                )

                await day_schedule.async_set_time_slots(schedule[day] or [])
        else:
            raise RemehaApiError("schedule_write_not_supported")

    async def async_set_day_schedule(
        self, schedule_id: ClimateZoneScheduleId, day: Weekday, time_slots: list[Timeslot]
    ) -> None:
        """Write a schedule for a single day.

        Setting a day schedule does not select it. For that, call ``async_set_selected_schedule()``.

        Args:
            schedule_id (ClimateZoneScheduleId): The containing schedule.
            day (Weekday): The week day of the time slots.
            time_slots (list[Timeslot]): The time slots to set.

        """

        day_schedule_start = day_schedule_start_address(self.id, schedule_id, day)
        day_schedule = DaySchedule(unit=self._unit, base_offset=day_schedule_start)

        await day_schedule.async_set_time_slots(time_slots)

    async def async_enable_holiday_mode(self, start: datetime, end: datetime) -> None:
        """Enable the holiday mode when time is between `start` and `end`.

        Conditions:
        * The holiday mode is automatically activated when the current time is between `start` and `end`.
        * Neither `start` nor `end` are allowed to be in the past.
        * `end` must be after `start`

        The modbus registers are not time zone aware, so any `tzinfo` of `start` and `end` is
        replaced by `self.time_zone`: 14:00 means 14:00 on the appliance, whatever the `tzinfo`.

        Args:
            start (datetime): The start date/time of the holiday mode.
            end (datetime): The end date/time of the holiday mode.

        Raises:
            ValueError: if one or more conditions are not met.

        """

        start = start.replace(tzinfo=self.time_zone)
        end = end.replace(tzinfo=self.time_zone)

        today = datetime.now(tz=self.time_zone).date()
        if start.date() < today or end.date() < today:
            raise ValueError(
                "Cannot enable holiday mode: both 'start' and 'end' must be today or later."
            )

        if end <= start:
            raise ValueError(
                f"Cannot enable holiday mode: end time {end} must be after start time {start}."
            )

        await self.write("_holiday_mode_start_time", TimeOfDay.to_bytes(start))
        await self.write("_holiday_mode_end_time", TimeOfDay.to_bytes(end))

    async def async_disable_holiday_mode(self) -> None:
        """Disable the holiday mode.

        The holiday mode is also disabled if planned in the future.
        """

        epoch_bytes = TimeOfDay.epoch_bytes()
        await self.write("_holiday_mode_start_time", epoch_bytes)
        await self.write("_holiday_mode_end_time", epoch_bytes)

    def __eq__(self, other: object) -> bool:
        """Compare this `ClimateZone` with another for equality.

        For equality, only the properties ``id``, ``type`` and ``function`` are considered.

        Returns:
            `bool`: `True` if the objects are considered equal, `False` otherwise.

        """
        if isinstance(other, self.__class__):
            return (
                self.id == other.id and self.type == other.type and self.function == other.function
            )

        return False

    def __hash__(self) -> int:
        """Return a hash of this zone."""

        return hash(frozenset(vars(self)))
