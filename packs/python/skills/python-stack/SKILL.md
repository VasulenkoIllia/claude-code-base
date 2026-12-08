---
name: python-stack
description: Стек Python-проєкту на uv (залежності, ruff, pyright, гейт check, CI, Docker). Use when adding or updating a Python dependency, changing pyproject.toml or uv.lock, setting up lint, types, CI or a Dockerfile, or starting a Python service or a Python part of a repo. Not for a repo of standalone scripts without pyproject.toml.
---

# Python stack: uv, ruff, pyright, pytest

For a project with `pyproject.toml`. The project takes precedence: a lock tool it already has (`poetry.lock`, `pdm.lock`), its type checker and its gate stay as they are unless the owner asks to migrate. A repository of standalone scripts with no `pyproject.toml` is out of scope: there a script with packages runs as the global rules say (`uv run --with <pkg>==<v> python3 -I script.py`), and nothing below is set up.

## Rules

- Dependencies only through uv: `uv add <pkg>`, `uv add --group dev <pkg>`, `uv remove <pkg>`. No `pip install`, no `uv pip install`, no hand-edited `uv.lock`, no new `requirements.txt`. `uv.lock` is committed together with `pyproject.toml`; the base's dependency rule (genuine package, osv-scanner) applies to every added or updated package.
- One Python minor per project, in `.python-version` and in `requires-python`. It changes only on the owner's word.
- Run everything in the project environment: `uv run <command>` (`uv run pytest`, `uv run ruff check`, `uv run pyright`). No `python -m venv`, no `source .venv/bin/activate`. `uvx <tool>@<version>` only for a well-known tool that is not a dependency of the project, always with a version.
- The gate, CI and the Dockerfile install with `uv sync --locked`: a lockfile that no longer matches `pyproject.toml` is an error there, never a silent update. `--frozen` skips that check, so it is not used in them.
- Lint and format with ruff, a pinned dev dependency: `uv run ruff check --fix <files>`, then `uv run ruff format <files>`, on the files you change. When `uv run ruff format --diff` rewrites an untouched file from top to bottom, the project does not format with ruff yet: leave the file and say so. `--unsafe-fixes` only after reading each change it proposes.
- Types with pyright in strict mode, a pinned dev dependency, run as `uv run pyright`. A project that already checks with mypy keeps mypy: its command is then the type step everywhere below.
- A suppression is the last resort and names its rule and its reason: `# noqa: <code>`, `# pyright: ignore[<rule>]`. No blanket `# noqa` or `# type: ignore`, no new per-file ignore and no weaker rule set to get green: fix the code, not the configuration. The one per-file ignore of the starting config, `assert` in `tests/**` (S101), stays. A change of the rule set is proposed to the owner, never made to get green (Cyrillic text for people: `references/pyproject.md`).
- Tests with pytest: the skill `python:python-tests`.
- One gate, the command `check`, the same locally and in CI, in this order: `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright` (or the project's mypy command), `uv run pytest`. A project that does not format with ruff yet has no format step until the owner decides to format it whole: say so, do not add the step on your own. "Done" is said after the gate passes. With a Dockerfile and Docker running, the image builds after it; Docker not running: say that the build was not checked.

## Reference files

Read the one you need with the Read tool, from the folder of this skill:

- `references/pyproject.md`: the sections of `pyproject.toml` for dependency groups, ruff, pyright and pytest, and the `check` script. Before creating or changing any of them, and when ruff reports Cyrillic letters in text for people (`RUF001`-`RUF003`).
- `references/typing.md`: how to write code that passes pyright in strict mode without suppressions (read-only parameters, JSON values, libraries without types, variants with `match`, casts, typed tests). When the type checker reports unknown or incompatible types, and before writing a public interface.
- `references/new-project.md`: the checklist of a new Python service, or of a Python part inside another repository: layout, files, the CI workflow, the Dockerfile. Before creating one. The base's `/new-project` has no Python type, and nothing is scaffolded without the owner's word.
