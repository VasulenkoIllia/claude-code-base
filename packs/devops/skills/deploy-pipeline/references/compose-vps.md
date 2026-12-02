# Docker Compose on one server: release, verify, roll back

The concrete form of `devops:deploy-pipeline` for a service that runs on Docker Compose on a single server. The scripts are sketches to adapt: they passed `bash -n`, `shellcheck` and a dry run against a fake `docker`, and were never run against a server. The release script the repo already has wins, and so do the rules of the project for compose files and server work. Every command on the server is the owner's step; nothing here is run against production from a session.

## 1. Layout on the server

The compose file takes the image tag from one variable, so a release and a rollback are the same command with another value:

```yaml
services:
  app:
    image: ghcr.io/<owner>/<app>:${APP_TAG:?the release script sets APP_TAG}
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://127.0.0.1:3000/health/ready"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 20s
```

- The health check calls the deep route, with a tool the image really has. `wget -qO-` fails on an HTTP error; with curl write `curl -fsS`, because plain `curl -s` exits 0 on a 503 and the container counts as healthy while the app is not.
- A service with no health check has no gate: `up --wait` then waits only until the container runs. The release script cannot refuse such a service before the start: it checks after it and ends in exit 4 with the new container already running. Add the health check before the first scripted release.
- The tag in use and the one before it live in two small files next to the compose file (`.release-tag`, `.release-prev`), written by the release script. They are not secrets. On a server that already runs the app, the owner writes the full commit SHA of the image that runs now into `.release-tag` before the first scripted release, and that image has to exist in the registry under this tag. Without the file that release has nothing to go back to.
- The server pulls from the registry with a read-only token. The login is done once by the owner, as the deploy account, with the token typed into a hidden prompt and passed through stdin (`docker login --password-stdin`), never as an argument.
- The compose file, the env file and the scripts reach the server by a step the runbook names. A release changes the image tag and nothing else; a change of those files is its own, announced step.
- The database and its volumes stay exactly as they are. A release touches the app service only (`--no-deps` in the script: without it `up` also reconciles the services the app depends on).

## 2. The release script (lives in the repo, runs on the server)

```bash
#!/usr/bin/env bash
# release.sh <image-tag>: pull, start, wait until healthy
# exit: 0 released | 1 stopped before anything was touched (a file it cannot write) | 2 bad tag
#       3 not released, the service runs what it ran before
#       4 not released and the service is not known good: needs a person
#       5 another release is running | 6 released, but the tag files were not written | 130 interrupted
set -euo pipefail
export LC_ALL=C

# yes: after a failed start go back to the previous tag without asking. Only for an app whose previous
# version runs on the current schema; with "no" the script stops and the owner decides.
auto_back=no

# a dropped ssh session must not stop the script halfway: the output of compose goes to a file
trap '' HUP PIPE

tag="${1:?usage: release.sh <image-tag>}"
[[ "$tag" =~ ^[0-9a-f]{40}$ ]] || { echo "the tag must be a full commit SHA" >&2; exit 2; }

cd "$(dirname "$0")"
log=.release.log
: >> "$log"   # stops here, before anything is touched, when the log cannot be written (a file left by root)

say() {
  printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >> "$log" || true
  printf '%s\n' "$*" >&2 || true
}

for tool in docker flock timeout; do
  command -v "$tool" > /dev/null || { say "$tool is not installed"; exit 1; }
done

# one release at a time
exec 9> .release.lock
flock -n 9 || { say "another release is running"; exit 5; }

trap 'say "interrupted: compare what runs with .release-tag before the next release"; exit 130' INT TERM

prev=""
[[ ! -e .release-tag ]] || prev="$(< .release-tag)"
[[ -z "$prev" || "$prev" =~ ^[0-9a-f]{40}$ ]] || { say ".release-tag must hold a full commit SHA: write the one that runs now, or remove the file"; exit 2; }
older=""
[[ ! -e .release-prev ]] || older="$(< .release-prev)"

# Start the app service on a tag and wait until it is healthy. Called inside `if`, where the shell does not
# stop on a failed line by itself: every step ends with `|| return 1`.
up() {
  local ids id state
  APP_TAG="$1" timeout 180 docker compose up -d --no-deps --wait --wait-timeout 120 app >> "$log" 2>&1 || return 1
  ids="$(APP_TAG="$1" docker compose ps -q app)" || return 1
  [[ -n "$ids" ]] || { say "no running container of the app service on $1"; return 1; }
  for id in $ids; do
    state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}no health check{{end}}' "$id")" || return 1
    [[ "$state" == healthy ]] || { say "container $id of $1: $state"; return 1; }
  done
}

# through a temporary file: a full disk must not leave an empty tag file
record() {
  if [[ -n "$prev" && "$prev" != "$tag" ]]; then
    printf '%s\n' "$prev" > .release-prev.new || return 1
    mv -f .release-prev.new .release-prev || return 1
  fi
  printf '%s\n' "$tag" > .release-tag.new || return 1
  mv -f .release-tag.new .release-tag
}

say "release of $tag started; recorded as running: ${prev:-nothing}"

# 1. The image first: a failed pull changes nothing. A tag this server already ran is not pulled: its image
#    is on the disk (`up` pulls it only if it is gone), so the way back does not need the registry.
if [[ "$tag" == "$prev" || "$tag" == "$older" ]]; then
  say "$tag ran here before: no pull"
elif ! APP_TAG="$tag" timeout 300 docker compose pull --quiet app >> "$log" 2>&1; then
  say "the pull of $tag failed: nothing was changed; the last lines of $log:"
  tail -n 5 "$log" >&2 || true
  exit 3
fi

# 2. A migration step, run the way the repo already runs it, goes here. When it fails: say so and exit 4.
#    It never runs on the way back, and a failed migration is never followed by an automatic step back.

# 3. The switch.
if up "$tag"; then
  if ! record; then
    say "$tag runs and is healthy, but the tag files were not written: write $tag into .release-tag before the next release"
    exit 6
  fi
  say "released $tag"
  exit 0
fi

say "$tag did not become healthy; the last lines of $log:"
tail -n 15 "$log" >&2 || true

if [[ -z "$prev" || "$prev" == "$tag" ]]; then
  say "no other tag is recorded as running: there is nothing to go back to"
  exit 4
fi
if [[ "$auto_back" != yes ]]; then
  say "the previous tag is $prev: going back is the owner's call (release.sh $prev)"
  exit 4
fi

say "going back to $prev"
if up "$prev"; then
  say "back on $prev; $tag was not released"
  exit 3
fi
say "the step back to $prev failed too: the service needs a person"
exit 4
```

