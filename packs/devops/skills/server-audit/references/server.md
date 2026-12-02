# The server side: commands for the owner and how to read what comes back

Everything here runs on the server, so every command is the owner's step. Give one step at a time, by the owner's rules for a server step: what it does, whether it reads or writes, the output to expect. The commands below are the material for those steps, not a script to send as a whole.

What comes back is the owner's data: addresses, user names, package lists. Use it for the report, do not copy it into files of the repo, and ask for the few lines that matter rather than for a whole log.

Flags are those of the versions checked on 2026-11-22. When a flag is refused, the tool's own help decides.

## 1. Fact sheet (reads only)

A handful of read-only commands that show the exposure before any scanner runs. Debian and Ubuntu names; on another distro the owner names the package manager and the firewall.

```bash
# what listens, on which address, and which process owns it
sudo ss -tulpn

# the settings sshd really uses (includes and defaults resolved), not the text of the file
sudo sshd -T | grep -Ei '^(port|permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|allowusers|allowgroups|maxauthtries|x11forwarding|allowtcpforwarding) '
# Match blocks are not in that answer: they can change a setting for one user or address.
# Include lines show whether config is read from anywhere else
sudo grep -RniE '^\s*(match|include)\s' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/

# firewall: whichever the server uses
sudo ufw status verbose
sudo nft list ruleset
sudo iptables -S DOCKER-USER

# updates: how fresh the package lists are, how many updates wait, the ones that matter first
stat -c '%y' /var/lib/apt/periodic/update-success-stamp 2>/dev/null || stat -c '%y' /var/lib/apt/lists
apt list --upgradable | grep -c '/'
apt list --upgradable | grep -Ei '^(linux-image|openssh|openssl|libssl|docker|containerd)'
# automatic security updates: the periodic settings and the timer that runs them
apt-config dump | grep -E 'APT::Periodic::(Update-Package-Lists|Unattended-Upgrade) '
systemctl is-enabled apt-daily-upgrade.timer
test -f /var/run/reboot-required && echo reboot-required

# accounts that can log in, and who has root-level groups
awk -F: '$7 !~ /(nologin|false)$/ {print $1, $3, $7}' /etc/passwd
getent group sudo docker

# containers: image, and which ports are published on which address
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Ports}}'
docker info --format '{{.SecurityOptions}}'
```

How to read it:

- A listener on `0.0.0.0` or `[::]` is reachable from outside unless a firewall stops it. Compare the list with the ports the owner said must be open: every other one is a finding.
- A port published by Docker (`0.0.0.0:5432->5432/tcp` in `docker ps`) is reachable from outside even when ufw denies it: Docker writes its own rules ahead of ufw's. The fix is in the compose file (publish on `127.0.0.1:` or do not publish), by the rules of the project; a rule in the `DOCKER-USER` chain is the second choice.
- `permitrootlogin yes` or `passwordauthentication yes` on a server that faces the internet is priority 1. `permitrootlogin prohibit-password` with key login only is a weaker finding.
- An empty answer of the `sshd -T` line is a failed command, not a server with no weak settings: ask for the whole output, errors included. Every `Match` line found is read by hand, or with `sudo sshd -T -C user=<name>,host=<host>,addr=<address>` for the case it covers.
- Membership in the group `docker` equals root on the host. An account in it that does not need it is a finding.
- apt prints a warning about its command line on every call: that line is not an error. A count of 0 next to a real apt error (a lock, broken lists) is a failed command, not a patched server.
- The count of updates is only as fresh as the package lists: an old or missing stamp means the last manual `apt update`, and refreshing the lists is a write, the owner's call. Automatic security updates are on only when the `Unattended-Upgrade` line is there with a value other than `"0"` and the timer is enabled; a missing line means off, and an installed package alone proves nothing.
- No automatic updates and a long list of pending ones: priority 2, or 1 when the list holds the kernel, OpenSSH or OpenSSL with known fixes.
- `reboot-required` means a patched kernel or library is not in use yet. The reboot is the owner's decision and step.

## 2. Lynis (OS audit)

Installing Lynis is the owner's step (the distro package, or the vendor's package repository for a current version). It can also run from an unpacked release folder without installation; that folder belongs to root, because its scripts then run as root.

```bash
sudo lynis audit system --quick --no-colors
```

- Reads the system; writes two files and changes nothing else: `/var/log/lynis.log` (what each test did) and `/var/log/lynis-report.dat` (findings and collected facts as `key=value`). Both are replaced on every run: a before and after needs the filtered lines of the first run kept before the second.
- Without root it refuses a full audit; `lynis audit system --pentest` runs the tests that need no privileges and skips the rest. Say in the report which mode ran.
- A run takes a few minutes and puts some load on the disk. It is safe on a live server, but the owner picks the moment.

Getting the result back without the whole report file, which lists packages, users and addresses:

```bash
sudo grep -E '^(hardening_index|lynis_version|warning\[\]|suggestion\[\])=' /var/log/lynis-report.dat
```

Reading:

