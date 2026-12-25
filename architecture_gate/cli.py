"""
The command line. check reads a folder against a baseline and says whether anything is worse: exit 0 when nothing is worse and nothing was
skipped, 1 when nothing is worse and something was skipped, 3 when something is worse. baseline reads a folder and writes the baseline: exit 0.
Exit 2 for a run that is refused and for a wrong command. MIT licence.
"""
import argparse
import json
import sys

from . import gate, rules
from .errors import Refusal
from .report import count

EXIT_OK, EXIT_INCOMPLETE, EXIT_USAGE, EXIT_FAILED = 0, 1, 2, 3
SHOWN = 20


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _parser():
    p = _Parser(prog=rules.TOOL, description='A gate for continuous integration: reads the Python files of a folder and fails when a cycle of imports at module '
                'scope is new, when a def is over the complexity budget that was not before or is worse, or when a file is a hub that was not before or is more of '
                'one, all against a baseline that is written on purpose. The code is read and never run.')
    p.add_argument('--version', action='store_true')
    sub = p.add_subparsers(dest='command', parser_class=_Parser)
    c = sub.add_parser('check', help='compare a folder with its baseline')
    c.add_argument('root', help='the folder to read')
    c.add_argument('--baseline', required=True, metavar='FILE', help='the baseline file (format %s)' % rules.BASELINE_FORMAT)
    c.add_argument('--out', metavar='FILE', help='write the report here as JSON')
    c.add_argument('--json', action='store_true', help='print the report as JSON')
    b = sub.add_parser('baseline', help='read a folder and write the baseline')
    b.add_argument('root', help='the folder to read')
    b.add_argument('--out', required=True, metavar='FILE', help='write the baseline here; a file that exists is not written over unless --replace is given')
    b.add_argument('--replace', action='store_true', help='replace a baseline of this tool that exists')
    b.add_argument('--source-root', action='append', default=None, metavar='DIR',
                   help='a folder inside the root from which imports are written (repeat for more; the default is the root)')
    b.add_argument('--exclude', action='append', default=None, metavar='PATTERN', help='leave out the files and folders that match this pattern (as code-facts does)')
    b.add_argument('--max-bytes', type=int, default=None, help='a Python file larger than this is skipped (default %d)' % rules.DEFAULTS['max_bytes'])
    b.add_argument('--max-complexity', type=int, default=None, help='a def with more complexity than this is over the budget (default %d)' % rules.DEFAULTS['max_complexity'])
    b.add_argument('--max-fan-in', type=int, default=None, help='a file that more files import than this is a hub (default %d)' % rules.DEFAULTS['max_fan_in'])
    b.add_argument('--max-fan-out', type=int, default=None, help='a file that imports more files than this is a hub (default %d)' % rules.DEFAULTS['max_fan_out'])
    b.add_argument('--folder-depth', type=int, default=None, help='a file belongs to the first this many parts of its folder (default %d)' % rules.DEFAULTS['folder_depth'])
    b.add_argument('--json', action='store_true', help='print the result as JSON')
    return p


def _safe(text):
    """A string that can be printed whatever it holds: characters that are not ASCII are written as escapes."""
    return str(text).encode('ascii', 'backslashreplace').decode('ascii')


def _refused(name, e, err):
    err.write('%s: refused, %s: %s\n' % (_safe(name), e.code, rules.CODES[e.code]))
    for k, v in sorted(e.detail.items()):
        if isinstance(v, list):
            for item in v:
                err.write('  %s: %s\n' % (k, _safe(item)))
        else:
            err.write('  %s: %s\n' % (k, _safe(v)))


def _coverage_lines(c, out):
    out.write('  %d files read, %d parsed (grammar of Python %s); %s in the tree, %d outside it\n' % (
        c['read'], c['parsed'], c['grammar'], count(c['imports']['in_tree'], 'import'), c['imports']['outside_tree']))
    ex = {k: v for k, v in c['excluded'].items() if v}
    if ex:
        out.write('  left out by rule: %s\n' % ', '.join('%s %d' % kv for kv in ex.items()))
    for label, rows, fmt in (('skipped', c['skipped'], lambda e: '%s: %s' % (_safe(e['path']), e['reason'])),
                             ('not parsed', c['parse_errors'], lambda e: '%s: %s%s' % (_safe(e['path']), e['code'], '' if e['line'] is None else ', line %d' % e['line'])),
                             ('import not turned into an edge', c['unresolved_imports'], lambda e: '%s, line %d: %s' % (_safe(e['file']), e['line'], e['reason']))):
        for e in rows[:SHOWN]:
            out.write('  %s: %s\n' % (label, fmt(e)))
        if len(rows) > SHOWN:
            out.write('  %s: %d more\n' % (label, len(rows) - SHOWN))


