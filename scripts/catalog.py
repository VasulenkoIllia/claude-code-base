#!/usr/bin/env python3
"""catalog.py: the catalog of the packs library, generated from the packs themselves (ADR-007).

  python3 -I scripts/catalog.py [<tree>]          write packs/.claude-plugin/marketplace.json, packs/catalog.json, packs/CATALOG.md
                                                  and the domains in the description of the advisor skill
  python3 -I scripts/catalog.py --check [<tree>]  write nothing: the packs pass the gates, the three files equal a fresh generation
  python3 -I scripts/catalog.py --hashes [<tree>] write nothing: per pack the two hashes measured.json records after an eval run

<tree>: the root of the base (default: the repo of this script). A pack is a Claude Code plugin in packs/<pack>/ and the
source of truth (plugin.json with metadata.library, the frontmatter of skills and agents, vendor/items.tsv, measured.json);
the catalog is generated, never edited by hand: marketplace.json for Claude Code (the catalog `library`, every pack with
defaultEnabled false: a project turns one on with claude-pack enable), catalog.json for claude-pack, CATALOG.md for the advisor.
Gates, offline, own code (claude plugin validate --strict says nothing about bin/, hooks, MCP or frontmatter keys):
  1  the three generated files equal a fresh generation, byte for byte (--check)
  2  names and layout: folder = name in plugin.json; only whitelisted keys there (defaultEnabled belongs to the catalog
     entry); version and author; only whitelisted entries in the pack folder; no skill or agent named as one of the core
  3  frontmatter of the pack's skills and agents: whitelisted keys only, each once, in plain `key: value` lines
  4  budget: a skill description up to 500 characters, a pack up to 3 000 characters of descriptions the model sees
     (4 000 with metadata.library.budget_reason), up to 10 skills with auto-trigger, up to 2 agents
  9  the advisor: the description of skills/own/library-advisor/SKILL.md ends with the domains of the packs it may
     propose (status pilot or active), byte for byte: a domain without such a pack would call the advisor for nothing, a
     pack without its domain would never be proposed by the task. A generation rewrites that list, --check compares.
     Checked once the packs pass the other gates; a tree without the advisor has no gate 9 (verify asks for the skill)
Gates 5, 6, 7 and 8 (provenance and licenses, file types and links, the remote MCP servers of .mcp.json, stale evals)
are in scripts/catalog_gates.py.
Exit: 0 OK | 1 a gate failed, one problem per line | 2 bad usage, or no packs/ folder in the tree.
"""
import glob
import json
import os
import re
import sys

sys.dont_write_bytecode = True   # the gates are a module next to this file: no __pycache__ in scripts/
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I drops the script folder from sys.path
import catalog_gates as gates  # noqa: E402

CATALOG = 'library'
CATALOG_DESC = 'Packs of the base: optional skills and agents for a project, off until the project enables one'
CATALOG_OWNER = 'claude-setup-base'
GENERATED = ('.claude-plugin/marketplace.json', 'catalog.json', 'CATALOG.md')
ITEMS_HEADER = ('path', 'class', 'repo', 'pin', 'upstream_path', 'license', 'sha256', 'upstream_blob', 'reviewed', 'patch')
PACK_CLASSES = ('verbatim', 'derived')   # no patches in packs: a file is the source's bytes or a rewrite
NAME = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}\Z')
ARGS = re.compile(r'\$(?:[0-9]|ARGUMENTS)|!`|```!')   # what Claude Code substitutes or runs when a skill is called
PLUGIN_KEYS = ('name', 'description', 'version', 'author', 'license', 'metadata')
LIBRARY_KEYS = ('domain', 'status', 'when', 'keywords', 'signals', 'card', 'requires', 'references', 'budget_reason')
STATUSES = ('pilot', 'active', 'frozen')
ADVISED = ('pilot', 'active')   # the packs the advisor may propose: its description names their domains (gate 9)
ADVISOR = 'skills/own/library-advisor/SKILL.md'
ADVISOR_MARK = 'no enabled skill covers it: '   # the description of the advisor: ...<mark><domains>.
DOMAIN = re.compile(r'^[a-z0-9][a-z0-9-]*( [a-z0-9][a-z0-9-]*)?\Z')   # one or two words: it stands in that list
DOMAIN_MAX = 30
PACK_ENTRIES = ('.claude-plugin', 'skills', 'agents', 'evals', 'vendor', 'LICENSES', 'NOTICE', 'measured.json', '.mcp.json')
SKILL_KEYS = ('name', 'description', 'when_to_use', 'disable-model-invocation', 'user-invocable', 'license')
AGENT_KEYS = ('name', 'description', 'tools', 'model', 'effort')
LISTS = {'signals': ('cwd', 'filesRead'), 'card': ('types', 'ui'), 'requires': ('packs', 'mcp', 'hosts', 'env', 'cli')}
SKILL_DESC_MAX = 500        # characters of description + when_to_use, as for the base's own skills (ADR-002)
PACK_DESC_MAX = 3000        # characters of descriptions of one pack that the model sees (skills with auto-trigger, agents)
PACK_DESC_MAX_REASONED = 4000
PACK_AUTO_SKILLS_MAX = 10
PACK_AGENTS_MAX = 2
WHEN_MAX = 160
CATALOG_MD_MAX = 4096       # bytes: the advisor reads the file whole


