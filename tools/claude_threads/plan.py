"""The rules of the pass as pure functions: which threads stay in the sidebar, which go to the archive, which come
back from it (docs/threads.md; the owner's decisions of 2026-11-29).

A thread stays when the owner pinned it (0), it is working now (1), it has an open PR (2), it moved in the last
quiet_days (3), it ended on a question to the owner not older than question_days (4), it is the newest thread of
its project and not older than project_days (5), or it is the root of a tree with a thread that stays (6). A test
folder (a temporary path, or a folder named as the settings list) stays only by 0-2 and for test_quiet_days.

The app archives the finished nested threads together with their parent, so the plan names only the top threads to
call archive for (calls); the nested ones that stay show up as archived in the next plan and come back (back).
Never archived by the pass, only reported (held): a thread with a worktree, as the archive removes the worktree,
and every thread above a thread with a worktree or above a kept thread that waits for a wake-up of its own.
"""
import collections
import os
from dataclasses import dataclass

from claude_threads.records import one_line

DAY = 86400.0
WAKE_LOOKBACK = 2 * 3600.0     # ScheduleWakeup waits an hour at most; twice that covers a late record of the app
PINNED = '0 pinned by the owner'
WORKING = '1 working now'
OPEN_PR = '2 open PR'
ODD_PR = '2 PR in a state the settings do not list'
MOVED = '3 moved in the last %g days'
TEST_MOVED = '3 test folder, moved in the last %g days'
QUESTION = '4 open question'
UNREAD = '4 transcript did not read whole, a question may be open'
SHOWN_SIDS = 5
NEWEST = '5 newest thread of the project'
ROOT = '6 root of a kept thread'
HAS_WORKTREE = 'has a worktree'
WAITS = 'waits for a wake-up'


@dataclass(frozen=True)
class Row:
    """One thread of a list of the plan; idle in days."""
    sid: str
    project: str
    title: str
    idle: float
    reason: str


@dataclass(frozen=True)
class Plan:
    """keep: {sid: rule} of every thread that stays; calls: the threads to call archive for; nested: the threads
    expected to go with their parent; back: archived threads that stay; held: threads the pass leaves to the owner;
    aged: threads to archive whose question got older than question_days; too_large: more to archive than
    max_archive, the owner's word is needed."""
    total: int
    archived: int
    keep: dict
    calls: tuple
    nested: tuple
    back: tuple
    held: tuple
    aged: tuple
    warnings: tuple
    too_large: bool


def is_test(thread, settings):
    name = os.path.basename(thread.folder)
    return ((thread.folder + '/').startswith(settings.temp_roots) or name.startswith(settings.test_folder_prefixes)
            or any(word in name for word in settings.test_folder_words))


def tails_wanted(threads, now, settings):
    """The threads whose transcript tail the plan needs: every thread quiet for quiet_days that is in the sidebar or
    may still come back by an open question, and every sidebar thread that moved lately enough to wait for a
    wake-up."""
    wanted = []
    for t in threads:
        quiet = now - t.last
        asks = quiet >= settings.quiet_days * DAY and (not t.archived or quiet <= settings.question_days * DAY)
        wakes = not t.archived and quiet <= WAKE_LOOKBACK + settings.wake_grace_minutes * 60
        if asks or wakes:
            wanted.append(t.sid)
    return wanted


class _Facts:
    """The numbers the rules read for each thread, worked out once."""

    def __init__(self, threads, tails, unread, now, settings):
        self.by_sid = {t.sid: t for t in threads}
        self.tails, self.now, self.settings = tails, now, settings
        # a transcript that did not read, or read with lines not to be trusted, may hide a question
        self.unread = set(unread) | {sid for sid, tail in tails.items() if tail.broken}
        self.orphans = sum(1 for t in threads if t.parent is not None and t.parent not in self.by_sid)
        self.up = {t.sid: t.parent if t.parent in self.by_sid else None for t in threads}
        self.cut = 0
        for sid in self.up:       # a loop in the records would leave its threads with no top thread: cut one link
            path, prev, cur = {sid}, sid, self.up[sid]
            while cur is not None and cur not in path:
                path.add(cur)
                prev, cur = cur, self.up[cur]
            if cur is not None:
                self.up[prev] = None
                self.cut += 1
        self.kids = collections.defaultdict(list)
        for t in threads:
            if self.up[t.sid] is not None:
                self.kids[self.up[t.sid]].append(t)
        self.test = {t.sid: is_test(t, settings) for t in threads}
        self.idle = {t.sid: (now - max(t.last, tails[t.sid].last if t.sid in tails else t.last)) / DAY
                     for t in threads}
        self.newest = {}
        for t in sorted(threads, key=lambda t: (self.idle[t.sid], t.sid)):
            if not self.test[t.sid]:
                self.newest.setdefault(t.folder, t.sid)

    def above(self, sid):
        """The threads above this one, nearest first."""
        cur = self.up[sid]
        while cur is not None:
            yield cur
            cur = self.up[cur]

    def question_age(self, sid):
        """Days since the open question of the thread, None when there is none: a nested thread started since the
        question (or just before it, from its card) answers it."""
        asked = self.tails[sid].question if sid in self.tails else None
        if asked is None:
            return None
        if any(kid.created >= asked - self.settings.question_card_seconds for kid in self.kids[sid]):
            return None
        return (self.now - asked) / DAY

    def waits(self, sid):
        thread, tail = self.by_sid[sid], self.tails.get(sid)
        due = tail.wake_due if tail else None
        return thread.cron_made or (due is not None and due >= self.now - self.settings.wake_grace_minutes * 60)

    def rule(self, sid):
        """The rule 0-5 that keeps the thread, or None."""
        t, s, idle = self.by_sid[sid], self.settings, self.idle[sid]
        if t.pinned:
            return PINNED
        if idle * DAY < s.working_minutes * 60:
            return WORKING
        if any(state in s.pr_open_states for state in t.pr_states):
            return OPEN_PR
        if any(state not in s.pr_closed_states for state in t.pr_states):
            return ODD_PR
        if self.test[sid]:
            return TEST_MOVED % s.test_quiet_days if idle < s.test_quiet_days else None
        if idle < s.quiet_days:
            return MOVED % s.quiet_days
        age = self.question_age(sid)
        if age is not None and age <= s.question_days:
            return QUESTION
        if sid in self.unread and idle <= s.question_days:
            return UNREAD
        if self.newest.get(t.folder) == sid and idle <= s.project_days:
            return NEWEST
        return None

    def row(self, sid, reason):
        t = self.by_sid[sid]
        return Row(sid=sid, project=one_line(os.path.basename(t.folder) or t.folder).replace('|', '/'),
                   title=t.title, idle=round(self.idle[sid], 1), reason=reason)