def _row_text(r):
    if r['check'] in ('cycles', 'folder-cycles'):
        return '%s cyclic %s: %s -> %s' % (r['change'], 'edge' if r['check'] == 'cycles' else 'folder edge', _safe(r['from']), _safe(r['to']))
    if r['check'] == 'complexity':
        who = '%s %s%s' % (_safe(r['file']), _safe(r['qualname']), '' if r['nth'] == 1 else ' (number %d of that name)' % r['nth'])
        if r['change'] == 'gone':
            return 'gone from the offenders: %s (complexity %d in the baseline)' % (who, r['was'])
        was = '' if r['was'] is None else ', %d in the baseline' % r['was']
        return '%s offender: %s, complexity %d%s' % (r['change'], who, r['now'], was)
    name = 'fan-in' if r['check'] == 'fan-in' else 'fan-out'
    if r['change'] == 'gone':
        return 'gone from the %s hubs: %s (%d in the baseline)' % (name, _safe(r['file']), r['was'])
    was = '' if r['was'] is None else ', %d in the baseline' % r['was']
    return '%s %s hub: %s, %d%s' % (r['change'], name, _safe(r['file']), r['now'], was)


def _text_check(name, r, out):
    s, b, p = r['summary'], r['baseline'], r['provenance']['parameters']
    out.write('%s: %s\n' % (_safe(name), r['verdict']))
    _coverage_lines(r['coverage'], out)
    out.write('  cycles at module scope: %s of %s, %s (baseline: %s of %s, %s)\n' % (
        count(s['cycle_groups'], 'group'), count(s['cycle_files'], 'file'), count(s['cycle_edges'], 'cyclic edge'),
        count(b['cycle_groups'], 'group'), count(b['cycle_files'], 'file'), count(b['cycle_edges'], 'cyclic edge')))
    out.write('  folder cycles at module scope: %s of %s, %s (baseline: %s of %s, %s)\n' % (
        count(s['folder_cycle_groups'], 'group'), count(s['folder_cycle_folders'], 'folder'), count(s['folder_cycle_edges'], 'cyclic edge'),
        count(b['folder_cycle_groups'], 'group'), count(b['folder_cycle_folders'], 'folder'), count(b['folder_cycle_edges'], 'cyclic edge')))
    out.write('  with deferred imports: %s of %s (baseline: %s of %s); folders: %s of %s (baseline: %s of %s); not a failure\n' % (
        count(s['deferred_groups'], 'group'), count(s['deferred_files'], 'file'), count(b['deferred_groups'], 'group'), count(b['deferred_files'], 'file'),
        count(s['folder_deferred_groups'], 'group'), count(s['folder_deferred_folders'], 'folder'),
        count(b['folder_deferred_groups'], 'group'), count(b['folder_deferred_folders'], 'folder')))
    out.write('  complexity over %d: %s, excess %d (baseline: %s, excess %d)\n' % (
        p['max_complexity'], count(s['offenders'], 'def'), s['excess'], count(b['offenders'], 'def'), b['excess']))
    out.write('  fan-in over %d: %s (baseline: %s); fan-out over %d: %s (baseline: %s)\n' % (
        p['max_fan_in'], count(s['fan_in_hubs'], 'file'), count(b['fan_in_hubs'], 'file'),
        p['max_fan_out'], count(s['fan_out_hubs'], 'file'), count(b['fan_out_hubs'], 'file')))
    worse = [x for x in r['changes'] if x['change'] in ('new', 'worse')]
    other = [x for x in r['changes'] if x['change'] not in ('new', 'worse')]
    out.write('  worse: %d, better or gone: %d\n' % (len(worse), len(other)))
    for label, rows in (('worse', worse), ('changed', other)):
        for x in rows[:SHOWN]:
            out.write('    %s: %s\n' % (label, _row_text(x)))
        if len(rows) > SHOWN:
            out.write('    %s: %d more\n' % (label, len(rows) - SHOWN))
    out.write('  input %s\n  baseline %s\n' % (r['provenance']['input_sha256'], r['provenance']['baseline_sha256']))
    for n in r['not_checked']:
        out.write('  not checked: %s: %s\n' % (n['item'], n['status']))


