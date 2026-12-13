"""The settings of claude-threads: the thresholds of the rules and the names of test folders.

They live in rules.json next to this file (installed as ~/bin/claude_threads/rules.json) and change only through the
base: repo, tag, install. Every key is required, typed and bounded, and a key the code does not know is refused, so a
typo cannot quietly switch a rule off or make every folder a test folder.
"""
import json
import os
from dataclasses import dataclass, fields

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'rules.json')
# name: (least, most). Days, minutes and seconds as the name says
NUMBERS = {'quiet_days': (1, 365), 'question_days': (1, 365), 'project_days': (1, 3650), 'test_quiet_days': (0.04, 365),
           'working_minutes': (1, 1440), 'wake_grace_minutes': (1, 1440), 'question_card_seconds': (1, 3600),
           'stale_days': (0.04, 30)}
COUNTS = {'transcript_tail_bytes': (100_000, 50_000_000), 'min_records': (1, 100_000), 'max_archive': (1, 500)}
# name: the least length of a name; a shorter one would match almost any folder or state
NAMES = {'temp_roots': 4, 'test_folder_prefixes': 3, 'test_folder_words': 3, 'pr_open_states': 2, 'pr_closed_states': 2,
         'expected_keys': 2}


class SettingsError(Exception):
    """rules.json does not read as the settings of claude-threads."""


@dataclass(frozen=True)
class Settings:
    """quiet_days: a thread stays this long after its last move; question_days: an open question holds its thread
    this long; project_days: the newest thread of a project stays this long (the life of a transcript);
    test_quiet_days: the same as quiet_days for a test folder; working_minutes: a thread that moved this lately is
    working now; wake_grace_minutes: a wake-up due this long ago still counts as waited for; question_card_seconds: a
    nested thread started this long before the question still counts as started from its card; stale_days: when the
    newest record is older, the folder is not the live one of the app (or the clock is off); max_archive: a plan with
    more threads to archive needs the owner's word; expected_keys: optional keys of a record that at least one record
    must carry, as a key gone from all of them means the app renamed it."""
    quiet_days: float
    question_days: float
    project_days: float
    test_quiet_days: float
    working_minutes: float
    wake_grace_minutes: float
    question_card_seconds: float
    stale_days: float
    transcript_tail_bytes: int
    min_records: int
    max_archive: int
    temp_roots: tuple
    test_folder_prefixes: tuple
    test_folder_words: tuple
    pr_open_states: tuple
    pr_closed_states: tuple
    expected_keys: tuple


def _number(name, value, whole):
    least, most = (COUNTS if whole else NUMBERS)[name]
    kinds = (int,) if whole else (int, float)
    if isinstance(value, bool) or not isinstance(value, kinds) or not least <= value <= most:
        raise SettingsError('%s must be a %snumber from %g to %g' % (name, 'whole ' if whole else '', least, most))
    return value


def _names(name, value):
    least = NAMES[name]
    if not isinstance(value, list) or not value or not all(isinstance(x, str) and len(x.strip()) >= least for x in value):
        raise SettingsError('%s must be a list of names of %d characters or more' % (name, least))
    if name == 'temp_roots' and not all(x.startswith('/') and x.endswith('/') for x in value):
        raise SettingsError('temp_roots must be folders written as /name/')
    return tuple(value)


def load(path=None):
    """The settings from rules.json (or the file given). Raises SettingsError with the reason."""
    path = path or DEFAULT_PATH
    try:
        with open(path, encoding='utf-8') as fh:
            raw = json.load(fh)
    except (OSError, ValueError, RecursionError) as err:
        raise SettingsError('%s does not read: %s' % (path, type(err).__name__)) from err
    if not isinstance(raw, dict):
        raise SettingsError('%s must hold one object' % path)
    known = {f.name for f in fields(Settings)}
    extra, missing = sorted(set(raw) - known), sorted(known - set(raw))
    if extra or missing:
        raise SettingsError('%s: unknown keys %s, missing keys %s' % (path, extra or 'none', missing or 'none'))
    values = {k: _number(k, raw[k], whole=False) for k in NUMBERS}
    values.update({k: _number(k, raw[k], whole=True) for k in COUNTS})
    values.update({k: _names(k, raw[k]) for k in NAMES})
    if set(values['pr_open_states']) & set(values['pr_closed_states']):
        raise SettingsError('a PR state is listed as both open and closed')
    if not values['quiet_days'] <= values['question_days'] <= values['project_days']:
        raise SettingsError('quiet_days, question_days and project_days must not go down in this order')
    return Settings(**values)
