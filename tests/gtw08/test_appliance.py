"""Tests for the appliance."""

from collections.abc import Callable, Coroutine
from datetime import time
from inspect import getmembers_static
from typing import Any

import pytest
from modbus_connection.mock import MockModbusUnit
from modbus_connection.model import CoilField, DiscreteInputField, RegisterField

from aio_remeha_modbus.gtw08.appliance import (
    Appliance,
    ApplianceStatus,
    ApplianceSubStatus,
    BackupType,
    BlockingInputActivation,
    BlockingInputSetting,
    CoolingType,
    DIContactLogicConfiguration,
    DigitalInputConfiguration,
    SeasonalMode,
    SilentMode,
)
from aio_remeha_modbus.gtw08.system_discovery_table import DeviceBoard, DeviceBoardType

_CU_HW_UNSUPPORTED_FIELDS = (
    "outside_temperature",
    "flow_temperature",
    "return_temperature",
    "heat_pump_flow_temperature",
    "heat_pump_return_temperature",
)

type _DigitalInputValue = DigitalInputConfiguration | DIContactLogicConfiguration
type _DigitalInputSetter = Callable[[Appliance, Any], Coroutine[Any, Any, None]]

_DIGITAL_INPUT_FIELDS: tuple[
    tuple[str, int, type[_DigitalInputValue], _DigitalInputSetter], ...
] = (
    (
        "digital_input_1_configuration",
        9009,
        DigitalInputConfiguration,
        Appliance.async_set_digital_input_1_configuration,
    ),
    (
        "digital_input_2_configuration",
        9010,
        DigitalInputConfiguration,
        Appliance.async_set_digital_input_2_configuration,
    ),
    (
        "digital_input_1_contact_logic",
        9011,
        DIContactLogicConfiguration,
        Appliance.async_set_digital_input_1_contact_logic,
    ),
    (
        "digital_input_2_contact_logic",
        9012,
        DIContactLogicConfiguration,
        Appliance.async_set_digital_input_2_contact_logic,
    ),
)

type _BlockingInputValue = BlockingInputActivation | BlockingInputSetting
type _BlockingInputSetter = Callable[[Appliance, Any], Coroutine[Any, Any, None]]

_BLOCKING_INPUT_FIELDS: tuple[
    tuple[str, int, type[_BlockingInputValue], _BlockingInputSetter], ...
] = (
    (
        "blocking_input_1_activation",
        473,
        BlockingInputActivation,
        Appliance.async_set_blocking_input_1_activation,
    ),
    (
        "blocking_input_2_activation",
        474,
        BlockingInputActivation,
        Appliance.async_set_blocking_input_2_activation,
    ),
    (
        "blocking_input_2_setting",
        475,
        BlockingInputSetting,
        Appliance.async_set_blocking_input_2_setting,
    ),
    (
        "blocking_input_1_setting",
        476,
        BlockingInputSetting,
        Appliance.async_set_blocking_input_1_setting,
    ),
)

_OTHER_BOARD_TYPES = [
    pytest.param(board_type, id=board_type.name)
    for board_type in DeviceBoardType
    if board_type != DeviceBoardType.CU_HW
]


