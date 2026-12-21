"""Remeha Modbus API exceptions."""

from modbus_connection.exceptions import (
    GatewayPathUnavailableError,
    GatewayTargetError,
    IllegalDataAddressError,
    IllegalDataValueError,
    MemoryParityError,
    ModbusConnectionError,
    ModbusDesyncError,
    ModbusTimeoutError,
    ServerDeviceBusyError,
    ServerDeviceFailureError,
)

from aio_remeha_modbus.shared.errors import RemehaApiError

type TransientModbusError = (
    GatewayPathUnavailableError
    | GatewayTargetError
    | IllegalDataAddressError
    | IllegalDataValueError
    | MemoryParityError
    | ModbusConnectionError
    | ModbusDesyncError
    | ModbusTimeoutError
    | ServerDeviceBusyError
    | ServerDeviceFailureError
)
"""Transient `ModbusError` subclasses.

These exceptions are candidates for the `async_retry` decorator.
Not all of them seem obvious, but especially `GatewayPathUnavailableError`,
`IllegalDataAddressError` and `IllegalDataValueError` have been observed
in the wild whenever either the GTW-08 itself or the backing L-bus are
overloaded or busy.
"""


class RemehaModbusError(RemehaApiError):
    """Base class for translateable modbus exceptions."""


class AutoSchedulingError(RemehaApiError):
    """Exception to indicate an error occurred while auto scheduling."""


class DiscoveryTableCorruptedError(RemehaModbusError):
    """Exception to indicate the modbus discovery table seems corrupted.

    This happens for example if the number of devices is 0 or None.
    This can be fixed by calling the `force_system_rediscovery` service.
    """


class InvalidZoneSchedule(RemehaApiError):
    """API exception to indicate that an invalid zone schedule was read from modbus.

    This exception is raised when the encoded zone schedule bytes are
    read from modbus successfully, but parsing them into a `TimeProgram` failed.
    """
