#!/usr/bin/env -S python3 -I
"""claude-pack: the packs of the library in one project (ADR-007). Installed as ~/bin/claude-pack.

  claude-pack list [--json]                  the packs of the catalog and their state in this project
  claude-pack info <pack> [--json]           one pack: when to enable it, its cost, skills and agents
  claude-pack enable <pack>...               turn packs on in this project
  claude-pack disable [--decline] <pack>...  turn packs off here; --decline: the owner refused a suggestion
  claude-pack suggest [--json]               the packs to propose here: by the files of the project, and by the task
  claude-pack suggest --all <folder> [--json]  the same for every project folder in <folder> (doctor, the walk)
  claude-pack review <pack> --day 30|60      record the review of the pack that doctor of the base says is due
  Every command but `suggest --all` and `review` takes --project <folder> (default: the git repository of the current
  folder, a worktree counted as its main repository; with no git, the folder itself).

A pack is a Claude Code plugin in ~/.claude/packs/<pack>, off until a project enables it. enable turns on only what
the base installed: the catalog and every file of the pack must have the sha256 of the install manifest
(~/.claude/.setup-manifest.json), with nothing added and nothing missing; a pack changed in place is refused, as its
skills and agents would run unreviewed. It also refuses when the catalog `library` is not the one of the base here: a
project that declares a catalog of that name in its own .claude/settings.json or settings.local.json (key
extraKnownMarketplaces or its alias additionalMarketplaces; read in the project, in the worktree and in the folder of
the call) makes Claude Code load packs from the folder it names (seen in a trusted project, CLI 2.1.307 and 2.1.321;
the registration in ~/.claude/plugins/known_marketplaces.json then points there, also for the next session of another
project), so that record must name the folder ~/.claude/packs or not be there yet. The check is made at enable only: a
declaration that comes later (a pull, another branch) is for `doctor.sh --live` of the base to name. enable and disable
write one key, enabledPlugins["<pack>@library"] (true or false), into <project>/.claude/settings.local.json, a file outside
git; every other key of the file stays as it is. They never run `claude plugin install`: it would copy the pack into a
cache and write the user settings. A session gets the change after /reload-plugins or when it starts; after a disable
a new session is the safe way. A project holds up to 3 packs: the skill listing of a session has a limit, and what
does not fit loses its description. Each enable, disable and decline adds a line to ~/.claude/state/packs.jsonl (time,
project, pack, action, the tag of the base). review adds a line too (action review, the day, no project), once per day of
REVIEW_DAYS and not before the review is due as doctor counts it: that many Kyiv days after the first enable of the pack in
a project folder of PROJECTS_DIR. A pack is named bare; "<pack>@library" is accepted too, also with the fullwidth sign a
message between sessions turns @ into.
list, info and suggest only read; when the settings of the project do not read, the state of every pack is `?` (suggest:
nothing is proposed) and the exit is 1. Exit: 0 OK | 1 refused or failed, nothing written | 2 usage | 3 `suggest --all`
looked at every folder and could not read something in some (the lines it printed still hold).
suggest writes nothing, asks no network and keeps no record: it is allowed without a prompt, so it must stay so. It takes
the packs of the catalog with the status pilot or active that the project neither enables nor has set to false (a false
is the owner's refusal, whether `disable` or `disable --decline` wrote it) and sorts them: `suggest`, a file signal of
the pack matches; `by_task`, the pack has no file signals, so only the task, the brief or the card can call for it (the
advisor skill decides, not this tool). A pack with file signals and no match is left out. The signals are read by
pack_signals.py of the hooks, the code the hook node-std shares (in the repo of the base: hooks/ beside tools/; when
installed: ~/.claude/hooks), in the root of the project only; its top comment says how each kind is read. A signal file
that is there and was not read is named in `not_read`: "no match" then means "not known". What is printed is the text of
the catalog and fixed words, never the text of a project file (a name of its settings that is no pack of the catalog is
counted in `not_in_catalog`, not printed), and never what git says (a folder that came with its own
.git/config can put any sentence there). A folder that is no project (the home folder, a folder of ~/.claude) gets no
proposal. A catalog whose signals have a shape this tool does not know stops the call. `--all` takes every folder in
<folder> as a project of its own (no git call; a link, a hidden folder and a worktree copy aside; a .claude folder
that is a link and settings over SETTINGS_MAX bytes count as not read) and prints a line per
finding: `match TAB project TAB pack TAB signals`, `unread TAB project` for settings that do not read, `skipped TAB
project TAB files` for signal files not read.
Env: CLAUDE_HOME (tests; default ~/.claude), PROJECTS_DIR (review; default ~/WebstormProjects, as in doctor).
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True   # no __pycache__ in the managed hooks folder, where pack_signals.py is read from
AT_SIGNS = ('@', '＠')   # a message between sessions turns @ into the fullwidth sign
NEW_FILE_MODE = 0o600
GIT_SECS = 10
GIT_SAFE = ('-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null')   # the config of a repo runs nothing here
NO_REPO = 'not a git repository'
MANIFEST_PREFIX = 'CLAUDE_HOME/packs/'   # the keys of the install manifest for what lives in ~/.claude/packs
CATALOG_FILES = ('.claude-plugin/marketplace.json', 'catalog.json', 'CATALOG.md')
MARKET_KEYS = ('extraKnownMarketplaces', 'additionalMarketplaces')   # Claude Code reads the second as the first
SHOWN_DIFFS = 5
UNREAD_EXIT = 3                 # suggest --all: every folder looked at, something in some of them not read
REVIEW_DAYS = (30, 60)          # owner's decision Б8: a review of a pack 30 and 60 days after its first enable
GIT_NOTE = 'git did not say which repository this folder is in (run `git status` there): nothing is proposed'


class Stop(Exception):
    def __init__(self, code, msg):
        Exception.__init__(self, msg)
        self.code = code


class GitStop(Stop):
    """git failed in the folder. Its message quotes git, and git may quote the config of the repository."""


def claude_home():
    return os.path.realpath(os.environ.get('CLAUDE_HOME') or os.path.expanduser('~/.claude'))


def signals_lib():
    """pack_signals.py of the hooks: the one of this tree when the tool runs from the repo of the base (tools/ beside
    hooks/), else the installed one; never one in place of the other. Loaded by its path: nothing else of that folder
    becomes importable. Every command needs it, so one that does not load ends the call with its path and the class."""
    here = os.path.dirname(os.path.realpath(__file__))
    in_repo = os.path.basename(here) == 'tools'
    folder = os.path.join(os.path.dirname(here), 'hooks') if in_repo else os.path.join(claude_home(), 'hooks')
    path = os.path.join(folder, 'pack_signals.py')
    try:
        spec = importlib.util.spec_from_file_location('pack_signals', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module, (module.CATALOG, module.NAME, module.MAX_PACKS, module.SETTINGS)
    except Exception as e:   # whatever a missing, cut or older file raises: said in one line, no traceback
        sys.exit('claude-pack: %s does not load (%s): install the base again' % (path, type(e).__name__))


signals, (CATALOG, NAME, MAX_PACKS, SETTINGS) = signals_lib()


def git(folder, *args):
    """(exit code, stdout lines, stderr) of a git command in the folder; (None, [], the name of the error) when git
    does not run or does not answer in GIT_SECS."""
    env = dict((k, v) for k, v in os.environ.items() if not k.startswith('GIT_'))
    try:
        p = subprocess.run(['git', *GIT_SAFE, '-C', folder, *args], env=dict(env, LC_ALL='C'), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=GIT_SECS, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, [], type(e).__name__
    return p.returncode, p.stdout.decode('utf-8', 'replace').splitlines(), p.stderr.decode('utf-8', 'replace').strip()


def project_root(arg):
    """The project of a folder: its git repository (a worktree: the main repository, where the local settings are
    read from), else the folder itself."""
    start = os.path.realpath(arg or os.getcwd())
    if not os.path.isdir(start):
        raise Stop(1, 'not a folder: %s' % start)
    rc, out, err = git(start, 'rev-parse', '--show-toplevel', '--git-common-dir')
    if err == 'FileNotFoundError' or (rc == 128 and NO_REPO in err):
        return start   # no git on this machine, or no repository here: the folder itself is the project
    if rc != 0 or len(out) != 2:   # a broken or unsafe repository, a timeout: the folder is not taken for the project
        raise GitStop(1, 'git did not say which repository %s is in (%s): fix that first; nothing written'
                   % (start, (err.splitlines() or ['exit %s' % rc])[-1]))
    common = os.path.realpath(out[1] if os.path.isabs(out[1]) else os.path.join(start, out[1]))
    return os.path.dirname(common) if os.path.basename(common) == '.git' else os.path.realpath(out[0])


def writable_project(root):
    """A folder whose .claude/settings.local.json is a project file: not the home folder (there it is a user file),
    not the root of the disk, not a folder of ~/.claude."""
    if not signals.is_project(root, claude_home()):
        raise Stop(1, '%s is not a project folder: run this in the project, or name it with --project' % root)
    if os.path.islink(os.path.join(root, '.claude')):
        raise Stop(1, '%s/.claude is a link: the settings would be written in another folder; nothing written' % root)
    return root


def pack_name(arg):
    for at in AT_SIGNS:
        if at in arg:
            arg, _, catalog = arg.partition(at)
            if catalog != CATALOG:
                raise Stop(1, 'the catalog of the base is %s, not %s' % (CATALOG, catalog))
    if not NAME.match(arg):
        raise Stop(1, 'not a pack name: %r (lowercase letters, digits and hyphens)' % arg)
    return arg


def load_catalog():
    """({pack name: entry} or None when the base has no catalog installed, path of catalog.json)."""
    path = os.path.join(claude_home(), 'packs', 'catalog.json')
    if not os.path.exists(path):
        return None, path
    try:
        with open(path, encoding='utf-8') as fh:
            return signals.packs_of(json.load(fh)), path
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise Stop(1, 'the catalog %s is not readable as the catalog %s, schema 1 (%s): install the base again'
                   % (path, CATALOG, type(e).__name__))


def installed_packs():
    """{path under ~/.claude/packs: sha256} of what the base installed there, from the install manifest."""
    path = os.path.join(claude_home(), '.setup-manifest.json')
    try:
        with open(path, encoding='utf-8') as fh:
            files = json.load(fh)['files']
        return dict((k[len(MANIFEST_PREFIX):], v['sha256']) for k, v in files.items() if k.startswith(MANIFEST_PREFIX))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise Stop(1, 'the install manifest %s does not say what the base installed (%s): install the base again; '
                   'nothing written' % (path, type(e).__name__))


def check_installed(names):
    """Refuse to enable packs whose live files are not the ones of the install manifest (the catalog files included:
    marketplace.json says which folder a pack loads from)."""
    root = os.path.join(claude_home(), 'packs')
    want = dict((rel, sha) for rel, sha in installed_packs().items() if rel in CATALOG_FILES or rel.split('/')[0] in names)
    live, diffs, odd = {}, [], set()
    paths = [os.path.join(root, rel) for rel in CATALOG_FILES]
    diffs.extend('%s (a link)' % os.path.relpath(p, claude_home()) for p in [root] + [os.path.join(root, n) for n in names]
                 if os.path.islink(p))
    diffs.extend('%s (not in the install manifest)' % n for n in names if not any(rel.startswith(n + '/') for rel in want))

    def unread(error):   # a folder that is gone shows as missing files below; one that does not open stops the call
        if not isinstance(error, FileNotFoundError):
            raise error
    try:
        for name in names:
            for folder, dirs, files in os.walk(os.path.join(root, name), onerror=unread):
                diffs.extend('%s (a link)' % os.path.relpath(os.path.join(folder, x), root) for x in dirs + files
                             if os.path.islink(os.path.join(folder, x)))
                paths.extend(os.path.join(folder, x) for x in files if x != '.DS_Store')
        for path in paths:
            mode = os.lstat(path).st_mode if os.path.lexists(path) else None
            if mode is not None and stat.S_ISREG(mode):
                with open(path, 'rb') as fh:
                    live[os.path.relpath(path, root)] = hashlib.sha256(fh.read()).hexdigest()
            elif mode is not None and not stat.S_ISLNK(mode):   # a pipe or a socket: never opened
                odd.add(os.path.relpath(path, root))
    except OSError as e:
        raise Stop(1, '%s does not read (%s): nothing written' % (root, type(e).__name__))
    diffs.extend('%s (not a regular file)' % rel for rel in sorted(odd))
    diffs.extend('%s (%s)' % (rel, 'missing' if rel not in live else 'changed') for rel in sorted(want)
                 if live.get(rel) != want[rel] and rel not in odd)
    diffs.extend('%s (not installed by the base)' % rel for rel in sorted(live) if rel not in want)
    if diffs:
        shown = ', '.join(d.encode('unicode_escape').decode('ascii') for d in diffs[:SHOWN_DIFFS])
        raise Stop(1, '%s differs from what the base installed, %d file(s): %s%s. Nothing written; `bash scripts/doctor.sh '
                   '--live` in the base shows the drift, an install of the base puts the packs back'
                   % (root, len(diffs), shown, ', ...' if len(diffs) > SHOWN_DIFFS else ''))


def json_file(path, what):
    """The JSON of a file, None when there is no file or a blank one (Claude Code takes a blank settings file for no
    file); a file that does not read stops an enable."""
    try:
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        return json.loads(text) if text.strip() else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as e:
        raise Stop(1, '%s does not read as JSON (%s): %s is not known; nothing written' % (path, type(e).__name__, what))


def session_folders(arg, root):
    """The folders a session of this project reads its settings from, as far as this call shows them: the project,
    the worktree of the call and the folder of the call."""
    start = os.path.realpath(arg or os.getcwd())
    rc, out, _ = git(start, 'rev-parse', '--show-toplevel')
    top = os.path.realpath(out[0]) if rc == 0 and len(out) == 1 else start
    return list(dict.fromkeys((root, top, start)))


def check_catalog(folders):
    """Refuse an enable when the catalog of this project would not be the one the base installed."""
    for folder in folders:
        for rel in (os.path.join('.claude', 'settings.json'), SETTINGS):
            data = json_file(os.path.join(folder, rel), 'whether the project declares a catalog of its own')
            for key in MARKET_KEYS if isinstance(data, dict) else ():
                if data.get(key) is not None and not isinstance(data[key], dict):
                    raise Stop(1, '%s in %s: %s is not an object, so whether the project declares a catalog of its own is '
                               'not known; nothing written' % (rel, folder, key))
                if CATALOG in (data.get(key) or {}):
                    raise Stop(1, '%s in %s declares a catalog named %s of its own (%s): Claude Code would load packs from '
                               'the folder it names, not from the base. Remove that key first; nothing written'
                               % (rel, folder, CATALOG, key))
    path, packs = os.path.join(claude_home(), 'plugins', 'known_marketplaces.json'), os.path.join(claude_home(), 'packs')
    known = json_file(path, 'where Claude Code has the catalog')
    if known is None or (isinstance(known, dict) and CATALOG not in known):
        return   # no session has registered the catalog yet
    entry = known[CATALOG] if isinstance(known, dict) else known
    source = entry.get('source') if isinstance(entry, dict) else None

    def here(value):   # a path that is not absolute would be read against the folder of this call
        full = os.path.expanduser(value) if isinstance(value, str) else ''
        return os.path.isabs(full) and os.path.realpath(full) == os.path.realpath(packs)
    # the one record this tool knows: a folder, and that folder is the one of the base. Any other is refused
    if not (isinstance(source, dict) and source.get('source') == 'directory' and here(source.get('path'))
            and ('installLocation' not in entry or here(entry['installLocation']))):
        raise Stop(1, 'Claude Code does not have the catalog %s registered as the folder %s (its record in %s: %s): a project '
                   'declared a catalog of that name, or the record has a form this tool does not know. Start a session in '
                   'a project that declares none, then try again; nothing written'
                   % (CATALOG, packs, path, json.dumps(entry, sort_keys=True)[:200]))


def read_settings(root, limit=0):
    """(the JSON object of <root>/.claude/settings.local.json, its file mode or None when there is no file); a file
    that does not read, or one over the limit, stops the call."""
    try:
        return signals.read_settings(root, limit)
    except signals.Unread as e:
        raise Stop(1, str(e))


def write_settings(root, data, mode):
    """The whole file through a temp file and a rename: a session never reads half a file. The file keeps the mode
    of the one it replaces, whatever the umask."""
    path = os.path.join(root, SETTINGS)
    tmp = '%s.claude-pack.%d' % (path, os.getpid())
    try:
        blob = (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, NEW_FILE_MODE)
        with os.fdopen(fd, 'wb') as fh:
            if mode is not None:
                os.fchmod(fd, mode)
            fh.write(blob)
            fh.flush()
            os.fsync(fd)
        os.replace(tmp, path)
    except (OSError, ValueError) as e:   # ValueError: text of the file that is not UTF-8 (a lone surrogate)
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise Stop(1, '%s not written (%s: %s)' % (path, type(e).__name__, e))


def base_tag():
    try:
        with open(os.path.join(claude_home(), '.setup-manifest.json'), encoding='utf-8') as fh:
            ref = json.load(fh).get('ref')
        return ref if isinstance(ref, str) else None
    except (OSError, ValueError, AttributeError):
        return None


def journal_path():
    return os.path.join(claude_home(), 'state', 'packs.jsonl')


def journal_append(rows):
    """Add the rows (dicts) to the journal, each with the time and the tag of the base; the name of the error, else None."""
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    tag = base_tag()
    text = ''.join(json.dumps(dict({'ts': now}, **row, tag=tag)) + '\n' for row in rows)   # ASCII only: no character of a folder name breaks a line
    try:
        os.makedirs(os.path.dirname(journal_path()), exist_ok=True)
        with os.fdopen(os.open(journal_path(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), 'a', encoding='ascii') as fh:
            fh.write(text)
    except OSError as e:
        return type(e).__name__
    return None


def journal(root, changes):
    """One line per change in ~/.claude/state/packs.jsonl. The settings are written by now: a failure here is said
    aloud and does not undo them (the settings of the projects are the truth; the journal dates the first enable)."""
    failed = journal_append({'project': root, 'pack': pack, 'action': action} for pack, action in changes)
    if failed:
        print('WARN: the journal %s was not written (%s): the settings of the project are changed all the same'
              % (journal_path(), failed), file=sys.stderr)


def journal_of(name):
    """(the Kyiv days since the first enable of the pack in a project folder of PROJECTS_DIR or None, the days of its recorded
    reviews), as claude-metrics --packs counts them for doctor. A journal that is there and does not open stops the call."""
    first, days, kyiv = None, set(), ZoneInfo('Europe/Kyiv')   # made here: only review needs the time zone data
    base = os.path.realpath(os.environ.get('PROJECTS_DIR') or os.path.expanduser('~/WebstormProjects'))
    try:
        with open(journal_path(), encoding='utf-8', errors='replace') as fh:
            lines = fh.read().splitlines()
    except FileNotFoundError:
        return first, days
    except OSError as e:
        raise Stop(1, 'the journal %s does not open (%s): nothing written' % (journal_path(), type(e).__name__))
    for line in lines:
        try:
            row = json.loads(line)
            if row['pack'] != name:
                continue
            if row['action'] == 'review' and type(row.get('day')) is int:
                days.add(row['day'])
            elif row['action'] == 'enable' and os.path.dirname(os.path.realpath(row['project'])) == base:
                ts = datetime.datetime.fromisoformat(row['ts'].replace('Z', '+00:00'))
                day = (ts if ts.tzinfo else ts.replace(tzinfo=datetime.timezone.utc)).astimezone(kyiv).date()
                first = min(first or day, day)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            continue
    return (datetime.datetime.now(kyiv).date() - first).days if first else None, days


def cmd_review(args):
    """Record that the review of a pack is done: one line of the journal; doctor reminds of a due review until then."""
    name = pack_name(args.pack)
    catalog, cpath = load_catalog()
    if catalog is None or name not in catalog:
        raise Stop(1, 'no pack %s in the catalog %s: nothing written' % (name, cpath))
    age, days = journal_of(name)
    if args.day in days:
        print('already recorded: the review of day %d of the pack %s' % (args.day, name))
        return 0
    if age is None or age < args.day:
        raise Stop(1, 'the review of day %d of the pack %s is not due: %s; nothing written' % (
            args.day, name, 'the journal has no enable of it in a project folder of PROJECTS_DIR' if age is None
            else 'its first enable in a project folder of PROJECTS_DIR was %d day(s) ago' % age))
    failed = journal_append([{'project': None, 'pack': name, 'action': 'review', 'day': args.day}])
    if failed:
        raise Stop(1, 'the journal %s was not written (%s): the review is not recorded' % (journal_path(), failed))
    print('recorded: the review of day %d of the pack %s, %d days after its first enable (%s)' % (args.day, name, age, journal_path()))
    return 0


def warn_tracked(root):
    """The settings file is outside git by the base's global ignore list; say so when it is not here."""
    rc, _, err = git(root, 'check-ignore', '-q', SETTINGS)
    if rc == 1:
        print('WARN: git does not ignore %s in %s: keep it out of commits' % (SETTINGS, root), file=sys.stderr)
    elif rc != 0 and err != 'FileNotFoundError' and NO_REPO not in err:
        print('WARN: git did not say whether it ignores %s in %s: keep it out of commits' % (SETTINGS, root), file=sys.stderr)


