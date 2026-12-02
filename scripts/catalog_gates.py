"""catalog_gates.py: gates 5, 6, 7 and 8 of the packs library for scripts/catalog.py (split off for size; ADR-007).
One problem per line goes to the list the caller gives.

  5  provenance: every row of vendor/items.tsv names a repo (owner/name), a full commit id, a license the library may
     carry, the date of the review and no patch; a verbatim file has the sha256 of its row (the gate is offline: it
     shows a change since the review, the comparison with the source is the reviewer's), a derived one names the blob
     of its original; LICENSES/<owner>_<name>.txt holds the license text of every source some other file comes from,
     with a verbatim row of its own and the words of that license, and LICENSES/ holds nothing else; a source under
     Apache-2.0 needs NOTICE. A file with no row is the base's own text
  6  files: nothing in a pack is a link; no name with a control character or a leading hyphen; a skill folder holds
     SKILL.md and references/ only; a file that is not .md, .json, .txt, .tsv or an image, or that can run (an exec bit,
     #!, a binary header), has a row with its sha256, so a script of a source never comes in unseen; no text of a pack
     holds a control, zero-width or direction character (what a reviewer cannot see); the files with a fixed name are
     regular files; an agent names only the tools of the whitelist
  7  MCP: a pack may carry .mcp.json with remote servers only (nothing of a server runs on the machine): the one key
     mcpServers; a server is {type "http", url, headers}, its url https://<host>/<path> with a host by name (no
     address; no local, test or xn-- name) and no user, port, query, fragment or variable; a header value is a
     reference to one env variable named after the server (EXPO_... for the server expo), never a value and never a
     key of another service; the names of the servers, of their hosts and of those variables stand in
     metadata.library.requires (mcp, hosts, env), so the advisor tells the owner what the pack connects and where it
     calls; requires.mcp and requires.hosts name nothing else: they are the servers the pack carries, not ones the
     owner connects on their own. A local
     server (command) is refused: its half of the gate (an exact version of the package, no @latest, no npx -y) comes
     with the first pack that needs one
  8  evals: measured.json records the hashes of what the evals ran on (the frontmatter of the skills and agents for
     the trigger cases, their bodies for the task cases) and the date of the run. A pack that changed since is stale:
     an error for the status active, a warning for pilot. A reference file does not make evals stale
"""
import datetime
import glob
import hashlib
import json
import os
import re
import unicodedata

