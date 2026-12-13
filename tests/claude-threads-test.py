#!/usr/bin/env -S python3 -I
"""Offline test of claude-threads (tools/claude-threads.py): the plan of the daily pass over the threads of the app.

Everything runs in a temp folder, deleted afterwards: made-up session records (<box>/app/<account>/<org>/local_*.json)
and made-up transcripts (<box>/home/projects/*/cli-*.jsonl), the tool pointed at them with --app-dir, --claude-home and
--rules. No live folder is read. The cases are in tests/claude_threads_cases.py and tests/claude_threads_drift.py:
  main      every rule on one set of threads: who stays and by which rule, the calls, the nested threads, what comes
            back, what is held (a worktree, a wake-up), the question that got too old, the warnings
  text      the lines of the plan: the header counts, the labels, a title and a folder name kept inside one line
  tail      the end of a transcript: a cut first line, lines not to be trusted, the delay of a wake-up, two files
  drift     one record that does not look as expected (a missing field, another type, a time in seconds, a file not
            named after its sessionId, a broken file), records that as a whole do not look live (too few, a key gone
            from all, no parent with a record, the newest too old), no folder, no wrap_up call in ten transcripts:
            exit 3, nothing printed to act on
  limits    more threads to archive than max_archive: exit 4 and the STOP line; the settings file: an unknown or
            missing key, a wrong type, a number out of bounds; the shipped rules.json
  readonly  a run changes no file of the box and leaves no __pycache__ under tools/
Run: python3 -I tests/claude-threads-test.py (verify.sh). Exit 0 = all checks passed.
"""
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(ROOT, 'tools'))
sys.path.append(os.path.join(ROOT, 'tests'))
import claude_threads_cases as cases  # noqa: E402
import claude_threads_drift as drift  # noqa: E402


def main():
    tmp = tempfile.mkdtemp(prefix='claude-threads-test-', dir='/private/tmp' if os.path.isdir('/private/tmp') else None)
    try:
        for case in (cases.main_case, cases.text_case, cases.tail_case, drift.drift_case, drift.limits_case,
                     cases.readonly_case):
            case(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for fail in cases.FAILS:
        print('FAIL ' + fail)
    print('claude-threads test: %d checks, %d failed' % (cases.CHECKS[0], len(cases.FAILS)))
    sys.exit(1 if cases.FAILS else 0)


if __name__ == '__main__':
    main()
