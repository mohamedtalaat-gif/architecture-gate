"""
The comparison of a tree with its baseline. Both are states in the form of state.measure. A change is one row; the rows that are new or worse
are the ones that fail the gate. MIT licence.
"""
from . import rules
from .report import key

FAILING = ('new', 'worse')


def _rows_of(check, base, now, make):
    """Rows for a mapping of name to value: new (not in the baseline), worse (greater than in the baseline), better (smaller), gone (not any more)."""
    rows = []
    for name in sorted(set(base) | set(now), key=lambda n: tuple(key(p) if isinstance(p, str) else p for p in (n if isinstance(n, tuple) else (n,)))):
        was, is_ = base.get(name), now.get(name)
        if was is None:
            change = 'new'
        elif is_ is None:
            change = 'gone'
        elif is_ > was:
            change = 'worse'
        elif is_ < was:
            change = 'better'
        else:
            continue
        rows.append(make(check, change, name, was, is_))
    return rows


def _edge_rows(check, base, now):
    """Rows for the cyclic edges of one kind (of files or of folders): new when the baseline does not hold the edge, gone when only the baseline does."""
    rows = []
    before, after = set(base), set(now)
    for edge in sorted(before | after, key=lambda e: (key(e[0]), key(e[1]))):
        if edge in after and edge not in before:
            change = 'new'
        elif edge in before and edge not in after:
            change = 'gone'
        else:
            continue
        rows.append({'check': check, 'change': change, 'from': edge[0], 'to': edge[1]})
    return rows


def compare(base, now):
    """The rows of change between the baseline state and the state now, ordered by check and then by name."""
    rows = _edge_rows('cycles', base['cycles'], now['cycles'])
    rows.extend(_edge_rows('folder-cycles', base['folder_cycles'], now['folder_cycles']))

    def complexity_row(check, change, name, was, is_):
        return {'check': check, 'change': change, 'file': name[0], 'qualname': name[1], 'nth': name[2], 'was': was, 'now': is_}

    def hub_row(check, change, name, was, is_):
        return {'check': check, 'change': change, 'file': name, 'was': was, 'now': is_}
    rows.extend(_rows_of('complexity', base['offenders'], now['offenders'], complexity_row))
    rows.extend(_rows_of('fan-in', base['fan_in'], now['fan_in'], hub_row))
    rows.extend(_rows_of('fan-out', base['fan_out'], now['fan_out'], hub_row))
    return rows


def failures(rows):
    return [r for r in rows if r['change'] in FAILING]


def verdict(rows, complete):
    if failures(rows):
        return 'failed'
    return 'passed' if complete else 'incomplete'


def check_names():
    return rules.CHECKS
