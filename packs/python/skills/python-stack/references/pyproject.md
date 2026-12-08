# pyproject.toml: dependency groups, ruff, pyright, pytest, the check script

The sections below are the starting point of a new project. In an existing project keep what it has and add only what is missing; a stricter setting that fails on old code is a separate task for the owner, never a side effect.

## Dependency groups

Development tools live in the `dev` group, which `uv sync` and `uv run` install by default; `uv.lock` pins their versions. Add them with uv, never by hand:

```bash
uv add --group dev ruff "pyright[nodejs]" pytest pytest-socket
```

- `pyright[nodejs]`: the extra brings Node.js binaries as a wheel. Without it the package looks for `node` in `PATH` and downloads one at run time when there is none, which is less reliable.
- An image for production installs without the group: `UV_NO_DEV=1` in the Dockerfile.

## ruff

```toml
[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "S", "ASYNC", "SIM", "C4", "PT", "DTZ", "T20", "BLE", "RUF"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101"]
```

- `S` is the security set, `ASYNC` the blocking calls in async code, `DTZ` naive datetimes, `T20` stray `print`, `BLE` blind `except`.
- The target Python version comes from `requires-python`; do not repeat it here.
- `tests/**` may use `assert` (S101). Every other ignore is a line of code with its rule and reason, not a config entry.
- A rule set of a project is widened or narrowed only on the owner's word.
- Text for people in Cyrillic (messages of a bot, alerts, CLI output, test data): `RUF001`, `RUF002` and `RUF003` report letters that look Latin, most often a one-letter word such as `і` or `а`. Rewording the text to get past the rule is the wrong fix, and so is a `noqa` on every line. Each way out is a change of the rule set, so propose one to the owner with the letters ruff reported: keep such text in a data file, which ruff does not read; a per-file ignore of the three rules for the modules that hold only such text; or `allowed-confusables` with exactly the reported letters, which switches the check off for those letters in every string of the project. Constants that are compared or authorised (roles, hosts, header names, commands, enum values) stay ASCII.

```toml
[tool.ruff.lint]
allowed-confusables = ["і"]  # only the letters ruff reported in this project's own text
```

## pyright

```toml
[tool.pyright]
include = ["src", "tests"]
typeCheckingMode = "strict"
```

- Run as `uv run pyright`: it resolves imports from the project environment.
- A library without type information fails strict mode at its import. Wrap the library behind one typed function or class of your own; the single suppression sits on that import line with the rule and the reason.
- A project with code that predates strict mode: strict for new packages through `strict = ["src/<package>/<new part>"]`, the rest in the default mode. Say so in the summary.

## pytest

The table `[tool.pytest]` needs pytest 9.0 or newer (older versions read `[tool.pytest.ini_options]` with INI-style values).

```toml
[tool.pytest]
testpaths = ["tests"]
strict = true
addopts = ["-ra", "--disable-socket", "--allow-unix-socket"]
filterwarnings = ["error"]
```

- `strict = true` turns on strict markers, strict config, strict parametrization ids and strict xfail. pytest may add options to this mode in a new version: fine with a locked version, as here.
- `--disable-socket` (the plugin pytest-socket) fails any test that opens a network connection; `--allow-unix-socket` keeps the event loop of async tests working.
- `filterwarnings = ["error"]`: a warning fails the test. A third-party warning that cannot be fixed gets its own `ignore` line with the module named, never a blanket ignore.

## The check script

One file, `scripts/check.sh`, run from the folder of `pyproject.toml`; CI runs the same file.

```bash
#!/usr/bin/env bash
set -euo pipefail
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

- The order is fixed: a lockfile out of date stops the run before anything else.
- The script never fixes, formats or updates anything. No step is skipped or made optional to get green.
- A project that already has a gate (a Makefile target, a `justfile`, a task runner) keeps it; make sure it runs these five steps, with the project's own type checker in the type step when that is mypy, and without the format step while the project does not format with ruff.