def _set_board_type(unit: MockModbusUnit, board_type: DeviceBoardType) -> None:
    """Replace the mainboard type in the high byte, keeping the generation in the low byte."""

    assert isinstance(unit.holding[129], int)
    unit.holding[129] = (board_type << 8) | (unit.holding[129] & 0xFF)


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance(remeha_modbus_unit: MockModbusUnit):
    """Test that an Appliance is read correctly."""

    appliance = Appliance(remeha_modbus_unit)
    await appliance.async_update()

    assert appliance.outside_temperature == 24.82
    assert appliance.season_mode == SeasonalMode.SUMMER
    assert appliance.summer_winter == 22.0
    assert appliance.neutral_band_summer_winter == 4.0
    assert not appliance.forced_summer_mode
    assert appliance.flow_temperature == 20.44
    assert appliance.return_temperature == 20.0
    assert appliance.heat_pump_flow_temperature == 21.14
    assert appliance.heat_pump_return_temperature == 22.54
    assert appliance.internal_setpoint == 23.10
    assert appliance.actual_water_pressure == 1.2
    assert appliance.flow_rate == 12.66
    assert appliance.appliance_status == ApplianceStatus.manual_heat_demand
    assert appliance.appliance_substatus == ApplianceSubStatus.power_controlled
    assert appliance.actual_relative_power == 0.5
    assert appliance.generator_starts_total == 1234
    assert appliance.backup1_starts == 321
    assert appliance.backup1_hours == 456
    assert appliance.backup2_starts == 100
    assert appliance.backup2_hours == 200
    assert appliance.power_on_hours == 10_000
    assert appliance.ch_energy_consumption == 5_000
    assert appliance.dhw_energy_consumption == 3000
    assert appliance.cooling_energy_consumption == 500
    assert appliance.backup_energy_consumption == 4000
    assert appliance.total_energy_consumption == 0
    assert appliance.total_energy_delivery == 0
    assert appliance.total_energy_delivery == 0
    assert appliance.ch_energy_delivery == 2200
    assert appliance.dhw_energy_delivery == 3500
    assert appliance.cooling_energy_delivery == 0
    assert appliance.backup_energy_delivery == 0
    assert appliance.pump_speed == 5.0
    assert appliance.actual_produced_power == 6.562
    assert appliance.cop_calculated == 3.2
    assert appliance.blocking_input_1_activation is BlockingInputActivation.OPEN
    assert appliance.blocking_input_2_activation is BlockingInputActivation.CLOSED
    assert appliance.blocking_input_2_setting is BlockingInputSetting.FULL_BLOCKING
    assert appliance.blocking_input_1_setting is BlockingInputSetting.HIGH_LOW_TARIFF
    assert appliance.min_time_between_dhw_productions == 2
    assert appliance.max_dhw_production_time == 3
    assert appliance.heat_pump_defrost_active is False
    assert appliance.bivalent_temperature == 5.0
    assert appliance.starting_delay_ch_backup == 20
    assert appliance.heat_pump_compressor_min_temperature == -20.0
    assert appliance.silent_mode == SilentMode.LEVEL_1
    assert appliance.silent_mode_start_time == time(hour=22)
    assert appliance.silent_mode_end_time == time(hour=7)
    assert appliance.ch_enabled
    assert appliance.cooling_type == CoolingType.ACTIVE_COOLING
    assert not appliance.forced_cooling_mode
    assert appliance.hybrid_internal_setpoint == 60.0
    assert appliance.hybrid_cop_calculated == 3.5


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_write(remeha_modbus_unit: MockModbusUnit):
    """Test that an Appliance can be written to successfully."""

    appliance = Appliance(remeha_modbus_unit)
    await appliance.async_update()

    expected = time(hour=23)
    assert appliance.silent_mode_start_time != expected

    await appliance.async_set_silent_mode_start_time(expected)
    await appliance.async_update()
    assert appliance.silent_mode_start_time == expected


