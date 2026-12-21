"""Unified modbus gateway model."""

from abc import abstractmethod
from collections.abc import Mapping, Sequence
from enum import Enum
from typing import Any, Protocol

from aio_remeha_modbus.gateway.discovery_table import DiscoveryTable
from aio_remeha_modbus.gateway.sensor import Sensor


class GatewayType(Enum):
    """A supported Remeha Modbus Gateway."""

    GATEWAY_08 = 8
    """A GTW-08"""

    GATEWAY_26 = 26
    """A GTW-26"""


class Gateway(Protocol):
    """A facade for GTW-08 and GTW-26 gateways."""

    @property
    @abstractmethod
    def discovery_table(self) -> DiscoveryTable:
        """A table containing appliance discovery information."""

    @abstractmethod
    def sensors(self) -> Mapping[str, Sequence[Sensor[Any]]]:
        """Return the sensors exposed by this gateway, mapped by scope.

        The scope is defined as the lowercase class that defines the sensor attribute,
        for example `"application"` for a sensor exposing ``Appliance.outdoor_temperature``.
        However, this key is only meant to allow for unique sensor names by joining the scope
        and the sensor name. It is not meant to define ancestry.

        Note:
        The sensors are populated only _after_ the first modbus update. Before that, an empty
        `dict` is returned.

        """
