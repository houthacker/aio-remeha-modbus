"""Module for sensor-related functionality."""

from abc import ABC, abstractmethod
from inspect import getattr_static
from typing import overload

from modbus_connection.model import CoilField, DiscreteInputField, RegisterField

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
    """Create a sensor."""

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


class Sensor[T](ABC):
    """A read-only value from a modbus register."""

    @abstractmethod
    def __init__(self, context: RemehaComponent) -> None:
        """Create a new ``_RegisterSensor``.

        Attrs:
          context (RemehaComponent): The component the sensor is related to.

        """

        self._context = context

    @property
    @abstractmethod
    def value(self) -> T | None:
        """The current sensor value."""


class _RegisterSensor[T](Sensor[T]):
    def __init__(self, context: RemehaComponent, field: RegisterField[T]) -> None:
        super().__init__(context)

        self._field = field

    @property
    def value(self) -> T | None:
        return self._field.__get__(self._context, type(self._context))


class _CoilSensor(Sensor[bool]):
    def __init__(self, context: RemehaComponent, field: CoilField) -> None:
        super().__init__(context)

        self._field = field

    @property
    def value(self) -> bool | None:
        return self._field.__get__(self._context, type(self._context))


class _DiscreteInputSensor(Sensor[int]):
    def __init__(self, context: RemehaComponent, field: DiscreteInputField) -> None:
        super().__init__(context)

        self._field = field

    @property
    def value(self) -> int | None:
        return self._field.__get__(self._context, type(self._context))