def read(path, newline=None):
    try:
        with open(path, encoding='utf-8', newline=newline) as fh:
            return fh.read()
    except UnicodeDecodeError:
        raise SystemExit('catalog: %s is not UTF-8 text' % path)


def listdir(path):
    return sorted(e for e in os.listdir(path) if e != '.DS_Store' or os.path.isdir(os.path.join(path, e)))   # the file only


def frontmatter(path):
    """(keys in order, {key: value}, text) of a file with a --- block at the top; (None, {}, text) without one."""
    text = read(path)
    lines = text.split('\n')
    end = next((i for i in range(1, len(lines)) if lines[i] == '---'), None)
    if not lines or lines[0] != '---' or end is None:
        return None, {}, text
    keys, fm, key = [], {}, None
    for line in lines[1:end]:
        m = re.match(r'^([A-Za-z0-9_-]+):(.*)$', line)
        if m:
            key = m.group(1)
            keys.append(key)
            fm[key] = m.group(2).strip()
        elif key and line[:1] in (' ', '\t'):
            fm[key] = (fm[key] + ' ' + line.strip()).strip()
        elif line.strip() and not line.startswith('#'):
            keys.append(line.strip())   # not a plain `key: value` line (a quoted key, `key :`): no whitelist has it
    return keys, fm, text


def scalar(fm, key):
    v = re.sub(r'^[>|][-+]?\s*', '', fm.get(key, '').strip())
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
        v = v[1:-1]
    return v.strip()


def core_names(tree):
    """({skill names}, {agent names}) of the core: a pack must not reuse one."""
    base = glob.escape(tree)
    return ({os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(base, 'skills', '*', '*', 'SKILL.md'))},
            {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(base, 'agents', '*', '*.md'))})


def str_list(value):
    return isinstance(value, list) and all(isinstance(x, str) and x for x in value)


