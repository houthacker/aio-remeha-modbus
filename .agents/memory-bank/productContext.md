# Product Context

## Why this project exists

Remeha appliances expose a Modbus interface, but the register layout differs per
gateway generation (`GTW-08` vs `GTW-26`) and per register layout (`base` vs
`isystem`). Consumers such as Home Assistant integrations need a readable,
typed object model instead of raw register addresses.

## Problems it solves

- Translates register/coil/discrete-input addresses into named attributes with
  conversion functions.
- Detects which gateway sits behind a `ModbusUnit` without crashing on
  wrong-device answers.
- Normalises the two gateways behind a single `Gateway` protocol, so zone,
  sensor and schedule data can be read through one shape.
- Provides errors that carry `translation_key` and `translation_placeholders`
  rather than fixed English message strings.

## How it should work

- A `ModbusUnit` is created by the consumer and injected into the API.
- Detection is non-throwing for wrong-device answers: `GTW08.async_detect()` and
  `GTW26.async_detect()` return a frozen dataclass with `success` and
  `failure_reason`; only transient `ModbusError`s propagate.
- Values are only fetched when `async_update()` (or `async_update_readings()` /
  `async_update_settings()`) is called explicitly, then retained until the next
  update.
- Sensor collections are populated only after the first Modbus update; before
  that they are empty.
- Writes go through `RemehaComponent.write(field, value)` for writable fields;
  the written value is retained until the next update.

## User experience goals

- Clear, documented public API (`GTW08.appliance`, `GTW08.zones`,
  `GTW26.climate_zones`, `GTW26.schedule`, `Gateway.sensors()`).
- Deterministic, testable behaviour verified against recorded register stores.
- A CLI that mirrors the library usage for quick manual inspection of an
  appliance.