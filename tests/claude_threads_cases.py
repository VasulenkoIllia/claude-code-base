"""The cases of tests/claude-threads-test.py: made-up records and transcripts in a box, the tool run against them."""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'claude-threads.py')
sys.path.append(os.path.join(ROOT, 'tools'))
from claude_threads import settings, transcript  # noqa: E402

DAY, MINUTE = 86400.0, 60.0
WORK = '/Users/someone/work'
ALPHA, GAMMA, DELTA, EPS, ZETA = (WORK + '/' + n for n in ('alpha', 'gamma', 'delta', 'eps', 'zeta'))
DROP = object()
CHECKS, FAILS = [0], []
WRAP = 'mcp__ccd_turn__wrap_up'
ASK, NO_ASK = (WRAP, {'recap': 'r', 'ask': 'Commit?'}), (WRAP, {'recap': 'r'})


def check(name, ok, detail=''):
    CHECKS[0] += 1
    if not ok:
        FAILS.append('%s %s' % (name, str(detail)[:500]))


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')


def model(ts, *tools):
    """An assistant line with tool calls (name, input) or (name, input, id); with none, a line of text."""
    content = [{'type': 'tool_use', 'id': t[2] if len(t) > 2 else 'tool', 'name': t[0], 'input': t[1]} for t in tools]
    return {'type': 'assistant', 'timestamp': iso(ts),
            'message': {'role': 'assistant', 'content': content or [{'type': 'text', 'text': 'done'}]}}


def owner(ts, kind='human'):
    return {'type': 'user', 'timestamp': iso(ts), 'origin': {'kind': kind}, 'message': {'role': 'user', 'content': 'go on'}}


def result(ts, tool_id):
    return {'type': 'user', 'timestamp': iso(ts), 'message': {
        'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': tool_id, 'content': 'ok'}]}}