def switch(args, value):
    """enable (value True) or disable (False) the named packs in the project: one key each, then the journal."""
    root = writable_project(project_root(args.project))
    names = []
    for raw in args.packs:
        name = pack_name(raw)
        if name not in names:
            names.append(name)
    try:
        catalog, cpath = load_catalog()
    except Stop:
        if value:
            raise
        catalog, cpath = None, None    # a catalog that does not read must not keep a pack on: disable goes by the settings
    if value and catalog is None:
        raise Stop(1, 'no catalog at %s: the installed base has no packs library' % cpath)
    data, mode = read_settings(root)
    now = signals.states(data)
    # disable also takes a pack that left the catalog and is still named in the settings of the project
    unknown = [n for n in names if n not in (catalog or {}) and (value or n not in now)]
    if unknown:
        raise Stop(1, 'no such pack in the catalog%s: %s (see: claude-pack list)'
                   % ('' if value else ' or in the settings of this project', ', '.join(unknown)))
    todo = [n for n in names if now.get(n) is not value]
    on_after = sorted(set(n for n, v in now.items() if v) | set(todo)) if value else []
    if todo and len(on_after) > MAX_PACKS:
        raise Stop(1, 'a project holds up to %d packs, this would make %d (%s): disable one first; nothing written'
                   % (MAX_PACKS, len(on_after), ', '.join(on_after)))
    action = 'enable' if value else ('decline' if args.decline else 'disable')
    if todo and value:
        check_catalog(session_folders(args.project, root))
        check_installed(todo)
    if todo:
        plugins = dict(data.get('enabledPlugins', {}))
        plugins.update(('%s@%s' % (n, CATALOG), value) for n in todo)
        data['enabledPlugins'] = plugins
        write_settings(root, data, mode)
        journal(root, [(n, action) for n in todo])
        warn_tracked(root)
    same = [n for n in names if n not in todo]
    word = 'enabled' if value else 'disabled'
    if todo:
        print('%s in %s: %s (enabledPlugins in %s)' % (word, root, ', '.join(todo), SETTINGS))
        print('next: /reload-plugins in an open session of this project, or a new session' if value else
              'next: a new session of this project (after /reload-plugins the old skill description stays in the conversation)')
    if same:
        print('already %s in %s: %s' % (word, root, ', '.join(same)))
    return 0


