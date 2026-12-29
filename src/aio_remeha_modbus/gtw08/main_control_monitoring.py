"""Implementation of the main control monitoring sub-unit."""

import inspect
import logging
from enum import IntEnum, IntFlag, auto

from modbus_connection.model import CoilField, DiscreteInputField, RegisterField, enum, flags

from aio_remeha_modbus.gtw08.const import REMEHA_MAX_SPAN
from aio_remeha_modbus.gtw08.model import RemehaComponent
from aio_remeha_modbus.gtw08.system_discovery_table import DeviceBoard
from aio_remeha_modbus.helpers.fields import float10_range, int16, uint8, uint16
from aio_remeha_modbus.helpers.validation import in_range

_LOGGER = logging.getLogger(__name__)


class ApplianceDemandStatus(IntFlag):
    """The appliance demand status shows bit fields from register 275."""

    UNMIXED_CIRCUITS_RELEASED = auto()
    """Whether unmixed circuits are released."""

    MIXED_CIRCUITS_RELEASED = auto()
    """Whether mixed circuits are released."""

    VALVES_OPEN_OR_PUMP_RUNNING_SAFETY = auto()
    """Whether all valves are open / pump is running within safety."""

    MANUAL_HEAT_DEMAND_ACTIVE = auto()
    """Whether manual heat demand is active."""

    COOLING_ALLOWED = auto()
    """Whether cooling is allowed at the appliance level.

    This refers to the appliance as a whole, not to an individual zone, so it may be
    `True` while no zone that is able to cool exists.
    """

    DHW_CIRCUITS_RELEASED = auto()
    """Whether DHW circuits are released."""

    BURNER_UNIT_ACTIVE = auto()
    """Whether the burner/generator unit is active."""


class ApplianceErrorPriority(IntEnum):
    """The available error priority types."""

    LOCKING = 0
    """For safety reasons, the appliance has stopped working and requires a manual reset."""

    BLOCKING = 3
    """To prevent future damage, the appliance has stopped temporarily.
    If the problem has been solved, the appliance will recover automatically.
    """

    WARNING = 6
    """The appliance has encountered and error. Refer to the manual to fix the issue."""

    NO_ERROR = 255
    """Normal state, no current error."""


class MonitoringStatus(IntFlag):
    """The appliance monitoring status shows various boolean status fields about the appliance."""

    FLAME_ON = 2**16
    """Whether the appliance flame is on."""

    HEAT_PUMP_ON = 2**17
    """Whether the appliance heat pump is on."""

    ELECTRICAL_BACKUP_ON = 2**18
    """Whether the central heating electrical backup is on."""

    ELECTRICAL_BACKUP2_ON = 2**19
    """Whether the 2nd central heating electrical backup is on."""

    DHW_ELECTRICAL_BACKUP_ON = 2**20
    """Whether the DHW electrical backup is on."""

    SERVICE_REQUIRED = 2**21
    """Whether the appliance requires service."""

    POWER_DOWN_RESET_NEEDED = 2**22
    """Whether the appliance must be powered down and reset. Leave it powered off at least 20 seconds."""

    WATER_PRESSURE_LOW = 2**23
    """Whether the water pressure is low."""

    APPLIANCE_PUMP_ON = 2**0
    """Whether the main pump is on."""

    THREE_WAY_VALVE_OPEN = 2**1
    """Whether the 3-way valve is open."""

    THREE_WAY_VALVE = 2**2
    """Unknown, but relate to 3-way valve obviously."""

    THREE_WAY_VALVE_CLOSED = 2**3
    """Whether the 3-way valve is closed."""

    DHW_ACTIVE = 2**4
    """Whether the DHW system is active."""

    CH_ACTIVE = 2**5
    """Whether the CH system is active."""

    COOLING_ACTIVE = 2**6
    """Whether the cooling system is active."""


class ModbusMapping(IntEnum):
    """The available mapping types for remote controlled heat demand."""

    DEFAULT = 0
    """Register 259 uses `7` for heating and `8` for cooling."""

    SIEMENS_COMPATIBILITY = 1
    """Register 259 uses `2` for heating and `1` for cooling."""


