"""Module for sensor-related functionality."""

from abc import ABC, abstractmethod
from enum import Enum
from inspect import getattr_static, isclass
from typing import Protocol, overload, override

from modbus_connection.model import CoilField, DiscreteInputField, NumberField, RegisterField

from aio_remeha_modbus.shared.model import RemehaComponent


@overload
def create_sensor[T](context: RemehaComponent, field: RegisterField[T]) -> Sensor[T]: ...


@overload
def create_sensor(context: RemehaComponent, field: CoilField) -> Sensor[bool]: ...


@overload
def create_sensor(context: RemehaComponent, field: DiscreteInputField) -> Sensor[int]: ...


def create_sensor[T](
    context: RemehaComponent, field: RegisterField[T] | CoilField | DiscreteInputField
) -> Sensor[T] | Sensor[bool] | Sensor[int]:
    """Create a new `Sensor`.

    Args:
        context (RemehaComponent): The modbus component the sensor resides in.
        field (RegisterField[T] | CoilField | DiscreteInputField): The class attribute describing the sensor.

    Raises:
        `AttributeError`: if `field` is not an attribute of `context` instances.

    """

    # `field` must be a member of `context`. This catches the case where
    # no attribute named `field.name` exists in `context` and also the
    # case where it _does_ have an attribute with that name, but it is not
    # the provided field.
    if getattr_static(context, field.name) is not field:
        raise AttributeError(f"field {field.name} is not a member of {type(context)}.")

    if isinstance(field, RegisterField):
        return _RegisterSensor(context, field)

    if isinstance(field, CoilField):
        return _CoilSensor(context, field)

    return _DiscreteInputSensor(context, field)


class _Named(Protocol):
    """A protocol for types having a `name` attribute."""

    name: str


class Sensor[T](ABC):
    """A read-only value from a modbus register."""

    @abstractmethod
    def __init__(self, context: RemehaComponent, field: _Named) -> None:
        """Create a new ``_RegisterSensor``.

        Attrs:
          context (RemehaComponent): The component the sensor is related to.
          field (_Named): The named field for this sensor.

        """

        self._context = context
        self._name = field.name

    @property
    def name(self) -> str:
        """The name of this sensor."""

        return self._name

    @property
    @abstractmethod
    def value(self) -> T | None:
        """The current sensor value."""

    def is_enum(self) -> bool:  # ruff: ignore[unused-self]
        """Whether the backing field returns an enum type."""

        return False


class _RegisterSensor[T](Sensor[T]):
    def __init__(self, context: RemehaComponent, field: RegisterField[T]) -> None:
        super().__init__(context, field)

        self._field = field
        self._is_enum = (
            isinstance(field, NumberField)
            and isclass(field.convert)
            and issubclass(field.convert, Enum)
        )

    @property
    def value(self) -> T | None:
        return self._field.__get__(self._context, type(self._context))

    @override
    def is_enum(self) -> bool:
        return self._is_enum


class _CoilSensor(Sensor[bool]):
    def __init__(self, context: RemehaComponent, field: CoilField) -> None:
        super().__init__(context, field)

        self._field = field

    @property
    def value(self) -> bool | None:
        return self._field.__get__(self._context, type(self._context))


class _DiscreteInputSensor(Sensor[int]):
    def __init__(self, context: RemehaComponent, field: DiscreteInputField) -> None:
        super().__init__(context, field)

        self._field = field

    @property
    def value(self) -> int | None:
        return self._field.__get__(self._context, type(self._context))