async def _updated_appliance(unit: MockModbusUnit) -> Appliance:
    """Create an appliance and read its values."""

    appliance = Appliance(unit)
    await appliance.async_update()

    return appliance


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize(
    ("field", "address", "value", "raw"),
    [
        pytest.param("min_time_between_dhw_productions", 477, 10, 10, id="DP048"),
        pytest.param("max_dhw_production_time", 478, 1, 1, id="DP047"),
        pytest.param("bivalent_temperature", 487, -10, -1000 & 0xFFFF, id="HP000"),
        pytest.param("starting_delay_ch_backup", 488, 600, 600, id="HP030"),
        pytest.param("heat_pump_compressor_min_temperature", 489, 5, 500, id="HP051"),
    ],
)
async def test_appliance_set_bounded_parameter(
    remeha_modbus_unit: MockModbusUnit, field: str, address: int, value: int, raw: int
):
    """Test that bounded parameters can be written at their range limits."""

    appliance = await _updated_appliance(remeha_modbus_unit)

    await getattr(appliance, f"async_set_{field}")(value)

    assert remeha_modbus_unit.holding[address] == raw
    await appliance.async_update()
    assert getattr(appliance, field) == value


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("min_time_between_dhw_productions", 11, id="DP048"),
        pytest.param("max_dhw_production_time", 11, id="DP047"),
        pytest.param("bivalent_temperature", 21, id="HP000"),
        pytest.param("starting_delay_ch_backup", 601, id="HP030"),
        pytest.param("heat_pump_compressor_min_temperature", -21, id="HP051"),
    ],
)
async def test_appliance_set_bounded_parameter_out_of_range(
    remeha_modbus_unit: MockModbusUnit, field: str, value: int
):
    """Test that bounded parameters reject values outside their range."""

    appliance = await _updated_appliance(remeha_modbus_unit)

    with pytest.raises(ValueError, match=f"Value {value} not in"):
        await getattr(appliance, f"async_set_{field}")(value)


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_set_summer_winter(remeha_modbus_unit: MockModbusUnit):
    """Test that the summer/winter outside temperature limit can be written."""

    appliance = await _updated_appliance(remeha_modbus_unit)
    assert appliance.summer_winter == 22.0

    await appliance.async_set_summer_winter(18.5)

    assert remeha_modbus_unit.holding[386] == 1850
    await appliance.async_update()
    assert appliance.summer_winter == 18.5


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_set_neutral_band_summer_winter(remeha_modbus_unit: MockModbusUnit):
    """Test that the summer/winter neutral band can be written."""

    appliance = await _updated_appliance(remeha_modbus_unit)
    assert appliance.neutral_band_summer_winter == 4.0

    await appliance.async_set_neutral_band_summer_winter(2.5)

    assert remeha_modbus_unit.holding[387] == 250
    await appliance.async_update()
    assert appliance.neutral_band_summer_winter == 2.5


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_forced_summer_mode(remeha_modbus_unit: MockModbusUnit):
    """Test that forced summer mode can be enabled and disabled."""

    appliance = await _updated_appliance(remeha_modbus_unit)
    assert not appliance.forced_summer_mode

    await appliance.async_enable_forced_summer_mode()
    assert remeha_modbus_unit.holding[389] != 0
    await appliance.async_update()
    assert appliance.forced_summer_mode is True

    await appliance.async_disable_forced_summer_mode()
    assert remeha_modbus_unit.holding[389] == 0
    await appliance.async_update()
    assert appliance.forced_summer_mode is False


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize("mode", list(SilentMode))
async def test_appliance_set_silent_mode(remeha_modbus_unit: MockModbusUnit, mode: SilentMode):
    """Test that every silent mode can be written."""

    appliance = await _updated_appliance(remeha_modbus_unit)

    await appliance.async_set_silent_mode(mode)

    assert remeha_modbus_unit.holding[490] == mode.value
    await appliance.async_update()
    assert appliance.silent_mode == mode


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_set_silent_mode_times(remeha_modbus_unit: MockModbusUnit):
    """Test that the silent mode start and end time can be written."""

    appliance = await _updated_appliance(remeha_modbus_unit)

    await appliance.async_set_silent_mode_start_time(time(21, 30))
    await appliance.async_set_silent_mode_end_time(time(6, 10))

    assert remeha_modbus_unit.holding[491] == 21 * 6 + 3
    assert remeha_modbus_unit.holding[492] == 6 * 6 + 1
    await appliance.async_update()
    assert appliance.silent_mode_start_time == time(21, 30)
    assert appliance.silent_mode_end_time == time(6, 10)


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize(
    ("kind", "address"), [pytest.param("ch", 500, id="ch"), pytest.param("dhw", 501, id="dhw")]
)
async def test_appliance_demand_processing(
    remeha_modbus_unit: MockModbusUnit, kind: str, address: int
):
    """Test that demand processing can be disabled and enabled."""

    appliance = await _updated_appliance(remeha_modbus_unit)
    assert getattr(appliance, f"{kind}_enabled") is True

    await getattr(appliance, f"async_disable_{kind}_processing")()
    assert remeha_modbus_unit.holding[address] == 0
    await appliance.async_update()
    assert getattr(appliance, f"{kind}_enabled") is False

    await getattr(appliance, f"async_enable_{kind}_processing")()
    assert remeha_modbus_unit.holding[address] != 0
    await appliance.async_update()
    assert getattr(appliance, f"{kind}_enabled") is True


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize("cooling_type", list(CoolingType))
async def test_appliance_set_cooling_type(
    remeha_modbus_unit: MockModbusUnit, cooling_type: CoolingType
):
    """Test that every cooling type can be written."""

    appliance = await _updated_appliance(remeha_modbus_unit)

    await appliance.async_set_cooling_type(cooling_type)

    assert remeha_modbus_unit.holding[502] == cooling_type.value
    await appliance.async_update()
    assert appliance.cooling_type == cooling_type


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_forced_cooling_mode(remeha_modbus_unit: MockModbusUnit):
    """Test that forced cooling mode can be enabled and disabled."""

    appliance = await _updated_appliance(remeha_modbus_unit)
    assert not appliance.forced_cooling_mode

    await appliance.async_enable_forced_cooling_mode()
    assert remeha_modbus_unit.holding[503] != 0
    await appliance.async_update()
    assert appliance.forced_cooling_mode is True

    await appliance.async_disable_forced_cooling_mode()
    assert remeha_modbus_unit.holding[503] == 0
    await appliance.async_update()
    assert appliance.forced_cooling_mode is False


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize(
    ("season_mode", "forced_cooling", "expected"),
    [
        (SeasonalMode.WINTER, False, False),
        (SeasonalMode.WINTER_FROST_PROTECTION, False, False),
        (SeasonalMode.SUMMER_NEUTRAL_BAND, False, False),
        (SeasonalMode.SUMMER, False, True),
        (SeasonalMode.WINTER, True, True),
        (SeasonalMode.WINTER_FROST_PROTECTION, True, True),
        (SeasonalMode.SUMMER, True, True),
    ],
)
async def test_appliance_is_cooling_required(
    remeha_modbus_unit: MockModbusUnit,
    season_mode: SeasonalMode,
    forced_cooling: bool,
    expected: bool,
):
    """Test that cooling is required when forced or in a summer season mode."""

    remeha_modbus_unit.holding[385] = season_mode.value
    remeha_modbus_unit.holding[503] = 1 if forced_cooling else 0

    appliance = await _updated_appliance(remeha_modbus_unit)

    assert appliance.is_cooling_required() is expected


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
async def test_appliance_nan_values(remeha_modbus_unit: MockModbusUnit):
    """Test that registers reporting their nan value are read as `None`."""

    remeha_modbus_unit.holding[385] = 0xFF  # season_mode
    remeha_modbus_unit.holding[503] = 0xFF  # forced_cooling_mode
    remeha_modbus_unit.holding[419] = 0xFFFF  # generator_starts_total (high word)
    remeha_modbus_unit.holding[420] = 0xFFFF  # generator_starts_total (low word)
    remeha_modbus_unit.holding[490] = 0xFF  # silent_mode
    remeha_modbus_unit.holding[491] = 0xFF  # silent_mode_start_time
    remeha_modbus_unit.holding[482] = 0xFF  # backup_type
    for _, address, _, _ in _BLOCKING_INPUT_FIELDS:
        remeha_modbus_unit.holding[address] = 0xFF

    appliance = await _updated_appliance(remeha_modbus_unit)

    assert all(getattr(appliance, field) is None for field, _, _, _ in _BLOCKING_INPUT_FIELDS)
    assert appliance.backup_type is None
    assert appliance.season_mode is None
    assert appliance.forced_cooling_mode is None
    assert appliance.generator_starts_total is None
    assert appliance.silent_mode is None
    assert appliance.silent_mode_start_time is None
    assert appliance.is_cooling_required() is False


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["appliance.json"], indirect=True)
@pytest.mark.parametrize(
    ("field", "address", "setter", "value"),
    [
        pytest.param(field, address, setter, value, id=f"{field}-{value.name}")
        for field, address, enum_type, setter in _BLOCKING_INPUT_FIELDS
        for value in enum_type
    ],
)
async def test_appliance_set_blocking_inputs(
    remeha_modbus_unit: MockModbusUnit,
    field: str,
    address: int,
    setter: _BlockingInputSetter,
    value: _BlockingInputValue,
):
    """Test that each blocking input field writes only its own register."""

    appliance = await _updated_appliance(remeha_modbus_unit)
    others = {
        other: remeha_modbus_unit.holding[other]
        for _, other, _, _ in _BLOCKING_INPUT_FIELDS
        if other != address
    }

    await setter(appliance, value)

    assert remeha_modbus_unit.holding[address] == value.value
    assert {other: remeha_modbus_unit.holding[other] for other in others} == others
    await appliance.async_update()
    assert getattr(appliance, field) is value


