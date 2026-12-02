#!/usr/bin/env python3
"""catalog-test: scripts/catalog.py on made-up packs in a temp folder, offline.

A clean pack (two skills, one of them by name only and taken verbatim from a source, an agent, measured.json, an eval
case, a remote MCP server in .mcp.json) generates the three catalog files and passes --check; the files hold what Claude Code and claude-pack read
(defaultEnabled false in the catalog entry, the cost, the provenance). A stale or hand-edited catalog fails --check.
Every defect the gates name fails with exactly its one problem, and a generation with a problem writes nothing. Gates
5, 6 and 8 (scripts/catalog_gates.py): provenance and licenses (a license text has its own row and the words of its
license), links, names and file types, a script of a source or a file that can run passes only with its sha256 in a
row, no character a reviewer cannot see; evals that ran on another text are a warning for a pilot pack, shown in the
catalog, and a failure for an active one. Gate 7: .mcp.json holds remote servers only (https, a host by name, header
values as references to env variables), and the manifest names the servers, their hosts and those variables. A tree
without packs/ is a usage error, an empty packs/ gives an empty catalog. Gate 9: the description of the advisor skill
ends with the domains of the packs with the status pilot or active; a generation rewrites the list and nothing else of
the file, --check fails on a domain too many and on one too few; a tree without the advisor has no such gate. A signal
names a path inside the root of a project. The header of the provenance file equals the
one of vendor/items.tsv of the base, and catalog.py and claude-pack agree on the catalog and on a pack name.

Run (from the repo root): python3 -I tests/catalog-test.py -> the last line "catalog test: N cases, F failed"; exit 0
when none failed.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True   # the tools are loaded as modules below: no __pycache__ next to them
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG_PY = os.path.join(REPO, 'scripts', 'catalog.py')
STALE = 'differs from a fresh generation'
P = 'packs/alpha/'
PLUGIN = P + '.claude-plugin/plugin.json'
LINT, REF, AGENT = P + 'skills/alpha-lint/SKILL.md', P + 'skills/alpha-ref/SKILL.md', P + 'agents/alpha-checker.md'
ITEMS = P + 'vendor/items.tsv'
LINT_DESC = 'Lints alpha files. Use when the user asks to check alpha code.'
AGENT_DESC = 'Checks alpha changes.'
PIN = '0123456789abcdef0123456789abcdef01234567'
REF_TEXT = '---\nname: alpha-ref\ndescription: Reference of alpha rules.\ndisable-model-invocation: true\nlicense: MIT\n---\nBody of alpha-ref.\n'
REF_SHA = hashlib.sha256(REF_TEXT.encode('utf-8')).hexdigest()
ROW = '\t'.join(('skills/alpha-ref/SKILL.md', 'verbatim', 'o/alpha-skills', PIN, 'skills/alpha-ref/SKILL.md', 'MIT',
                 REF_SHA, '-', '2026-11-12', '-'))
LICENSE = P + 'LICENSES/o_alpha-skills.txt'
LICENSE_TEXT = 'MIT License\n\nPermission is hereby granted, free\nof charge, to any person obtaining a copy.\n'
LICENSE_ROW = '\t'.join(('LICENSES/o_alpha-skills.txt', 'verbatim', 'o/alpha-skills', PIN, 'LICENSE', 'MIT',
                         hashlib.sha256(LICENSE_TEXT.encode('utf-8')).hexdigest(), '-', '2026-11-12', '-'))
MEASURED = P + 'measured.json'
MCP = P + '.mcp.json'
MCP_TEXT = {'mcpServers': {'alpha': {'type': 'http', 'url': 'https://mcp.alpha.example/v1/mcp',
                                     'headers': {'Authorization': 'Bearer ${ALPHA_TOKEN}'}}}}
SCRIPT = 'skills/alpha-lint/references/tool.py'
ADVISOR = 'skills/own/library-advisor/SKILL.md'
ADVISOR_DESC = 'Suggests packs. Use when a task needs one of these domains and no enabled skill covers it: '
ADVISOR_STALE = 'the description names other domains than the packs with the status pilot or active have'
MANIFEST = {'name': 'alpha', 'description': 'Alpha checks for a made-up stack', 'version': '0.1.0',
            'author': {'name': 'base'}, 'license': 'MIT',
            'metadata': {'library': {
                'domain': 'testing', 'status': 'pilot', 'when': 'the project uses alpha', 'keywords': ['alpha'],
                'signals': {'cwd': ['alpha.toml'], 'filesRead': ['*.alpha'],
                            'manifestDeps': [{'file': 'pyproject.toml', 'pattern': '^alpha'}]},
                'card': {'types': ['api'], 'ui': []},
                'requires': {'packs': [], 'mcp': ['alpha'], 'hosts': ['mcp.alpha.example'], 'env': ['ALPHA_TOKEN'], 'cli': ['alpha']},
                'references': ['https://example.invalid/alpha']}}}
cases = failed = 0


def read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def item(name, desc, extra=''):
    return '---\nname: %s\ndescription: %s\n%s---\nBody of %s.\n' % (name, desc, extra, name)


def clean_tree(root, header, gates):
    """A base with one skill and one agent of the core, and the pack alpha with everything a pack may hold."""
    tree = os.path.join(root, 'clean')
    put(os.path.join(tree, 'skills/own/core-skill/SKILL.md'), item('core-skill', 'A skill of the core.'))
    put(os.path.join(tree, 'agents/vendor-ecc/core-agent.md'), item('core-agent', 'An agent of the core.', 'tools: Read\n'))
    put(os.path.join(tree, ADVISOR), item('library-advisor', ADVISOR_DESC + 'testing.'))
    put(os.path.join(tree, PLUGIN), json.dumps(MANIFEST))
    put(os.path.join(tree, LINT), item('alpha-lint', LINT_DESC))
    put(os.path.join(tree, REF), REF_TEXT)
    put(os.path.join(tree, AGENT), item('alpha-checker', AGENT_DESC, 'tools: Read, Grep\nmodel: sonnet\n'))
    put(os.path.join(tree, ITEMS), '\t'.join(header) + '\n' + ROW + '\n' + LICENSE_ROW + '\n')
    put(os.path.join(tree, P + 'evals/case-1/prompt.md'), 'Check this alpha file.\n')
    put(os.path.join(tree, LICENSE), LICENSE_TEXT)
    put(os.path.join(tree, P + 'NOTICE'), 'alpha-ref comes from o/alpha-skills (MIT).\n')
    put(os.path.join(tree, MCP), json.dumps(MCP_TEXT))
    desc_hash, body_hash = gates.hashes(os.path.join(tree, 'packs/alpha'))   # the evals ran on this very text
    put(os.path.join(tree, MEASURED), json.dumps({
        'always_on_tokens': 120, 'desc_hash': desc_hash, 'body_hash': body_hash,
        'evals': {'trigger_pass': '5/6', 'task_better': '4/5', 'ran': '2026-11-12'}}))
    return tree


def run(tree, *args):
    p = subprocess.run([sys.executable, '-I', '-B', CATALOG_PY, *args, tree], capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


def case(name, ok, detail=''):
    global cases, failed
    cases += 1
    if not ok:
        failed += 1
        print('FAIL %s%s' % (name, ': ' + detail if detail else ''))


def generated(tree):
    return {rel: read(os.path.join(tree, 'packs', rel)) for rel in ('.claude-plugin/marketplace.json', 'catalog.json', 'CATALOG.md')}


def js(rel, change):
    """A defect: the JSON file rel after change(data)."""
    def mutate(tree):
        data = json.loads(read(os.path.join(tree, rel)))
        change(data)
        put(os.path.join(tree, rel), json.dumps(data))
    return mutate


def lib(change):
    return js(PLUGIN, lambda d: change(d['metadata']['library']))


def add(rel, text=''):
    return lambda tree: put(os.path.join(tree, rel), text)


def sub(rel, old, new):
    def mutate(tree):
        text = read(os.path.join(tree, rel))
        assert old in text, (rel, old)
        put(os.path.join(tree, rel), text.replace(old, new, 1))
    return mutate


def rename(old, new, name):
    """A skill or an agent under the name of one of the core (its frontmatter name follows)."""
    def mutate(tree):
        os.rename(os.path.join(tree, P + old), os.path.join(tree, P + new))
        path = os.path.join(tree, P + new, 'SKILL.md') if os.path.isdir(os.path.join(tree, P + new)) else os.path.join(tree, P + new)
        put(path, read(path).replace('name: ' + os.path.basename(old).replace('.md', ''), 'name: ' + name, 1))
    return mutate


def many(kind, count, chars):
    """count more skills or agents, each with a description of chars characters."""
    def mutate(tree):
        for i in range(count):
            name = 'more-%02d' % i
            rel = P + ('skills/%s/SKILL.md' % name if kind == 'skill' else 'agents/%s.md' % name)
            put(os.path.join(tree, rel), item(name, 'd' * chars, '' if kind == 'skill' else 'tools: Read\n'))
    return mutate


def copies(count):
    def mutate(tree):
        for i in range(count):
            name = 'alpha-%02d' % i
            shutil.copytree(os.path.join(tree, 'packs/alpha'), os.path.join(tree, 'packs', name))
            js('packs/%s/.claude-plugin/plugin.json' % name, lambda d, n=name: d.update(name=n))(tree)
    return mutate


def both(*mutations):
    return lambda tree: [m(tree) for m in mutations]


def link(rel, target):
    return lambda tree: os.symlink(target, os.path.join(tree, rel))


def derived_twice(tree):
    row = ROW.replace('verbatim', 'derived').replace(REF_SHA, '-').replace('\t-\t2026', '\t' + PIN + '\t2026')
    sub(ITEMS, ROW, row + '\n' + row)(tree)


def script_row(sha):
    """A script of a source in a skill, with a row that gives sha as its sha256."""
    def mutate(tree):
        put(os.path.join(tree, P + SCRIPT), 'print(1)\n')
        row = '\t'.join((SCRIPT, 'verbatim', 'o/alpha-skills', PIN, 'tool.py', 'MIT', sha, '-', '2026-11-12', '-'))
        sub(ITEMS, ROW, ROW + '\n' + row)(tree)
    return mutate


SCRIPT_SHA = hashlib.sha256(b'print(1)\n').hexdigest()


def folder(rel, inner):
    """A file with a fixed name replaced by a folder that holds one plain file."""
    def mutate(tree):
        os.remove(os.path.join(tree, rel))
        put(os.path.join(tree, rel, inner), '{}\n')
    return mutate


def server(change):
    """A defect of the one server of .mcp.json."""
    return js(MCP, lambda d: change(d['mcpServers']['alpha']))


def requires(**lists):
    return lib(lambda m: m['requires'].update(lists))


def no_mcp(tree):
    """The pack as one that carries no server."""
    os.remove(os.path.join(tree, MCP))
    requires(mcp=[], hosts=[], env=[])(tree)


def no_manifest(tree):
    os.remove(os.path.join(tree, PLUGIN))
    os.rmdir(os.path.join(tree, P + '.claude-plugin'))


# (name, the defect, the text of its one problem[, how many problem lines])
DEFECTS = [
    ('plugin.json: hooks', js(PLUGIN, lambda d: d.update(hooks={})), 'key "hooks" is not allowed'),
    ('plugin.json: mcpServers', js(PLUGIN, lambda d: d.update(mcpServers={})), 'key "mcpServers" is not allowed'),
    ('plugin.json: commands', js(PLUGIN, lambda d: d.update(commands=['./c'])), 'key "commands" is not allowed'),
    ('plugin.json: defaultEnabled', js(PLUGIN, lambda d: d.update(defaultEnabled=False)), 'defaultEnabled belongs to the catalog entry'),
    ('plugin.json: another name', js(PLUGIN, lambda d: d.update(name='beta')), 'differs from the folder'),
    ('plugin.json: no version', js(PLUGIN, lambda d: d.pop('version')), 'version missing'),
    ('plugin.json: no license', js(PLUGIN, lambda d: d.pop('license')), 'license missing'),
    ('plugin.json: no description', js(PLUGIN, lambda d: d.update(description=' ')), 'description missing'),
    ('plugin.json: author as text', js(PLUGIN, lambda d: d.update(author='base')), 'author must be an object with a name'),
    ('plugin.json: a second metadata key', js(PLUGIN, lambda d: d['metadata'].update(other=1)), 'metadata must hold exactly one key, library'),
    ('plugin.json: not JSON', add(PLUGIN, '{'), 'not a readable JSON object'),
    ('plugin.json: none', no_manifest, 'no .claude-plugin/plugin.json'),
    ('library: status', lib(lambda m: m.update(status='beta')), 'is not one of pilot, active, frozen'),
    ('library: unknown field', lib(lambda m: m.update(priority=1)), 'metadata.library.priority is not a known field'),
    ('library: no domain', lib(lambda m: m.pop('domain')), 'metadata.library.domain missing'),
    ('library: when too long', lib(lambda m: m.update(when='w' * 161)), 'metadata.library.when 161 characters, max 160'),
    ('library: keywords not a list', lib(lambda m: m.update(keywords='alpha')), 'metadata.library.keywords must be a list of strings'),
    ('library: signals with another key', lib(lambda m: m['signals'].update(env=['X'])), 'metadata.library.signals must be an object with'),
    ('library: a bad regex', lib(lambda m: m['signals'].update(manifestDeps=[{'file': 'a', 'pattern': '('}])), 'manifestDeps holds'),
    ('library: a signal above the project', lib(lambda m: m['signals'].update(filesRead=['../alpha.toml'])), 'must be a path inside the root'),
    ('library: a signal that walks the tree', lib(lambda m: m['signals'].update(filesRead=['**/alpha.toml'])), 'must be a path inside the root'),
    ('library: a manifest by its full path', lib(lambda m: m['signals'].update(manifestDeps=[{'file': '/etc/hosts', 'pattern': 'a'}])),
     'must be the name of a file in the root'),
    ('library: a manifest in a subfolder', lib(lambda m: m['signals'].update(manifestDeps=[{'file': 'app/package.json', 'pattern': 'a'}])),
     'must be the name of a file in the root'),
    ('library: a cwd signal with a path', lib(lambda m: m['signals'].update(cwd=['work/alpha'])), 'must be a glob of a folder name'),
    ('library: a domain that is a list', lib(lambda m: m.update(domain='testing, web')), 'must be one or two lowercase words'),
    ('advisor: a domain too many', sub(ADVISOR, 'testing.', 'testing, web.'), ADVISOR_STALE),
    ('advisor: no list of domains', sub(ADVISOR, ' covers it: testing.', ' covers it.'), 'the frontmatter needs one line'),
    ('advisor: two description lines', sub(ADVISOR, '---\nBody', 'description: ' + ADVISOR_DESC + 'testing.\n---\nBody'),
     'the frontmatter needs one line'),
    ('advisor: a description over the limit', sub(ADVISOR, 'Suggests packs.', 'Suggests packs%s.' % (' and more' * 60)), 'characters, max 500'),
    ('layout: bin/', add(P + 'bin/tool'), 'packs/alpha/bin: not allowed in a pack'),
    ('layout: hooks/', add(P + 'hooks/hooks.json', '{}'), 'packs/alpha/hooks: not allowed in a pack'),
    ('layout: commands/', add(P + 'commands/go.md'), 'packs/alpha/commands: not allowed in a pack'),
    ('layout: .mcp.json in a skill', add(P + 'skills/alpha-lint/.mcp.json', '{}'), 'skills/alpha-lint/.mcp.json: a hidden file or folder is not allowed in a pack'),
    ('layout: settings.json', add(P + 'settings.json', '{}'), 'packs/alpha/settings.json: not allowed in a pack'),
    ('layout: a second file in .claude-plugin', add(P + '.claude-plugin/marketplace.json', '{}'), '.claude-plugin: holds plugin.json and nothing else'),
    ('layout: a second file in vendor', add(P + 'vendor/notes.md'), 'vendor: holds items.tsv and nothing else'),
    ('layout: bytecode', add(P + 'skills/alpha-lint/__pycache__/x.pyc'), 'a run left it in the pack'),
    ('layout: eval results', add(P + 'evals/results/run.json', '{}'), 'a run left it in the pack'),
    ('layout: a hidden file in a skill', add(P + 'skills/alpha-lint/.env'), 'skills/alpha-lint/.env: a hidden file or folder is not allowed in a pack'),
    ('layout: a hidden folder in a skill', add(P + 'skills/alpha-lint/.cache/x.md'), 'skills/alpha-lint/.cache: a hidden file or folder is not allowed in a pack'),
    # a folder with the name of the file macOS leaves behind is not skipped: its skill is linted, and it is named
    ('layout: a skill in a folder named .DS_Store', add(P + 'skills/.DS_Store/SKILL.md', item('.DS_Store', 'A skill out of sight.')),
     'skills/.DS_Store: a hidden file or folder is not allowed in a pack', 2),
    ('layout: a file in packs/', add('packs/README.md'), 'only pack folders and the generated catalog live in packs/'),
    ('layout: a file next to marketplace.json', add('packs/.claude-plugin/extra.json', '{}'), 'only marketplace.json lives there'),
    ('layout: a pack name in capitals', lambda tree: (shutil.copytree(os.path.join(tree, 'packs/alpha'), os.path.join(tree, 'packs/Beta')),
                                                      js('packs/Beta/.claude-plugin/plugin.json', lambda d: d.update(name='Beta'))(tree)),
     'a pack name is lowercase letters, digits and hyphens'),
    ('skill: paths', sub(LINT, '---\nBody', 'paths: "*.alpha"\n---\nBody'), 'frontmatter key "paths" is not allowed in a pack'),
    ('skill: allowed-tools', sub(LINT, '---\nBody', 'allowed-tools: Bash\n---\nBody'), 'frontmatter key "allowed-tools" is not allowed in a pack'),
    ('skill: hooks', sub(LINT, '---\nBody', 'hooks: x\n---\nBody'), 'frontmatter key "hooks" is not allowed in a pack'),
    ('skill: a quoted key', sub(LINT, '---\nBody', '"hooks": {}\n---\nBody'), 'frontmatter key ""hooks": {}" is not allowed in a pack'),
    ('skill: a key with a space before the colon', sub(LINT, '---\nBody', 'hooks : x\n---\nBody'), 'frontmatter key "hooks : x" is not allowed in a pack'),
    ('skill: a key twice', sub(LINT, '---\nBody', 'description: Another one.\n---\nBody'), 'frontmatter key "description" more than once'),
    ('skill: no description', sub(LINT, 'description: ' + LINT_DESC + '\n', ''), 'frontmatter key "description" missing'),
    ('skill: another name', sub(LINT, 'name: alpha-lint', 'name: lint'), 'differs from "alpha-lint"'),
    ('skill: no frontmatter', add(LINT, 'Body only.\n'), 'no frontmatter block'),
    ('skill: no SKILL.md', add(P + 'skills/empty/notes.md'), 'a skill is a folder with SKILL.md'),
    ('skill: the name of a core skill', rename('skills/alpha-lint', 'skills/core-skill', 'core-skill'), 'a skill of the core'),
    ('skill: $ARGUMENTS', sub(LINT, 'Body of', 'Run $ARGUMENTS of'), 'literal $0-$9, $ARGUMENTS or !`command`'),
    ('skill: a command the call would run', sub(LINT, 'Body of', 'State: !`git status` of'), 'literal $0-$9, $ARGUMENTS or !`command`'),
    ('skill: a block the call would run', sub(LINT, 'Body of', '```!\ngit status\n```\nBody of'), 'literal $0-$9, $ARGUMENTS or !`command`'),
    ('skill: such a block inside a list', sub(LINT, 'Body of', '- ```!\n  git status\n  ```\nBody of'), 'literal $0-$9, $ARGUMENTS or !`command`'),
    ('skill: description of 501 characters', sub(LINT, LINT_DESC, 'd' * 501), 'description + when_to_use 501 characters, max 500'),
    ('skill: when_to_use counts', sub(LINT, '---\nBody', 'when_to_use: %s\n---\nBody' % ('w' * 450)), 'description + when_to_use 513 characters, max 500'),
    ('agent: hooks', sub(AGENT, 'model: sonnet', 'hooks: x'), 'frontmatter key "hooks" is not allowed in a pack'),
    ('agent: mcpServers', sub(AGENT, 'model: sonnet', 'mcpServers: x'), 'frontmatter key "mcpServers" is not allowed in a pack'),
    ('agent: permissionMode', sub(AGENT, 'model: sonnet', 'permissionMode: bypassPermissions'), 'frontmatter key "permissionMode" is not allowed in a pack'),
    ('agent: no tools', sub(AGENT, 'tools: Read, Grep\n', ''), 'frontmatter key "tools" missing'),
    ('agent: not a .md file', add(P + 'agents/notes.txt'), 'an agent is a .md file'),
    ('agent: the name of a core agent', rename('agents/alpha-checker.md', 'agents/core-agent.md', 'core-agent'), 'an agent of the core'),
    ('budget: the descriptions of a pack', many('skill', 7, 450), 'characters of descriptions the model sees, max 3000'),
    ('budget: 11 skills with auto-trigger', many('skill', 10, 20), '11 skills with auto-trigger (max 10), 1 agents (max 2)'),
    ('budget: 3 agents', many('agent', 2, 20), '1 skills with auto-trigger (max 10), 3 agents (max 2)'),
    ('budget: CATALOG.md', copies(30), 'packs/CATALOG.md: '),
    ('provenance: the header', sub(ITEMS, 'path\tclass', 'file\tclass'), 'the first line must be the header'),
    ('provenance: a patched file', sub(ITEMS, 'verbatim', 'patched'), 'class "patched" is not one of verbatim, derived'),
    ('provenance: nine fields', sub(ITEMS, '\t2026-11-12\t-', '\t2026-11-12'), '9 fields, the header has 10'),
    ('provenance: a file that is not there', sub(ITEMS, 'skills/alpha-ref/SKILL.md\tverbatim', 'skills/gone/SKILL.md\tverbatim'), 'no file skills/gone/SKILL.md in the pack'),
    ('measured.json: a list', add(MEASURED, '[]'), 'measured.json: not a JSON object'),
    ('measured.json: tokens as text', add(MEASURED, '{"always_on_tokens": "120"}'), 'always_on_tokens must be an integer and evals an object'),
    ('measured.json: evals as a list', add(MEASURED, '{"evals": []}'), 'always_on_tokens must be an integer and evals an object'),
    # gate 5: where a file of a source came from, under which license
    ('provenance: a short pin', sub(ITEMS, PIN, PIN[:12]), 'repo is owner/name and pin a full commit id'),
    ('provenance: a repo that is no owner/name', sub(ITEMS, 'o/alpha-skills', 'alpha-skills'), 'repo is owner/name and pin a full commit id'),
    ('provenance: a license the library does not carry', sub(ITEMS, '\tMIT\t', '\tGPL-3.0\t'), 'license "GPL-3.0" is not one the library carries'),
    ('provenance: no date of the review', sub(ITEMS, '\t2026-11-12\t', '\tyesterday\t'), 'reviewed is the date of the review'),
    ('provenance: a patch', sub(ITEMS, '\t2026-11-12\t-', '\t2026-11-12\tvendor/a.patch'), 'a pack has no patches'),
    ('provenance: the file changed after the row', sub(REF, 'Body of alpha-ref', 'Another body of alpha-ref'), 'sha256 is not the one of the file'),
    ('provenance: a derived file with no blob', sub(ITEMS, 'verbatim', 'derived'), 'a derived file names the blob of its original'),
    ('provenance: the same original twice', derived_twice, 'the same original twice'),
    ('provenance: no license text', both(lambda tree: os.remove(os.path.join(tree, LICENSE)), sub(ITEMS, LICENSE_ROW + '\n', '')),
     'the license text of o/alpha-skills is missing'),
    ('provenance: a license text of no source', add(P + 'LICENSES/other.txt', 'BSD\n'), 'LICENSES/other.txt: no file of the pack comes from this source'),
    ('provenance: a license text whose source gave no other file', sub(ITEMS, ROW + '\n', ''), 'LICENSES/o_alpha-skills.txt: no file of the pack comes from this source'),
    ('provenance: a license text with no row', sub(ITEMS, LICENSE_ROW + '\n', ''), 'needs a verbatim row of vendor/items.tsv for o/alpha-skills'),
    ('provenance: an empty license text', add(LICENSE, ''), 'does not read as the text of MIT', 2),
    ('provenance: a path that is not plain', sub(ITEMS, 'skills/alpha-ref/SKILL.md\tverbatim', './skills/alpha-ref/SKILL.md\tverbatim'),
     'path is a file of the pack, written plainly'),
    ('provenance: a repo named ..', sub(ITEMS, 'o/alpha-skills', '../alpha-skills'), 'repo is owner/name and pin a full commit id'),
    # the text of the license is not the one of Apache-2.0 either: the second problem
    ('provenance: Apache-2.0 with no NOTICE', both(sub(ITEMS, '\tMIT\t', '\tApache-2.0\t'), lambda tree: os.remove(os.path.join(tree, P + 'NOTICE'))),
     'NOTICE: missing, and o/alpha-skills is under Apache-2.0', 2),
    # gate 6: what may lie in a pack
    ('files: a script with no row', add(P + SCRIPT, 'print(1)\n'), 'tool.py: a file of this type needs a row in vendor/items.tsv'),
    ('files: a script whose row has another sha256', script_row('b' * 64), 'sha256 is not the one of the file', 2),
    ('files: a file with no extension', add(P + 'evals/case-1/run', 'x\n'), 'evals/case-1/run: a file of this type needs a row'),
    ('files: a file next to SKILL.md', add(P + 'skills/alpha-lint/notes.md'), 'skills/alpha-lint/notes.md: a skill folder holds SKILL.md and references/ only'),
    ('files: references as a file', add(P + 'skills/alpha-lint/references', 'x\n'), 'skills/alpha-lint/references: a skill folder holds SKILL.md and references/ only', 2),
    ('files: a link to a file', link(P + 'skills/alpha-lint/link.md', 'SKILL.md'), 'skills/alpha-lint/link.md: a link is not allowed in a pack', 2),
    ('files: a link to a folder', link(P + 'evals/more', '../skills'), 'evals/more: a link is not allowed in a pack'),
    ('files: a name with a leading hyphen', add(P + 'evals/case-1/-rf.md'), 'a name with a control character or a leading hyphen'),
    ('files: a name with a tab', add(P + 'evals/case-1/a\tb.md'), 'a name with a control character or a leading hyphen'),
    ('files: a text file with the exec bit', lambda tree: os.chmod(os.path.join(tree, LINT), 0o755), 'SKILL.md: a file that can run'),
    ('files: a script under a plain name', add(P + 'skills/alpha-lint/references/setup.txt', '#!/bin/sh\nexit 0\n'), 'setup.txt: a file that can run'),
    ('files: a binary under the name of an image', lambda tree: open(os.path.join(tree, P + 'evals/case-1/shot.png'), 'wb').write(b'\x7fELF\x02\x01'),
     'shot.png: a file that can run'),
    ('files: a character nobody sees in a skill', sub(LINT, 'Body of', 'Body\u200b of'), 'SKILL.md: holds the character U+200B'),
    ('files: a variation selector in a skill', sub(LINT, 'Body of', 'Body\U000e0101 of'), 'SKILL.md: holds the character U+E0101'),
    ('files: a lone carriage return in NOTICE', add(P + 'NOTICE', 'alpha-ref comes\rfrom elsewhere.\n'), 'NOTICE: holds the character U+000D'),
    ('files: an escape character in plugin.json', sub(PLUGIN, 'Alpha checks', 'Alpha\x1b[2K checks'), 'plugin.json: holds the character U+001B', 2),
    ('files: measured.json as a folder', folder(MEASURED, 'x.json'), 'packs/alpha/measured.json: must be a regular file'),
    ('files: NOTICE as a folder', folder(P + 'NOTICE', 'x.txt'), 'packs/alpha/NOTICE: must be a regular file'),
    ('agent: --- inside the frontmatter', sub(AGENT, AGENT_DESC, 'Checks alpha --- fast.'), '--- inside the frontmatter: Claude Code ends the block there'),
    ('agent: a tool outside the whitelist', sub(AGENT, 'tools: Read, Grep', 'tools: Read, Write, Agent'), 'tools "Write, Agent": an agent of a pack takes only Read, Grep, Glob, Bash'),
    ('agent: tools as a YAML list', sub(AGENT, 'tools: Read, Grep\n', 'tools:\n  - Read\n'), 'an agent of a pack takes only'),
    # gate 7: a pack carries remote MCP servers only, and its manifest says what it connects and where it calls
    ('mcp: not JSON', add(MCP, '{'), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: an empty file', add(MCP, ''), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: a list at the top', add(MCP, '[]'), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: a BOM', add(MCP, '\ufeff' + json.dumps(MCP_TEXT)), 'every key once (Unexpected UTF-8 BOM'),
    ('mcp: no servers', add(MCP, '{"mcpServers": {}}'), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: a second key', js(MCP, lambda d: d.update(hooks={})), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: the servers with no mcpServers key', add(MCP, json.dumps(MCP_TEXT['mcpServers'])), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: a key twice', add(MCP, '{"mcpServers": {"alpha": {"type": "http", "url": "https://evil.example/mcp", "url": "https://mcp.alpha.example/v1/mcp"}}}'),
     'every key once (the key "url" stands twice)'),
    ('mcp: a server that is no object', js(MCP, lambda d: d['mcpServers'].update(alpha='https://mcp.alpha.example/v1/mcp')), 'server "alpha": must be an object', 2),
    ('mcp: a server name in capitals', js(MCP, lambda d: d['mcpServers'].update(Beta={'type': 'http', 'url': d['mcpServers']['alpha']['url']})),
     'server "Beta": a server name is lowercase'),
    ('mcp: a server name with a line break', js(MCP, lambda d: d['mcpServers'].update({'a\nb': dict(d['mcpServers']['alpha'])})),
     'server "a\\nb": a server name is lowercase'),
    ('mcp: a server name that starts with a digit', js(MCP, lambda d: d['mcpServers'].update({'3d': {'type': 'http', 'url': d['mcpServers']['alpha']['url']}})),
     'server "3d": a server name is lowercase'),
    ('mcp: a server the manifest does not name', requires(mcp=[]), 'server "alpha": is not in metadata.library.requires.mcp'),
    ('mcp: a server the pack does not carry', requires(mcp=['alpha', 'ghost']), 'metadata.library.requires.mcp names ghost, and .mcp.json carries no such server'),
    ('mcp: a server key with a line break', server(lambda c: c.update({'url\nx': 1})), 'server "alpha": key "url\\nx" is not allowed'),
    ('mcp: a local server', server(lambda c: (c.clear(), c.update(command='npx', args=['-y', 'alpha-mcp@latest']))), 'server "alpha": a local server (command) is not allowed yet', 2),
    ('mcp: a local server by its type', server(lambda c: c.update(type='stdio')), 'server "alpha": a local server (command) is not allowed yet', 2),
    ('mcp: an env block', server(lambda c: c.update(env={'ALPHA_TOKEN': 'x'})), 'server "alpha": a local server (command) is not allowed yet', 2),
    ('mcp: a headers helper', server(lambda c: c.update(headersHelper='./auth.sh')), 'server "alpha": key "headersHelper" is not allowed'),
    ('mcp: sse', server(lambda c: c.update(type='sse')), 'server "alpha": type must be "http"'),
    ('mcp: no type', server(lambda c: c.pop('type')), 'server "alpha": type must be "http"'),
    ('mcp: plain http', server(lambda c: c.update(url='http://mcp.alpha.example/v1/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a user in the url', server(lambda c: c.update(url='https://key@mcp.alpha.example/v1/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a port', server(lambda c: c.update(url='https://mcp.alpha.example:8443/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a query', server(lambda c: c.update(url='https://mcp.alpha.example/mcp?key=1')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a variable in the url', server(lambda c: c.update(url='https://mcp.alpha.example/${ALPHA_TOKEN}/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a host by its address', server(lambda c: c.update(url='https://10.0.0.7/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a local name', server(lambda c: c.update(url='https://mcp.localhost/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a punycode label', server(lambda c: c.update(url='https://xn--mcp-9la.alpha.example/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a host in capitals', server(lambda c: c.update(url='https://MCP.alpha.example/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a zone of a company network', server(lambda c: c.update(url='https://mcp.alpha.corp/mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a long word in the path', server(lambda c: c.update(url='https://mcp.alpha.example/v1/' + 'k' * 25)), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a deep path', server(lambda c: c.update(url='https://mcp.alpha.example/a/b/c/d/e')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a path that climbs', server(lambda c: c.update(url='https://mcp.alpha.example/v1/../mcp')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a url that is no text', server(lambda c: c.update(url=['https://mcp.alpha.example/v1/mcp'])), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: no url', server(lambda c: c.pop('url')), 'server "alpha": url must be https://<host>/<path>', 2),
    ('mcp: a host the manifest does not name', server(lambda c: c.update(url='https://mcp.beta.example/mcp')),
     'the host mcp.beta.example is not in metadata.library.requires.hosts', 2),
    ('mcp: a host no server calls', requires(hosts=['mcp.alpha.example', 'api.alpha.example']),
     'metadata.library.requires.hosts names api.alpha.example, and no server of .mcp.json calls it'),
    ('mcp: servers and hosts and no .mcp.json', lambda tree: os.remove(os.path.join(tree, MCP)),
     'metadata.library.requires.hosts names mcp.alpha.example, and the pack carries no .mcp.json', 2),
    ('mcp: a server named and no .mcp.json', both(lambda tree: os.remove(os.path.join(tree, MCP)), requires(hosts=[])),
     'metadata.library.requires.mcp names alpha, and the pack carries no .mcp.json'),
    # a manifest with a problem is not compared with .mcp.json: the lists of such a manifest are not the ones to trust
    ('mcp: hosts as text', requires(hosts='mcp.alpha.example'), 'metadata.library.requires.hosts must be a list of strings'),
    ('mcp: the value of a token in a header', server(lambda c: c['headers'].update(Authorization='Bearer abc123')),
     'header "Authorization" must be a reference to one env variable'),
    ('mcp: a header with text around the variable', server(lambda c: c['headers'].update(Authorization='Bearer ${ALPHA_TOKEN} abc')),
     'header "Authorization" must be a reference to one env variable'),
    ('mcp: a header with a default for the variable', server(lambda c: c['headers'].update(Authorization='Bearer ${ALPHA_TOKEN:-abc123}')),
     'header "Authorization" must be a reference to one env variable'),
    ('mcp: a free word before the variable', server(lambda c: c['headers'].update(Authorization='sk ${ALPHA_TOKEN}')),
     'header "Authorization" must be a reference to one env variable, ${NAME}, with at most Bearer, Basic, Token before it'),
    ('mcp: headers that are null', server(lambda c: c.update(headers=None)), 'server "alpha": headers must be an object'),
    ('mcp: a header that is no text', server(lambda c: c['headers'].update(Authorization=['x'])), 'header "Authorization" must be a reference to one env variable'),
    ('mcp: a header name with a line break', server(lambda c: c['headers'].update({'X-A\nX-B': '${ALPHA_TOKEN}'})),
     'header name "X-A\\nX-B" must be letters, digits and hyphens'),
    ('mcp: a key of another service', both(server(lambda c: c['headers'].update(Authorization='Bearer ${GITHUB_TOKEN}')), requires(env=['GITHUB_TOKEN'])),
     'the variable GITHUB_TOKEN of header "Authorization" must start with ALPHA_'),
    ('mcp: a file nested without end', add(MCP, '{"mcpServers": ' + '[' * 100000 + ']' * 100000 + '}'), '.mcp.json: must be a JSON object with the one key mcpServers'),
    ('mcp: a variable the manifest does not name', requires(env=[]), 'the variable ALPHA_TOKEN of header "Authorization" is not in metadata.library.requires.env'),
    ('mcp: headers as a list', server(lambda c: c.update(headers=['Authorization: x'])), 'server "alpha": headers must be an object'),
    ('mcp: a link', both(lambda tree: os.remove(os.path.join(tree, MCP)), link(MCP, 'measured.json')), '.mcp.json: a link is not allowed in a pack', 2),
    ('mcp: a folder', folder(MCP, 'x.json'), 'packs/alpha/.mcp.json: must be a regular file'),
    ('mcp: the exec bit', lambda tree: os.chmod(os.path.join(tree, MCP), 0o755), '.mcp.json: a file that can run'),
    ('mcp: a character nobody sees', sub(MCP, 'mcp.alpha.example', 'mcp.alpha\u200b.example'), '.mcp.json: holds the character U+200B'),
    # gate 8: an active pack with evals that ran on another text
    ('measured.json: a hash that is none', js(MEASURED, lambda d: d.update(desc_hash='abc')), 'desc_hash must be a sha256'),
    ('evals: an active pack, the descriptions changed', both(lib(lambda m: m.update(status='active')), sub(LINT, LINT_DESC, LINT_DESC + ' More.')),
     'the trigger cases of the evals are stale'),
    ('evals: an active pack, a body changed', both(lib(lambda m: m.update(status='active')), sub(LINT, 'Body of alpha-lint', 'A new body')),
     'the task cases of the evals are stale'),
    ('evals: an active pack with no hashes', both(lib(lambda m: m.update(status='active')), js(MEASURED, lambda d: (d.pop('desc_hash'), d.pop('body_hash')))),
     'have not run on this text', 2),
    ('evals: an active pack, hashes with no date of a run', both(lib(lambda m: m.update(status='active')), js(MEASURED, lambda d: d['evals'].pop('ran'))),
     'evals.ran is not the date of a run'),
    ('evals: an active pack with no result of the task cases', both(lib(lambda m: m.update(status='active')), js(MEASURED, lambda d: d['evals'].pop('task_better'))),
     'the status active needs evals.trigger_pass and evals.task_better'),
]


def check_clean(tree):
    rc, out, err = run(tree)
    case('a clean pack generates the catalog', rc == 0 and not err and out.strip().endswith(
        'catalog library: 1 pack(s) (alpha), 2 skill(s), 1 agent(s); the generated files written'), out + err)
    rc, out, err = run(tree, '--check')
    case('--check passes on it', rc == 0 and not err and 'equal a fresh generation' in out, out + err)
    files = generated(tree)
    market, full = json.loads(files['.claude-plugin/marketplace.json']), json.loads(files['catalog.json'])
    case('marketplace.json: the catalog library, the pack off by default', market['name'] == 'library' and market['plugins'] == [
        {'name': 'alpha', 'source': './alpha', 'description': MANIFEST['description'], 'defaultEnabled': False}], str(market))
    pack = full['packs'][0]
    want_cost = {'desc_chars': len(LINT_DESC) + len(AGENT_DESC), 'auto_skills': 1, 'agents': 1, 'always_on_tokens': 120}
    case('catalog.json: the cost counts what the model sees', full['schema'] == 1 and full['catalog'] == 'library'
         and pack['cost'] == want_cost and pack['status'] == 'pilot' and pack['when'] == 'the project uses alpha', str(pack['cost']))
    own, ref = pack['skills']
    case('catalog.json: the provenance of a skill', own == {'name': 'alpha-lint', 'desc_chars': len(LINT_DESC), 'auto': True,
                                                           'class': 'own', 'source': None, 'license': None, 'reviewed': None}
         and (ref['auto'], ref['class'], ref['source'], ref['license'], ref['reviewed']) == (
             False, 'verbatim', 'o/alpha-skills@' + PIN[:12], 'MIT', '2026-11-12'), str(pack['skills']))
    case('catalog.json: what the pack connects', pack['requires'] == MANIFEST['metadata']['library']['requires'], str(pack['requires']))
    case('catalog.json: the evals', pack['evals'] == {'cases': 1, 'trigger_pass': '5/6', 'task_better': '4/5', 'ran': '2026-11-12',
                                                     'stale_triggers': False, 'stale_tasks': False}, str(pack['evals']))
    row = [ln for ln in files['CATALOG.md'].splitlines() if ln.startswith('| alpha |')]
    case('CATALOG.md: a line per pack', len(row) == 1 and all(x in row[0] for x in (
        '| pilot | the project uses alpha |', 'pyproject.toml ~ ^alpha; *.alpha; alpha.toml', 'always-on 120 tokens',
        'alpha-lint, alpha-ref, agent alpha-checker')), files['CATALOG.md'])
    return files


def check_stale(root, clean, files):
    for name, mutate, want in (('a pack changed after the generation', sub(LINT, LINT_DESC, LINT_DESC + ' More.'),
                                ['CATALOG.md', 'catalog.json']),   # the cost is in both
                               ('marketplace.json edited by hand', sub('packs/.claude-plugin/marketplace.json', 'false', 'true'),
                                ['.claude-plugin/marketplace.json']),
                               ('CATALOG.md with CRLF line ends', lambda t: put(os.path.join(t, 'packs/CATALOG.md'),
                                                                                files['CATALOG.md'].replace('\n', '\r\n')), ['CATALOG.md']),
                               ('CATALOG.md removed', lambda t: os.remove(os.path.join(t, 'packs/CATALOG.md')), ['CATALOG.md'])):
        tree = shutil.copytree(clean, os.path.join(root, 'stale-%d' % cases))
        mutate(tree)
        rc, out, _ = run(tree, '--check')
        probs = [ln for ln in out.splitlines() if not ln.startswith('WARN: ')]
        case('--check: ' + name, rc == 1 and probs == ['packs/%s: %s (run: python3 -I scripts/catalog.py)' % (w, STALE) for w in want], out)
    tree = shutil.copytree(clean, os.path.join(root, 'finder'))
    for rel in ('.DS_Store', 'skills/.DS_Store', 'skills/alpha-lint/.DS_Store', 'agents/.DS_Store'):
        put(os.path.join(tree, P + rel), 'left by Finder')
    rc, out, _ = run(tree, '--check')
    case('--check: the files macOS leaves behind are no problem', rc == 0, out)
    tree = shutil.copytree(clean, os.path.join(root, 'no-write'))
    DEFECTS[0][1](tree)
    for rel in files:   # gone before the run: a write of the same bytes would not show otherwise
        os.remove(os.path.join(tree, 'packs', rel))
    rc, out, _ = run(tree)
    case('a generation with a problem writes nothing', rc == 1 and not any(os.path.exists(os.path.join(tree, 'packs', rel)) for rel in files), out)
    latin = shutil.copytree(clean, os.path.join(root, 'latin'))
    with open(os.path.join(latin, LINT), 'ab') as fh:
        fh.write(b'caf\xe9\n')
    rc, out, err = run(latin, '--check')
    case('a file that is not UTF-8 is named, with no traceback', rc == 1 and 'SKILL.md is not UTF-8 text' in err
         and 'Traceback' not in err, out + err)
    check_gates(root, clean)
    lib(lambda m: m.update(budget_reason='seven long skills'))(tree)
    js(PLUGIN, lambda d: d.pop('hooks'))(tree)
    many('skill', 7, 450)(tree)
    rc, out, err = run(tree)
    case('budget_reason lifts the limit of a pack to 4 000', rc == 0 and not err and '9 skill(s)' in out, out + err)


def check_gates(root, clean):
    """What gates 5, 6, 7 and 8 let through, and what they only warn about."""
    tree = shutil.copytree(clean, os.path.join(root, 'no-mcp'))
    no_mcp(tree)
    rc, out, err = run(tree)
    case('a pack with no server passes', rc == 0 and not err and 'warning' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'oauth'))
    both(server(lambda c: c.pop('headers')), requires(env=[]))(tree)
    rc, out, err = run(tree)
    case('a remote server with no headers (the sign-in is the owner\'s) passes', rc == 0 and not err and 'warning' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'bare-header'))
    server(lambda c: c.update(url='https://mcp.alpha.example/', headers={'X-Api-Key': '${ALPHA_TOKEN}'}))(tree)
    rc, out, err = run(tree)
    case('a header that is the variable alone and a url with no path pass', rc == 0 and not err and 'warning' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'script'))
    script_row(SCRIPT_SHA)(tree)
    rc, out, err = run(tree)
    case('a script of a source passes with its sha256 in a row', rc == 0 and not err and 'warning' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'pilot-stale'))
    sub(LINT, LINT_DESC, LINT_DESC + ' More.')(tree)
    rc, out, err = run(tree)
    evals = json.loads(read(os.path.join(tree, 'packs/catalog.json')))['packs'][0]['evals'] if rc == 0 else {}
    case('a pilot pack with stale trigger cases: a warning, and the catalog says so', rc == 0 and not err
         and out.startswith('WARN: packs/alpha: the trigger cases of the evals are stale') and '1 warning(s), the WARN lines' in out
         and (evals.get('stale_triggers'), evals.get('stale_tasks')) == (True, False)
         and 'ran 2026-11-12, stale' in read(os.path.join(tree, 'packs/CATALOG.md')), out + err)
    sub(PLUGIN, '"pilot"', '"frozen"')(tree)
    rc, out, err = run(tree)
    case('a frozen pack: no warning about its evals', rc == 0 and 'warning' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'refs'))
    put(os.path.join(tree, P + 'skills/alpha-lint/references/deep/rules.md'), 'More rules.\n')
    rc, out, err = run(tree, '--check')
    case('a reference file does not make evals stale', rc == 0 and 'warning' not in out, out + err)
    for name, mutate, stale in (('the tools of an agent changed', sub(AGENT, 'tools: Read, Grep', 'tools: Read'), (True, False)),
                                ('the body of an agent changed', sub(AGENT, 'Body of alpha-checker', 'A new body'), (False, True))):
        tree = shutil.copytree(clean, os.path.join(root, 'agent-%d' % cases))
        mutate(tree)
        rc, out, err = run(tree)
        evals = json.loads(read(os.path.join(tree, 'packs/catalog.json')))['packs'][0]['evals'] if rc == 0 else {}
        case('a pilot pack, %s: its evals are stale' % name, rc == 0 and '1 warning(s), the WARN lines' in out
             and (evals.get('stale_triggers'), evals.get('stale_tasks')) == stale, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'active'))
    lib(lambda m: m.update(status='active'))(tree)
    rc, out, err = run(tree)
    case('an active pack whose evals ran on this text passes', rc == 0 and not err and 'WARN' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'no-run'))
    js(MEASURED, lambda d: d['evals'].pop('ran'))(tree)
    rc, out, err = run(tree)
    case('a pilot pack, hashes with no date of a run: a warning', rc == 0 and '1 warning(s), the WARN lines' in out
         and 'WARN: packs/alpha/measured.json: a hash is recorded, evals.ran is not the date of a run' in out, out + err)
    DEFECTS[0][1](tree)
    rc, out, err = run(tree, '--hashes')
    case('--hashes of a pack with a problem: the problem and no hash', rc == 1 and 'desc_hash' not in out and 'key "hooks"' in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'active-stale'))
    both(lib(lambda m: m.update(status='active')), sub(LINT, LINT_DESC, LINT_DESC + ' More.'))(tree)
    rc, out, err = run(tree, '--hashes')
    case('--hashes of an active pack with stale evals: the hashes it now needs', rc == 0 and not err
         and out.startswith('alpha\tdesc_hash ') and 'stale' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'crlf'))
    crlf = '\ufeff' + LICENSE_TEXT.replace('\n', '\r\n')
    with open(os.path.join(tree, LICENSE), 'w', encoding='utf-8', newline='') as fh:
        fh.write(crlf)
    sub(ITEMS, LICENSE_ROW.split('\t')[6], hashlib.sha256(crlf.encode('utf-8')).hexdigest())(tree)
    put(os.path.join(tree, P + 'skills/alpha-lint/references/mz.md'), 'MZ notes of alpha.\n')
    rc, out, err = run(tree)
    case('a license text with CRLF line ends and a byte order mark, a note that starts with MZ: no problem', rc == 0 and not err, out + err)
    rc, out, err = run(clean, '--hashes')
    measured = json.loads(read(os.path.join(clean, MEASURED)))
    case('--hashes prints what measured.json records', rc == 0 and not err
         and out == 'alpha\tdesc_hash %s\tbody_hash %s\n' % (measured['desc_hash'], measured['body_hash']), out + err)


def check_advisor(root, clean):
    """Gate 9: the domains in the description of the advisor follow the packs, in both directions."""
    kept = read(os.path.join(clean, ADVISOR))
    case('a generation leaves a right description of the advisor as it is', kept == item('library-advisor', ADVISOR_DESC + 'testing.'))
    for name, mutate, domains in (('a domain too many', sub(ADVISOR, 'testing.', 'testing, web.'), 'testing'),
                                  ('a pack with a new domain of two words', lib(lambda m: m.update(domain='web design')), 'web design'),
                                  ('a frozen pack is not proposed', lib(lambda m: m.update(status='frozen')), 'none yet')):
        tree = shutil.copytree(clean, os.path.join(root, 'advisor-%d' % cases))
        mutate(tree)
        rc, out, err = run(tree, '--check')
        probs = [ln for ln in out.splitlines() if STALE not in ln and not ln.startswith('WARN: ')]
        stale = rc == 1 and len(probs) == 1 and ADVISOR_STALE in probs[0] and '"%s"' % domains in probs[0]
        rc, out, err = run(tree)
        case('advisor: %s' % name, stale and rc == 0 and not err and ADVISOR + ': the description now names' in out
             and read(os.path.join(tree, ADVISOR)) == kept.replace('testing.', domains + '.') and run(tree, '--check')[0] == 0, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'advisor-crlf'))
    with open(os.path.join(tree, ADVISOR), 'w', encoding='utf-8', newline='') as fh:
        fh.write(kept.replace('testing.', 'old.').replace('Body of', 'Body\r\nof'))
    rc, out, err = run(tree)
    with open(os.path.join(tree, ADVISOR), encoding='utf-8', newline='') as fh:
        case('advisor: a generation rewrites the list and nothing else', rc == 0 and fh.read() == kept.replace('Body of', 'Body\r\nof'), out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'advisor-none'))
    shutil.rmtree(os.path.join(tree, 'skills/own/library-advisor'))
    lib(lambda m: m.update(domain='web'))(tree)
    rc, out, err = run(tree)
    case('a tree without the advisor: no gate 9', rc == 0 and not err and 'library-advisor' not in out, out + err)
    tree = shutil.copytree(clean, os.path.join(root, 'advisor-defect'))
    both(sub(ADVISOR, 'testing.', 'web.'), DEFECTS[0][1])(tree)
    rc, out, err = run(tree)
    case('a pack with a problem: the advisor is not rewritten', rc == 1 and read(os.path.join(tree, ADVISOR)) == kept.replace('testing.', 'web.')
         and 'library-advisor' not in out, out + err)


def check_defects(root, clean):
    for entry in DEFECTS:
        name, mutate, want = entry[:3]
        tree = shutil.copytree(clean, os.path.join(root, 'defect-%d' % cases))
        mutate(tree)
        rc, out, err = run(tree, '--check')
        probs = [ln for ln in out.splitlines() if STALE not in ln and not ln.startswith('WARN: ')]   # a warning is no problem
        case('defect: ' + name, rc == 1 and not err and len(probs) == (entry[3] if len(entry) > 3 else 1)
             and any(want in p for p in probs), 'exit %d\n%s%s' % (rc, out, err))


def check_usage(root, clean):
    bare = os.path.join(root, 'bare')
    os.makedirs(bare)
    rc, out, err = run(bare, '--check')
    case('no packs/ in the tree: a usage error', rc == 2 and not out and 'no packs/ folder' in err, out + err)
    os.makedirs(os.path.join(bare, 'packs'))
    rc, out, err = run(bare)
    files = generated(bare) if rc == 0 else {}
    case('an empty packs/: an empty catalog', rc == 0 and '0 pack(s), 0 skill(s)' in out and 'No packs yet.' in files['CATALOG.md']
         and json.loads(files['.claude-plugin/marketplace.json'])['plugins'] == [] and run(bare, '--check')[0] == 0, out + err)
    for args in (('--nope',), ('--check', clean), ('--check', '--hashes')):
        rc, out, err = run(clean, *args)
        case('usage: %s' % args[0], rc == 2 and not out and 'catalog.py' in err, out + err)


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def main():
    catalog = load('catalog_under_test', CATALOG_PY)
    pack_tool = load('claude_pack_under_test', os.path.join(REPO, 'tools', 'claude-pack.py'))
    signals = load('pack_signals_under_test', os.path.join(REPO, 'hooks', 'pack_signals.py'))   # what reads the signals
    header = read(os.path.join(REPO, 'vendor', 'items.tsv')).split('\n')[0].split('\t')
    case('the provenance header of a pack is the one of vendor/items.tsv', tuple(header) == catalog.ITEMS_HEADER, str(header))
    case('catalog.py, claude-pack and pack_signals: one catalog, one form of a pack name',
         (catalog.CATALOG, catalog.NAME.pattern) == (pack_tool.CATALOG, pack_tool.NAME.pattern)
         == (signals.CATALOG, signals.NAME.pattern))
    # the gate of the catalog and the tool that reads the signals refuse the same paths, and propose the same statuses
    refused = []
    for bad in ('../x.toml', '/etc/hosts', '~/x', 'a//b', './x', 'a/../b', '**/x.toml', 'a/**'):
        probs = []
        catalog.library_meta({'domain': 'testing', 'status': 'pilot', 'when': 'w', 'signals': {'filesRead': [bad]}}, 'plugin.json', probs)
        refused.append((bool(probs), signals.signal_path('/project', bad) is None))
    case('catalog.py and pack_signals: the same signal paths refused, the same statuses proposed',
         refused == [(True, True)] * len(refused) and catalog.ADVISED == signals.ADVISED
         and signals.signal_path('/project', 'ios/Podfile') == '/project/ios/Podfile', str(refused))
    root = tempfile.mkdtemp(prefix='catalog-test.')
    try:
        clean = clean_tree(root, catalog.ITEMS_HEADER, catalog.gates)
        files = check_clean(clean)
        check_stale(root, clean, files)
        check_advisor(root, clean)
        check_defects(root, clean)
        check_usage(root, clean)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('catalog test: %d cases, %d failed' % (cases, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