class RemoteControlType(IntEnum):
    """The available types of remote control."""

    REMOTE_MANAGEMENT_BOTH = 0
    """Remote management of power and temperature."""

    REMOTE_MANAGEMENT_POWER = 1
    """Remote management of power only."""

    REMOTE_MANAGEMENT_TEMPERATURE = 2
    """Remote management of temperature only."""

    MONITORING_ONLY = 3
    """Remote monitoring only."""


class RemoteHeatDemandType(IntEnum):
    """The available types of remote controlled heat demand."""

    NONE = 0
    """Turn off heat demand."""

    COOLING_SIEMENS = 1
    """The power- or temperature request is meant for cooling (Siemens compatibility)."""

    HEATING_SIEMENS = 2
    """The power- or temperature request is meant for heating (Siemens compatibility)."""

    HEATING = 7
    """The power- or temperature request is meant for heating (default)."""

    COOLING = 8
    """The power- or temperature request is meant for cooling (default)."""


class MainControlMonitoring(RemehaComponent):
    """A component that contains status- and control fields at appliance level."""

    restrictions_by_gtw_version: dict[int, set[str]] = {
        0x0100: {
            "rc_heat_demand_power_setpoint",
            "rc_heat_demand_heating_setpoint",
            "rc_remote_control_type",
            "rc_heat_demand",
            "demand_status",
            "current_error",
            "error_priority",
            "monitoring_status",
        },
        0x0102: {"rc_modbus_mapping", "rc_heat_demand_cooling_setpoint"},
    }

    max_span = REMEHA_MAX_SPAN
    register_ranges = ((12, 12), (256, 260), (272, 280), (288, 304), (340, 342), (350, 350))

    rc_modbus_mapping = enum(address=12, enum_type=ModbusMapping, writable=True)
    """The mapping of the remote controlled heat demand values."""

    rc_heat_demand_power_setpoint = uint8(address=256, writable=in_range(range(101)), unit="%")
    """External Remote Management: power percentage setpoint."""

    rc_heat_demand_heating_setpoint = uint16(
        address=257, scale=0.01, writable=float10_range(20.0, 75.0), unit="°C"
    )
    """External Remote Management: heating setpoint."""

    rc_remote_control_type = enum(address=258, enum_type=RemoteControlType, writable=True)
    """External Remote Management: the configured type of remote control."""

    rc_heat_demand = enum(address=259, enum_type=RemoteHeatDemandType, writable=True)
    """External Remote Management: the remote controlled operating mode."""

    rc_heat_demand_cooling_setpoint = int16(
        address=260, scale=0.01, writable=float10_range(11.0, 23.0)
    )
    """External Remote Management: cooling setpoint."""

    demand_status = flags(address=275, flag_type=ApplianceDemandStatus)
    """Status bitfield of the appliance."""

    current_error = uint16(address=277)
    """The current error, encoded in two unsigned bytes. `None` means no error.

    The joined bytes show the error that can be looked up in the manual
    , e.g. `0x0207` is error `02.07`.
    """

    error_priority = enum(address=278, enum_type=ApplianceErrorPriority)
    """The current appliance error priority."""

    monitoring_status = flags(address=279, flag_type=MonitoringStatus, count=2)
    """Various appliance-level monitoring status fields."""

    @classmethod
    def _gateway_restrictions(cls, gateway: DeviceBoard) -> set[str]:
        gateway_version = gateway.software_version

        if gateway_version is None:
            _LOGGER.info(
                "Could not detect gateway version; using all MainControlMonitoring fields."
            )
            return {f for fs in cls.restrictions_by_gtw_version.values() for f in fs}
        _LOGGER.info(
            "Using MainControlMonitoring fields for gateway version %02d.%02d",
            gateway_version[0],
            gateway_version[1],
        )
        merged_version = (gateway_version[0] << 8) | gateway_version[1]
        return {
            field
            for version, version_fields in cls.restrictions_by_gtw_version.items()
            for field in version_fields
            if merged_version >= version
        }

    def restrict_fields_for_device(self, gateway: DeviceBoard) -> None:
        """Ensure that only fields supported by `device` can be read and written.

        This method assumes it is called once, on gateway setup.

        Args:
            gateway (DeviceBoard): The modbus gateway board to restrict field availability by.

        """

        # Restrict fields by gateway version
        self.restrict_fields([
            name
            for name, _ in inspect.getmembers_static(
                MainControlMonitoring,
                lambda member: (
                    (isinstance(member, (RegisterField, CoilField, DiscreteInputField)))
                    and member.name in MainControlMonitoring._gateway_restrictions(gateway)
                ),
            )
        ])

    def error_as_str(self) -> str:
        """Return a user-friendly string representing the current error."""

        prefix: str
        match self.error_priority:
            case ApplianceErrorPriority.NO_ERROR:
                return "OK"
            case ApplianceErrorPriority.WARNING:
                prefix = "A"
            case ApplianceErrorPriority.BLOCKING:
                prefix = "H"
            case ApplianceErrorPriority.LOCKING:
                prefix = "E"
            case _:
                prefix = "?"

        assert self.current_error is not None
        return (
            f"{prefix}{(self.current_error >> 8):02d}.{(self.current_error & int('00ff', 16)):02d}"
        )

    async def async_set_rc_modbus_mapping(self, mapping: ModbusMapping) -> None:
        """Configure the modbus register mapping.

        This exists mostly to support Siemens BMS systems.
        """

        await self.write("rc_modbus_mapping", mapping)

    async def async_set_rc_remote_control_type(self, control_type: RemoteControlType) -> None:
        """Set the required type of remote control."""

        await self.write("rc_remote_control_type", control_type)

    async def async_set_rc_heat_demand(self, demand_type: RemoteHeatDemandType) -> None:
        """Set the requested heat demand type.

        Set to `RemoteHeatDemandType.NONE` to turn it off. Attempting to set a heat
        demand type that doesn't match with `self.rc_modbus_mapping` results in a `ValueError`.

        Args:
            demand_type (RemoteHeatDemandType): The heat demand type.

        Raises:
            `ValueError`: If a value is provided that does not match the current
                modbus mapping.

        """

        accepted_values = (
            [RemoteHeatDemandType.NONE, RemoteHeatDemandType.HEATING, RemoteHeatDemandType.COOLING]
            if self.rc_modbus_mapping is ModbusMapping.DEFAULT
            else [
                RemoteHeatDemandType.NONE,
                RemoteHeatDemandType.COOLING_SIEMENS,
                RemoteHeatDemandType.HEATING_SIEMENS,
            ]
        )

        if demand_type not in accepted_values:
            raise ValueError(
                f"Invalid heat demand type. Expected one of [{','.join(t.name for t in accepted_values)}], got {demand_type.name}"
            )

        await self.write("rc_heat_demand", demand_type)

    async def async_set_rc_heat_demand_power_setpoint(self, percentage: int) -> None:
        """Set the power output percentage.

        Args:
            percentage (int): An integer value between 0 and 100

        Raises:
            `ValueError`: If `percentage` contains an illegal value.

        """

        await self.write("rc_heat_demand_power_setpoint", percentage)

    async def async_set_rc_heat_demand_heating_setpoint(self, setpoint: float) -> None:
        """Set the heating setpoint.

        Before setting this, ensure that `rc_heat_demand` is set to `HEATING`.

        Args:
            setpoint (float): The heating target temperature in °C.

        """

        await self.write("rc_heat_demand_heating_setpoint", setpoint)

    async def async_set_rc_heat_demand_cooling_setpoint(self, setpoint: float) -> None:
        """Set the cooling setpoint.

        Before setting this, ensure that `rc_heat_demand` is set to `COOLING`.

        Args:
            setpoint (float): The cooling target temperature in °C.

        """

        await self.write("rc_heat_demand_cooling_setpoint", setpoint)