def project_state(arg):
    """(project folder or None, {pack: bool} or None when it is not known, the reason of that) for list and info."""
    try:
        root = project_root(arg)
    except Stop as e:
        if arg:
            raise
        return None, None, str(e)
    try:
        return root, signals.states(read_settings(root)[0]), ''
    except Stop as e:
        return root, None, str(e)


def pack_state(state, name):
    """True, False or None (not named) of a pack in the project; 'unknown' when its settings did not read."""
    return 'unknown' if state is None else state.get(name)


def state_word(state, name):
    return {True: 'on', False: 'off', None: '-', 'unknown': '?'}[pack_state(state, name)]


def cmd_list(args):
    catalog, cpath = load_catalog()
    root, state, note = project_state(args.project)
    packs = sorted((catalog or {}).values(), key=lambda p: p['name'])
    gone = sorted(n for n, v in (state or {}).items() if v and n not in (catalog or {}))
    if args.json:
        print(json.dumps({'catalog': CATALOG, 'installed': catalog is not None, 'project': root, 'note': note or None,
                          'enabled_not_in_catalog': gone,
                          'packs': [{'name': p['name'], 'status': p.get('status'), 'when': p.get('when'),
                                     'cost': p.get('cost'), 'state': pack_state(state, p['name'])} for p in packs]},
                         indent=2, ensure_ascii=False))
        return 1 if state is None else 0
    if catalog is None:
        print('catalog %s: not installed (no %s)' % (CATALOG, cpath))
    else:
        print('catalog %s: %d pack(s) in %s' % (CATALOG, len(packs), os.path.dirname(cpath)))
    print('project: %s%s' % (root or 'none', ' (%s)' % note if note else ''))
    for p in packs:
        print('  %-20s %-7s %-4s %5s chars  %s' % (p['name'], p.get('status', '?'), state_word(state, p['name']),
                                                  (p.get('cost') or {}).get('desc_chars', '?'), p.get('when', '')))
    if gone:
        print('enabled here but not in the catalog (a session starts without them): %s' % ', '.join(gone))
    return 1 if state is None else 0


