# A new Python service or a Python part of a repo: checklist

The base's `/new-project` has no Python type yet. Go through this list by hand, one step at a time, and only after the owner said to create the project. What had to be done by hand and is not on this list goes into the summary: it is the input for a future module of `/new-project`.

## 0. Before any file

- Ask what the repo does not show: a repository of its own or a folder inside an existing repo, the Python minor (the newest stable CPython that every dependency supports), the web framework if any, the database, where it will run.
- A repository of its own: the name, private or public, and the working branch come from the owner.
- A folder inside a TypeScript repo (for example `services/<name>/`): everything below lives in that folder, with its own `pyproject.toml`, `uv.lock` and `.python-version`. The gate of the repo calls the `check` script of the folder; nothing of the Node side changes.

## 1. Layout

```
pyproject.toml        [project] with requires-python, dependencies; [dependency-groups]; ruff, pyright, pytest
uv.lock               committed
.python-version       one minor, the same as requires-python allows
src/<package>/        the code (src layout: tests import the installed package, not the folder)
tests/                pytest; tests/fixtures/ for recorded data
scripts/check.sh      the gate
.env.example          names of the variables, no values
.gitignore            .venv/, __pycache__/, .pytest_cache/, .ruff_cache/, .env
.dockerignore         .venv, .git, .env*, tests output and caches
Dockerfile            when the service runs in a container
.github/workflows/ci.yml
```

Commands, in order:

```bash
uv init --package <name>
uv python pin <minor>
uv add --group dev ruff "pyright[nodejs]" pytest pytest-socket
```

Then the sections of `pyproject.toml` and `scripts/check.sh` from `references/pyproject.md`. Runtime dependencies with `uv add <pkg>`, each one checked as the base's dependency rule says. A dependency that is young, has one maintainer or is marked beta gets an exact version (`uv add "<pkg>==<version>"`), and its container image, if it ships one, a version tag and a digest, never `latest`.

## 2. Configuration and secrets

- One settings object read from the environment and validated at startup; the code does not read `os.environ` elsewhere.
- `.env` is never committed and never printed; `.env.example` holds every variable name. Real values are set by the owner.

## 3. CI (GitHub Actions)

One workflow, `ci.yml`, on pull requests and on pushes to the working branch:

```yaml
permissions:
  contents: read

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<full commit sha> # vX.Y.Z
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@<full commit sha> # vX.Y.Z
        with:
          version: "<uv version>"
          enable-cache: true
      - run: uv python install
      - run: bash scripts/check.sh
```

- Every action is pinned to a full commit sha with the version in a comment. Take the sha from the release page of the action at the moment of writing, never from memory and never a branch or a moving tag.
- The uv version is written out, the same one the Dockerfile uses. `uv python install` reads `.python-version`.
- `permissions` at the top gives the job read access only; a job that needs more says so itself.
- A Python part in a folder: `defaults.run.working-directory` of the job points at the folder, and the workflow runs when files of the folder change.
- With a Dockerfile: a second job builds the image (`docker build`), without pushing it.
- osv-scanner on `uv.lock` as the base's dependency rule says; found vulnerabilities are named, not fixed silently.
- No `continue-on-error`, no skipped step to get green.

## 4. Dockerfile

Two stages: the first builds the environment with uv, the final image has no uv and runs as a non-root user.

```dockerfile
FROM ghcr.io/astral-sh/uv:<uv version>-python<minor>-<debian>-slim@sha256:<digest> AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

FROM python:<minor>-slim-<debian>@sha256:<digest>
RUN groupadd --system --gid 999 nonroot \
 && useradd --system --gid 999 --uid 999 --create-home nonroot
COPY --from=builder --chown=nonroot:nonroot /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER nonroot
WORKDIR /app
CMD ["<entry point of the project>"]
```

- Both base images carry a version tag and a digest; the tags name the same Python minor and the same Debian release, or the interpreter path of the environment breaks in the final image. Take the digests from the registry at the moment of writing.
- Dependencies install in a layer of their own (`--no-install-project`) before the code is copied, so a code change does not reinstall them.
- `.dockerignore` keeps `.venv`, `.git` and `.env*` out of the build context: the environment is built inside the image.
- A healthcheck only if the service listens on HTTP. Storage, ports and compose follow the base's deploy rule.
- Tools the service needs at run time beyond Python packages (a browser, system libraries) are a separate decision: ask the owner before adding them to the image.

## 5. Before the first commit

- `bash scripts/check.sh` passes; with Docker running, `docker build` passes too, and the test image is removed after it.
- README: what the service does, the commands (`uv sync`, `bash scripts/check.sh`, how to run), the variables of `.env.example`.
- The project's `CLAUDE.md` gets the facts of this project only: the gate command, the Python minor, where the fixtures live.
