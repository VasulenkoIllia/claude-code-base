"""Checks of the optional tool claude-threads in scripts/install.sh, plan.sh and rollback.sh for
tests/install-drift-test.py (split off for size). Tags on top of v8 of its made-up base: t1 brings the command
(tools/claude-threads.py) and its package with the settings (tools/claude_threads), t2 changes only the settings,
t3 has the command without the package and t4 the package without the command: these two must not install. The
command and the package come as two plan items, a change of the settings is an item of the package alone, a live
settings file edited by hand is drift, and a rollback to a tag without the tool takes both away. The tool is removed
again after t4, so the tags of the later cases have none: they prove that such a tag still installs."""
import os

from install_pack_checks import changes, fact, kept, new, retire, update

COMMAND, PACKAGE = 'tools/claude-threads.py', 'tools/claude_threads'
LIVE_COMMAND, LIVE_RULES = 'bin/claude-threads', 'bin/claude_threads/rules.json'
ITEMS = ('BIN_DIR/claude-threads', 'BIN_DIR/claude_threads')


def threads_tags(t, repo):
    def tag(name):
        t.git(repo, 'add', '-A')
        t.git(repo, *t.USER, 'commit', '-q', '-m', name)
        t.git(repo, 'tag', name)

    def package(rules):
        t.write(os.path.join(repo, PACKAGE, '__init__.py'), '')
        t.write(os.path.join(repo, PACKAGE, 'rules.json'), rules)

    t.write(os.path.join(repo, COMMAND), 'print(1)\n')
    package('{"quiet_days": 7}\n')
    tag('t1')
    package('{"quiet_days": 5}\n')
    tag('t2')
    t.git(repo, 'rm', '-r', '-q', PACKAGE)
    tag('t3')
    package('{"quiet_days": 5}\n')
    t.git(repo, 'rm', '-q', COMMAND)
    tag('t4')
    t.git(repo, 'rm', '-r', '-q', '-f', PACKAGE)
    t.git(repo, *t.USER, 'commit', '-q', '-m', 'no claude-threads again')


def threads_cases(t, root, repo):
    threads_tags(t, repo)
    box = t.Box(root, repo, 'v8')

    def live(rel):
        return t.read_or_none(os.path.join(box.dir, rel))
    t.check('threads: the plan of the first tag with the tool is its two items', box, box.run('plan.sh', 't1'), 0, 'v8',
            has=[new(key) for key in ITEMS] + [changes(2)], wrote=False)
    t.check('threads: the tool installs', box, box.run('install.sh', 't1'), 0, 't1', has=('live = t1, drift 0',))
    fact(t, 'threads: the command and its settings are live', live(LIVE_COMMAND) == 'print(1)\n' and live(LIVE_RULES) == '{"quiet_days": 7}\n')
    t.check('threads: nothing to do after it', box, box.run('install.sh', 't1'), 0, 't1', has=('nothing to do',), wrote=False)
    t.check('threads: other settings are an item of the package alone', box, box.run('plan.sh', 't2'), 0, 't1',
            has=(update(ITEMS[1]), changes(1)), hasnt=(ITEMS[0],), wrote=False)
    t.check('threads: the same, install', box, box.run('install.sh', 't2'), 0, 't2', has=('live = t2, drift 0',))
    fact(t, 'threads: the new settings are live', live(LIVE_RULES) == '{"quiet_days": 5}\n')
    for ref, text in (('t3', 'tools/claude-threads.py needs its package'), ('t4', 'tools/claude_threads needs its command')):
        t.check('threads: the tag %s does not install' % ref, box, box.run('install.sh', ref), 1, 't2', has=(text,), wrote=False)
    t.write(os.path.join(box.dir, LIVE_RULES), '{"quiet_days": 700}\n')
    t.check('threads: live settings edited by hand are drift', box, box.run('plan.sh', 't1'), 3, 't2',
            has=(t.row('changed', 'BIN_DIR/claude_threads/rules.json'),))
    t.check('threads: a rollback to a tag without the tool takes it away, over the drift', box, box.run('rollback.sh', 'v8'), 0, 'v8',
            has=[retire(key) for key in ITEMS] + ['live = v8, drift 0'])
    left = [rel for rel in (LIVE_COMMAND, 'bin/claude_threads') if os.path.lexists(os.path.join(box.dir, rel))]
    fact(t, 'threads: nothing of the tool is live after the rollback, the edited file is in the snapshot',
         not left and kept(box, 'BIN_DIR/claude_threads/rules.json'), str(left))