- A warning is something Lynis thinks needs action; a suggestion is room for improvement. There are always many more suggestions than warnings, and a run with no warnings does not mean a secure server.
- Each line carries a test id (`SSH-7408`, `PKGS-7392`). `lynis show details <TEST-ID>` on the server prints what the test saw; the log file has the same under that id. Read the details before proposing a fix: the one-line text is often broader than the actual finding.
- The families that matter most on a small server: `SSH` (sshd options), `FIRE` (firewall present and with rules), `PKGS` (security updates, automatic upgrades), `AUTH` (accounts, sudo, password policy), `KRNL` (kernel in use, sysctl hardening), `LOGG` and `ACCT` (logging, auditd), `CONT` (Docker warnings), `FINT` and `HRDN` (file integrity, malware scanner).
- Usually priority 1 or 2: `PKGS-7392` (security updates waiting), `FIRE-4590` and `FIRE-4512` (no active firewall, or one with an empty rule set), `PKGS-7420` (no automatic upgrades), `KRNL-5830` (not running the newest installed kernel), the parts of `SSH-7408` that name root login, password login and `MaxAuthTries`, `SSH-7440` (no `AllowUsers` or `AllowGroups`) when more than one account can log in.
- Usually priority 3 on a rented virtual server, to accept with a reason rather than to fix: `BOOT-5122` (GRUB password), `USB-1000` and `STRG-1846` (USB and FireWire storage), `FILE-6310` (separate partitions), `BANN-7126` (login banners), most single keys of `KRNL-6000` with no service behind them. `HRDN-7230`, `FINT-4350`, `ACCT-9628` (malware scanner, file integrity, auditd) are real controls with a running cost: name them, let the owner decide.
- `hardening_index` compares two runs of this server made with the same profile. It is not a grade.
- A test that does not apply is skipped with `skip-test=<TEST-ID>` in `custom.prf` next to the default profile (`lynis show profiles` says where). That hides it from every later run: the owner's OK first, and the reason goes into the report.

## 3. docker-bench-security (Docker host and containers)

A shell script of the Docker project that checks the host against the CIS Docker Benchmark. Getting it onto the server (a clone of a release tag of `docker/docker-bench-security`) and reading it before the first run are the owner's steps: it runs as root, so its folder belongs to root. The report names the tag and the commit it ran at.

```bash
sudo sh docker-bench-security.sh -b
sudo sh docker-bench-security.sh -b -c container_runtime
```

- Reads the daemon through the `docker` CLI and host files (`/etc/docker/daemon.json`, systemd units, audit rules). Writes its log and a JSON copy into `log/` next to the script (`-l <file>` moves it) and changes nothing else.
- `-b` prints without colors, `-c` runs only the named checks or sections, `-e` excludes checks, `-i` and `-x` limit the containers and images by name pattern.
- The script can also run as a container with the host's `/etc`, `/var/lib` and the Docker socket mounted. That is a privileged container from an image someone else built: prefer the script, and let the owner choose.

Reading:

- Lines start with `[PASS]`, `[WARN]`, `[INFO]` or `[NOTE]`. `WARN` is a benchmark item the host does not meet; `INFO` and `NOTE` are manual items and lists (for example the containers a check applies to).
- Sections: 1 host configuration, 2 daemon configuration, 3 daemon configuration files, 4 images and build files, 5 container runtime, 6 security operations, 7 swarm. The numbers of single checks move between benchmark versions: cite a finding by its text, not by number alone.
- Section 5 is where a small server usually has real findings: a privileged container; the host network or PID namespace shared; the Docker socket or a sensitive host directory mounted into a container; ports bound to all interfaces; no memory, CPU or PID limits; a writable root filesystem; added capabilities. Weigh each by what the container faces: the same item is priority 1 on a public web container and priority 3 on a one-off job.
- Section 4: containers running as root and images with no `HEALTHCHECK` are fixed in the Dockerfile and compose file of the repo, by the rules of the project.
- Sections 1 to 3 on a single rented server are mostly hardening with a cost (audit rules for Docker files, user namespace remapping, an authorization plugin, content trust, a separate partition). Name them, mark most as accepted or priority 3, and say what each would cost to run.
- The score at the end compares two runs of one host. It is not a goal.

## 4. Fixes that can lock the owner out

A fix on a server is the owner's step, one change at a time, with the rollback written down before it. For the risky kinds:

- **sshd.** Confirm in a fresh session that a non-root account logs in with its key and that its sudo works, before root login or password login is switched off. Put the change into a drop-in file under `/etc/ssh/sshd_config.d/` rather than editing the main file: `grep -n '^Include' /etc/ssh/sshd_config` shows whether that folder is read at all. sshd keeps the first value it reads for a keyword, so the file is named to sort first (`00-hardening.conf`): a provider file such as `50-cloud-init.conf` wins over a later name, and the reload still succeeds. Validate with `sudo sshd -t`, then reload the service, not restart. After the reload `sudo sshd -T` must show the new value: that line is the evidence, not the reload. Test a new login from a second terminal before the first one closes. `AllowUsers` and `AllowGroups` lock out everyone they do not name, a typo included. Rollback: remove the drop-in, reload. Moving the SSH port is rarely worth its cost; when it is asked for, first read how this release of the distro starts sshd (a service or a socket unit).
- **Firewall.** Allow SSH before the default-deny rule and before enabling, on the port that `sshd -T` shows, which is not always 22. Keep the provider's console at hand as the second way in. For a change made over the same SSH session the safety net is a timed revert: a one-off timer that puts back the state from before the change (the saved rules, or the firewall off when it was off) in a few minutes. Once a fresh login works the owner cancels it and checks that the timer is gone. List the ports that must stay open from the fact sheet, not from memory. Remember that Docker's published ports bypass ufw.
- **sudo and accounts.** Edit sudoers only through `visudo`. Lock an account before deleting it; keep one tested admin account besides root.
- **Updates.** A kernel or OpenSSH upgrade needs a restart of the service or the server: the owner picks the window, and the release path of the project (`devops:deploy-pipeline`) says how the app comes back.
- **Docker daemon options.** A change of `daemon.json` restarts the daemon and with it every container, unless live restore is already on. Treat it as a release.

After each fix: the same fact-sheet command or scanner check again, and the before and after go into the report.
