"""
The parameters of a run, checked and written in one form: the source roots as code-facts reads them, the patterns sorted and without repeats, and
the three numbers of the budget. The command line and the reading of a baseline both come through here, so that a baseline holds nothing that an
option could not have given. MIT licence.
"""
import re

from . import rules

# A source root is written from the root, with / or \ between its parts. The same texts are refused on every machine: one that starts with a slash or a
# backslash, and one that starts with a drive letter and a colon.
_DRIVE = re.compile(r'\A[A-Za-z]:')
NAMES = ('source_roots', 'exclude', 'max_bytes', 'max_complexity', 'max_fan_in', 'max_fan_out', 'folder_depth')


class OptionError(ValueError):
    """A parameter that is not allowed. `option` names it and `problem` says why."""

    def __init__(self, option, problem):
        super().__init__('%s: %s' % (option, problem))
        self.option = option
        self.problem = problem


def _int(value, option, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise OptionError(option, 'an integer from %d to %d' % (low, high))
    return value


def normalize(source_roots=None, exclude=None, max_bytes=None, max_complexity=None, max_fan_in=None, max_fan_out=None, folder_depth=None):
    """The parameters as a dictionary in their one form, with the defaults filled in. Raises OptionError."""
    lim, dflt = rules.LIMITS, rules.DEFAULTS
    for name, value in (('source_roots', source_roots), ('exclude', exclude)):
        if value is not None and not isinstance(value, (list, tuple)):
            raise OptionError(name, 'a list is needed')
    roots = list(dflt['source_roots'] if source_roots is None else source_roots)
    patterns = list(dflt['exclude'] if exclude is None else exclude)
    if len(roots) > lim['max_source_roots'] or len(patterns) > lim['max_excludes']:
        raise OptionError('source_roots' if len(roots) > lim['max_source_roots'] else 'exclude',
                          'at most %d source roots and %d patterns' % (lim['max_source_roots'], lim['max_excludes']))
    if not roots:
        raise OptionError('source_roots', 'at least one source root is needed')
    clean = []
    for r in roots:
        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\')):
            raise OptionError('source_roots', 'a folder inside the root, written from the root')
        parts = [p for p in r.replace('\\', '/').split('/') if p not in ('', '.')]
        if '..' in parts:
            raise OptionError('source_roots', 'a folder inside the root, written from the root')
        norm = '/'.join(parts) or '.'
        if norm not in clean:
            clean.append(norm)
    for p in patterns:
        if not isinstance(p, str) or p == '' or len(p) > lim['max_pattern_length'] or '\x00' in p:
            raise OptionError('exclude', 'a pattern of 1 to %d characters' % lim['max_pattern_length'])
    return {
        'source_roots': clean,
        'exclude': sorted(set(patterns)),
        'max_bytes': _int(dflt['max_bytes'] if max_bytes is None else max_bytes, 'max_bytes', lim['min_file_bytes'], lim['max_file_bytes']),
        'max_complexity': _int(dflt['max_complexity'] if max_complexity is None else max_complexity, 'max_complexity',
                               lim['min_complexity'], lim['max_complexity_value']),
        'max_fan_in': _int(dflt['max_fan_in'] if max_fan_in is None else max_fan_in, 'max_fan_in', lim['min_fan'], lim['max_fan_value']),
        'max_fan_out': _int(dflt['max_fan_out'] if max_fan_out is None else max_fan_out, 'max_fan_out', lim['min_fan'], lim['max_fan_value']),
        'folder_depth': _int(dflt['folder_depth'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_folder_depth'], lim['max_folder_depth']),
    }
