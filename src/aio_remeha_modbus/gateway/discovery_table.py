"""Classes related to appliance/system discovery."""

from abc import abstractmethod
from collections.abc import Sequence
from functools import cached_property
from typing import Protocol

from aio_remeha_modbus.gtw08.system_discovery_table import DeviceBoardCategory


class DeviceBoard(Protocol):
    """An electronig board exposed by the appliance."""

    @cached_property
    @abstractmethod
    def id(self) -> int:
        """The index of the PCB on the appliance."""

    @cached_property
    @abstractmethod
    def board_category(self) -> DeviceBoardCategory | None:
        """The category of this device board, or `None` if it does not exist."""

    @property
    @abstractmethod
    def software_version(self) -> tuple[int, int] | None:
        """The software version of this board in `[<major>, <minor>]` format."""

    @property
    @abstractmethod
    def config_table_version(self) -> tuple[int, int] | None:
        """The version of the configuration table in `[<major>, <minor>]` format."""

    @property
    @abstractmethod
    def hardware_version(self) -> tuple[int, int] | None:
        """The hardware version of this board in `[<major>, <minor>]` format."""

    @property
    @abstractmethod
    def article_number(self) -> int | None:
        """The manufacturer article number of this device board, or `None` if it is unknown."""

    @abstractmethod
    def is_mainboard(self) -> bool:
        """Whether this device board is a mainboard."""


class DiscoveryTable(Protocol):
    """An optional table containing appliance discovery information."""

    @property
    @abstractmethod
    def device_boards(self) -> Sequence[DeviceBoard]:
        """A list of electronic boards exposed by the appliance. If the appliance does not expose device boards, the list is empty."""

    @property
    @abstractmethod
    def number_of_zones(self) -> int | None:
        """The number of zones on the appliance, or `None` if the number of zones is unknown."""

    @abstractmethod
    async def reset(self) -> None:
        """Force the appliance to re-initialize the discovery table."""
