"""More cases of tests/claude-threads-test.py (split off for size): everything the tool must refuse. A record that
does not look as expected, records that as a whole do not look live, transcripts with no wrap_up call or no question
in any (exit 3, nothing printed to act on), a plan over max_archive (exit 4), a settings file that does not read
(exit 2)."""
import os
import shutil
import subprocess
import sys
import time

from claude_threads import settings

from claude_threads_cases import ASK, DAY, DROP, NO_ASK, TOOL, Box, check, model, owner


def drift_box(tmp, name, **rules):
    rules.setdefault('expected_keys', ['title'])
    box = Box(tmp, name, **rules)
    box.thread('anchor', 1), box.thread('quiet', 9), box.thread('other', 3)
    return box


DRIFTS = (
    ('time_text', {'lastActivityAt': 'yesterday'}), ('time_seconds', {'lastActivityAt': int(time.time())}),
    ('time_true', {'createdAt': True}), ('time_ahead', {'lastActivityAt': int((time.time() + 5 * DAY) * 1000)}),
    ('no_archived', {'isArchived': DROP}), ('archived_text', {'isArchived': 'no'}),
    ('other_id', {'sessionId': 'local_else'}), ('no_folder', {'cwd': DROP, 'originCwd': DROP}),
    ('folder_number', {'cwd': 7}), ('started_no_id', {'spawnedFrom': {'title': 'x'}}),
    ('started_text', {'spawnedFrom': 'local_anchor'}), ('pr_no_state', {'prs': [{'url': 'x'}]}),
    ('prs_object', {'prs': {'state': 'OPEN'}}), ('pinned_text', {'isStarred': 'yes'}),
    ('detached_number', {'lineageDetached': 1}), ('cron_text', {'cronMade': 'true'}),
    ('gone_text', {'transcriptUnavailable': 'yes'}),
)


def refused(name, box, text, args=('plan',)):
    code, out, err = box.run(*args)
    check('drift %s: exit 3, nothing on stdout' % name, code == 3 and out == '' and 'no plan, archive nothing' in err
          and text in err, (code, out, err))


def drift_case(tmp):
    for name, change in DRIFTS:
        box = drift_box(tmp, 'drift-' + name)
        box.thread('odd', 9, **change)
        refused(name, box, '1 of 4 records do not look as the rules expect')
        check('drift %s: the message names the file' % name, box.run('plan')[2].rstrip().endswith('the first: local_odd.json'))
    box = drift_box(tmp, 'drift-id')
    box.thread('bad id', 9)
    refused('an id with a space', box, 'sessionId has a character an id never had: 1); the first: local_bad id.json')
    box = drift_box(tmp, 'drift-id-end')
    box.thread('line\n', 9)
    refused('an id that ends with a line break', box, 'sessionId has a character an id never had: 1); the first: local_line .json')
    box = drift_box(tmp, 'drift-broken')
    box.write(os.path.join(box.app, 'account', 'org', 'local_half.json'), '{"sessionId": "local_half", ')
    box.write(os.path.join(box.app, 'account', 'org', 'local_list.json'), '[]')
    box.write(os.path.join(box.app, 'account', 'org', 'local_deep.json'), '[' * 100000)
    refused('a cut file, a list and a file too deep', box, '3 of 6 records')
    box = drift_box(tmp, 'drift-twice')
    box.thread('quiet', 9, org='second/org')
    refused('one sessionId in two folders', box, 'two records have one sessionId', ('plan', '--json'))
    refused('fewer records than min_records', drift_box(tmp, 'drift-few', min_records=4), 'only 3 records')
    refused('no folder of records', Box(tmp, 'drift-nothing'), 'no folder of session records')
    refused('a key gone from every record', drift_box(tmp, 'drift-key', expected_keys=['title', 'prs']), 'no record has the key prs')
    box = drift_box(tmp, 'drift-parents')
    box.thread('kid', 2, parent='nobody'), box.thread('kid2', 2, parent='nobody2')
    refused('no parent has a record', box, '2 threads name a parent and none')
    box = Box(tmp, 'drift-stale', expected_keys=['title'])
    box.thread('old', 3), box.thread('older', 9)
    refused('the newest record is older than stale_days', box, 'over stale_days 2')
    box = drift_box(tmp, 'drift-projects')
    shutil.rmtree(os.path.join(box.home, 'projects'))
    refused('no folder of transcripts', box, 'no folder of transcripts')
    box = drift_box(tmp, 'drift-wrap')
    for n in range(10):
        box.thread('plain%d' % n, 9, lines=[model(box.ago(9))])
    refused('ten transcripts and no wrap_up call', box, 'none of 10 transcripts has a wrap_up call')
    box.thread('plain0', 9, lines=[model(box.ago(9), NO_ASK)])
    code, out, err = box.run('plan')
    check('drift control: one wrap_up call among the ten and the plan is made', code == 0 and out.count('ARCHIVE local_plain') == 10, (code, err))
    box = drift_box(tmp, 'drift-ask')
    for n in range(10):
        box.thread('told%d' % n, 9, lines=[model(box.ago(9), NO_ASK)])
    refused('ten transcripts with wrap_up calls and no question', box, 'none of 10 transcripts with wrap_up calls has a question')
    box.thread('told0', 9, lines=[model(box.ago(9.5), ASK), owner(box.ago(9.2)), model(box.ago(9), NO_ASK)])
    code, out, err = box.run('plan')
    check('drift control: one answered question among the ten and the plan is made', code == 0 and out.count('ARCHIVE local_told') == 10, (code, err))
    box = drift_box(tmp, 'drift-none')
    code, out, err = box.run('plan')
    check('drift control: the box with no odd record plans', code == 0 and 'ARCHIVE local_quiet' in out, (code, out, err))