def _keep(facts):
    keep = {}
    for sid in facts.by_sid:
        rule = facts.rule(sid)
        if rule:
            keep[sid] = rule
    for sid in list(keep):
        root = sid
        for root in facts.above(sid):
            pass
        if root not in keep and not facts.test[root]:
            keep[root] = ROOT
    return keep


def _held(facts, keep, leaving):
    """{sid: why} of the threads of `leaving` the pass must not archive."""
    held = {}
    for sid, t in facts.by_sid.items():
        if t.archived:
            continue
        why = HAS_WORKTREE if t.has_worktree else WAITS if sid in keep and facts.waits(sid) else None
        if why is None:
            continue
        if sid in leaving:
            held[sid] = why
        for upper in facts.above(sid):
            if upper in leaving:
                held.setdefault(upper, 'a nested thread ' + why)
    return held


def _warnings(facts, keep):
    found = []
    odd = sorted({state for sid, rule in keep.items() if rule == ODD_PR for state in facts.by_sid[sid].pr_states
                  if state not in facts.settings.pr_open_states + facts.settings.pr_closed_states})
    if odd:
        found.append('PR states the settings do not list, their threads are kept: %s' % ', '.join(odd))
    if facts.unread:
        some = ', '.join(sorted(facts.unread)[:SHOWN_SIDS]) + (', ...' if len(facts.unread) > SHOWN_SIDS else '')
        found.append('transcripts missing, unreadable or with lines not to be trusted: %d (%s); such a thread stays up '
                     'to %g days as if a question were open' % (len(facts.unread), some, facts.settings.question_days))
    broken = sum(tail.broken for tail in facts.tails.values())
    if broken:
        found.append('transcript lines that are no JSON or have no time to go by: %d' % broken)
    if facts.cut:
        found.append('loops among the parents in the records: %d link(s) cut' % facts.cut)
    if facts.orphans:
        found.append('threads whose parent has no record: %d, counted as top threads' % facts.orphans)
    return found


def build_plan(threads, tails, unread, now, settings):
    """The Plan. tails: {sid: Tail} of the threads of tails_wanted that have a transcript; unread: the sids whose
    transcript should be there and is missing or did not read."""
    facts = _Facts(threads, tails, unread, now, settings)
    keep = _keep(facts)
    leaving = {sid for sid, t in facts.by_sid.items() if sid not in keep and not t.archived}
    held = _held(facts, keep, leaving)
    going = leaving - set(held)

    def order(sid):
        return (os.path.basename(facts.by_sid[sid].folder), -facts.idle[sid], sid)

    def aged(sid):
        """Days since the question of a thread that waited for the owner longer than question_days, else None."""
        age = None if facts.test[sid] else facts.question_age(sid)
        return age if age is not None and age > settings.question_days else None

    def why_leaving(sid):
        reason = 'quiet %.1f d' % facts.idle[sid] + (', test folder' if facts.test[sid] else '')
        age = aged(sid)
        if age is None:
            return reason
        return reason + ', its question of %.1f d ago is past %g d' % (age, settings.question_days)

    calls = [sid for sid in going if not any(upper in going for upper in facts.above(sid))]
    return Plan(
        total=len(threads),
        archived=sum(1 for t in threads if t.archived),
        keep=keep,
        calls=tuple(facts.row(sid, why_leaving(sid)) for sid in sorted(calls, key=order)),
        nested=tuple(facts.row(sid, why_leaving(sid)) for sid in sorted(going - set(calls), key=order)),
        back=tuple(facts.row(sid, keep[sid]) for sid in sorted(keep, key=order) if facts.by_sid[sid].archived),
        held=tuple(facts.row(sid, 'quiet %.1f d; %s' % (facts.idle[sid], held[sid])) for sid in sorted(held, key=order)),
        aged=tuple(facts.row(sid, why_leaving(sid)) for sid in sorted(going, key=order) if aged(sid) is not None),
        warnings=tuple(_warnings(facts, keep)),
        too_large=len(going) > settings.max_archive,
    )
