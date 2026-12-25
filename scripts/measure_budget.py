"""
Measures what the two runs cost, on the machine that runs them: the time of the baseline and of the check and the size of the baseline for a part of the
standard library, for a file with 4000 defs that are all over the limit, for a ring of 3000 files and for 3000 files that all import one file, and
the peak memory of the check of the standard library part in a new process. The tests of the budget use these functions and compare them with the
limits written in tests/test_budget.py. Run it to see the numbers:

    python scripts/measure_budget.py

MIT licence.
"""
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from architecture_gate import gate  # noqa: E402

STDLIB = sysconfig.get_paths()['stdlib']
# the folders of the standard library that hold the modules every program uses; the others hold tests, tools and bundled data
SKIP = ['/test', '/idlelib', '/lib2to3', '/site-packages', '/tkinter', '/turtledemo', '/ensurepip', '/distutils', '/config-*',
        '/lib-dynload', '/pydoc_data', '/venv', '/__phello__*', '/encodings', '/unittest']


def best_of(n, f):
    best, out = None, None
    for _ in range(n):
        start = time.perf_counter()
        out = f()
        took = time.perf_counter() - start
        best = took if best is None or took < best else best
    return best, out


def both(root, **given):
    """The time of the baseline, the time of the check and the size of the baseline, for a folder."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'b.json')

        def make():
            if os.path.exists(path):
                os.remove(path)
            return gate.create(root, path, **given)
        made, r = best_of(2, make)
        checked, c = best_of(2, lambda: gate.check(root, path))
        return {'baseline_seconds': made, 'check_seconds': checked, 'bytes': os.path.getsize(path), 'verdict': c['verdict'], 'summary': r['summary'],
                'read': r['coverage']['read']}


def stdlib_part():
    r = both(STDLIB, exclude=SKIP)
    r['files'] = r['summary']['files']
    return r


def _tree(files):
    d = tempfile.mkdtemp(prefix='budget')
    for name, text in files.items():
        path = os.path.join(d, *name.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            f.write(text)
    return d


def many_offenders(n=4000):
    """One file with n defs, each of complexity 16: the baseline holds n rows."""
    body = ''.join('def f%d(a):\n%s    return 0\n' % (i, ''.join('    if a == %d:\n        return %d\n' % (k, k) for k in range(15))) for i in range(n))
    d = _tree({'big.py': body})
    try:
        r = both(d)
        r['rows'] = r['summary']['offenders']
        r['bytes_per_row'] = r['bytes'] / max(1, r['rows'])
        return r
    finally:
        shutil.rmtree(d, ignore_errors=True)


def big_ring(n=3000):
    """n files that import the next one, the last the first: one group, n cyclic edges."""
    d = _tree({'m%d.py' % i: 'import m%d\n' % ((i + 1) % n) for i in range(n)})
    try:
        r = both(d)
        r['rows'] = r['summary']['cycle_edges']
        r['bytes_per_row'] = r['bytes'] / max(1, r['rows'])
        return r
    finally:
        shutil.rmtree(d, ignore_errors=True)


def big_hub(n=3000):
    """n files that all import one file: one fan-in hub of n, and n edges."""
    files = {'core.py': 'X = 1\n'}
    files.update({'m%d.py' % i: 'import core\n' for i in range(n)})
    d = _tree(files)
    try:
        return both(d, max_fan_in=20)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def worst_report(n=4000):
    """The largest report that a check can give for a file of n defs: the baseline holds none of them, so every def is a new offender and a row of the report."""
    from architecture_gate.report import canonical
    body = ''.join('def f%d(a):\n%s    return 0\n' % (i, ''.join('    if a == %d:\n        return %d\n' % (k, k) for k in range(15))) for i in range(n))
    small = _tree({'big.py': 'def f0(a):\n    return 0\n'})
    big = _tree({'big.py': body})
    try:
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'b.json')
            gate.create(small, path)
            seconds, r = best_of(2, lambda: gate.check(big, path))
            data = canonical(r)
        return {'seconds': seconds, 'bytes': len(data), 'rows': len(r['changes']), 'bytes_per_row': len(data) / max(1, len(r['changes'])), 'verdict': r['verdict']}
    finally:
        shutil.rmtree(small, ignore_errors=True)
        shutil.rmtree(big, ignore_errors=True)


def peak_memory_bytes():
    """The peak memory, in bytes, of a new process that checks the standard library part against its baseline and writes the report as JSON."""
    # On Linux the peak that getrusage gives for a new process also holds the size of the process that started it, so the process
    # reads its own peak from the kernel instead (VmHWM, in kilobytes). macOS gives the peak of the new process alone, in bytes.
    code = ('import io, sys\n'
            'from architecture_gate import cli\n'
            'out = io.StringIO()\n'
            'code = cli.main(sys.argv[1:], stdout=out)\n'
            'peak = None\n'
            'if sys.platform.startswith("linux"):\n'
            '    for line in open("/proc/self/status"):\n'
            '        if line.startswith("VmHWM:"):\n'
            '            peak = int(line.split()[1]) * 1024\n'
            'if peak is None:\n'
            '    import resource\n'
            '    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)\n'
            'print(code, peak)\n')
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join([ROOT] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p])
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'b.json')
        gate.create(STDLIB, path, exclude=SKIP)
        args = [sys.executable, '-c', code, 'check', STDLIB, '--baseline', path, '--json']
        r = subprocess.run(args, capture_output=True, env=env, cwd=tempfile.gettempdir())
    status, peak = r.stdout.split()[-2:]
    if int(status) != 0:
        raise RuntimeError('the command ended with %s: %s' % (status, r.stderr.decode('utf-8', 'replace')[-300:]))
    return int(peak)


def numbers():
    """The numbers that tests/reference/measured.json holds for one version of Python, under the names that the tests use."""
    s, o, r, h, w = stdlib_part(), many_offenders(), big_ring(), big_hub(), worst_report()
    return {
        'stdlib_baseline_seconds': round(s['baseline_seconds'], 3), 'stdlib_check_seconds': round(s['check_seconds'], 3), 'stdlib_bytes': s['bytes'],
        'offenders_baseline_seconds': round(o['baseline_seconds'], 3), 'offenders_check_seconds': round(o['check_seconds'], 3), 'offenders_bytes': o['bytes'],
        'offenders_bytes_per_row': round(o['bytes_per_row'], 1), 'ring_baseline_seconds': round(r['baseline_seconds'], 3),
        'ring_check_seconds': round(r['check_seconds'], 3), 'ring_bytes': r['bytes'], 'ring_bytes_per_row': round(r['bytes_per_row'], 1),
        'hub_baseline_seconds': round(h['baseline_seconds'], 3), 'hub_check_seconds': round(h['check_seconds'], 3), 'hub_bytes': h['bytes'],
        'report_seconds': round(w['seconds'], 3), 'report_bytes': w['bytes'], 'report_bytes_per_row': round(w['bytes_per_row'], 1),
        'memory_bytes': peak_memory_bytes(),
    }


def main(argv):
    if argv[1:] == ['--json']:
        import json
        print(json.dumps({'python': '%d.%d' % sys.version_info[:2], 'numbers': numbers(), 'stdlib_files': stdlib_part()['files']}))
        return 0
    print('python', '%d.%d.%d' % sys.version_info[:3], sys.platform)
    for name, f in (('standard library part', stdlib_part), ('4000 defs over the limit in one file', many_offenders),
                    ('ring of 3000 files', big_ring), ('3000 files that import one file', big_hub), ('the largest report', worst_report)):
        r = f()
        print(' ', name, {k: round(v, 3) if isinstance(v, float) else v for k, v in r.items() if k != 'summary'})
    print('  peak memory of a new process that checks the standard library part: %.0f MB' % (peak_memory_bytes() / 1e6))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