class Box:
    """One sandbox: its own records, transcripts and settings file (the shipped one with min_records 1 and `rules`)."""

    def __init__(self, tmp, name, **rules):
        self.app, self.home = os.path.join(tmp, name, 'app'), os.path.join(tmp, name, 'home')
        self.rules, self.now = os.path.join(tmp, name, 'rules.json'), time.time()
        os.makedirs(os.path.join(self.home, 'projects', 'made-up'))
        with open(settings.DEFAULT_PATH, encoding='utf-8') as fh:
            conf = json.load(fh)
        conf.update(min_records=1)
        conf.update(rules)
        self.write(self.rules, json.dumps({k: v for k, v in conf.items() if v is not DROP}))

    @staticmethod
    def write(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def ago(self, days=0.0, minutes=0.0):
        return self.now - days * DAY - minutes * MINUTE

    def path(self, name, folder='made-up'):
        return os.path.join(self.home, 'projects', folder, 'cli-%s.jsonl' % name)

    def thread(self, name, days=0.0, minutes=0.0, folder=ALPHA, parent=None, org='account/org', lines=None, **extra):
        """A record of the thread local_<name> that last moved `days` and `minutes` ago; with `lines`, its transcript
        (and the record names it); with none, the record says the transcript is gone, as the app's records do."""
        last = self.ago(days, minutes)
        rec = {'sessionId': 'local_' + name, 'title': name, 'cwd': folder, 'originCwd': folder, 'isArchived': False,
               'createdAt': int((last - 3600) * 1000), 'lastActivityAt': int(last * 1000)}
        if parent:
            rec['spawnedFrom'] = {'sessionId': 'local_' + parent, 'title': parent}
        if lines is None:
            rec['transcriptUnavailable'] = True
        else:
            rec['cliSessionId'] = 'cli-' + name
            self.lines(name, *lines)
        rec.update(extra)
        text = json.dumps({k: v for k, v in rec.items() if v is not DROP})
        self.write(os.path.join(self.app, org, 'local_%s.json' % name), text)

    def lines(self, name, *entries, folder='made-up'):
        """A transcript: dicts as compact JSON lines, text as it is."""
        text = ''.join((e if isinstance(e, str) else json.dumps(e, separators=(',', ':'))) + '\n' for e in entries)
        self.write(self.path(name, folder), text)

    def run(self, *args):
        done = subprocess.run([sys.executable, '-I', TOOL, *args, '--app-dir', self.app, '--claude-home', self.home,
                               '--rules', self.rules], capture_output=True, text=True, timeout=60, check=False)
        return done.returncode, done.stdout, done.stderr

    def plan(self):
        code, out, err = self.run('plan', '--json')
        try:
            return code, json.loads(out), err
        except ValueError:
            return code, {}, err + out


def names(rows):
    return sorted(row['sid'][len('local_'):] for row in rows)


def fill_main(box):
    """The threads of the main case; what each one checks is said in EXPECT_* below."""
    t = box.thread
    t('anchor', 1)
    t('quiet', 9, title='line one\nline two \x07' + 'x' * 100)
    t('pinned', 30, isStarred=True)
    t('working', minutes=10)
    t('pr_open', 30, prs=[{'state': 'MERGED'}, {'state': 'OPEN'}])
    t('pr_merged', 30, prs=[{'state': 'MERGED'}])
    t('pr_odd', 30, prs=[{'state': 'DRAFT'}])
    t('q_open', 9, lines=[model(box.ago(9), ASK)])
    t('q_answered', 9, lines=[model(box.ago(9.2), ASK), owner(box.ago(9.1)), model(box.ago(9), NO_ASK)])
    t('q_typed', 9, lines=[model(box.ago(9.1), ASK), owner(box.ago(9))])
    t('q_machine', 9, lines=[model(box.ago(9.1), ASK), owner(box.ago(9), 'task-notification')])
    t('q_card', 9, lines=[model(box.ago(9), ASK)])
    t('q_card_kid', 8, parent='q_card', createdAt=int((box.ago(9) + 60) * 1000))
    # a nested thread answers the question when it was started after it or up to question_card_seconds before it
    t('q_kid_old', 9, lines=[model(box.ago(9), ASK)])
    t('q_kid_old_kid', 8, parent='q_kid_old', createdAt=int(box.ago(10) * 1000))
    t('q_kid_near', 9, lines=[model(box.ago(9), ASK)])
    t('q_kid_near_kid', 8, parent='q_kid_near', createdAt=int((box.ago(9) - 100) * 1000))
    t('q_old', 15, lines=[model(box.ago(15), ASK)])
    t('quiz_open', 8, lines=[model(box.ago(8), ('AskUserQuestion', {}, 'quiz'))])
    t('quiz_done', 8, lines=[model(box.ago(8.1), ('AskUserQuestion', {}, 'quiz')), result(box.ago(8), 'quiz')])
    # a transcript the rules cannot trust keeps its thread for question_days, unless another rule keeps it anyway
    t('later', 8, lines=['{"type":"user", cut short', model(box.ago(1))])
    t('half', 9, lines=['{"type":"user", cut short', model(box.ago(9), NO_ASK)])
    t('future', 9, lines=[model(box.ago(-10)), model(box.ago(9), NO_ASK)])
    t('garbage', 9, lines=['not json', '{"type":"user"}'])
    t('garbage_old', 20, lines=['not json', '{"type":"user"}'])
    # no transcript and no word of the app that it is gone: kept the same way, with a name in the record or without
    t('no_file', 9, cliSessionId='cli-no_file', transcriptUnavailable=DROP)
    t('no_name', 9, transcriptUnavailable=DROP), t('no_name_old', 20, transcriptUnavailable=False)
    t('tr_gone', 9, cliSessionId='cli-tr_gone')
    t('root', 20), t('mid', 20, parent='root'), t('leaf', 1, parent='mid'), t('low', 9, parent='leaf')
    t('r2', 20), t('detached', 1, parent='r2', lineageDetached=True)
    t('x', 10), t('y', 9, parent='x')
    t('archived_fresh', 2, isArchived=True), t('archived_old', 30, isArchived=True)
    t('wt_parent', 10), t('wt', 10, parent='wt_parent', cwd=ALPHA + '/.claude/worktrees/feature')
    # the root of a tree with a kept thread stays by rule 6, so a thread is held only in the middle of a chain: `top`
    t('top', 20)
    t('wt_parent2', 10, parent='top'), t('wt_live', 1, parent='wt_parent2', worktreePath=WORK + '/elsewhere')
    wake = 'ScheduleWakeup'
    t('loop_parent', 10, parent='top')
    t('loop', minutes=30, parent='loop_parent', lines=[model(box.ago(minutes=30), (wake, {'delaySeconds': 3600}))])
    t('odd_delay_parent', 10, parent='top')
    t('odd_delay', minutes=30, parent='odd_delay_parent', lines=[model(box.ago(minutes=30), (wake, {'delaySeconds': 'soon'}))])
    t('stopped_parent', 10, parent='top')
    t('stopped', minutes=30, parent='stopped_parent', lines=[model(box.ago(minutes=31), (wake, {'delaySeconds': 3600})),
                                                             model(box.ago(minutes=30), (wake, {'stop': True}))])
    t('missed_parent', 10, parent='top')
    t('missed', minutes=100, parent='missed_parent', lines=[model(box.ago(minutes=100), (wake, {'delaySeconds': 600}))])
    # due 10 minutes ago is inside wake_grace_minutes (15), due 20 minutes ago is not
    t('grace_in_parent', 10, parent='top')
    t('grace_in', minutes=25, parent='grace_in_parent', lines=[model(box.ago(minutes=25), (wake, {'delaySeconds': 900}))])
    t('grace_out_parent', 10, parent='top')
    t('grace_out', minutes=35, parent='grace_out_parent', lines=[model(box.ago(minutes=35), (wake, {'delaySeconds': 900}))])
    # the record of the app is 100 minutes old, the transcript asked for a wake-up 20 minutes ago
    t('late_rec_parent', 10, parent='top')
    t('late_rec', minutes=100, parent='late_rec_parent', lines=[model(box.ago(minutes=20), (wake, {'delaySeconds': 3600}))])
    t('cron_parent', 10, parent='top'), t('cron', 2, parent='cron_parent', cronMade=True)
    t('cron_dead_parent', 12, parent='top'), t('cron_dead', 9, parent='cron_dead_parent', cronMade=True)
    t('loop_a', 10, parent='loop_b'), t('loop_b', 10, parent='loop_a')
    t('self_parent', 10, parent='self_parent'), t('orphan', 10, parent='nobody')
    t('nulls', 20, spawnedFrom=None, prs=None, isStarred=None, cronMade=None, worktreePath=None, title=None,
      cliSessionId=None, transcriptUnavailable=None)
    t('g30', 30, folder=GAMMA), t('g40', 40, folder=GAMMA)
    t('d200', 200, folder=DELTA)
    t('e20', 20, folder=EPS, isArchived=True), t('e25', 25, folder=EPS, isArchived=True)
    t('z_repo', 30, folder=ZETA)
    t('z_wt', 20, folder=ZETA + '/.claude/worktrees/a')
    t('tmp_old', 2, folder='/private/tmp/sandbox/proj'), t('tmp_new', 0.5, folder='/private/tmp/sandbox/proj')
    t('np', 3, folder=WORK + '/np-demo'), t('np_q', 3, folder=WORK + '/np-demo', lines=[model(box.ago(3), ASK)])
    t('can_root', 3, folder=WORK + '/my-canary-run'), t('can_kid', 0.5, folder=WORK + '/my-canary-run', parent='can_root')
    t('evil', 9, folder=EVIL), t('evil_new', 8, folder=EVIL)


EVIL = WORK + '/line\nARCHIVE local_anchor | x'      # a folder name must not become a line of the plan
UNREAD = '4 transcript did not read whole'
EXPECT_KEEP = {
    'anchor': '3 moved', 'pinned': '0 pinned', 'working': '1 working', 'pr_open': '2 open PR', 'pr_odd': '2 PR in a state',
    'q_open': '4 open question', 'q_machine': '4 open question', 'quiz_open': '4 open question',
    'q_kid_old': '4 open question',
    'later': '3 moved', 'half': UNREAD, 'future': UNREAD, 'garbage': UNREAD, 'no_file': UNREAD, 'no_name': UNREAD,
    'root': '6 root', 'top': '6 root', 'leaf': '3 moved', 'detached': '3 moved', 'archived_fresh': '3 moved',
    'wt_live': '3 moved', 'loop': '1 working', 'odd_delay': '1 working', 'stopped': '1 working', 'missed': '3 moved',
    'grace_in': '1 working', 'grace_out': '1 working', 'late_rec': '1 working',
    'cron': '3 moved', 'g30': '5 newest', 'e20': '5 newest', 'z_wt': '5 newest', 'tmp_new': '3 test folder',
    'can_kid': '3 test folder', 'evil_new': '5 newest'}
EXPECT_CALLS = ['quiet', 'pr_merged', 'q_answered', 'q_typed', 'q_card', 'q_old', 'quiz_done', 'garbage_old', 'tr_gone',
                'no_name_old',
                'q_kid_old_kid', 'q_kid_near', 'mid', 'r2', 'x', 'stopped_parent', 'missed_parent', 'grace_out_parent',
                'cron_dead_parent', 'self_parent', 'orphan', 'nulls', 'g40', 'd200', 'z_repo', 'tmp_old', 'np', 'np_q',
                'can_root', 'evil']
EXPECT_NESTED = ['q_card_kid', 'q_kid_near_kid', 'low', 'y', 'cron_dead']
WAITS = 'a nested thread waits for a wake-up'
EXPECT_HELD = {'wt': 'has a worktree', 'wt_parent': 'a nested thread has a worktree',
               'wt_parent2': 'a nested thread has a worktree', 'loop_parent': WAITS, 'odd_delay_parent': WAITS,
               'grace_in_parent': WAITS, 'late_rec_parent': WAITS, 'cron_parent': WAITS}
TOTAL, ARCHIVED = 82, 4


def main_case(tmp):
    box = Box(tmp, 'main')
    fill_main(box)
    code, plan, err = box.plan()
    check('main: exit 0', code == 0, err)
    keep = {sid[len('local_'):]: rule for sid, rule in plan.get('keep', {}).items()}
    for name, rule in EXPECT_KEEP.items():
        check('main: %s stays by "%s"' % (name, rule), keep.get(name, '').startswith(rule), keep.get(name))
    check('main: nobody else stays', sorted(keep) == sorted(EXPECT_KEEP), sorted(set(keep) ^ set(EXPECT_KEEP)))
    loop = [n for n in names(plan.get('calls', [])) if n.startswith('loop_')]
    check('main: a loop of two records gives one call', len(loop) == 1, loop)
    check('main: calls', names(plan.get('calls', [])) == sorted(EXPECT_CALLS + loop), names(plan.get('calls', [])))
    other = ['loop_b' if loop == ['loop_a'] else 'loop_a']
    check('main: nested', names(plan.get('nested', [])) == sorted(EXPECT_NESTED + other), names(plan.get('nested', [])))
    check('main: back', names(plan.get('back', [])) == ['archived_fresh', 'e20'], names(plan.get('back', [])))
    held = {row['sid'][len('local_'):]: row['reason'] for row in plan.get('held', [])}
    check('main: held', sorted(held) == sorted(EXPECT_HELD) and all(held[n].endswith(why) for n, why in EXPECT_HELD.items()), held)
    check('main: aged is the question past 14 days only', names(plan.get('aged', [])) == ['q_old'], plan.get('aged'))
    reasons = {row['sid'][len('local_'):]: row['reason'] for row in plan.get('calls', [])}
    check('main: the reason of q_old names its question', 'question of 15.0 d ago is past 14 d' in reasons.get('q_old', ''), reasons.get('q_old'))
    check('main: a test folder is named in the reason, its question is not',
          reasons.get('np_q', '').endswith('test folder') and 'test folder' in reasons.get('tmp_old', ''), reasons.get('np_q'))
    warnings = ' / '.join(plan.get('warnings', []))
    check('main: warning of the unknown PR state', 'DRAFT' in warnings and 'MERGED' not in warnings, warnings)
    check('main: warning of the nine transcripts missing or not to be trusted, with their threads', 'not to be trusted: 9 (local_future, '
          'local_garbage, local_garbage_old, local_half, local_later, ...)' in warnings, warnings)
    check('main: warning of the three lines', 'no time to go by: 3' in warnings, warnings)
    check('main: warning of the two loops and of the parent with no record', '2 link(s) cut' in warnings
          and 'parent has no record: 1,' in warnings, warnings)
    check('main: counts', (plan.get('total'), plan.get('archived'), plan.get('too_large')) == (TOTAL, ARCHIVED, False),
          (plan.get('total'), plan.get('archived'), plan.get('too_large')))


def text_case(tmp):
    box = Box(tmp, 'text')
    fill_main(box)
    code, out, err = box.run('plan')
    lines = out.splitlines()
    check('text: exit 0', code == 0, err)
    check('text: the header counts', len(lines) > 4 and lines[1].startswith('threads 82: in the sidebar 78, archived 4; after the pass 43 ')
          and lines[2].startswith('the rules keep 35: 0 pinned by the owner 1 | 1 working now 7 | ')
          and lines[3] == 'to archive 37 (calls 31), to bring back 2, held 8', lines[:4])
    evil = [line for line in lines if line.startswith('ARCHIVE local_evil |')]
    check('text: a folder name with a line break and a bar stays inside its own line', len(evil) == 1
          and evil[0].split(' | ')[1] == 'line ARCHIVE local_anchor / x' and not any(line.startswith('ARCHIVE local_anchor') for line in lines), evil)
    labels = ('ARCHIVE ', 'NESTED  ', 'BACK    ', 'HELD    ', 'AGED    ', 'WARN ')
    check('text: every line after the header has a known label', all(line.startswith(labels) for line in lines[4:]),
          [line for line in lines[4:] if not line.startswith(labels)][:3])
    quiet = [line for line in lines if line.startswith('ARCHIVE local_quiet |')]
    check('text: a title is one line of printable text, cut', len(quiet) == 1 and quiet[0].split(' | ')[1:3] == ['alpha', 'quiet 9.0 d']
          and quiet[0].endswith('line one line two ' + 'x' * 42), quiet)
    check('text: a held thread has no ARCHIVE line', not any(line.startswith('ARCHIVE local_wt') for line in lines))
    code, out, err = box.run('rules')
    check('text: rules prints the settings', code == 0 and '  quiet_days: 7' in out and 'test_folder_prefixes: np-, stagep-' in out
          and '  transcript_tail_bytes: 3000000' in out, out + err)


def tail_case(tmp):
    box = Box(tmp, 'tail')

    def tail(name, *entries, size=10 ** 6):
        box.lines(name, *entries)
        return transcript.read_tail(box.path(name), size, box.now)
    ask = model(box.ago(9), (WRAP, {'ask': 'Push?'}))
    cut = tail('cut', {'type': 'user', 'filler': 'user ' * 300}, ask, size=400)
    check('tail: a first line cut by the tail is not a broken line', cut.broken == 0 and cut.question is not None
          and (cut.wraps, cut.asks) == (1, 1), cut)
    spaced = tail('spaced', json.dumps(ask))
    check('tail: a line with spaces after the colons reads the same', spaced.question == cut.question, spaced)
    empty = tail('empty_ask', model(box.ago(9), (WRAP, {'ask': '  '})))
    check('tail: an empty ask is no question', empty.question is None and empty.wake_due is None
          and (empty.wraps, empty.asks) == (1, 0), empty)
    both = tail('both', ask, owner(box.ago(8)), model(box.ago(7), NO_ASK))
    check('tail: an earlier question counts in asks when the last wrap_up has none', both.question is None
          and (both.wraps, both.asks) == (2, 1), both)
    order = tail('order', model(box.ago(2)), model(box.ago(5)))
    check('tail: last is the latest time, not the last line', abs(order.last - box.ago(2)) < 1, order)
    odd = tail('odd', model(box.ago(1), ('AskUserQuestion', {}, ['a list'])), {'type': 'user', 'timestamp': iso(box.ago(1)),
               'message': {'content': [{'type': 'tool_result', 'tool_use_id': {'an': 'object'}}]}})
    check('tail: an id that is no text does not stop the tool, the quiz stays open', odd.question is not None, odd)
    bad = tail('bad', {'type': 'assistant', 'timestamp': '2026-11-01T10:00:00', 'message': {}}, {'type': 'assistant'},
               model(box.ago(-3)), '{"type":"assistant"' + '[' * 100000, model(box.ago(4)))
    check('tail: no zone, no time, a time ahead and a line too deep are four broken lines', bad.broken == 4 and abs(bad.last - box.ago(4)) < 1, bad)
    for delay, due in ((600, 600), ('soon', 3600), (True, 3600), (-5, 3600), (99999, 3600), (None, 3600)):
        got = tail('wake', model(box.ago(minutes=5), ('ScheduleWakeup', {'delaySeconds': delay})))
        check('tail: a delay %r is due in %d s' % (delay, due), abs(got.wake_due - box.ago(minutes=5) - due) < 1, got)
    box.lines('naive', {'type': 'assistant', 'timestamp': '2026-11-01T10:00:00', 'message': {}})
    for name in ('naive', 'missing'):
        try:
            transcript.read_tail(box.path(name), 10 ** 6, box.now)
            check('tail: %s raises TranscriptError' % name, False)
        except transcript.TranscriptError:
            check('tail: %s raises TranscriptError' % name, True)
    for name, newer, older in (('twice', 'a-worktree', 'made-up'), ('twice2', 'made-up', 'a-worktree')):
        box.lines(name, model(box.ago(1)), folder=newer)      # both orders: the listing of the folders has its own
        box.lines(name, ask, folder=older)
        os.utime(box.path(name, older), (box.ago(5), box.ago(5)))
    found = transcript.find_transcripts(box.home)
    check('tail: of two transcripts of one name the one written last is taken', found.get('cli-twice') == box.path('twice', 'a-worktree')
          and found.get('cli-twice2') == box.path('twice2', 'made-up'), (found.get('cli-twice'), found.get('cli-twice2')))


def snapshot(folder):
    state = {}
    for base, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(base, name)
            with open(path, 'rb') as fh:
                state[path] = (hashlib.sha256(fh.read()).hexdigest(), os.stat(path).st_mtime_ns)
    return state


def readonly_case(tmp):
    box = Box(tmp, 'readonly')
    fill_main(box)
    before = snapshot(os.path.dirname(box.app))
    for args in (('plan',), ('plan', '--json'), ('rules',)):
        box.run(*args)
    check('readonly: no file of the box is added, removed or changed', snapshot(os.path.dirname(box.app)) == before)
    check('readonly: no __pycache__ under tools/', not any('__pycache__' in dirs for _b, dirs, _f in os.walk(os.path.join(ROOT, 'tools'))))
