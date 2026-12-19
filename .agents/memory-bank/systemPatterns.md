# System Patterns

## Architecture

```text
consumer (Home Assistant integration / remeha-query CLI)
        |
   gateway/            unified public model: Gateway protocol, GatewayType,
        |              factory (detect + create), DiscoveryTable protocol,
        |              Sensor + create_sensor()
        |
  gtw08/ , gtw26/      concrete gateway implementations (Device subclasses)
        |
   shared/             RemehaComponent, RemehaApiError
        |
   helpers/            field descriptors, encoding, iterators, validation,
                      retrying modbus unit, error inspection
        |
  modbus_connection    transport + register/coil field model
```

## Key design patterns

- **Structural typing over inheritance**: `Gateway`, `DiscoveryTable` and
  `DeviceBoard` are `Protocol`s with `@abstractmethod` members. `GTW08`/`GTW26`
  satisfy them without a common base class.
- **Component + descriptor fields**: modbus attributes are descriptors
  (`RegisterField[T]`, `CoilField`, `DiscreteInputField`) resolved per instance
  (`resolved_fields`). `Sensor[T]` wraps a field plus its owning component and
  reads through `field.__get__(context, type(context))`.
- **Overload-driven factory**: `create_sensor()` has `@overload` signatures so
  the value type is inferred from the field kind.
- **Detection returns data, not exceptions**: frozen dataclasses
  (`GTW08Detection`, `GTW26Detection`) with `success` / `failure_reason`.
  Wrong-device modbus errors are caught and converted; transient errors re-raise.
- **Translation-ready errors**: `RemehaApiError(translation_key, ...)`
  subclasses such as `AutoSchedulingError`, `InvalidZoneSchedule`,
  `RemehaModbusError`, `GTW26ProbeError`.
- **Poll bundles**: update groups are tuples of component names, e.g.
  `READINGS = ("main_control_monitoring", "appliance", "buffer_tank", "_zones")`
  and `SETTINGS = ("discovery_table",)`. GTW-26 mirrors this with
  `_BASE_READINGS` / `_ISYSTEM_READINGS` plus read-once bundles.
- **Layout policy**: GTW-26 detects `base` vs `isystem` register layout and
  controller generation; layout can be overridden by constructor argument.

## Critical implementation paths

1. `ModbusUnit` -> `GTW08(...)` / `GTW26(...)` -> `_async_setup()` -> components.
2. `async_update()` -> per-component `async_update()` -> retained values.
3. `create_sensor(component, field)` -> `Sensor[T]` -> `sensor.value` /
   `sensor.is_enum()`.
4. `async_detect_gateway(unit)` -> `create_gateway(type, unit, ...)`.

## Conventions

- Awaitable methods use the `async_` prefix.
- PEP 695 generics (`Sensor[T]`), `@override`, lazy annotations (PEP 649) —
  Python 3.14 is the floor.
- `__all__` sorted; line length 100; docstrings required outside `tests/`.
- Comments state *why*, never *what*; no divider/section comments; try-clauses
  kept as small as possible; direct `data["key"]` access when the key is
  guaranteed.