- The exit code says what state the service is in, and a caller treats each one separately: 1 and 3 mean the service runs what it ran before this call, 4 means nobody knows and a person looks, 6 means the release is live and only the bookkeeping failed.
- An interrupt (Ctrl-C, a cancelled job) is noticed only when the running compose call returns, and ends in exit 130 with the tag files unwritten even when the start succeeded: compare what runs with `.release-tag` before the next release.
- `up --wait` returns when the service is healthy and fails when it is not within the timeout. The script then asks Docker for the health status itself: a service with no health check would pass `--wait` as soon as it runs.
- `--wait-timeout` has to be longer than the health check can take: `start_period` plus `retries` times (`interval` plus `timeout`), here 20 + 5 × 13 = 85 seconds. A slower health check with the old timeout fails a good release.
- The step back is off by default and is a decision per app: it is safe only while the previous code runs on the current schema. Going back, by the script or by hand, uses the image that is still on the server, so a registry outage does not block it.
- With one container the switch is a recreate: the old one stops, the new one starts, and the gap is the start time of the app. Section 5 is the way without the gap.
- The script writes its lock, its log and the two tag files in its folder and nothing else. It never prints the environment. Those files stay out of git and out of the reach of a `git clean`.
- It runs as the deploy account, never through `sudo`: a file created by root stops the next release at the first line that writes.

## 3. The verification script (runs from the pipeline and by hand)

```bash
#!/usr/bin/env bash
# verify.sh <base-url> <expected-version>: the public route is ready and serves the released version
set -euo pipefail

base="${1:?usage: verify.sh <base-url> <expected-version>}"
want="${2:?usage: verify.sh <base-url> <expected-version>}"
base="${base%/}"
attempts=12
pause=10
need=3          # passes in a row: one answer can come from one of two backends or from a cache
streak=0
last="no answer yet"

for i in $(seq 1 "$attempts"); do
  ready="$(curl --silent --show-error --max-time 5 -H 'Cache-Control: no-cache' -o /dev/null -w '%{http_code}' "$base/health/ready" || true)"
  if [[ "$ready" != 200 ]]; then
    streak=0
    last="/health/ready answered HTTP ${ready:-nothing}"
  else
    out="$(curl --silent --show-error --max-time 5 -H 'Cache-Control: no-cache' -w $'\n%{http_code}' "$base/version" || true)"
    code="${out##*$'\n'}"
    got="$(printf '%s' "${out%$'\n'*}" | tr -d '[:space:]')"
    if [[ "$code" == 200 && "$got" == "$want" ]]; then
      streak=$((streak + 1))
      if (( streak >= need )); then
        echo "ok: $want is live"
        exit 0
      fi
      last="the version matches ($streak/$need)"
    else
      streak=0
      last="/version answered HTTP $code with ${#got} characters that are not $want"
    fi
  fi
  echo "attempt $i/$attempts: $last"
  sleep "$pause"
done

echo "verification failed: $want is not live at $base ($last)" >&2
exit 1
```

