#!/usr/bin/env python3
"""project-doctor-pack-test: the packs column of scripts/project-doctor.sh on a made-up home and project folders,
offline.

With a catalog in CLAUDE_HOME the second table has the column `packs` and the flags name what to do: `PACK?<pack>` (a
file signal matches, the pack is off and was not refused), `PACK-UNREAD` (the settings of the project did not read:
"nothing to propose" is not said), `PACK-SKIPPED` (a signal file was not read); a pack that is on or set to false is
not proposed, and the summary counts the proposals. With no catalog (a home before the library) there is no column, no legend
and no count: the output has no word of the packs. Read-only: the tree of the projects is the same after the run.

Run (from the repo root): python3 -I tests/project-doctor-pack-test.py -> the last line "project-doctor pack test: N
cases, F failed"; exit 0 when none failed.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, 'scripts', 'project-doctor.sh')
LOCAL = os.path.join('.claude', 'settings.local.json')
WORDS = ('PACK', 'packs', 'library', 'claude-pack')   # what the report says of the packs, and only with a catalog
STAMP = re.compile(r'\A# project-doctor \d{4}-\d{2}-\d{2} \d{2}:\d{2} \| ')   # the header: the day and minute of the run
cases = failed = 0


def case(name, ok, detail=''):
    global cases, failed
    cases += 1
    if not ok:
        failed += 1
        print('FAIL %s%s' % (name, ': ' + str(detail)[-1500:] if detail else ''))


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(data if isinstance(data, str) else json.dumps(data))


def tree(folder):
    found = {}
    for base, dirs, names in os.walk(folder):
        for x in dirs + names:
            path = os.path.join(base, x)
            found[path] = os.readlink(path) if os.path.islink(path) else (
                open(path, 'rb').read() if os.path.isfile(path) else None)
    return found


def run(root, projects):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('GIT_', 'CLAUDE'))}
    env.update(HOME=os.path.join(root, 'home'), CLAUDE_HOME=os.path.join(root, 'home', '.claude'), PROJECTS_DIR=projects,
               VIS_CACHE=os.path.join(root, 'visibility.tsv'), GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    p = subprocess.run(['/bin/bash', SCRIPT, '--all'], env=env, capture_output=True, text=True, timeout=300,
                       stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr


def rows(out, title):
    """{folder: the cells of its row} of one table of the report."""
    part = out.split('# == %s' % title, 1)[1].split('\n#\n', 1)[0]
    lines = [ln.split() for ln in part.splitlines()[1:] if ln and not ln.startswith('#')]   # [0]: the rest of the title
    return lines[0], {r[0]: r for r in lines[1:]}


def first_table(out):
    """The report up to its second table, without the day and minute of the run in the header: the two runs that are
    compared can fall into two minutes. '' when the header has no such stamp: a new header format fails the case, and
    the comparison does not quietly depend on the clock again."""
    part = out.split('# == 2.', 1)[0]
    return STAMP.sub('# project-doctor | ', part, count=1) if STAMP.match(part) else ''


def main():
    root = os.path.realpath(tempfile.mkdtemp(prefix='project-doctor-pack-test.'))
    try:
        projects = os.path.join(root, 'work')
        catalog = os.path.join(root, 'home', '.claude', 'packs', 'catalog.json')
        for name in ('plain', 'match', 'on', 'refused', 'torn', 'linked'):
            os.makedirs(os.path.join(projects, name))
        for name in ('match', 'on', 'refused', 'torn'):
            put(os.path.join(projects, name, 'alpha.toml'), '')
        put(os.path.join(projects, 'on', LOCAL), {'enabledPlugins': {'alpha@library': True, 'beta@library': True}})
        put(os.path.join(projects, 'refused', LOCAL), {'enabledPlugins': {'alpha@library': False}})
        put(os.path.join(projects, 'torn', LOCAL), '{')
        os.symlink(os.path.join(projects, 'match', 'alpha.toml'), os.path.join(projects, 'linked', 'package.json'))
        before = tree(projects)
        rc, bare, err = run(root, projects)
        case('no catalog: the report has no word of the packs', rc == 0 and '== 3. flags' in bare and not any(w in bare for w in WORDS), (rc, bare, err))
        put(catalog, {'schema': 1, 'catalog': 'library', 'packs': [
            {'name': 'alpha', 'status': 'pilot', 'signals': {'filesRead': ['alpha.toml']}},
            {'name': 'beta', 'status': 'active', 'signals': {'manifestDeps': [{'file': 'package.json', 'pattern': 'three'}]}},
            {'name': 'gamma', 'status': 'pilot', 'signals': {}}]})
        rc, out, err = run(root, projects)
        head, second = rows(out, '2.') if rc == 0 and '# == 2.' in out else ([], {})
        col = head.index('packs') if 'packs' in head else -1
        got = {name: r[col] for name, r in second.items()} if col >= 0 else {}
        case('a catalog: the column packs', got == {'plain': '-', 'match': '-', 'on': 'alpha+beta', 'refused': '-', 'torn': '?',
                                                   'linked': '-'}, (rc, got, out, err))
        flags = {r[0]: r[1] for r in rows(out, '3.')[1].values()} if rc == 0 and '# == 3.' in out else {}
        packs = {name: sorted(f for f in cell.split(',') if f.startswith('PACK')) for name, cell in flags.items()}
        case('a catalog: the flags of the packs', {k: v for k, v in packs.items() if v} == {
            'match': ['PACK?alpha'], 'torn': ['PACK-UNREAD'], 'linked': ['PACK-SKIPPED']}, (packs, out[-1500:], err))
        case('a catalog: the legend and the count', 'PACK?<pack>' in out and 'PACK-UNREAD' in out and '; packs to propose: 1\n' in out, out[-900:])
        first = [first_table(out), first_table(bare)]
        case('the first table is the one without a catalog', len(first[0].splitlines()) > 6 and first[0] == first[1], (first, out[:120], bare[:120]))
        put(catalog, '{')
        rc, out, err = run(root, projects)
        flags = {r[0]: r[1] for r in rows(out, '3.')[1].values()} if rc == 0 and '# == 3.' in out else {}
        case('a catalog that does not read: PACK-ERR for every folder, nothing counted', len(flags) == 6 and all(
            'PACK-ERR' in f.split(',') for f in flags.values()) and '; packs to propose: 0\n' in out, (rc, flags, err))
        case('the projects are as they were', tree(projects) == before)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('project-doctor pack test: %d cases, %d failed' % (cases, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