def library_meta(lib, rel, probs):
    """metadata.library with every optional field filled in; problems go to probs."""
    out = {'domain': '', 'status': '', 'when': '', 'keywords': [], 'references': [],
           'signals': {'cwd': [], 'filesRead': [], 'manifestDeps': []}, 'card': {'types': [], 'ui': []},
           'requires': {'packs': [], 'mcp': [], 'hosts': [], 'env': [], 'cli': []}}
    if not isinstance(lib, dict):
        probs.append('%s: metadata.library must be an object' % rel)
        return out
    probs.extend('%s: metadata.library.%s is not a known field' % (rel, k) for k in lib if k not in LIBRARY_KEYS)
    for key in ('domain', 'status', 'when'):
        if not isinstance(lib.get(key), str) or not lib[key].strip():
            probs.append('%s: metadata.library.%s missing' % (rel, key))
        else:
            out[key] = lib[key].strip()
    if out['domain'] and (not DOMAIN.match(out['domain']) or len(out['domain']) > DOMAIN_MAX):
        probs.append('%s: metadata.library.domain "%s" must be one or two lowercase words, up to %d characters (it stands '
                     'in the description of the advisor)' % (rel, out['domain'], DOMAIN_MAX))
    if out['status'] and out['status'] not in STATUSES:
        probs.append('%s: metadata.library.status "%s" is not one of %s' % (rel, out['status'], ', '.join(STATUSES)))
    if len(out['when']) > WHEN_MAX:
        probs.append('%s: metadata.library.when %d characters, max %d' % (rel, len(out['when']), WHEN_MAX))
    for key in ('keywords', 'references'):
        if key in lib and not str_list(lib[key]):
            probs.append('%s: metadata.library.%s must be a list of strings' % (rel, key))
        elif key in lib:
            out[key] = lib[key]
    for key, parts in LISTS.items():
        group = lib.get(key, {})
        allowed = parts + (('manifestDeps',) if key == 'signals' else ())
        if not isinstance(group, dict) or any(k not in allowed for k in group):
            probs.append('%s: metadata.library.%s must be an object with %s' % (rel, key, ', '.join(allowed)))
            continue
        for part in parts:
            if part in group and not str_list(group[part]):
                probs.append('%s: metadata.library.%s.%s must be a list of strings' % (rel, key, part))
            elif part in group:
                out[key][part] = group[part]
    deps = lib.get('signals', {}).get('manifestDeps', []) if isinstance(lib.get('signals', {}), dict) else []
    for dep in deps if isinstance(deps, list) else [None]:
        try:
            ok = isinstance(dep, dict) and sorted(dep) == ['file', 'pattern'] and str_list(list(dep.values()))
            ok = ok and bool(re.compile(dep['pattern'], re.M))   # claude-pack searches with re.M: ^ is a line start
        except re.error:
            ok = False
        if not ok:
            probs.append('%s: metadata.library.signals.manifestDeps holds {"file", "pattern"} with a valid regex' % rel)
        else:
            out['signals']['manifestDeps'].append({'file': dep['file'], 'pattern': dep['pattern']})
    # claude-pack suggest reads signals in the root of a project only: a path that leaves it, or a walk, never matches
    probs.extend('%s: metadata.library.signals.filesRead: "%s" must be a path inside the root of a project (no /, ~ or '
                 '.. at the start, no ** walk)' % (rel, x) for x in out['signals']['filesRead']
                 if x.startswith(('/', '~')) or any(part in ('', '.', '..', '**') for part in x.split('/')))
    probs.extend('%s: metadata.library.signals.manifestDeps: "%s" must be the name of a file in the root of a project, '
                 'with no /' % (rel, d['file']) for d in out['signals']['manifestDeps']
                 if '/' in d['file'] or d['file'] in ('.', '..') or d['file'].startswith('~'))
    probs.extend('%s: metadata.library.signals.cwd: "%s" must be a glob of a folder name, with no /' % (rel, x)
                 for x in out['signals']['cwd'] if '/' in x)
    return out


