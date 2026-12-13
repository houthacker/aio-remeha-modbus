"""Unified modbus gateway model."""

from abc import abstractmethod
from datetime import tzinfo
from enum import Enum
from typing import Protocol

from modbus_connection import ModbusUnit

from aio_remeha_modbus.gateway.discovery_table import DiscoveryTable
from aio_remeha_modbus.gtw08 import GTW08
from aio_remeha_modbus.gtw26 import GTW26
from aio_remeha_modbus.shared.errors import RemehaApiError


class GatewayType(Enum):
    """A supported Remeha Modbus Gateway."""

    GATEWAY_08 = 8
    """A GTW-08"""

    GATEWAY_26 = 26
    """A GTW-26"""


async def async_detect_gateway(
    unit: ModbusUnit,
) -> GatewayType:
    """Detect the gateway type used by the appliance.

    Args:
        unit (ModbusUnit): The modbus unit used to connect to the gateway.

    Raises:
        ``ModbusError`` if an error occurs while detecting the type of gateway.
        ``RemehaApiError(gateway_detection_failed)`` if no gateway could successfully be detected.

    """

    detection = await GTW08.async_detect(unit)
    if detection.success:
        return GatewayType.GATEWAY_08

    detection = await GTW26.async_detect(unit)
    if detection.success:
        return GatewayType.GATEWAY_26

    raise RemehaApiError(translation_key="gateway_detection_failed")


def create_gateway(
    type: GatewayType,
    unit: ModbusUnit,
    message_spacing_seconds: float,
    request_timeout: float,
    time_zone: tzinfo | None = None,
) -> Gateway:
    """Create a gateway of type `type`."""

    return GTW08(
        name="GTW-08",
        unit=unit,
        time_zone=time_zone,
        message_spacing_seconds=message_spacing_seconds,
        request_timeout=request_timeout,
    )


class Gateway(Protocol):
    """A facade for GTW-08 and GTW-26 gateways."""

    @property
    @abstractmethod
    def discovery_table(self) -> DiscoveryTable:
        """A table containing appliance discovery information."""