ALLOWED_LICENSES = ('MIT', 'Apache-2.0', 'BSD-2-Clause', 'BSD-3-Clause', 'ISC', 'CC0-1.0')
NOTICE_LICENSES = ('Apache-2.0',)
PLAIN_TYPES = ('.md', '.json', '.txt', '.tsv', '.png', '.jpg', '.jpeg', '.gif', '.webp')   # read, never run
TEXT_TYPES = ('.md', '.json', '.txt', '.tsv')
FIXED_FILES = ('NOTICE', 'measured.json', '.claude-plugin/plugin.json', 'vendor/items.tsv', '.mcp.json')
BINARY_HEADERS = (b'\x7fELF', b'MZ', b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xfe\xed\xfa\xce', b'\xca\xfe\xba\xbe')
# what a reviewer does not see on the screen: controls, format characters (zero-width, direction, tags), private and
# unassigned ones, line and paragraph separators, and the letters and marks that draw nothing
UNSEEN_CATEGORIES = ('Cc', 'Cf', 'Co', 'Cn', 'Cs', 'Zl', 'Zp')
UNSEEN_OTHERS = frozenset('\u034f\u115f\u1160\u2800\u3164\uffa0')
# words every text of the license has, whatever the line breaks
LICENSE_WORDS = {'MIT': 'Permission is hereby granted, free of charge', 'Apache-2.0': 'Apache License',
                 'BSD-2-Clause': 'Redistribution and use in source and binary forms',
                 'BSD-3-Clause': 'Redistribution and use in source and binary forms',
                 'ISC': 'Permission to use, copy, modify, and', 'CC0-1.0': 'CC0 1.0 Universal'}
WALKED = ('skills', 'agents', 'evals', 'LICENSES')   # the rest of a pack has a fixed content (layout of catalog.py)
SKILL_ENTRIES = ('SKILL.md', 'references')
AGENT_TOOLS = ('Read', 'Grep', 'Glob', 'Bash')        # what the reviewers of the core have; more is a new decision
HEX40, HEX64 = re.compile(r'^[0-9a-f]{40}\Z'), re.compile(r'^[0-9a-f]{64}\Z')
REPO = re.compile(r'^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+\Z')
BAD_NAME = re.compile(r'^-|[\x00-\x1f\x7f]')
MCP_FILE = '.mcp.json'
MCP_SERVER_KEYS = ('type', 'url', 'headers')   # a remote server; oauth settings and a headers helper are new decisions
MCP_LOCAL_KEYS = ('command', 'args', 'env')    # what only a server that runs on the machine has
MCP_SERVER = re.compile(r'^[a-z][a-z0-9-]{0,63}\Z')   # a letter first: the prefix of its variables is this name
_LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
# group 1: the host; a path of at most 4 short segments, so that no key of a service fits into it
MCP_URL = re.compile(r'^https://((?:%s\.)+[a-z]{2,63})(?:/[A-Za-z0-9][A-Za-z0-9._~-]{0,23}){0,4}/?\Z' % _LABEL)
# names of this machine or network; a public name that points home (nip.io and the like) is not caught: the owner
# reads the host in requires.hosts and in the proposal of the advisor
MCP_LOCAL_TLDS = ('localhost', 'local', 'localdomain', 'internal', 'intranet', 'private', 'corp', 'lan', 'home', 'arpa', 'test', 'invalid')
MCP_HEADER = re.compile(r'^[A-Za-z][A-Za-z0-9-]*\Z')
MCP_SCHEMES = ('Bearer', 'Basic', 'Token')   # a free word before the variable could be a value itself
MCP_HEADER_VALUE = re.compile(r'^(?:(?:%s) )?\$\{([A-Z][A-Z0-9_]*)\}\Z' % '|'.join(MCP_SCHEMES))   # ${NAME}, or a scheme before it


def sha256_file(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def license_file(repo):
    return repo.replace('/', '_') + '.txt'


def valid_date(text):
    try:
        return datetime.date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def named(repo):
    return bool(REPO.match(repo)) and not any(part in ('.', '..') for part in repo.split('/'))


def row_problems(pdir, path, row, single):
    """What is wrong with one row of items.tsv; single: the only row of its file."""
    out = []
    if os.path.isabs(path) or os.path.normpath(path) != path or path.split('/')[0] == '..':
        out.append('path is a file of the pack, written plainly (no ./, no .., no //)')
    if not named(row['repo']) or not HEX40.match(row['pin']):
        out.append('repo is owner/name and pin a full commit id (40 hex)')
    if row['license'] not in ALLOWED_LICENSES:
        out.append('license "%s" is not one the library carries (%s): such a source is a line of the backlog only'
                   % (row['license'], ', '.join(ALLOWED_LICENSES)))
    if not valid_date(row['reviewed']):
        out.append('reviewed is the date of the review, YYYY-MM-DD')
    if row['patch'] != '-':
        out.append('a pack has no patches: a file is the bytes of its source or a rewrite')
    full = os.path.join(pdir, path)
    if row['class'] == 'verbatim':
        if not single:
            out.append('a verbatim file has one row')
        if os.path.isfile(full) and sha256_file(full) != row['sha256']:
            out.append('sha256 is not the one of the file: a verbatim file is the bytes that were reviewed')
    elif row['class'] == 'derived':
        if not HEX40.match(row['upstream_blob']):
            out.append('a derived file names the blob of its original at the pin (40 hex)')
        if row['sha256'] != '-' and os.path.isfile(full) and sha256_file(full) != row['sha256']:
            out.append('sha256 is not the one of the file')
    return out


def provenance(pdir, name, rows, probs):
    """Gate 5. rows: {path in the pack: [row dict]} of vendor/items.tsv, its shape checked by catalog.py."""
    rel = 'packs/%s/vendor/items.tsv' % name
    repos, seen, all_named = {}, set(), True
    for path, found in sorted(rows.items()):
        for row in found:
            key = (path, row['repo'], row['upstream_path'])
            where = '%s: %s <- %s' % (rel, path, row['upstream_path'])
            if key in seen:
                probs.append('%s: the same original twice' % where)
            seen.add(key)
            probs.extend('%s: %s' % (where, p) for p in row_problems(pdir, path, row, len(found) == 1))
            if not named(row['repo']):
                all_named = False
            elif not path.startswith('LICENSES/'):   # the row of a license text is no reason to carry that text
                repos.setdefault(row['repo'], set()).add(row['license'])
    if not all_named:
        return   # a source with no name has no license file to look for: the row is the one problem
    ldir = os.path.join(pdir, 'LICENSES')
    have = sorted(e for e in os.listdir(ldir) if e != '.DS_Store') if os.path.isdir(ldir) else []
    want = {}
    for repo in sorted(repos):
        if license_file(repo) in want:
            probs.append('%s: %s and %s would share LICENSES/%s' % (rel, want[license_file(repo)], repo, license_file(repo)))
        want[license_file(repo)] = repo
    for f in sorted(want):
        where, full = 'packs/%s/LICENSES/%s' % (name, f), os.path.join(ldir, f)
        if f not in have or not os.path.isfile(full):
            probs.append('%s: the license text of %s is missing' % (where, want[f]))
            continue
        if not any(r['class'] == 'verbatim' and r['repo'] == want[f] for r in rows.get('LICENSES/' + f, [])):
            probs.append('%s: needs a verbatim row of vendor/items.tsv for %s (its sha256 keeps the text as reviewed)' % (where, want[f]))
        with open(full, encoding='utf-8', errors='replace') as fh:
            text = ' '.join(fh.read().split())
        probs.extend('%s: does not read as the text of %s (no "%s")' % (where, lic, LICENSE_WORDS[lic])
                     for lic in sorted(repos[want[f]]) if lic in LICENSE_WORDS and LICENSE_WORDS[lic] not in text)
    probs.extend('packs/%s/LICENSES/%s: no file of the pack comes from this source' % (name, f) for f in have if f not in want)
    needs_notice = sorted(repo for repo, licenses in repos.items() if licenses & set(NOTICE_LICENSES))
    if needs_notice and not os.path.isfile(os.path.join(pdir, 'NOTICE')):
        probs.append('packs/%s/NOTICE: missing, and %s is under Apache-2.0' % (name, ', '.join(needs_notice)))


def recorded(rows, rel_path, full):
    """A row of items.tsv gives the sha256 of this file."""
    return any(HEX64.match(r['sha256']) and r['sha256'] == sha256_file(full) for r in rows.get(rel_path, []))


def can_run(full):
    """A file the system would run whatever its name: an exec bit, a #! line, or the header of a binary (looked for
    outside the text types only: a note may start with the letters MZ)."""
    with open(full, 'rb') as fh:
        head = fh.read(4)
    binary = os.path.splitext(full)[1].lower() not in TEXT_TYPES and head.startswith(BINARY_HEADERS)
    return bool(os.stat(full).st_mode & 0o111) or head.startswith(b'#!') or binary


def is_unseen(char):
    code = ord(char)
    return char not in '\t\n' and (unicodedata.category(char) in UNSEEN_CATEGORIES or char in UNSEEN_OTHERS
                                   or 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF)


def unseen(full):
    """The first character of a text file that a reviewer would not see, as text for a problem line; '' when clean.
    A file of a source keeps its bytes, so its line ends (CR before LF) and a byte order mark at the start pass."""
    try:
        with open(full, encoding='utf-8', newline='') as fh:
            text = fh.read()
    except UnicodeDecodeError:
        return 'is not UTF-8 text'
    bad = next((c for c in text[text.startswith('\ufeff'):].replace('\r\n', '\n') if is_unseen(c)), None)
    return 'holds the character U+%04X, which a reviewer does not see (a control, zero-width or direction character)' % ord(bad) if bad else ''


def files(pdir, name, rows, probs):
    """Gate 6: links, names, files that can run and unseen characters anywhere in the pack, the files with a fixed
    name, the content of skill folders, the types of the files."""
    top = os.path.dirname(os.path.dirname(pdir))   # problems name files from the root of the tree
    for d, dirs, names in os.walk(pdir):
        for x in dirs + names:
            full = os.path.join(d, x)
            where = os.path.relpath(full, top)
            if os.path.islink(full):
                probs.append('%s: a link is not allowed in a pack' % where)
            if BAD_NAME.search(x):
                probs.append('%s: a name with a control character or a leading hyphen' % where.encode('unicode_escape').decode())
            if x not in names or x.startswith('.') or os.path.islink(full) or not os.path.isfile(full):
                continue
            if can_run(full) and not recorded(rows, os.path.relpath(full, pdir), full):
                probs.append('%s: a file that can run (an exec bit, #! or a binary header) needs a row in vendor/items.tsv '
                             'with its sha256 and the date of the review' % where)
            if os.path.splitext(x)[1].lower() in TEXT_TYPES or x == 'NOTICE':
                bad = unseen(full)
                if bad:
                    probs.append('%s: %s' % (where, bad))
    for e in FIXED_FILES:
        if os.path.lexists(os.path.join(pdir, e)) and (os.path.islink(os.path.join(pdir, e)) or not os.path.isfile(os.path.join(pdir, e))):
            probs.append('packs/%s/%s: must be a regular file' % (name, e))
    sdir = os.path.join(pdir, 'skills')
    for s in sorted(os.listdir(sdir)) if os.path.isdir(sdir) else []:
        if s.startswith('.') or not os.path.isfile(os.path.join(sdir, s, 'SKILL.md')):
            continue   # named by the layout gate and by the skill loop of catalog.py
        for e in sorted(os.listdir(os.path.join(sdir, s))):
            ok = e in SKILL_ENTRIES and os.path.isdir(os.path.join(sdir, s, e)) == (e == 'references')
            if not ok and not e.startswith('.') and e != '__pycache__':
                probs.append('packs/%s/skills/%s/%s: a skill folder holds SKILL.md and references/ only' % (name, s, e))
    for sub in WALKED:
        for d, dirs, names in os.walk(os.path.join(pdir, sub)):
            # hidden entries, bytecode and eval results have their own problem line (layout of catalog.py)
            dirs[:] = [x for x in dirs if not x.startswith('.') and x != '__pycache__'
                       and not (x == 'results' and os.path.basename(d) == 'evals')]
            for x in sorted(names):
                full = os.path.join(d, x)
                if x.startswith('.') or os.path.islink(full) or os.path.splitext(x)[1].lower() in PLAIN_TYPES:
                    continue
                if not recorded(rows, os.path.relpath(full, pdir), full):
                    probs.append('%s: a file of this type needs a row in vendor/items.tsv with its sha256 and the date of'
                                 ' the review (plain: %s)' % (os.path.relpath(full, top), ', '.join(PLAIN_TYPES)))


def shown(text):
    """A name from a JSON file as one line of a problem."""
    return text.encode('unicode_escape').decode()


def mcp_document(full):
    """(the servers of .mcp.json: the object under its one key mcpServers, None), or (None, why the file is anything
    else). A key written twice is refused: a reader takes the first one, the parser of Claude Code the last."""
    def pairs(found):
        keys = [k for k, _ in found]
        twice = sorted(k for k in set(keys) if keys.count(k) > 1)
        if twice:
            raise ValueError('the key "%s" stands twice' % twice[0])
        return dict(found)
    try:
        with open(full, encoding='utf-8') as fh:
            data = json.load(fh, object_pairs_hook=pairs)
    except RecursionError:
        return None, 'nested too deep'
    except (UnicodeDecodeError, ValueError) as exc:   # a JSON error names its line; a BOM is one of them
        return None, shown(str(exc))
    servers = data.get('mcpServers') if isinstance(data, dict) and list(data) == ['mcpServers'] else None
    if not isinstance(servers, dict) or not servers:
        return None, 'the keys or the servers are not that'
    return servers, None


def mcp_host(url):
    """The host of a server url the gate takes; None for any other url, a local name or a punycode (look-alike) label."""
    found = MCP_URL.match(url) if isinstance(url, str) else None
    labels = found.group(1).split('.') if found else []
    return found.group(1) if found and labels[-1] not in MCP_LOCAL_TLDS and not any(x.startswith('xn--') for x in labels) else None


def mcp_server(where, server, conf, requires, probs):
    """One server of .mcp.json -> its host, or None when the url does not give one."""
    if not isinstance(conf, dict):
        probs.append('%s: must be an object' % where)
        return None
    if conf.get('type') == 'stdio' or any(k in conf for k in MCP_LOCAL_KEYS):
        probs.append('%s: a local server (command) is not allowed yet: its half of gate 7 (an exact version of the '
                     'package, no @latest, no npx -y) comes with the first pack that needs one' % where)
        return None
    probs.extend('%s: key "%s" is not allowed (allowed: %s)' % (where, shown(k), ', '.join(MCP_SERVER_KEYS))
                 for k in sorted(conf) if k not in MCP_SERVER_KEYS)
    if conf.get('type') != 'http':
        probs.append('%s: type must be "http" (a remote server over HTTPS)' % where)
    host = mcp_host(conf.get('url'))
    if not host:
        probs.append('%s: url must be https://<host>/<path>, the host by name (no address; no local, test or xn-- name), '
                     'with no user, port, query, fragment or variable, the path at most 4 segments of 24 characters' % where)
    elif host not in requires['hosts']:
        probs.append('%s: the host %s is not in metadata.library.requires.hosts (the advisor tells the owner where a pack '
                     'calls)' % (where, host))
    headers = conf.get('headers', {})
    if not isinstance(headers, dict):
        probs.append('%s: headers must be an object' % where)
        headers = {}
    prefix = server.upper().replace('-', '_') + '_'
    for header, value in sorted(headers.items()):
        if not MCP_HEADER.match(header):
            probs.append('%s: header name "%s" must be letters, digits and hyphens' % (where, shown(header)))
            continue
        ref = MCP_HEADER_VALUE.match(value) if isinstance(value, str) else None
        if not ref:
            probs.append('%s: header "%s" must be a reference to one env variable, ${NAME}, with at most %s before it: '
                         'a pack holds no value of a secret' % (where, header, ', '.join(MCP_SCHEMES)))
        elif not ref.group(1).startswith(prefix):
            probs.append('%s: the variable %s of header "%s" must start with %s: a server reads variables named after it, '
                         'never a key of another service' % (where, ref.group(1), header, prefix))
        elif ref.group(1) not in requires['env']:
            probs.append('%s: the variable %s of header "%s" is not in metadata.library.requires.env' % (where, ref.group(1), header))
    return host


def mcp(pdir, name, requires, probs):
    """Gate 7. requires: metadata.library.requires of the pack with every list filled in (mcp, hosts, env)."""
    rel, full = 'packs/%s/%s' % (name, MCP_FILE), os.path.join(pdir, MCP_FILE)
    manifest = 'packs/%s/.claude-plugin/plugin.json: metadata.library.requires' % name
    if not os.path.lexists(full):
        probs.extend('%s.%s names %s, and the pack carries no %s' % (manifest, key, shown(', '.join(requires[key])), MCP_FILE)
                     for key in ('mcp', 'hosts') if requires[key])
        return
    if os.path.islink(full) or not os.path.isfile(full):
        return   # gate 6 names a link and a folder under this name
    if can_run(full):
        probs.append('%s: a file that can run (an exec bit or #!)' % rel)
    bad = unseen(full)
    if bad:
        probs.append('%s: %s' % (rel, bad))
        return
    servers, why_not = mcp_document(full)
    if servers is None:
        probs.append('%s: must be a JSON object with the one key mcpServers, an object with a server or more, every key once (%s)'
                     % (rel, why_not))
        return
    hosts = set()
    for server, conf in sorted(servers.items()):
        where = '%s: server "%s"' % (rel, shown(server))
        if not MCP_SERVER.match(server):
            probs.append('%s: a server name is lowercase letters, digits and hyphens, a letter first (max 64)' % where)
            continue   # the rest of such a server is not looked at: the name is its one problem
        if server not in requires['mcp']:
            probs.append('%s: is not in metadata.library.requires.mcp (the advisor tells the owner what a pack connects)' % where)
        hosts.add(mcp_server(where, server, conf, requires, probs))
    probs.extend('%s.mcp names %s, and %s carries no such server' % (manifest, shown(s), MCP_FILE) for s in requires['mcp'] if s not in servers)
    probs.extend('%s.hosts names %s, and no server of %s calls it' % (manifest, shown(h), MCP_FILE) for h in requires['hosts'] if h not in hosts)


def agent_tools(value, rel, probs):
    """The tools of a pack agent (the text of its frontmatter key) are of the whitelist."""
    extra = [t.strip() for t in value.split(',') if t.strip() and t.strip() not in AGENT_TOOLS]
    if extra:
        probs.append('%s: tools "%s": an agent of a pack takes only %s' % (rel, ', '.join(extra), ', '.join(AGENT_TOOLS)))


def split_frontmatter(text):
    lines = text.split('\n')
    end = next((i for i in range(1, len(lines)) if lines[i] == '---'), None) if lines and lines[0] == '---' else None
    return ('', text) if end is None else ('\n'.join(lines[:end + 1]), '\n'.join(lines[end + 1:]))


def hashes(pdir):
    """(hash of the frontmatter blocks, hash of the bodies) of the skills and agents of a pack: what the trigger cases
    and the task cases of its evals ran on."""
    base = glob.escape(pdir)
    paths = sorted(p for p in glob.glob(os.path.join(base, 'skills', '*', 'SKILL.md')) + glob.glob(os.path.join(base, 'agents', '*.md'))
                   if os.path.isfile(p) and not os.path.islink(p))   # the other gates name what is no regular file
    heads, bodies = hashlib.sha256(), hashlib.sha256()
    for path in paths:
        with open(path, encoding='utf-8', errors='replace') as fh:
            head, body = split_frontmatter(fh.read())
        rel = os.path.relpath(path, pdir).replace(os.sep, '/')
        heads.update(('%s\0%s\0' % (rel, head)).encode('utf-8'))
        bodies.update(('%s\0%s\0' % (rel, body)).encode('utf-8'))
    return heads.hexdigest(), bodies.hexdigest()


def evals_state(pdir, name, status, measured, probs, warns):
    """Gate 8 -> {'stale_triggers', 'stale_tasks'}: None when measured.json records no hash, else whether it differs."""
    state, now = {}, dict(zip(('desc_hash', 'body_hash'), hashes(pdir)))
    for key, field, what in (('desc_hash', 'stale_triggers', 'trigger'), ('body_hash', 'stale_tasks', 'task')):
        value = measured.get(key)
        if value is not None and not (isinstance(value, str) and HEX64.match(value)):
            probs.append('packs/%s/measured.json: %s must be a sha256 (64 hex)' % (name, key))
            value = None
        state[field] = None if value is None else value != now[key]
        if state[field] is not False and status in ('active', 'pilot'):
            text = ('packs/%s: the %s cases of the evals %s (measured.json: %s; now: python3 -I scripts/catalog.py --hashes)'
                    % (name, what, 'are stale' if state[field] else 'have not run on this text', key))
            (probs if status == 'active' else warns).append(text)
    evals = measured.get('evals') if isinstance(measured.get('evals'), dict) else {}
    ran = isinstance(evals.get('ran'), str) and valid_date(evals['ran'])
    if status in ('active', 'pilot') and not ran and any(measured.get(k) is not None for k in ('desc_hash', 'body_hash')):
        (probs if status == 'active' else warns).append(
            'packs/%s/measured.json: a hash is recorded, evals.ran is not the date of a run (YYYY-MM-DD): the hashes are '
            'written after an eval run only' % name)
    if status == 'active' and (evals.get('trigger_pass') is None or evals.get('task_better') is None):
        probs.append('packs/%s/measured.json: the status active needs evals.trigger_pass and evals.task_better (the result '
                     'of the trigger cases and of the task cases against the arm without the pack)' % name)
    return state