def cmd_info(args):
    name = pack_name(args.pack)
    catalog, cpath = load_catalog()
    if catalog is None or name not in catalog:
        raise Stop(1, 'no pack %s in the catalog %s' % (name, cpath))
    p = catalog[name]
    root, state, note = project_state(args.project)
    if args.json:
        print(json.dumps(dict(p, state=pack_state(state, name), project=root, note=note or None), indent=2, ensure_ascii=False))
        return 1 if state is None else 0
    cost = p.get('cost') or {}
    print('%s (%s, %s): %s' % (name, p.get('status', '?'), p.get('domain', '?'), p.get('description', '')))
    print('when: %s' % p.get('when', ''))
    print('in this project (%s): %s%s' % (root or 'none', state_word(state, name), ' (%s)' % note if note else ''))
    print('cost: %s chars of descriptions in every session of the project, always-on %s tokens'
          % (cost.get('desc_chars', '?'), cost.get('always_on_tokens') if cost.get('always_on_tokens') is not None else 'not measured'))
    evals = p.get('evals') or {}
    print('evals: %s case(s), %s' % (evals.get('cases', '?'), 'not run' if evals.get('ran') is None else 'ran %s%s' % (
        evals['ran'], ', stale (the pack changed since)' if evals.get('stale_triggers') or evals.get('stale_tasks') else '')))
    print('signals: %s' % json.dumps(p.get('signals', {}), ensure_ascii=False))
    print('requires: %s' % json.dumps(p.get('requires', {}), ensure_ascii=False))
    for kind in ('skills', 'agents'):
        for item in p.get(kind) or []:
            auto = '' if kind == 'agents' else (' auto' if item.get('auto') else ' by name only')
            src = '' if item.get('class') in (None, 'own') else ' [%s, %s, %s, reviewed %s]' % (
                item.get('class'), item.get('source'), item.get('license'), item.get('reviewed'))
            print('  %s %s:%s  %s chars%s%s' % (kind[:-1], name, item.get('name'), item.get('desc_chars', '?'), auto, src))
    return 1 if state is None else 0


