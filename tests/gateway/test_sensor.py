"""Tests for sensor-related functionality."""

import pytest
from modbus_connection.mock import MockModbusUnit

from aio_remeha_modbus.gateway.sensor import create_sensor
from aio_remeha_modbus.gtw08 import GTW08
from aio_remeha_modbus.gtw08.appliance import Appliance
from aio_remeha_modbus.gtw08.system_discovery_table import SystemDiscoveryTable


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_create_sensor(remeha_modbus_unit: MockModbusUnit) -> None:
    """Test that a Sensor can be created using the appropriate values."""

    appliance = Appliance(remeha_modbus_unit)
    await appliance.async_update()

    sensor = create_sensor(appliance, Appliance.outside_temperature)
    assert sensor.value == 24.82
    assert not sensor.is_enum()
    assert sensor.name == Appliance.outside_temperature.name


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_create_enum_sensor(remeha_modbus_unit: MockModbusUnit) -> None:
    """Test that a Sensor correctly reports whether it is backed by an enum field."""

    appliance = Appliance(remeha_modbus_unit)
    await appliance.async_update()

    sensor = create_sensor(appliance, Appliance.appliance_status)
    assert sensor.is_enum()
    assert sensor.name == Appliance.appliance_status.name


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_create_sensor_field_validation(remeha_modbus_unit: MockModbusUnit) -> None:
    """Test that creating a Sensor raises an exception when provided with a field that does not reside in the given context."""

    appliance = Appliance(remeha_modbus_unit)
    await appliance.async_update()

    with pytest.raises(AttributeError):
        create_sensor(appliance, SystemDiscoveryTable.number_of_zones)


@pytest.mark.asyncio
async def test_appliance_sensors_exist_after_update(gtw_08: GTW08) -> None:
    """Test that the appliance sensors match the read-only fields after the initial modbus sync."""

    # Derived from the declaration so the test tracks Appliance field changes.
    expected = {name for name, field in Appliance.declared_fields.items() if not field.writable}
    actual = {sensor.name for sensor in gtw_08.sensors()["appliance"]}

    assert actual == expected
