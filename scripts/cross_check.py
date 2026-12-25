"""
Checks the gate against a reader that shares no code with it and none with code-facts. A folder is copied without its tests to a work folder, and the
copy is read twice: by the gate (code-facts and then the gate's own state) and by tests/reader.py, which uses the ast of the interpreter and works the
cycles out again from the closure of the edges. The two must give the same files that parse, the same edges with their relation and the kinds of the
imports that make them, the same complexity for every def, and, for several settings of the limits, the same cyclic edges and groups, the same
groups that deferred imports add, the same offenders with their place among defs of one name and the same hubs. Then cycles are injected into the copy,
one at a time: an import at module scope that closes a cycle must be found as new, with the edges that the reader expects, and the same import written
in a def must not add a cycle (it can still make a file a hub, which the gate reports). Every difference is printed. Numbers are printed; names of files are printed only for a difference.

    python scripts/cross_check.py FOLDER [--package] [--trials N] [--seed N] [--skip NAME ...]

FOLDER is copied with its folders that hold tests left out. With --package the folder is copied under its own name, so that its modules keep the name of
the package (the way a project is checked from the folder above it); otherwise its contents are the root, as for the standard library. Exit status 0
when nothing differs. MIT licence.
"""
import argparse
import os
import random
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from architecture_gate import compare, facts, gate, options, rules, state  # noqa: E402
from architecture_gate.errors import Refusal  # noqa: E402
from tests import reader  # noqa: E402

SKIP = ('test', 'tests', 'idlelib', 'lib2to3', 'tkinter', 'turtledemo', 'site-packages', '__pycache__', 'ensurepip', 'distutils', 'lib-dynload', 'pydoc_data',
        'venv', 'encodings', 'unittest', '.git')
SETTINGS = ((15, 20, 20), (10, 10, 10), (5, 5, 5), (30, 40, 40))
FOLDER_DEPTHS = (1, 2, 3)