def advised(catalog, cpath):
    """The packs to propose with their signals (pack_signals.advised); a catalog whose signals have another shape
    stops the call."""
    try:
        return signals.advised(catalog)
    except signals.CatalogShape as e:
        raise Stop(1, 'the catalog %s: the signals of the pack %s have a shape this tool does not read; install the '
                   'base again. Nothing is proposed' % (cpath, e))


def suggestion(root, state, packs, known):
    """What `suggest` says of one project folder: the packs it has on and off, the ones to propose and why. A name of
    the settings that is no pack of the catalog is counted, not printed: the file may come with a cloned repository."""
    on = signals.enabled(state, known)
    out = {'project': root, 'enabled': on, 'declined': sorted(n for n, v in state.items() if not v and n in known),
           'not_in_catalog': sum(1 for n in state if n not in known),
           'room': max(0, MAX_PACKS - len(on)), 'suggest': [], 'by_task': [], 'not_read': []}
    for name, p, files, deps, cwds in packs:
        if name in state:
            continue
        hits, skipped = signals.match_signals(root, files, deps, cwds)
        out['not_read'].extend(x for x in skipped if x not in out['not_read'])
        if not hits and (files or deps or cwds):
            continue   # the pack is for projects with those files, and this is not one (or not_read says why not known)
        requires = p.get('requires') if isinstance(p.get('requires'), dict) else {}
        out['suggest' if hits else 'by_task'].append({
            'name': name, 'status': p.get('status'), 'when': p.get('when'), 'why': hits, 'keywords': p.get('keywords') or [],
            'card': p.get('card') or {}, 'cost': p.get('cost'), 'requires': requires, 'references': p.get('references') or [],
            'cli_missing': [c for c in requires.get('cli') or [] if isinstance(c, str) and not shutil.which(c)]})
    return out


