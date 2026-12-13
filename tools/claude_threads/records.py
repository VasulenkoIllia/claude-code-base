"""The session records of the desktop app, read and checked.

One record per Code thread: <app folder>/<account>/<organization>/local_<id>.json. The format is described nowhere
and the app may change it, so every record is checked before any rule looks at it: the fields the rules read must be
there and of the type seen on 2026-11-29 (789 records), a time must be in milliseconds and plausible, the file must be
named after its sessionId. One record that fails stops the whole plan (RecordsError): a rule working on a field that
changed its meaning could send live threads to the archive. An optional field may be missing or null in a record, but
the keys of expected_keys must be in at least one record (a key gone from all of them was renamed, and the rules
would read "no PR", "no parent", "no transcript" everywhere), some thread must name a parent that has a record, and
the newest record must not be older than stale_days (a folder the app no longer writes, or a clock that is off).
"""
import collections
import glob
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Optional

DEFAULT_DIR = os.path.expanduser('~/Library/Application Support/Claude/claude-code-sessions')
WORKTREE = re.compile(r'^(.*)/\.claude/worktrees/[^/]+/?$')
SESSION_ID = re.compile(r'local_[0-9A-Za-z_-]+')       # an id is printed in the plan and acted on: nothing but these
RETRY_PAUSE = 0.3                    # seconds before the second try at a record the app may be writing just now
DAY = 86400.0
EARLIEST_MS = 1_600_000_000_000      # 2020-09-13: an older time, or a time in seconds, is not a time of the app
AHEAD_MS = 2 * 86_400_000            # a clock two days ahead of this computer is no time of the app either
OPTIONAL = (('title', str), ('spawnedFrom', dict), ('lineageDetached', bool), ('prs', list), ('isStarred', bool),
            ('cliSessionId', str), ('cronMade', bool), ('worktreePath', str), ('worktreeName', str),
            ('transcriptUnavailable', bool))
SHOWN_PROBLEMS, SHOWN_FILES = 6, 3
TITLE_CHARS, NAME_CHARS = 60, 80     # a title and a file name as printed


class RecordsError(Exception):
    """The records of the app are not there or do not look as the rules expect: nothing may be planned."""


@dataclass(frozen=True)
class Thread:
    """One thread. folder: the project folder (a worktree counted as its repository); created and last: seconds;
    parent: the thread that started this one, unless the owner detached it; transcript: the name of its transcript;
    transcript_gone: the app itself says the transcript is not there any more."""
    sid: str
    title: str
    folder: str
    archived: bool
    pinned: bool
    created: float
    last: float
    parent: Optional[str]
    pr_states: tuple
    transcript: Optional[str]
    transcript_gone: bool
    has_worktree: bool
    cron_made: bool


def _is_time(value, now_ms):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and EARLIEST_MS <= value <= now_ms + AHEAD_MS)


def _problems(rec, stem, now_ms):
    """What is wrong with one record, as short labels with no value of the record in them."""
    if not isinstance(rec, dict):
        return ['a record is no object']
    found = []
    if not isinstance(rec.get('sessionId'), str) or rec['sessionId'] != stem:
        found.append('sessionId is not the name of its file')
    elif not SESSION_ID.fullmatch(stem):
        found.append('sessionId has a character an id never had')
    if not isinstance(rec.get('isArchived'), bool):
        found.append('isArchived is no true or false')
    for key in ('lastActivityAt', 'createdAt'):
        if not _is_time(rec.get(key), now_ms):
            found.append('%s is no time in milliseconds' % key)
    folders = [rec.get(k) for k in ('originCwd', 'cwd') if rec.get(k) is not None]
    if not folders or not all(isinstance(f, str) and f for f in folders):
        found.append('originCwd and cwd give no folder')
    for key, kind in OPTIONAL:
        if rec.get(key) is not None and not isinstance(rec[key], kind):
            found.append('%s is no %s' % (key, kind.__name__))
    started = rec.get('spawnedFrom')
    if isinstance(started, dict) and not isinstance(started.get('sessionId'), str):
        found.append('spawnedFrom has no sessionId')
    prs = rec.get('prs')
    if isinstance(prs, list) and not all(isinstance(p, dict) and isinstance(p.get('state'), str) for p in prs):
        found.append('prs has an entry with no state')
    return found