def _text_baseline(name, out_path, r, out):
    s, p = r['summary'], r['provenance']['parameters']
    out.write('%s: baseline written to %s\n' % (_safe(name), _safe(out_path)))
    _coverage_lines(r['coverage'], out)
    out.write('  cycles at module scope: %s of %s, %s; with deferred imports %s of %s\n' % (
        count(s['cycle_groups'], 'group'), count(s['cycle_files'], 'file'), count(s['cycle_edges'], 'cyclic edge'),
        count(s['deferred_groups'], 'group'), count(s['deferred_files'], 'file')))
    out.write('  folder cycles at module scope: %s of %s, %s; with deferred imports %s of %s\n' % (
        count(s['folder_cycle_groups'], 'group'), count(s['folder_cycle_folders'], 'folder'), count(s['folder_cycle_edges'], 'cyclic edge'),
        count(s['folder_deferred_groups'], 'group'), count(s['folder_deferred_folders'], 'folder')))
    out.write('  complexity over %d: %s, excess %d\n' % (p['max_complexity'], count(s['offenders'], 'def'), s['excess']))
    out.write('  fan-in over %d: %s; fan-out over %d: %s\n' % (p['max_fan_in'], count(s['fan_in_hubs'], 'file'), p['max_fan_out'], count(s['fan_out_hubs'], 'file')))
    rep = r['replaced']
    if rep is not None:
        if rep['compared']:
            worse = [x for x in rep['rows'] if x['change'] in ('new', 'worse')]
            out.write('  replaced the baseline %s; what the new one accepts: %d\n' % (rep['sha256'], len(worse)))
            for x in worse[:SHOWN]:
                out.write('    accepted: %s\n' % _row_text(x))
            if len(worse) > SHOWN:
                out.write('    accepted: %d more\n' % (len(worse) - SHOWN))
        else:
            out.write('  replaced a baseline that was not compared (%s)%s\n' % (
                rep['why'], '' if rep['sha256'] is None else ', its hash was ' + rep['sha256']))
    out.write('  input %s\n  baseline %s, %d bytes\n' % (r['provenance']['input_sha256'], r['written']['sha256'], r['written']['bytes']))
    for n in r['not_checked']:
        out.write('  not checked: %s: %s\n' % (n['item'], n['status']))


def main(argv=None, stdout=None, stderr=None):
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    try:
        args = _parser().parse_args(argv)
    except ValueError as e:
        err.write('%s\n' % e)
        return EXIT_USAGE
    except SystemExit as e:
        return 0 if e.code in (0, None) else EXIT_USAGE
    if args.version:
        out.write('%s %s\n' % (rules.TOOL, rules.VERSION))
        return EXIT_OK
    if args.command == 'check':
        try:
            r = gate.check(args.root, args.baseline, args.out)
        except Refusal as e:
            _refused(args.root, e, err)
            return EXIT_USAGE
        if args.json:
            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\n')
        else:
            _text_check(args.root, r, out)
        return {'passed': EXIT_OK, 'incomplete': EXIT_INCOMPLETE, 'failed': EXIT_FAILED}[r['verdict']]
    if args.command == 'baseline':
        try:
            r = gate.create(args.root, args.out, args.replace, source_roots=args.source_root, exclude=args.exclude, max_bytes=args.max_bytes,
                            max_complexity=args.max_complexity, max_fan_in=args.max_fan_in, max_fan_out=args.max_fan_out,
                            folder_depth=args.folder_depth)
        except Refusal as e:
            _refused(args.root, e, err)
            return EXIT_USAGE
        if args.json:
            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\n')
        else:
            _text_baseline(args.root, args.out, r, out)
        return EXIT_OK
    err.write('give a command: check or baseline\n')
    return EXIT_USAGE