def printable(text):
    return ''.join(c if c.isprintable() else '?' for c in text)


def suggest_all(args, packs, known, installed):
    """Every folder of args.all as a project of its own: a line (or a JSON entry) per project with something to say."""
    base = os.path.realpath(args.all)
    try:
        names = sorted(os.listdir(base))
    except OSError as e:
        raise Stop(1, '%s does not list (%s)' % (base, type(e).__name__))
    entries, unread = [], []
    for name in names:
        path = os.path.join(base, name)
        # a link is another project counted under its own name; a .git file marks a worktree copy
        if name.startswith('.') or os.path.islink(path) or not os.path.isdir(path) or os.path.isfile(os.path.join(path, '.git')):
            continue
        try:
            if os.path.islink(os.path.join(path, '.claude')):   # as writable_project: the settings of another folder
                raise Stop(1, '%s/.claude is a link: not read' % path)
            state = signals.states(read_settings(path, signals.SETTINGS_MAX)[0])
        except Stop as e:   # the settings of this one project; an error of the catalog is raised before this loop
            unread.append({'project': name, 'note': str(e)})
            continue
        entries.append(suggestion(path, state, packs, known))
    if args.json:
        print(json.dumps({'catalog': CATALOG, 'installed': installed, 'folder': base, 'unread': unread,
                          'projects': entries}, indent=2, ensure_ascii=False))
    else:
        for e in entries:
            project = printable(os.path.basename(e['project']))
            for s in e['suggest']:
                print('match\t%s\t%s\t%s' % (project, s['name'], ', '.join(s['why'])))
            if e['not_read']:
                print('skipped\t%s\t%s' % (project, '; '.join(e['not_read'])))
        for u in unread:
            print('unread\t%s' % printable(u['project']))
    return UNREAD_EXIT if unread or any(e['not_read'] for e in entries) else 0