def one_line(text, limit=TITLE_CHARS):
    """A text of a record as it may be printed in a line of the plan: one line, printable, cut."""
    return ''.join(ch for ch in ' '.join(str(text or '').split()) if ch.isprintable())[:limit]


def _thread(rec):
    folders = [rec.get(k) for k in ('originCwd', 'cwd') if rec.get(k)]
    match = WORKTREE.match(folders[0])
    started = rec.get('spawnedFrom')
    return Thread(
        sid=rec['sessionId'],
        title=one_line(rec.get('title')),
        folder=(match.group(1) if match else folders[0]).rstrip('/') or '/',
        archived=rec['isArchived'],
        pinned=bool(rec.get('isStarred')),
        created=rec['createdAt'] / 1000.0,
        last=rec['lastActivityAt'] / 1000.0,
        parent=started['sessionId'] if isinstance(started, dict) and not rec.get('lineageDetached') else None,
        pr_states=tuple(sorted({p['state'] for p in rec.get('prs') or []})),
        transcript=rec.get('cliSessionId') or None,
        transcript_gone=bool(rec.get('transcriptUnavailable')),
        has_worktree=(any(WORKTREE.match(f) for f in folders) or bool(rec.get('worktreePath'))
                      or bool(rec.get('worktreeName'))),
        cron_made=bool(rec.get('cronMade')),
    )


def _load(path, patient):
    """The JSON of one record. The app may be in the middle of writing it (a pass reads the records right after its
    own archive calls), so a file that does not parse is read once more after a moment: while `patient`, that is
    until one record has failed for good and the plan is refused anyway (no wait per file when all of them changed)."""
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except ValueError:
        if not patient:
            raise
        time.sleep(RETRY_PAUSE)
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _read_all(app_dir, now):
    """({sessionId: Thread}, the keys seen in any record). Raises RecordsError naming what is wrong and where."""
    paths = sorted(glob.glob(os.path.join(glob.escape(app_dir), '*', '*', 'local_*.json')))
    problems, bad_files, threads, seen = collections.Counter(), [], {}, set()
    for path in paths:
        try:
            rec = _load(path, patient=not bad_files)
        except (OSError, ValueError, RecursionError) as err:
            found = ['a record does not read (%s)' % type(err).__name__]
        else:
            found = _problems(rec, os.path.basename(path)[:-len('.json')], now * 1000.0)
            if not found and rec['sessionId'] in threads:
                found = ['two records have one sessionId']
        if found:
            problems.update(found)
            bad_files.append(os.path.basename(path))
            continue
        threads[rec['sessionId']] = _thread(rec)
        seen.update(key for key, value in rec.items() if value is not None)
    if problems:
        shown = ['%s: %d' % kv for kv in problems.most_common(SHOWN_PROBLEMS)]
        first = ', '.join(one_line(name, NAME_CHARS) for name in bad_files[:SHOWN_FILES])
        raise RecordsError('%d of %d records do not look as the rules expect (%s); the first: %s' % (
            len(bad_files), len(paths), '; '.join(shown), first))
    return threads, seen


def read_records(app_dir, now, conf):
    """Every thread of the app as a Thread. Raises RecordsError when the folder is missing, holds fewer than
    min_records records, any record does not read or does not pass the check, or the records as a whole do not look
    live (see the head of this file)."""
    if not os.path.isdir(app_dir):
        raise RecordsError('no folder of session records: %s' % app_dir)
    threads, seen = _read_all(app_dir, now)
    if len(threads) < conf.min_records:
        raise RecordsError('only %d records in %s, at least %d expected' % (len(threads), app_dir, conf.min_records))
    gone = [key for key in conf.expected_keys if key not in seen]
    if gone:
        raise RecordsError('no record has the key %s: the app may have renamed it' % ', '.join(gone))
    parents = [t.parent for t in threads.values() if t.parent]
    if parents and not any(parent in threads for parent in parents):
        raise RecordsError('%d threads name a parent and none of the parents has a record' % len(parents))
    newest = max(t.last for t in threads.values())
    if now - newest > conf.stale_days * DAY:
        raise RecordsError('the newest record moved %.1f days ago, over stale_days %g: the app does not write here, or '
                           'the clock is off' % ((now - newest) / DAY, conf.stale_days))
    return list(threads.values())
