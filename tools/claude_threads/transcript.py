"""What the rules need from the end of a thread's transcript (~/.claude/projects/<folder>/<cliSessionId>.jsonl).

Only the last transcript_tail_bytes are read, and only of the threads the plan asks about. Three things are taken:
the time of the latest line of the owner or the model; whether the thread ended on a question to the owner (the last
mcp__ccd_turn__wrap_up has an `ask`, or an AskUserQuestion got no result) that the owner has not answered since in
the thread itself (a line with origin.kind == "human"); and when the wake-up the thread asked for with
ScheduleWakeup is due. No text of the transcript is kept or printed.

A line that cannot be trusted is counted in `broken`, never skipped quietly: no JSON (the cut first line of the tail
apart), no readable time, a time ahead of this computer's clock. The plan keeps a thread with such a line as if a
question were open. `wraps` counts the wrap_up calls seen and `asks` those of them with a question, so that the
caller can tell a set of tails with none at all: the sign that the app renamed the tool or its `ask` field and no
question would be found any more.
"""
import datetime
import glob
import json
import os
from dataclasses import dataclass
from typing import Optional

WRAP_UP = 'ccd_turn__wrap_up'
MAX_WAKE = 3600.0          # the longest wait ScheduleWakeup takes; assumed when the delay does not read
AHEAD = 2 * 86400.0        # a line stamped this far ahead of the clock is not a time to go by


class TranscriptError(Exception):
    """The transcript is there but gave no line the rules can read."""


@dataclass(frozen=True)
class Tail:
    """last: the time of the latest line; question: the time of an open question, None when there is none; wake_due:
    when the wake-up asked for last is due, None when none was asked or it was stopped; broken: lines not to be
    trusted; wraps: wrap_up calls seen; asks: those of them with a question."""
    last: float
    question: Optional[float]
    wake_due: Optional[float]
    broken: int
    wraps: int
    asks: int


def find_transcripts(claude_home):
    """{cliSessionId: path} of the main transcripts under claude_home/projects. A name in two folders (a thread that
    moved to a worktree) goes to the file written last."""
    found, written = {}, {}
    for path in glob.glob(os.path.join(glob.escape(claude_home), 'projects', '*', '*.jsonl')):
        name = os.path.basename(path)[:-len('.jsonl')]
        try:
            at = os.path.getmtime(path)
        except OSError:
            continue                    # gone between the listing and now: as if it were not listed
        if name not in found or at > written[name]:
            found[name], written[name] = path, at
    return found


def _stamp(text):
    try:
        parsed = datetime.datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except ValueError:
        return None
    return parsed.timestamp() if parsed.tzinfo else None


def _tail_lines(path, tail_bytes):
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            lines = fh.read().split(b'\n')
    except OSError as err:
        raise TranscriptError('does not read (%s)' % type(err).__name__) from err
    return lines[1:] if size > tail_bytes else lines


def _blocks(entry, kind):
    message = entry.get('message')
    content = message.get('content') if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict) and b.get('type') == kind] if isinstance(content, list) else []


class _Scan:
    """The state of one pass over the lines of a tail."""

    def __init__(self):
        self.last, self.own, self.wrap, self.wake, self.quizzes = None, None, None, None, {}
        self.broken = self.wraps = self.asks = 0

    def model_line(self, entry, ts):
        for block in _blocks(entry, 'tool_use'):
            name = str(block.get('name', ''))
            given = block.get('input') if isinstance(block.get('input'), dict) else {}
            if name.endswith(WRAP_UP):
                self.wrap = (ts, bool(str(given.get('ask') or '').strip()))
                self.wraps += 1
                self.asks += self.wrap[1]
            elif name == 'AskUserQuestion':
                self.quizzes[str(block.get('id'))] = ts
            elif name == 'ScheduleWakeup':
                delay = given.get('delaySeconds')
                readable = isinstance(delay, (int, float)) and not isinstance(delay, bool) and 0 <= delay <= MAX_WAKE
                self.wake = None if given.get('stop') is True else ts + (delay if readable else MAX_WAKE)

    def owner_line(self, entry, ts):
        results = _blocks(entry, 'tool_result')
        for block in results:
            self.quizzes.pop(str(block.get('tool_use_id')), None)
        if results or entry.get('isMeta') or entry.get('isCompactSummary'):
            return
        origin = entry.get('origin')
        if isinstance(origin, dict) and origin.get('kind') == 'human':
            self.own = ts if self.own is None else max(self.own, ts)

    def question(self):
        asked = list(self.quizzes.values())
        if self.wrap and self.wrap[1]:
            asked.append(self.wrap[0])
        if not asked or (self.own is not None and self.own > max(asked)):
            return None
        return max(asked)


def read_tail(path, tail_bytes, now):
    """The Tail of one transcript. Raises TranscriptError when the file does not read or has no line with a time."""
    scan = _Scan()
    for raw in _tail_lines(path, tail_bytes):
        if b'"user"' not in raw and b'"assistant"' not in raw:
            continue
        try:
            entry = json.loads(raw)
        except (ValueError, RecursionError):
            scan.broken += 1
            continue
        if not isinstance(entry, dict) or entry.get('isSidechain') or entry.get('type') not in ('user', 'assistant'):
            continue
        ts = _stamp(entry.get('timestamp'))
        if ts is None or ts > now + AHEAD:
            scan.broken += 1
            continue
        scan.last = ts if scan.last is None else max(scan.last, ts)
        if entry['type'] == 'assistant':
            scan.model_line(entry, ts)
        else:
            scan.owner_line(entry, ts)
    if scan.last is None:
        raise TranscriptError('has no line with a time in its last %d bytes' % tail_bytes)
    return Tail(last=scan.last, question=scan.question(), wake_due=scan.wake, broken=scan.broken, wraps=scan.wraps,
                asks=scan.asks)
