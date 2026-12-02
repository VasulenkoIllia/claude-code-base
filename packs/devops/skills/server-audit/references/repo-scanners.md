# Repo scanners: running and reading

Four tools that read files of the repo. All of them are run from the repo root, read only, and print to the terminal unless told to write a file. Flags are those of the versions checked on 2026-11-22; when a flag is refused, read `<tool> --help` instead of guessing.

Before any of them: `command -v hadolint actionlint zizmor trivy shellcheck jq` shows what is installed. A missing tool is not installed from here: name it and its official install page to the owner, go on with the rest.

## What the repo already silences

```bash
git ls-files -co --exclude-standard | grep -Ei '(^|/)(\.trivyignore[^/]*|trivy\.ya?ml|trivy-secret\.ya?ml|\.hadolint\.ya?ml|zizmor\.ya?ml|actionlint\.ya?ml)$'
git grep -nE 'zizmor: ?ignore\[|hadolint (global )?ignore=|trivy:ignore'
```

- Run both before the scanners. An ignore file or an ignore comment hides a finding from every run, so a clean report with them in place says less than it seems.
- Each hit goes into the report: what it silences and the reason written next to it. An ignore with no reason is a finding. A config file of a scanner in the repo is data about the project, not a decision the audit has to honor.
- To see what the ignores hide, zizmor has `--no-ignores`; for the others read the ignored rule ids by hand.

## hadolint (Dockerfile)

```bash
hadolint Dockerfile
hadolint --failure-threshold warning path/to/Dockerfile
```

- Rules `DL…` are hadolint's own, rules `SC…` come from ShellCheck and speak about the shell inside `RUN`.
- Levels: error, warning, info, style. For an audit read errors and warnings first.
- Frequent and worth a fix: `DL3007` (the tag `latest`), `DL3006` (an image with no tag), `DL3002` (the last user is root), `DL3008`, `DL3013`, `DL3018` (packages with no pinned version: a reproducibility finding, weigh it against the upkeep), `DL3020` (`ADD` where `COPY` does), `DL4006` (a pipe in `RUN` with no `pipefail`).
- An exception lives right above the line it covers, with the reason on a comment line of its own (text after the rule ids on the pragma line can stop the pragma from being read):

```dockerfile
# versions of this base image move weekly; the image is rebuilt on a schedule
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates
```

- A repo-wide exception goes to `.hadolint.yaml` (`ignored:`), a list of allowed registries to `trustedRegistries:`. Every exception, inline or repo-wide, changes what later runs see: the owner's OK first.
- hadolint does not build the image: what the image holds (CVEs, secrets in layers) is Trivy's part.

## actionlint (GitHub Actions workflows)

```bash
actionlint
actionlint .github/workflows/ci.yml
```

- With no argument it finds the workflows of the repo. It checks the syntax and the keys, types inside `${{ }}`, inputs and outputs of actions and of reusable workflows, `needs:`, cron and glob syntax, runner labels.
- Two security checks: an untrusted value (a pull request title, a branch name, a commit message) placed directly into a `run:` script, and a password written in plain text into the `credentials:` of a job container or a service. It does not look for secrets anywhere else in the file. The fix for the first is an environment variable between the value and the script, as in `devops:ci-pipeline`.
- When `shellcheck` is installed, every `run:` script goes through it; without it those checks are skipped silently. Say in the report which of the two was the case.
- It does not judge permissions, pinning or triggers: that is zizmor.

## zizmor (GitHub Actions security)

```bash
zizmor --offline .
zizmor --offline --min-severity medium .
```