def limits_case(tmp):
    box = drift_box(tmp, 'large', max_archive=1)
    box.thread('quiet2', 12)
    code, out, err = box.run('plan')
    check('limits: over max_archive is exit 4 with the STOP line', code == 4 and '\nSTOP: 2 threads to archive is over max_archive 1' in out
          and out.count('ARCHIVE local_') == 2, (code, out, err))
    code, plan, err = box.plan()
    check('limits: too_large in --json', code == 4 and plan.get('too_large') is True, (code, err))
    box = drift_box(tmp, 'at-limit', max_archive=1)
    check('limits: exactly max_archive is exit 0', box.run('plan')[0] == 0)
    for name, change in (('unknown', {'quite_days': 7}), ('missing', {'quiet_days': DROP}), ('text', {'quiet_days': '7'}),
                         ('zero', {'max_archive': 0}), ('huge', {'max_archive': 10 ** 6}), ('tiny', {'quiet_days': 0.001}),
                         ('fraction', {'min_records': 1.5}), ('true', {'question_days': True}),
                         ('names', {'test_folder_words': 'canary'}), ('empty_name', {'temp_roots': ['']}),
                         ('slash', {'temp_roots': ['/']}), ('no_slash', {'temp_roots': ['/tmp']}),
                         ('short', {'test_folder_words': ['a']}), ('both', {'pr_closed_states': ['OPEN']}),
                         ('order', {'question_days': 3}), ('order2', {'project_days': 10})):
        box = drift_box(tmp, 'rules-' + name, **change)
        code, out, err = box.run('plan')
        check('limits: settings %s are refused with exit 2' % name, code == 2 and out == '' and err.startswith('claude-threads: '), (code, out, err))
    box = drift_box(tmp, 'rules-none')
    os.remove(box.rules)
    check('limits: no settings file is exit 2', box.run('rules')[0] == 2)
    conf = settings.load()
    check('limits: the shipped rules.json holds the numbers of the rules', (conf.quiet_days, conf.question_days, conf.project_days,
          conf.test_quiet_days, conf.max_archive) == (7, 14, 180, 1, 60) and conf.test_folder_prefixes == ('np-', 'stagep-'), conf)
    done = subprocess.run([sys.executable, '-I', TOOL, 'archive'], capture_output=True, text=True, timeout=60, check=False)
    check('limits: there is no command but plan and rules', done.returncode == 2, done.stderr[-200:])

