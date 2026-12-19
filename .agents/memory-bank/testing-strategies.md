# Testing Strategies

## Fixture model

- Tests run against recorded register stores (`tests/fixtures/*.json`) loaded into
  a `MockModbusUnit`; a real connection must never be opened.
- `mock_modbus_unit` / `mock_modbus_connection` come from the `modbus_connection`
  pytest plugin; `tests/conftest.py::remeha_modbus_unit` loads the store named by
  `request.param` (`indirect=True`), and the `gtw_08` fixture builds a device on
  top of it and runs `async_update()` unless `require_update` is false.
- A fresh mock unit answers unwritten registers with `0`, which makes
  "device not present" cases deterministic without a fixture file.
- `fail_read(address, error)` models a wrong-device answer and `fail_requests(error)`
  a dead device. Reads are recorded in `read_events` *before* raising, so a test can
  prove a branch was not reached (e.g. `assert len(unit.read_events) == 1`).
- Seeding registers directly is preferred over a fixture file when only a few
  addresses matter. `tests/fixtures/gtw26_store.json` cannot be used for GTW-08
  detection: `GTW08.async_detect` raises `ValueError` there because a field at
  address 199 crosses a readable range boundary.

## Test conventions

- `pytest-asyncio` runs in strict mode, so async tests need an explicit
  `@pytest.mark.asyncio`; keep a test sync when the code under test is sync.
- All test parameters are annotated with concrete types, no branching in tests,
  `pytest.param(..., id=...)` to merge shared bodies.
- `SLF001` is only ignored for `tests/gtw26/*`, so private access elsewhere needs
  `# noqa: SLF001` (e.g. `GTW08._time_zone`).
- Known-broken behaviour is captured with `@pytest.mark.xfail(reason=...)` instead
  of asserting the current wrong behaviour, so the test flips to passing when the
  gap is closed.
- `MockModbusUnit` records `message_spacing` and `required_timeout`, and
  `Device.modbus_unit` is public — these allow asserting constructor/factory
  settings without touching private attributes.

## Verification workflow

- `ty` excludes `tests/**` from its `src` scope, so `prek run --all-files` does not
  type-check tests; check a test file with `ty check tests/<file>` separately.
- `prek` collects files through git, so a brand-new untracked test file is skipped
  by `prek run --all-files`. Stage it, or run `prek run --files <path>`, otherwise
  issues such as a missing trailing newline survive.