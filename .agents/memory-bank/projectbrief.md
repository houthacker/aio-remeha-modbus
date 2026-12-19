# Project Brief

## Identity

`aio-remeha-modbus` is an async Python Modbus API for Remeha appliances
(central heating boilers and heat pumps). Current version: `4.16.1`.
License: `LGPL-3.0-or-later`. Minimum Python: `3.14`.

Source of truth for project scope: this document. All other memory bank
files must stay consistent with it.

## Core requirements

- Talk to Remeha appliances over Modbus using `modbus-connection`, and be
  agnostic to how the connection (transport) is obtained.
- Support the two supported gateways: `GTW-08` and `GTW-26`.
- Expose a stable, typed public API: gateways, components, sensors, climate
  zones, schedules, hot water.
- Ship a CLI tool (`remeha-query`, entry point `aio_remeha_modbus.query:run`)
  to query an appliance without writing code.
- Publish API documentation on readthedocs (Sphinx).
- Provide translation-ready errors so consumers (Home Assistant) can render
  localized messages.

## Goals

- Model both gateways behind one unified facade (`Gateway` protocol) so
  consumers do not need gateway-specific code paths.
- Keep the API read-mostly and predictable: explicit update calls, values
  retained until the next update.
- Keep coverage high (`fail_under = 95`) and all work verified by tests.

## Non-goals

- No automatic retry on transient Modbus errors inside the API; consumers
  that need retries wrap the unit (e.g. `RetryingModbusUnit`).
- No connection management, persistence, or scheduling — that belongs to the
  consumer.