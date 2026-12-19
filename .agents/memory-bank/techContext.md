# Tech Context

## Runtime & dependencies

- Python `>=3.14` (`.python-version`, `pyproject.toml`, CI matrix).
- Runtime deps: `pydantic>=2.13.4`, `modbus-connection~=4.12.1`,
  `python-dateutil>=2.9.0.post0`.
- Dev group: `pytest>=9.1.1`, `pytest-asyncio>=1.4.0`, `pytest-cov>=7.1.0`,
  `freezegun`, `modbus-connection[tmodbus]`, `prek`, `ty`, `build`, `twine`,
  `pyclean`, `types-python-dateutil`.
- Docs group: `sphinx>=9.1.0`.
- Build backend: `uv_build`.

## Commands

- Run tests: `uv run --no-sync pytest`
- Lint/format check after a session: `uv run --no-sync prek run --all-files`
- Build docs: `uv run --group docs sphinx-build -W -b html docs/source docs/_build/html`
- CLI: `remeha-query` (or `python -m aio_remeha_modbus.query`)

## Tooling & settings

- `prek` configured in `pyproject.toml`, excluding `docs/`, `assets/`, `dist/`,
  `scripts/`. Hooks: `pyupgrade --py314-plus`, `codespell`, `ruff-check`
  (`--fix --exit-non-zero-on-fix`), `ruff-format`, `ty`, `actionlint`.
- Ruff: `preview = true`, `line-length = 100`, large curated `lint.select`
 (docstrings `D`, complexity `C`, `TRY`, `SIM`, `SLF`, `SLOT`, `PERF`, `PT`,
  `PTH`, `PYI`, `TID`, ...). `per-file-ignores`: `tests/*` relaxes `D` and
  `PLC2701`; `tests/gtw26/*` additionally relaxes `PLR0917`, `PT006`, `SLF001`.
- `ty` type checker: `python-version = "3.14"`, `include = ["src"]`,
  `exclude = ["src/aio_remeha_modbus/gtw26", "tests/**"]`, strict rules for
  decorator returns and unsound returns.
- Coverage: branch coverage on, `tests/*` omitted, `fail_under = 95`.
- Package ships `py.typed`.

## Testing patterns

- Fixtures load recorded JSON register stores (`tests/fixtures/*.json`) into a
  `MockModbusUnit`; tests must never touch a real connection.
- `tests/` is split by module: `gateway/`, `gtw08/`, `gtw26/`, `helpers/`, plus
  `test_query.py` and `smoke_test.py`.
- All test function parameters must be type annotated; prefer concrete types
  over `Any`; prefer `@pytest.mark.usefixtures`; no branching in tests — split
  tests or use `pytest.mark.parametrize` with `pytest.param(..., id=...)`.
- `pytest-asyncio` currently emits a deprecation warning about the default
  fixture loop scope; tests use `@pytest.mark.asyncio` explicitly.
- `pytest-asyncio` is in strict mode, so async tests need an explicit
  `@pytest.mark.asyncio`; `mock_modbus_unit` comes from the `modbus_connection`
  pytest plugin and answers unwritten registers with `0`.
- `xfail` is used to pin expected behaviour for known-incomplete code paths rather
  than asserting the current wrong behaviour.
- `SLF001` is only ignored for `tests/gtw26/*`, so private access in other test
  directories needs an inline `# noqa: SLF001`.
- `ty` excludes `tests/**` and `prek` collects only git-tracked files, so a new
  test file is verified with `ty check <path>` and `prek run --files <path>`; see
  `testing-strategies.md` for the full testing conventions.

## Repo governance

- Code owners: `@houthacker` for everything, `@DaanVervacke` for
  `src/aio_remeha_modbus/gtw26/` and `tests/gtw26/`.
- Open a GitHub issue first; open a PR only when a code owner asks for one.
- Never amend, squash or rebase commits already pushed to an open PR branch.
- AI contributions are allowed but must be disclosed, tested, and explained by a
  human; fully autonomous agent submissions are rejected.