def manifest(pdir, name, probs):
    """plugin.json of a pack -> (description, library fields, budget reason given)."""
    rel = 'packs/%s/.claude-plugin/plugin.json' % name
    try:
        data = json.loads(read(os.path.join(pdir, '.claude-plugin', 'plugin.json')))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        probs.append('%s: not a readable JSON object' % rel)
        return '', library_meta({}, rel, []), False
    if 'defaultEnabled' in data:
        probs.append('%s: defaultEnabled belongs to the catalog entry (catalog.py writes it there), not to plugin.json' % rel)
    probs.extend('%s: key "%s" is not allowed (a pack carries no hooks, commands or settings; its MCP servers live in .mcp.json)' % (rel, k)
                 for k in data if k not in PLUGIN_KEYS and k != 'defaultEnabled')
    if data.get('name') != name:
        probs.append('%s: name "%s" differs from the folder "%s"' % (rel, data.get('name'), name))
    for key in ('description', 'version', 'license'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            probs.append('%s: %s missing' % (rel, key))
    author = data.get('author')
    if not isinstance(author, dict) or not isinstance(author.get('name'), str) or not author['name'].strip():
        probs.append('%s: author must be an object with a name' % rel)
    meta = data.get('metadata')
    if not isinstance(meta, dict) or list(meta) != ['library']:
        probs.append('%s: metadata must hold exactly one key, library' % rel)
        meta = {}
    lib = library_meta(meta.get('library', {}), rel, probs) if meta else library_meta({}, rel, [])
    reason = isinstance(meta.get('library'), dict) and bool(str(meta['library'].get('budget_reason', '')).strip())
    return str(data.get('description', '')).strip(), lib, reason


def lint_item(path, rel, expected, allowed, need, probs):
    """Frontmatter of one skill or agent file -> (description + when_to_use length, auto-trigger, the frontmatter)."""
    keys, fm, text = frontmatter(path)
    if keys is None:
        probs.append('%s: no frontmatter block (--- ... ---) at the top' % rel)
        return 0, False, {}
    head = text.split('\n')
    # Claude Code ends the block at the first --- anywhere (2.1.307 and 2.1.321): the keys below one would not count
    probs.extend('%s:%d: --- inside the frontmatter: Claude Code ends the block there and drops the keys below' % (rel, no)
                 for no, line in enumerate(head[1:head.index('---', 1)], 2) if '---' in line)
    probs.extend('%s: frontmatter key "%s" is not allowed in a pack (allowed: %s)' % (rel, k, ', '.join(allowed))
                 for k in keys if k not in allowed)
    probs.extend('%s: frontmatter key "%s" more than once' % (rel, k) for k in sorted(set(keys)) if keys.count(k) > 1)
    probs.extend('%s: frontmatter key "%s" missing' % (rel, k) for k in need if not scalar(fm, k))
    if scalar(fm, 'name') and scalar(fm, 'name') != expected:
        probs.append('%s: name "%s" differs from "%s"' % (rel, scalar(fm, 'name'), expected))
    wtu = scalar(fm, 'when_to_use')
    shown = len(scalar(fm, 'description')) + (len(wtu) + 1 if wtu else 0)
    if rel.endswith('/SKILL.md'):
        if shown > SKILL_DESC_MAX:
            probs.append('%s: description + when_to_use %d characters, max %d' % (rel, shown, SKILL_DESC_MAX))
        probs.extend('%s:%d: literal $0-$9, $ARGUMENTS or !`command` (Claude Code substitutes or runs these in skills)' % (rel, no)
                     for no, line in enumerate(text.split('\n'), 1) if ARGS.search(line))
    return shown, scalar(fm, 'disable-model-invocation').lower() != 'true', fm


def provenance(pdir, name, probs):
    """vendor/items.tsv of a pack -> {path in the pack: [row dict]}; only its shape is checked here (gate 5 does the rest)."""
    path = os.path.join(pdir, 'vendor', 'items.tsv')
    rel = 'packs/%s/vendor/items.tsv' % name
    if not os.path.isfile(path):
        return {}
    rows, lines = {}, [line for line in read(path).split('\n') if line.strip()]
    if not lines or tuple(lines[0].split('\t')) != ITEMS_HEADER:
        probs.append('%s: the first line must be the header %s' % (rel, ' '.join(ITEMS_HEADER)))
        return rows
    for no, line in enumerate(lines[1:], 2):
        cells = line.split('\t')
        if len(cells) != len(ITEMS_HEADER) or any(not c.strip() for c in cells):
            probs.append('%s:%d: %d fields, the header has %d (an empty one is written as -)' % (rel, no, len(cells), len(ITEMS_HEADER)))
            continue
        row = dict(zip(ITEMS_HEADER, cells))
        if row['class'] not in PACK_CLASSES:
            probs.append('%s:%d: class "%s" is not one of %s' % (rel, no, row['class'], ', '.join(PACK_CLASSES)))
        if not os.path.isfile(os.path.join(pdir, row['path'])):
            probs.append('%s:%d: no file %s in the pack' % (rel, no, row['path']))
        rows.setdefault(row['path'], []).append(row)
    return rows


def origin(rows, prefix):
    """The provenance of the files under prefix as catalog fields: own, or the class, sources, licenses, oldest review."""
    hit = [r for path, found in sorted(rows.items()) if path == prefix or path.startswith(prefix + '/') for r in found]
    if not hit:
        return {'class': 'own', 'source': None, 'license': None, 'reviewed': None}
    return {'class': 'derived' if any(r['class'] == 'derived' for r in hit) else 'verbatim',
            'source': ', '.join(sorted({'%s@%s' % (r['repo'], r['pin'][:12]) for r in hit})),
            'license': ', '.join(sorted({r['license'] for r in hit})),
            'reviewed': min(r['reviewed'] for r in hit)}


def layout(pdir, name, probs):
    """Only whitelisted entries in the pack folder, nothing a run leaves behind."""
    rel = 'packs/' + name
    probs.extend('%s/%s: not allowed in a pack (allowed: %s)' % (rel, e, ', '.join(PACK_ENTRIES))
                 for e in listdir(pdir) if e not in PACK_ENTRIES)
    for sub, only in (('.claude-plugin', 'plugin.json'), ('vendor', 'items.tsv')):
        if os.path.isdir(os.path.join(pdir, sub)) and listdir(os.path.join(pdir, sub)) != [only]:
            probs.append('%s/%s: holds %s and nothing else' % (rel, sub, only))
    for d, dirs, files in os.walk(pdir):
        where = os.path.relpath(d, os.path.dirname(os.path.dirname(pdir)))
        probs.extend('%s/%s: a run left it in the pack (bytecode and eval results stay out of the repo)' % (where, x)
                     for x in dirs if x == '__pycache__' or (x == 'results' and os.path.basename(d) == 'evals'))
        probs.extend('%s/%s: a hidden file or folder is not allowed in a pack' % (where, x) for x in dirs + files
                     if d != pdir and x.startswith('.') and not (x == '.DS_Store' and x in files))


def measured(pdir, name, probs):
    path = os.path.join(pdir, 'measured.json')
    try:
        data = json.loads(read(path)) if os.path.isfile(path) else {}
    except ValueError:
        data = None
    if not isinstance(data, dict):
        probs.append('packs/%s/measured.json: not a JSON object' % name)
    return data if isinstance(data, dict) else {}


def pack(tree, name, core, probs, warns, hashing=False):
    """The catalog entry of one pack; its problems go to probs, what is no failure yet to warns. hashing: the call
    prints the hashes that gate 8 would ask for, so what that gate says does not stop it."""
    pdir = os.path.join(tree, 'packs', name)
    if not NAME.match(name):
        probs.append('packs/%s: a pack name is lowercase letters, digits and hyphens (max 64)' % name)
    if not os.path.isfile(os.path.join(pdir, '.claude-plugin', 'plugin.json')):
        probs.append('packs/%s: no .claude-plugin/plugin.json' % name)
        return None
    layout(pdir, name, probs)
    before = len(probs)
    desc, lib, reasoned = manifest(pdir, name, probs)
    if len(probs) == before:   # gate 7 compares .mcp.json with the lists of a manifest whose shape is right
        gates.mcp(pdir, name, lib['requires'], probs)
    before = len(probs)
    rows = provenance(pdir, name, probs)
    if len(probs) == before:   # gate 5 reads rows of a file whose shape is right
        gates.provenance(pdir, name, rows, probs)
    gates.files(pdir, name, rows, probs)
    skills, agents, sdir, adir = [], [], os.path.join(pdir, 'skills'), os.path.join(pdir, 'agents')
    for s in listdir(sdir) if os.path.isdir(sdir) else []:
        rel = 'packs/%s/skills/%s/SKILL.md' % (name, s)
        if not os.path.isfile(os.path.join(sdir, s, 'SKILL.md')):
            probs.append('packs/%s/skills/%s: a skill is a folder with SKILL.md' % (name, s))
            continue
        if not NAME.match(s) or s in core[0]:
            probs.append('%s: the skill name "%s" is %s' % (rel, s, 'a skill of the core' if s in core[0] else 'not lowercase letters, digits and hyphens'))
        shown, auto, _ = lint_item(os.path.join(sdir, s, 'SKILL.md'), rel, s, SKILL_KEYS, ('name', 'description'), probs)
        skills.append(dict({'name': s, 'desc_chars': shown, 'auto': auto}, **origin(rows, 'skills/' + s)))
    for a in listdir(adir) if os.path.isdir(adir) else []:
        rel = 'packs/%s/agents/%s' % (name, a)
        if not a.endswith('.md') or not os.path.isfile(os.path.join(adir, a)):
            probs.append('%s: an agent is a .md file' % rel)
            continue
        if not NAME.match(a[:-3]) or a[:-3] in core[1]:
            probs.append('%s: the agent name "%s" is %s' % (rel, a[:-3], 'an agent of the core' if a[:-3] in core[1] else 'not lowercase letters, digits and hyphens'))
        shown, _, fm = lint_item(os.path.join(adir, a), rel, a[:-3], AGENT_KEYS, ('name', 'description', 'tools'), probs)
        gates.agent_tools(scalar(fm, 'tools'), rel, probs)
        agents.append(dict({'name': a[:-3], 'desc_chars': shown}, **origin(rows, 'agents/' + a)))
    auto = [s for s in skills if s['auto']]
    seen = sum(s['desc_chars'] for s in auto) + sum(a['desc_chars'] for a in agents)
    limit = PACK_DESC_MAX_REASONED if reasoned else PACK_DESC_MAX
    if seen > limit:
        probs.append('packs/%s: %d characters of descriptions the model sees, max %d (%d with metadata.library.budget_reason)'
                     % (name, seen, limit, PACK_DESC_MAX_REASONED))
    if len(auto) > PACK_AUTO_SKILLS_MAX or len(agents) > PACK_AGENTS_MAX:
        probs.append('packs/%s: %d skills with auto-trigger (max %d), %d agents (max %d)'
                     % (name, len(auto), PACK_AUTO_SKILLS_MAX, len(agents), PACK_AGENTS_MAX))
    m = measured(pdir, name, probs)
    if type(m.get('always_on_tokens', 0)) is not int or not isinstance(m.get('evals', {}), dict):
        probs.append('packs/%s/measured.json: always_on_tokens must be an integer and evals an object' % name)
    evals = m.get('evals') if isinstance(m.get('evals'), dict) else {}
    edir = os.path.join(pdir, 'evals')
    cases = len([e for e in listdir(edir) if os.path.isdir(os.path.join(edir, e))]) if os.path.isdir(edir) else 0
    entry = dict({'name': name, 'description': desc}, **lib)
    entry.update({'cost': {'desc_chars': seen, 'auto_skills': len(auto), 'agents': len(agents),
                           'always_on_tokens': m.get('always_on_tokens') if isinstance(m.get('always_on_tokens'), int) else None},
                  'skills': skills, 'agents': agents,
                  'evals': dict({'cases': cases, 'trigger_pass': evals.get('trigger_pass'), 'task_better': evals.get('task_better'),
                                 'ran': evals.get('ran')}, **gates.evals_state(pdir, name, lib['status'], m, [] if hashing else probs, warns))})
    return entry


def build(tree, hashing=False):
    """([catalog entry per pack], [problem], [warning]) of the packs of the tree."""
    root, probs, warns, entries, core = os.path.join(tree, 'packs'), [], [], [], core_names(tree)
    for e in listdir(root):
        path = os.path.join(root, e)
        if os.path.isdir(path) and e != '.claude-plugin':
            entry = pack(tree, e, core, probs, warns, hashing)
            if entry:
                entries.append(entry)
        elif e not in ('.claude-plugin', 'catalog.json', 'CATALOG.md'):
            probs.append('packs/%s: only pack folders and the generated catalog live in packs/' % e)
    extra = [e for e in listdir(os.path.join(root, '.claude-plugin')) if e != 'marketplace.json'] \
        if os.path.isdir(os.path.join(root, '.claude-plugin')) else []
    probs.extend('packs/.claude-plugin/%s: only marketplace.json lives there' % e for e in extra)
    return entries, probs, warns


def catalog_md(entries):
    lines = ['# Packs of the library', '',
             'Generated by scripts/catalog.py from packs/: never edit by hand. One line per pack; its skills and agents:'
             ' `~/bin/claude-pack info <pack>`. A pack is off until a project enables it: `~/bin/claude-pack enable <pack>`.', '']
    if not entries:
        return '\n'.join(lines + ['No packs yet.', ''])
    lines += ['| Pack | Status | When to enable | Signals | Cost | Evals | Skills and agents |', '|---|---|---|---|---|---|---|']
    for e in entries:
        sig = e['signals']
        signals = ['%s ~ %s' % (d['file'], d['pattern']) for d in sig['manifestDeps']] + sig['filesRead'] + sig['cwd']
        cost = '%d chars' % e['cost']['desc_chars'] + (', always-on %d tokens' % e['cost']['always_on_tokens']
                                                      if e['cost']['always_on_tokens'] is not None else '')
        evals = 'not run' if e['evals']['ran'] is None else 'ran %s' % e['evals']['ran'] + (
            ', stale' if e['evals']['stale_triggers'] or e['evals']['stale_tasks'] else '')
        names = [s['name'] for s in e['skills']] + ['agent ' + a['name'] for a in e['agents']]
        lines.append('| %s |' % ' | '.join(str(x).replace('|', '/').replace('\n', ' ') for x in (
            e['name'], e['status'], e['when'], '; '.join(signals) or 'none (by the task or the brief)', cost, evals,
            ', '.join(names) or '-')))
    return '\n'.join(lines + [''])


def advisor(tree, entries, check, probs):
    """Gate 9. (path, text) of the advisor skill with its domains rewritten, when a generation has to write it."""
    path = os.path.join(tree, ADVISOR)
    if probs or not os.path.isfile(path):   # the domains of packs with a problem are not the ones to compare with
        return None
    lines = read(path, '').split('\n')
    end = lines.index('---', 1) if lines[0] == '---' and '---' in lines[1:] else 0
    found = [i for i in range(1, end) if lines[i].startswith('description: ')]
    if len(found) != 1 or lines[found[0]].count(ADVISOR_MARK) != 1 or not lines[found[0]].endswith('.'):
        probs.append('%s: the frontmatter needs one line `description: ...%s<domains>.`' % (ADVISOR, ADVISOR_MARK))
        return None
    line = lines[found[0]]
    domains = ', '.join(sorted({e['domain'] for e in entries if e['status'] in ADVISED})) or 'none yet'
    want = line[:line.index(ADVISOR_MARK) + len(ADVISOR_MARK)] + domains + '.'
    if len(want) - len('description: ') > SKILL_DESC_MAX:
        probs.append('%s: the description with the domains "%s" is %d characters, max %d (shorten a domain)'
                     % (ADVISOR, domains, len(want) - len('description: '), SKILL_DESC_MAX))
    elif line != want and check:
        probs.append('%s: the description names other domains than the packs with the status %s have, "%s" (run: python3 '
                     '-I scripts/catalog.py)' % (ADVISOR, ' or '.join(ADVISED), domains))
    elif line != want:
        lines[found[0]] = want
        return path, '\n'.join(lines)
    return None


def render(entries):
    """{file under packs/: text} of the three generated files."""
    market = {'name': CATALOG, 'description': CATALOG_DESC, 'owner': {'name': CATALOG_OWNER},
              'plugins': [{'name': e['name'], 'source': './' + e['name'], 'description': e['description'],
                           'defaultEnabled': False} for e in entries]}
    files = {GENERATED[0]: market, GENERATED[1]: {'schema': 1, 'catalog': CATALOG, 'packs': entries}}
    files = {rel: json.dumps(data, indent=2, ensure_ascii=False) + '\n' for rel, data in files.items()}
    return dict(files, **{GENERATED[2]: catalog_md(entries)})


def main(argv):
    check, hashes, rest = '--check' in argv, '--hashes' in argv, [a for a in argv if a not in ('--check', '--hashes')]
    if len(rest) > 1 or any(a.startswith('-') for a in rest) or (check and hashes):
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    tree = os.path.abspath(rest[0]) if rest else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isdir(os.path.join(tree, 'packs')):
        print('catalog: no packs/ folder in %s' % tree, file=sys.stderr)
        return 2
    entries, probs, warns = build(tree, hashes)
    if hashes:   # only of packs that pass the other gates: a hash of a broken pack would be recorded as measured
        if probs:
            print('\n'.join(probs))
            return 1
        for e in entries:
            print('%s\tdesc_hash %s\tbody_hash %s' % ((e['name'],) + gates.hashes(os.path.join(tree, 'packs', e['name']))))
        return 0
    files = render(entries)
    size = len(files['CATALOG.md'].encode('utf-8'))
    if size > CATALOG_MD_MAX:
        probs.append('packs/CATALOG.md: %d B, max %d B (shorten metadata.library.when of the packs)' % (size, CATALOG_MD_MAX))
    rewrite = advisor(tree, entries, check, probs)
    for rel, text in sorted(files.items()):
        path = os.path.join(tree, 'packs', rel)
        if check:
            if not os.path.isfile(path) or read(path, '') != text:   # '': a CRLF copy is not the generation
                probs.append('packs/%s: differs from a fresh generation (run: python3 -I scripts/catalog.py)' % rel)
        elif not probs:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(text)
    print('\n'.join(probs + ['WARN: ' + w for w in warns]), end='\n' if probs or warns else '')
    if probs:
        return 1
    if rewrite:
        with open(rewrite[0], 'w', encoding='utf-8', newline='') as fh:
            fh.write(rewrite[1])
        print('%s: the description now names the domains of the packs to propose' % ADVISOR)
    print('catalog %s: %d pack(s)%s, %d skill(s), %d agent(s); the generated files %s%s'
          % (CATALOG, len(entries), ' (%s)' % ', '.join(e['name'] for e in entries) if entries else '',
             sum(len(e['skills']) for e in entries), sum(len(e['agents']) for e in entries),
             'equal a fresh generation' if check else 'written', '; %d warning(s), the WARN lines' % len(warns) if warns else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