async def _restricted_appliance(unit: MockModbusUnit, gateway_base_offset=12) -> Appliance:
    """Create an appliance restricted to the unit's mainboard and read its values."""

    device_board = DeviceBoard(unit=unit)
    await device_board.async_update()

    gateway = DeviceBoard(unit=unit, base_offset=gateway_base_offset)
    await gateway.async_update()

    appliance = Appliance(unit)
    appliance.restrict_fields_for_device(device_board, gateway)
    await appliance.async_update()

    return appliance


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["azorra_ace_store.json"], indirect=True)
async def test_appliance_restrict_fields_for_cu_hw(remeha_modbus_unit: MockModbusUnit):
    """Test that fields unsupported by a CU-HW mainboard read as `None`."""

    appliance = await _restricted_appliance(remeha_modbus_unit)

    assert all(getattr(appliance, name) is None for name in _CU_HW_UNSUPPORTED_FIELDS)
    assert appliance.silent_mode == SilentMode.LEVEL_1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("remeha_modbus_unit", "expected", "gateway_base_offset"),
    [
        pytest.param("azorra_ace_store.json", BackupType.SINGLE_STAGE_ELECTRICAL, 12, id="CU_HW"),
        pytest.param("modbus_store.json", BackupType.DOUBLE_STAGE_ELECTRICAL, 12, id="EHC"),
    ],
    indirect=["remeha_modbus_unit"],
)
async def test_appliance_read_backup_type(
    remeha_modbus_unit: MockModbusUnit, expected: BackupType, gateway_base_offset: int
):
    """Test that the backup type is read."""

    appliance = await _restricted_appliance(remeha_modbus_unit)

    assert appliance.backup_type == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["azorra_ace_store.json"], indirect=True)