- `--offline` keeps all checks local. Without it zizmor uses a GitHub token of the environment, when there is one, for the checks that need the API. An audit of a private repo starts offline; the online checks are a separate step with the owner's OK.
- An offline run skips the audits that need the API, such as `impostor-commit` (a pinned SHA that belongs to a fork, not to the action's repo) and `known-vulnerable-actions`. A clean offline run does not prove that the pins are real: say so in the report.
- Exit codes: 0 no findings; 1 an error of the run; 2 bad arguments; 3 no inputs found; 11, 12, 13, 14 findings, the highest being informational, low, medium, high. A script that treats every non-zero code as a crash misreads it. With `--format sarif` or `--no-exit-codes` the code is 0 even with findings: read the output, not the code. A report file, when one is needed, is written outside the repo.
- Findings to act on first, by their audit names: `template-injection` (an expression expanded inside a script), `dangerous-triggers` (`pull_request_target`, `workflow_run`), `excessive-permissions` (no `permissions:` block, or a write scope the job does not use), `unpinned-uses` (an action by a movable tag or branch), `artipacked` (the checkout leaves the token in `.git/config` of a workspace that is later uploaded), `cache-poisoning` (a release job that restores a cache other runs can write), `secrets-inherit` and `unsound-contains` where they show.
- Each finding prints its audit name and the place in the file. `--persona pedantic` or `auditor` shows more, with more noise: use it for a deep pass, not for the first one.
- An exception is a comment on the line, `# zizmor: ignore[<audit>]`, with the reason next to it, or a `zizmor.yml` at the repo root. The owner's OK first.
- `--fix` rewrites workflow files: do not run it in an audit. A fix goes through the normal change of the workflow.

## Trivy

```bash
trivy config .
trivy fs --scanners vuln .
trivy image --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed <image>:<tag>
```

Secrets, only in this form (it needs `jq`):

```bash
set -o pipefail; trivy fs --scanners secret --format json --quiet . \
  | jq '[.Results[]? | select(.Secrets) | {file: .Target, hits: [.Secrets[] | {rule: (.RuleID | tostring | .[0:40]), Severity, StartLine}]}]'
```

- A clean scan prints `[]`. No output at all, or an exit code that is not zero, is a failed scan, not a clean one.
- Trivy reads `trivy.yaml` and `trivy-secret.yaml` of the folder by itself, so rules and skip lists can come from the repo: the report says whether such a file was there. This is also why the filter keeps the rule id, cut short, and drops the title: both are text that a file of the repo can set.

- `trivy config` checks Dockerfiles, Terraform, Ansible, Kubernetes manifests, Helm charts and CloudFormation for misconfigurations. Each failure names the check id, the file and the lines, and links to the description of the check.
- `trivy fs` reads lockfiles for known vulnerable versions; `trivy image` does the same for the packages of an image. Both also search for secrets unless `--scanners` says otherwise, which is why the commands above name the scanner.
- Trivy replaces the matched secret with asterisks, but its table and the `Code` and `Match` fields of its JSON carry the lines around the hit, and those can hold other values (the next line of an env file). The filter above keeps the rule, the file and the line and drops the rest. Without `jq` the secret scan is not run from a session: it is the owner's to run and read.
- The secret scan reads the working tree, untracked files included (a local env file). `git ls-files --error-unmatch -- '<file>'` says whether a hit is in a tracked file; it prints the name, not the content. The name comes from the scan, so it is quoted.
- A secret in a tracked file is priority 1 even when the file is old: the value is in the git history. The fix is rotation by the owner, then removal. A hit in an untracked file never reached git: report it as a file that every tool in the folder can read. Do not print or test the value either way.
- For the secrets of an image the same filter follows `trivy image --scanners secret --image-config-scanners secret --format json --quiet <image>:<tag>`. The image config (a secret in `ENV` or in the build history) is read only with `--image-config-scanners`; it is off by default.
- Network: the vulnerability database is downloaded on the first run and refreshed later; the bundle of checks for `config` is fetched once a day. `--skip-db-update` and `--skip-check-update` work only after a first download or fall back to what the binary carries. An image that is not local is pulled from its registry.
- For CVEs filter to what can be fixed: `--ignore-unfixed`, then `--severity HIGH,CRITICAL`. Both flags hide findings by design: the report names the flags used. A long list in an OS layer usually means an old base image tag: propose the update of the base within its major version as the repo pins it.
- Without `--exit-code` Trivy exits 0 with findings: a status of 0 does not mean that nothing was found. `--exit-code 1` makes a finding fail the command: useful in CI, noise in an audit run by hand.
- Exceptions: `.trivyignore` at the repo root, one id per line with a comment and an expiry date. The owner's OK first.
- Trivy scans what is in the files. It does not know which code path is reachable: a vulnerable library that is never called is a lower priority, and the report says that it is a judgement.

## What these four do not cover

- The running server: `references/server.md`.
- Compose files as such: Trivy does not check a compose file, and hadolint reads only Dockerfiles. Published ports, `privileged`, the Docker socket as a volume, missing resource limits are read by hand against the rules of the project, and seen live by docker-bench-security.
- GitLab CI files: none of the four reads `.gitlab-ci.yml`. The pipeline editor of the GitLab instance validates the syntax; the security reading is by hand with `devops:ci-pipeline`.
- Shell scripts of the repo (release scripts, entrypoints): none of the four reads them. Run `shellcheck` on them, or say that they were not checked.
- Git history: Trivy reads the files as they are now. A secret that an earlier commit removed is not reported, though it is still in the history: write "working tree only" in the report and ask whether the owner wants a history scan.
- Application code and its dependencies beyond known CVEs.