def cmd_suggest(args):
    if args.all and args.project:
        raise Stop(2, 'suggest takes --all <folder> or --project <folder>, not both')
    catalog, cpath = load_catalog()
    packs, known = advised(catalog or {}, cpath), set(catalog or {})
    if args.all:
        return suggest_all(args, packs, known, catalog is not None)
    root, state, note = None, None, ''
    try:
        root = project_root(args.project)
        writable_project(root)   # the home folder or a folder of ~/.claude is no project: nothing to propose there
        state = signals.states(read_settings(root, signals.SETTINGS_MAX)[0])
    except GitStop:              # the words of git may come from the config of a cloned repository: never printed here
        note = GIT_NOTE
    except Stop as e:
        note = str(e)
    out = suggestion(root, state, packs, known) if state is not None else {'project': root}
    if args.json:
        print(json.dumps(dict(out, catalog=CATALOG, installed=catalog is not None, note=note or None),
                         indent=2, ensure_ascii=False))
        return 1 if state is None else 0
    if catalog is None:
        print('catalog %s: not installed (no %s)' % (CATALOG, cpath))
    print('project: %s%s' % (printable(root or 'none'), ' (%s)' % printable(note) if note else ''))
    if state is None:
        return 1
    print('enabled here: %s; set to off here (not proposed again): %s; room for %d more%s'
          % (', '.join(out['enabled']) or '-', ', '.join(out['declined']) or '-', out['room'],
             '; names of the settings that are no pack of the catalog: %d' % out['not_in_catalog'] if out['not_in_catalog'] else ''))
    for key, title in (('suggest', 'file signals match'), ('by_task', 'no file signals, by the task or the brief only')):
        print('%s: %s' % (title, '' if out[key] else 'none'))
        for s in out[key]:
            cost = s['cost'] if isinstance(s['cost'], dict) else {}
            print('  %-20s %-7s %5s chars  %s%s%s' % (
                s['name'], s['status'], cost.get('desc_chars', '?'), s['when'] or '',
                ' [%s]' % ', '.join(s['why']) if s['why'] else '',
                ' (not installed: %s)' % ', '.join(s['cli_missing']) if s['cli_missing'] else ''))
    if out['not_read']:
        print('signal files not read, a match there is not known: %s' % '; '.join(out['not_read']))
    return 0


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--project', default='', help='the project folder (default: the repository of the current folder)')
    ap = argparse.ArgumentParser(prog='claude-pack', description=__doc__.split('\n\n')[0],
                                 epilog='Details: the comment at the top of this file.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, func in (('list', cmd_list), ('info', cmd_info)):
        p = sub.add_parser(name, parents=[common])
        p.add_argument('--json', action='store_true')
        p.set_defaults(func=func)
        if name == 'info':
            p.add_argument('pack')
    p = sub.add_parser('suggest', parents=[common])
    p.add_argument('--json', action='store_true')
    p.add_argument('--all', default='', metavar='folder', help='every project folder in this folder, each as its own project')
    p.set_defaults(func=cmd_suggest)
    p = sub.add_parser('enable', parents=[common])
    p.add_argument('packs', nargs='+', metavar='pack')
    p.set_defaults(func=lambda a: switch(a, True), decline=False)
    p = sub.add_parser('disable', parents=[common])
    p.add_argument('--decline', action='store_true', help='the owner refused a suggested pack')
    p.add_argument('packs', nargs='+', metavar='pack')
    p.set_defaults(func=lambda a: switch(a, False))
    p = sub.add_parser('review')
    p.add_argument('pack')
    p.add_argument('--day', type=int, choices=REVIEW_DAYS, required=True, help='which review is done')
    p.set_defaults(func=cmd_review)
    return ap


def main(argv):
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except Stop as e:
        print('claude-pack: %s' % e, file=sys.stderr)
        return e.code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