- It goes through the public address, the way a user arrives, and compares the version: a healthy container behind a proxy that still serves the old one fails here.
- Both routes have to answer 200 at the address given: a redirect counts as a failure, so the base address is the final one. The version route returns the full commit SHA as plain text, exactly the release tag. A short SHA or a JSON body never matches; the last line then names the HTTP status and the length of what came back, not the body itself.
- The routes are examples. Use the health and version routes the app has; adding them is a code change to agree on.
- The number of attempts is bounded (about four minutes at most) and the exit code is 1 on failure, so a pipeline stops and a person sees it.

## 4. Who starts the release

**By hand.** The pipeline builds and pushes the image; the owner runs the release script on the server with the commit SHA and then the verification script. The simplest form, and the default while the project has no rule that lets a pipeline deploy.

**From the pipeline, started by a person.** Only when the owner asked for it. In GitHub Actions a workflow of its own:

```yaml
name: Deploy

on:
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: deploy-production
  cancel-in-progress: false

jobs:
  deploy:
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    timeout-minutes: 25
    environment:
      name: production
    env:
      APP_TAG: ${{ github.sha }}
    steps:
      - name: Check before the release
        env:
          GH_TOKEN: ${{ github.token }}
          PUBLIC_URL: ${{ vars.PUBLIC_URL }}
        run: |
          test -n "$PUBLIC_URL"
          head_sha="$(gh api "repos/$GITHUB_REPOSITORY/commits/main" --jq .sha)"
          [ "$head_sha" = "$APP_TAG" ] || { echo "$APP_TAG is not the head of main: start a new run" >&2; exit 1; }
      - uses: actions/checkout@<full-commit-sha> # vX.Y.Z
        with:
          persist-credentials: false
      - name: Release over ssh
        env:
          DEPLOY_SSH_KEY: ${{ secrets.DEPLOY_SSH_KEY }}
          DEPLOY_KNOWN_HOSTS: ${{ secrets.DEPLOY_KNOWN_HOSTS }}
          DEPLOY_TARGET: ${{ secrets.DEPLOY_TARGET }}
        run: |
          install -d -m 700 ~/.ssh
          printf '%s\n' "$DEPLOY_KNOWN_HOSTS" > ~/.ssh/known_hosts
          ( umask 077; printf '%s\n' "$DEPLOY_SSH_KEY" > ~/.ssh/deploy_key )
          trap 'rm -f ~/.ssh/deploy_key' EXIT
          ssh -i ~/.ssh/deploy_key -o IdentitiesOnly=yes -o BatchMode=yes \
            -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 \
            -o StrictHostKeyChecking=yes "$DEPLOY_TARGET" "release $APP_TAG"
      - name: Verify
        env:
          PUBLIC_URL: ${{ vars.PUBLIC_URL }}
        run: ./deploy/verify.sh "$PUBLIC_URL" "$APP_TAG"
```

- The start by a person is the gate that exists on every plan. `main` stands for the default branch of the repo: a run started on another branch is skipped, not red. The run releases the commit it was started on, and its first step refuses a commit that is no longer the head of the main branch: a re-run keeps the old commit, and without the check an older commit could land after a newer one. The image of that commit has to be built already by the CI workflow; when it is not, the pull fails and nothing changes (exit 3).
- It is a workflow of its own, not the last job of CI: a CI run that is cancelled or queued by its concurrency group would take a running release with it.
- The environment `production` carries the three secrets, a required reviewer where the plan has one, and the limit to the main branch in its settings: the `if:` line lives in a file that any branch can edit, the limit in the settings does not. Creating all of it is the owner's step. Where the plan has no environments for a private repo, the secrets could only live at the repository level, where a workflow of any branch reads them: that is a decision for the owner, not a workaround to apply.
- The host key is pinned: `DEPLOY_KNOWN_HOSTS` holds the server's key line, which the owner checked against the server itself. `StrictHostKeyChecking=no` or `accept-new` on a fresh runner trusts whoever answers. The address sits in the secrets to stay out of the repo, not because the log hides it: ssh names the host in its own error lines, and masking covers only the whole stored string.
- The step fails with the exit code of the release script (section 2). 255 is ssh itself: the state on the server is unknown, and the owner reads `.release.log` and `.release-tag` there before anything runs again.
- The job runs on a hosted runner. A self-hosted runner keeps files between jobs and never lives on the production server; adding one is the owner's decision.
- The key belongs to a deploy account that can do one thing. Its line in `authorized_keys` on the server forces a command and switches everything else off:

```
command="/srv/app/release-entry.sh",restrict <public-key> deploy-from-ci
```

```bash
#!/usr/bin/env bash
# release-entry.sh: the only thing the deploy key can run
set -euo pipefail
export LC_ALL=C

read -r verb tag extra <<< "${SSH_ORIGINAL_COMMAND:-}"
if [[ "$verb" != "release" || -n "${extra:-}" || ! "$tag" =~ ^[0-9a-f]{40}$ ]]; then
  echo "refused" >&2
  exit 2
fi
exec /srv/app/release.sh "$tag"
```

- That account runs Docker, which equals root on the host: this is why the key is limited to one command with a checked argument, and why setting the account up is the owner's step. What the key can still do is release any tag that exists in the registry, an old one included. A tag is not proof of the content: a workflow of the repo that asks for the right to write packages can push over a SHA tag, and the server pulls by tag. Who may write to the package is a setting the owner checks; a digest recorded by the build job would close this, and adopting it is the owner's decision.
- For GitLab CI the whole job, with the ssh call and the verification, is in the GitLab reference of `devops:ci-pipeline`.

## 5. Blue-green on one host

For a release that must not drop a request. It needs a reverse proxy on the host and room for two copies of the app while the release runs.

- Only the stateless app service is doubled: two compose projects from one file (`docker compose -p app-blue …`, `-p app-green …`), each publishing the app on its own port of `127.0.0.1`. The database, its volumes, and anything that must run once (a scheduler, a queue worker with no locking) stay in their own project and are not doubled. A new project name on a stateful service would start it with empty volumes.
- Every command for a color names the app service and carries `--no-deps`: with `depends_on` in the file, `up` would otherwise start a second, empty database inside the new project, and every health check would pass against it. The app reaches the real database by a name that exists outside both colors (an external network that both join), never by the service name of a doubled project. Before the proxy switch, `docker compose -p <color> ps` lists the app and nothing else.
- The release: start the idle color with the new tag and wait until it is healthy; check it on its local port; point the proxy at it, validate the proxy config (for nginx `nginx -t`) and reload, not restart; run the verification script on the public address; keep the old color running through the watch period; stop it.
- The rollback is the proxy switch back, for as long as the old color still runs.
- Both colors use one database at the same time: the schema of the release has to work for both versions.
- Which color is live is recorded in one file that the switch script writes, so the next release knows which one is idle.

## 6. Rolling back by hand

Read before acting:

```bash
tail -n +1 .release-tag .release-prev                       # what the files say, each under its name
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}'    # what really runs
```

When the two agree and `.release-prev` names the version to return to:

```bash
./release.sh "$(cat .release-prev)"
```

The same script as a release, with the previous tag, then the verification script with that tag.

- When the two disagree because a release just failed (exit 4), `.release-tag` still names the last version that was released and healthy: the way back is `./release.sh "$(cat .release-tag)"`, as the message of the script says. `.release-prev` would skip one version.
- After exit 6 `.release-tag` is behind what runs: read `.release.log` first.
- After an automatic step back the files already name the version that serves: a rollback "to be safe" at that point goes one more version back. Afterwards write down what was seen, what was rolled back and what state the database is in: the next release starts from that note.

## 7. Other shapes

- **The image is built on the server** from a git checkout. Keep the repo's way, with two additions: build before touching the running container, so a failed build changes nothing, and tag the built image with the commit SHA, so the previous one can still be started.
- **A platform or Kubernetes.** The stages, the checks and the rollback plan stay; the commands are the platform's own (a rollout status that waits for readiness, its rollback to the previous revision). Do not bring the scripts of this file there.

*Derived from the reference file details.md of the skill deployment-pipeline-design of wshobson/agents (MIT).*