@pytest.mark.parametrize(
    "backup_type",
    [pytest.param(backup_type, id=backup_type.name) for backup_type in BackupType],
)
async def test_appliance_set_backup_type(
    remeha_modbus_unit: MockModbusUnit, backup_type: BackupType
):
    """Test that a CU-HW mainboard accepts all backup types."""

    appliance = await _restricted_appliance(remeha_modbus_unit)

    await appliance.async_set_backup_type(backup_type)

    assert remeha_modbus_unit.holding[482] == backup_type.value
    await appliance.async_update()
    assert appliance.backup_type == backup_type


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["azorra_ace_store.json"], indirect=True)
async def test_appliance_read_digital_inputs_cu_hw(remeha_modbus_unit: MockModbusUnit):
    """Test that the digital input configuration is read for a CU-HW mainboard."""

    appliance = await _restricted_appliance(remeha_modbus_unit)

    assert appliance.digital_input_1_configuration == DigitalInputConfiguration.OFF
    assert appliance.digital_input_2_configuration == DigitalInputConfiguration.OFF
    # The fixture reports the nan value for the contact logic registers.
    assert appliance.digital_input_1_contact_logic is None
    assert appliance.digital_input_2_contact_logic is None


@pytest.mark.asyncio
@pytest.mark.parametrize("remeha_modbus_unit", ["azorra_ace_store.json"], indirect=True)
@pytest.mark.parametrize(
    ("field", "address", "setter", "value"),
    [
        pytest.param(field, address, setter, value, id=f"{field}-{value.name}")
        for field, address, enum_type, setter in _DIGITAL_INPUT_FIELDS
        for value in enum_type
    ],
)
async def test_appliance_set_digital_inputs_cu_hw(
    remeha_modbus_unit: MockModbusUnit,
    field: str,
    address: int,
    setter: _DigitalInputSetter,
    value: _DigitalInputValue,
):
    """Test that the digital input configuration can be set for a CU-HW mainboard."""

    appliance = await _restricted_appliance(remeha_modbus_unit)

    await setter(appliance, value)

    assert remeha_modbus_unit.holding[address] == value.value
    await appliance.async_update()
    assert getattr(appliance, field) == value


@pytest.mark.asyncio
@pytest.mark.parametrize("board_type", _OTHER_BOARD_TYPES)
async def test_appliance_read_digital_inputs_other_boards(
    remeha_modbus_unit: MockModbusUnit, board_type: DeviceBoardType
):
    """Test that the digital input configuration is unavailable for non CU-HW mainboards."""

    _set_board_type(remeha_modbus_unit, board_type)

    appliance = await _restricted_appliance(remeha_modbus_unit)

    assert all(getattr(appliance, field) is None for field, _, _, _ in _DIGITAL_INPUT_FIELDS)


@pytest.mark.asyncio
@pytest.mark.parametrize("board_type", _OTHER_BOARD_TYPES)
@pytest.mark.parametrize(
    ("field", "setter", "value"),
    [
        pytest.param(field, setter, next(iter(enum_type)), id=field)
        for field, _, enum_type, setter in _DIGITAL_INPUT_FIELDS
    ],
)
async def test_appliance_set_digital_inputs_other_boards(
    remeha_modbus_unit: MockModbusUnit,
    board_type: DeviceBoardType,
    field: str,
    setter: _DigitalInputSetter,
    value: _DigitalInputValue,
):
    """Test that the digital input configuration cannot be set for non CU-HW mainboards."""

    _set_board_type(remeha_modbus_unit, board_type)
    appliance = await _restricted_appliance(remeha_modbus_unit)

    with pytest.raises(AttributeError, match=field):
        await setter(appliance, value)


@pytest.mark.parametrize(
    "field",
    [
        pytest.param(name, id=name)
        for name, _ in getmembers_static(
            Appliance,
            lambda member: isinstance(member, (RegisterField, CoilField, DiscreteInputField)),
        )
    ],
)
def test_appliance_fields_have_gtw_version_restriction(field: str):
    """Test that every appliance field is listed in some GTW version restriction set."""

    assert any(field in fields for fields in Appliance.restrictions_by_gtw_version.values())