def copy_tree(src, dst, package, skip):
    """Copies the .py files of the folder without the folders that are named, to `dst` (under the name of the folder when `package`). Returns the count."""
    base = os.path.join(dst, os.path.basename(os.path.normpath(src))) if package else dst
    n = 0
    for folder, dirs, names in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in skip and not d.startswith('config-'))
        for name in sorted(names):
            if name.endswith('.py') and os.path.isfile(os.path.join(folder, name)):
                rel = os.path.relpath(os.path.join(folder, name), src)
                target = os.path.join(base, rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(os.path.join(folder, name), target)
                n += 1
    return n


def mine(root, **given):
    params = options.normalize(**given)
    f = facts.read(root, params['source_roots'], params['exclude'], params['max_bytes'])
    return state.measure(f, params), f, params


def differences(root):
    """(list of differences, numbers) between the gate and the reader on a folder, for every setting of the limits."""
    diff = []
    s0, f, _ = mine(root)
    r = reader.read(root)
    reader_edges = {e: (v['relation'], v['kinds']) for e, v in r['edges'].items()}
    gate_edges = {(a, b): (rel, set(k)) for a, b, rel, k in f['edges']}
    bad_parse = {e['path'] for e in f['coverage']['parse_errors']}
    if sorted(set(f['files']) - bad_parse) != r['parsed']:
        diff.append('files that parse: %d against %d' % (len(set(f['files']) - bad_parse), len(r['parsed'])))
    for e in sorted(set(gate_edges) | set(reader_edges)):
        if gate_edges.get(e) != reader_edges.get(e):
            diff.append('edge %s -> %s: %s against %s' % (e[0], e[1], gate_edges.get(e), reader_edges.get(e)))
    mine_defs = {(a, q, line): c for a, q, line, c in f['functions']}
    their_defs = {(a, q, line): c for a, ds in r['defs'].items() for q, line, c in ds}
    for d in sorted(set(mine_defs) | set(their_defs)):
        if mine_defs.get(d) != their_defs.get(d):
            diff.append('def %s %s line %d: %s against %s' % (d[0], d[1], d[2], mine_defs.get(d), their_defs.get(d)))
    for cx, fi, fo in SETTINGS:
        got, _, _ = mine(root, max_complexity=cx, max_fan_in=fi, max_fan_out=fo)
        want = reader.expected_state(root, ('.',), cx, fi, fo)
        for key in ('cycles', 'groups', 'deferred_groups', 'deferred_files', 'offenders', 'fan_in', 'fan_out', 'files'):
            if got[key] != want[key]:
                diff.append('state %s at limits %s: %s against %s' % (key, (cx, fi, fo), _short(got[key]), _short(want[key])))
    for depth in FOLDER_DEPTHS:
        got, _, _ = mine(root, folder_depth=depth)
        want = reader.expected_state(root, ('.',), folder_depth=depth)
        for key in ('folder_cycles', 'folder_groups', 'folder_deferred_groups', 'folder_deferred_folders'):
            if got[key] != want[key]:
                diff.append('state %s at folder depth %d: %s against %s' % (key, depth, _short(got[key]), _short(want[key])))
    numbers = {
        'files': len(f['files']), 'parsed': f['coverage']['parsed'], 'edges': len(gate_edges), 'defs': len(mine_defs),
        'module_scope_edges': s0['module_scope_edges'], 'cycle_groups': len(s0['groups']), 'cycle_files': sum(len(g) for g in s0['groups']),
        'cyclic_edges': len(s0['cycles']), 'with_deferred_groups': s0['deferred_groups'], 'with_deferred_files': s0['deferred_files'],
        'folder_cycle_groups': len(s0['folder_groups']), 'folder_cycle_folders': sum(len(g) for g in s0['folder_groups']),
        'folder_cyclic_edges': len(s0['folder_cycles']), 'folder_with_deferred_groups': s0['folder_deferred_groups'],
        'folder_with_deferred_folders': s0['folder_deferred_folders'],
        'offenders_at_15': len(s0['offenders']), 'fan_in_hubs_at_20': len(s0['fan_in']), 'fan_out_hubs_at_20': len(s0['fan_out']),
        'skipped': len(f['coverage']['skipped']), 'parse_errors': len(f['coverage']['parse_errors']), 'unresolved_imports': len(f['coverage']['unresolved_imports']),
        'complete': facts.is_complete(f),
    }
    return diff, numbers, f


def _short(x):
    text = repr(x)
    return text if len(text) < 200 else text[:200] + '...'


def candidates(root):
    """Module-scope edges that lie on no cycle, between files with a module name: where an import can be added that closes a cycle."""
    r = reader.read(root)
    tree = r['tree']
    module = [e for e, v in r['edges'].items() if v['kinds'] & set(reader.MODULE_SCOPE)]
    _, cyc = reader.cycles(r['files'], module)
    cyclic = set(cyc)
    out = []
    for (u, v) in sorted(module):
        if u != v and (u, v) not in cyclic and (u, v) not in cyclic and tree.module.get(u) and v in r['parsed']:
            out.append((u, v, tree.module[u]))
    return out


def inject(root, seed, trials):
    """Closes a cycle by an import at module scope, and then writes the same import in a def, for a number of edges. Returns (differences, counts)."""
    diff = []
    counts = {'tried': 0, 'found as new': 0, 'deferred without a cycle': 0}
    cands = candidates(root)
    if not cands:
        return diff, counts
    rng = random.Random(seed)
    picked = rng.sample(cands, min(trials, len(cands)))
    before, _, params = mine(root)
    for u, v, name in picked:
        path = os.path.join(root, *v.split('/'))
        with open(path, 'rb') as fh:
            original = fh.read()
        try:
            for how, text in (('module', b'\nimport %s\n' % name.encode('ascii')), ('deferred', b'\n\ndef injected_late_import():\n    import %s\n' % name.encode('ascii'))):
                with open(path, 'wb') as fh:
                    fh.write(original + text)
                after, f, _ = mine(root)
                want = reader.expected_state(root)
                counts['tried'] += 1
                for key in ('cycles', 'groups', 'deferred_groups', 'deferred_files', 'folder_cycles', 'folder_groups', 'folder_deferred_groups', 'folder_deferred_folders', 'offenders', 'fan_in', 'fan_out'):
                    if after[key] != want[key]:
                        diff.append('injected %s into %s: state %s differs' % (how, v, key))
                rows = compare.compare(before, after)
                verdict = compare.verdict(rows, facts.is_complete(f))
                new = {(r['from'], r['to']) for r in rows if r['check'] == 'cycles' and r['change'] == 'new'}
                if how == 'module':
                    if (u, v) in new and (v, u) in new and verdict == 'failed':
                        counts['found as new'] += 1
                    else:
                        diff.append('injected module-scope import of %s into %s was not found as a new cycle (verdict %s)' % (u, v, verdict))
                else:
                    # a def adds an edge that is not at module scope: no cyclic edge may be new. The edge can still make a file a hub or a worse hub, which
                    # the gate reports, so a failure is only wrong when a row other than a hub row is behind it
                    other = [r for r in rows if r['change'] in compare.FAILING and r['check'] not in ('fan-in', 'fan-out')]
                    if not new and not other:
                        counts['deferred without a cycle'] += 1
                    else:
                        diff.append('an import of %s in a def of %s made a cycle or another row that is not a hub' % (u, v))
        finally:
            with open(path, 'wb') as fh:
                fh.write(original)
    return diff, counts


def through_the_files(root):
    """The two commands on the folder, the way that a workflow runs them: a baseline, then a check that passes. Returns the differences found."""
    diff = []
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'b.json')
        try:
            gate.create(root, path)
        except Refusal as e:
            return ['the baseline was refused: %s' % e.code]
        try:
            r = gate.check(root, path)
        except Refusal as e:
            return ['the check against its own baseline was refused: %s' % e.code]
        if r['verdict'] != 'passed' or r['changes']:
            diff.append('the check against its own baseline gave %s with %d changes' % (r['verdict'], len(r['changes'])))
    return diff


def main(argv):
    ap = argparse.ArgumentParser(description='cross check of the gate against an independent reader')
    ap.add_argument('folder')
    ap.add_argument('--package', action='store_true')
    ap.add_argument('--trials', type=int, default=12)
    ap.add_argument('--seed', type=int, default=20261225)
    ap.add_argument('--skip', action='append', default=[])
    ap.add_argument('--label', default=None)
    args = ap.parse_args(argv[1:])
    label = args.label or os.path.basename(os.path.normpath(args.folder))
    skip = set(SKIP) | set(args.skip)
    with tempfile.TemporaryDirectory(prefix='cross') as work:
        n = copy_tree(args.folder, work, args.package, skip)
        print('%s: %d files copied' % (label, n), flush=True)
        diff, numbers, f = differences(work)
        print('  numbers:', numbers, flush=True)
        total = list(diff)
        if numbers['complete']:
            total += through_the_files(work)
        else:
            print('  not read completely, so no baseline is made of it: %d skipped, %d not parsed, %d imports not resolved' %
                  (numbers['skipped'], numbers['parse_errors'], numbers['unresolved_imports']), flush=True)
        d2, counts = inject(work, args.seed, args.trials)
        total += d2
        print('  injected:', counts, flush=True)
    for line in total[:40]:
        print('  DIFFERENCE', line)
    print('%s: %d differences' % (label, len(total)))
    return 1 if total else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
