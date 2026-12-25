"""
Makes the fixtures of the tests: the made-up projects, each one small enough to count by hand, and the golden files that the tool writes for
some of them (baselines with the default parameters and with others, and one report). With --check it writes nothing and says which file is
not the file that the tool makes now. MIT licence.

    python scripts/make_fixtures.py [--check]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from architecture_gate import gate  # noqa: E402
from architecture_gate.report import canonical  # noqa: E402

FIXTURES = os.path.join(ROOT, 'tests', 'fixtures')
PROJECTS = os.path.join(FIXTURES, 'projects')
GOLDEN = os.path.join(FIXTURES, 'golden')
GRAMMAR = '3.13'


def package(name, modules, init=''):
    """The files of a package: its __init__.py and one file for each module given as {name: text}."""
    out = {'%s/__init__.py' % name: init}
    for m, text in modules.items():
        out['%s/%s.py' % (name, m)] = text
    return out


def branches(n, indent=4, var='a'):
    """The lines of n ifs one after the other, each one a branch of complexity 1, at the indent given."""
    pad = ' ' * indent
    return ''.join('%sif %s == %d:\n%s    return %d\n' % (pad, var, i, pad, i) for i in range(1, n + 1))


def make_projects():
    p = {}
    # a chain of three files and nothing else: no cycle, no def over the budget, no hub
    p['clean'] = package('clean', {
        'a': 'from clean import b\n\n\ndef run(x):\n    return b.go(x)\n',
        'b': 'from clean import c\n\n\ndef go(x):\n    return c.leaf(x)\n',
        'c': 'def leaf(x):\n    return x\n',
    })
    # the same chain with one more import, so that c reaches a again: a cycle of three files at module scope
    p['clean_cycle'] = package('clean', {
        'a': 'from clean import b\n\n\ndef run(x):\n    return b.go(x)\n',
        'b': 'from clean import c\n\n\ndef go(x):\n    return c.leaf(x)\n',
        'c': 'from clean import a\n\n\ndef leaf(x):\n    return a.run\n',
    })
    p['cycle2'] = package('cycle2', {
        'a': 'from cycle2 import b\n\n\ndef fa():\n    return b.fb\n',
        'b': 'from cycle2 import a\n\n\ndef fb():\n    return a.fa\n',
    })
    # a cycle of three files, and a fourth file that imports into it from outside
    p['cycle3'] = package('cycle3', {
        'a': 'from cycle3 import b\n\n\ndef fa():\n    return b.fb\n',
        'b': 'from cycle3 import c\n\n\ndef fb():\n    return c.fc\n',
        'c': 'from cycle3 import a\n\n\ndef fc():\n    return a.fa\n',
        'd': 'from cycle3 import a\n\n\ndef fd():\n    return a.fa\n',
    })
    # a closes only inside a function: it does not run at import and is not at module scope
    p['deferred'] = package('deferred', {
        'a': 'from deferred import b\n\n\ndef fa():\n    return b.late\n',
        'b': 'def late():\n    from deferred import a\n    return a\n',
    })
    # a closes only under TYPE_CHECKING, which does not run
    p['typeonly'] = package('typeonly', {
        'a': 'from typeonly import b\n\n\ndef fa():\n    return b\n',
        'b': 'from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from typeonly import a\n\n\ndef fb():\n    return 1\n',
    })
    # a closes in a try at module level, which runs
    p['conditional'] = package('conditional', {
        'a': 'from conditional import b\n\n\ndef fa():\n    return b\n',
        'b': 'try:\n    from conditional import a\nexcept ImportError:\n    a = None\n\n\ndef fb():\n    return a\n',
    })
    # a package that imports a module that imports a module of a sub-package: the cycle is made by the __init__.py of the sub-package, which runs first
    files = package('top', {'other': 'import top.sub.leaf\n\n\ndef fo():\n    return top.sub.leaf\n'})
    files['top/sub/__init__.py'] = 'from top import other\n'
    files['top/sub/leaf.py'] = 'def fl():\n    return 1\n'
    p['implicit'] = files
    # relative imports of the three forms
    p['relative'] = package('rel', {
        'a': 'from . import b\n\n\ndef fa():\n    return b\n',
        'b': 'from .c import thing\n\n\ndef fb():\n    return thing\n',
        'c': 'thing = 1\n',
    })
    # the budget: defs of known complexity, and two defs with the same name
    fns = (
        'def exactly_15(a):\n' + branches(14) + '    return 0\n\n\n'
        'def over_by_one(a):\n' + branches(15) + '    return 0\n\n\n'
        'def very_complex(a):\n' + branches(24) + '    return 0\n\n\n'
        'def mixed(items):\n'
        '    total = 0\n'
        '    for i in items:\n'
        '        if i and i > 0:\n'
        '            total += i\n'
        '        elif i:\n'
        '            total -= 1\n'
        '    while total > 10:\n'
        '        total -= 1\n'
        '    return [x for x in items if x]\n\n\n'
        'def outer(a):\n'
        '    def inner(b):\n' + branches(20, 8, 'b') + '        return 0\n'
        '    return inner(a)\n\n\n'
        'class Holder:\n'
        '    def method(self, a):\n' + branches(19, 8) + '        return 0\n\n\n'
        'def twice(a):\n' + branches(15) + '    return 1\n\n\n'
        'def twice(a):\n' + branches(16) + '    return 2\n'
    )
    p['budget'] = package('budget', {'fns': fns})
    # a file that 22 files import, and a file that imports 22 files
    hubs = {'core': 'def core():\n    return 1\n'}
    for i in range(1, 23):
        hubs['imp%02d' % i] = 'from hubs import core\n\n\ndef f%d():\n    return core.core\n' % i
        hubs['leaf%02d' % i] = 'def leaf%d():\n    return %d\n' % (i, i)
    hubs['wide'] = ''.join('from hubs import leaf%02d\n' % i for i in range(1, 23)) + '\n\ndef wide():\n    return 1\n'
    p['hubs'] = package('hubs', hubs)
    # a project of which three files do not read
    files = package('broken', {'ok': 'def fine():\n    return 1\n', 'syntax': 'def (:\n    pass\n'})
    files['broken/nulls.py'] = b'x = 1\n\x00\x00\n'
    p['broken'] = files
    # a source layout: the package is below src, and a script outside it imports it
    files = {'src/lib/__init__.py': '', 'src/lib/a.py': 'from lib import b\n\n\ndef fa():\n    return b\n', 'src/lib/b.py': 'def fb():\n    return 1\n',
             'main.py': 'from lib import a\n\n\ndef main():\n    return a.fa\n'}
    p['srclayout'] = files
    # an import that goes above the top, and a dynamic import that cannot be turned into an edge
    p['beyond'] = package('beyond', {'a': 'from ... import x\n'})
    p['dynamic'] = package('dyn', {
        'a': 'import importlib\n\nrel = importlib.import_module(".c")\n',
        'b': 'mod = __import__("dyn.c")\n',
        'c': 'def fc():\n    return 1\n',
    })
    # the shape of a package with folders: alpha and beta import each other at module scope, in two different pairs of files, so that no
    # file is in a cycle and two folders are; gamma and delta close their cycle only inside a def; top.py stands above the folders
    p['folders'] = {
        'fold/__init__.py': '',
        'fold/top.py': 'from fold.gamma import a\n\n\ndef t():\n    return a.fa\n',
        'fold/alpha/__init__.py': '',
        'fold/alpha/a.py': 'from fold.beta import x\n\n\ndef fa():\n    return x.fx\n',
        'fold/alpha/b.py': 'def fb():\n    return 1\n',
        'fold/beta/__init__.py': '',
        'fold/beta/x.py': 'def fx():\n    return 1\n',
        'fold/beta/y.py': 'from fold.alpha import b\n\n\ndef fy():\n    return b.fb\n',
        'fold/gamma/__init__.py': '',
        'fold/gamma/a.py': 'from fold.delta import e1\n\n\ndef fa():\n    return e1.fe\n',
        'fold/gamma/a2.py': 'from fold import top\n\n\ndef fa2():\n    return top.t\n',
        'fold/delta/__init__.py': '',
        'fold/delta/e1.py': 'def fe():\n    return 1\n',
        'fold/delta/e2.py': 'def fe2():\n    from fold.gamma import a2\n    return a2.fa2\n',
    }
    return p


def write_tree(base, files):
    for rel, text in files.items():
        path = os.path.join(base, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(text if isinstance(text, bytes) else text.encode('utf-8'))


def golden_files():
    """{file name: bytes} for the golden files, written by the tool from the projects as they are on disk."""
    out = {}
    runs = [('clean', {}), ('cycle3', {}), ('deferred', {}), ('implicit', {}), ('budget', {}), ('folders', {}),
            ('hubs', {'max_fan_in': 21, 'max_fan_out': 21}), ('srclayout', {'source_roots': ['src']})]
    import tempfile
    from architecture_gate import baseline
    with tempfile.TemporaryDirectory() as work:
        for name, given in runs:
            target = os.path.join(work, name + '.json')
            gate.create(os.path.join(PROJECTS, name), target, **given)
            with open(target, 'rb') as f:
                out['%s.baseline.json' % name] = f.read()
        r = gate.check(os.path.join(PROJECTS, 'clean_cycle'), os.path.join(work, 'clean.json'))
        del baseline
    # the report names the grammar of the Python that read the files, and the golden file is made for one of them
    r['coverage']['grammar'] = GRAMMAR
    out['clean_cycle-against-clean.report.json'] = canonical(r) + b'\n'
    return out


def tree_of(folder):
    found = {}
    for base, _, names in os.walk(folder):
        for n in names:
            full = os.path.join(base, n)
            with open(full, 'rb') as f:
                found[os.path.relpath(full, folder).replace(os.sep, '/')] = f.read()
    return found


def main(argv):
    check = '--check' in argv
    wanted = {}
    for name, files in make_projects().items():
        for rel, text in files.items():
            wanted['projects/%s/%s' % (name, rel)] = text if isinstance(text, bytes) else text.encode('utf-8')
    # the golden files are made from the projects on disk, so the projects are written first
    different = []
    if check:
        have = tree_of(PROJECTS)
        for rel, data in wanted.items():
            if have.get(rel[len('projects/'):]) != data:
                different.append(rel)
        for rel in have:
            if 'projects/' + rel not in wanted:
                different.append('projects/' + rel + ' (not made by this script)')
    else:
        for rel, data in wanted.items():
            path = os.path.join(FIXTURES, *rel.split('/'))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(data)
    made = golden_files()
    os.makedirs(GOLDEN, exist_ok=True)
    for name, data in made.items():
        path = os.path.join(GOLDEN, name)
        if check:
            try:
                with open(path, 'rb') as f:
                    if f.read() != data:
                        different.append('golden/' + name)
            except OSError:
                different.append('golden/' + name + ' (missing)')
        else:
            with open(path, 'wb') as f:
                f.write(data)
    from architecture_gate.report import rules_sha256
    stored = os.path.join(os.path.dirname(FIXTURES), 'rules_sha256.txt')
    if check:
        try:
            with open(stored, encoding='ascii') as f:
                if f.read().strip() != rules_sha256():
                    different.append('rules_sha256.txt')
        except OSError:
            different.append('rules_sha256.txt (missing)')
    else:
        with open(stored, 'w', encoding='ascii') as f:
            f.write(rules_sha256() + '\n')
    if check:
        have = set(os.listdir(GOLDEN)) if os.path.isdir(GOLDEN) else set()
        for name in sorted(have - set(made)):
            different.append('golden/' + name + ' (not made by this script)')
        for d in different:
            print(d)
        print('%d files, %d differ' % (len(wanted) + len(made) + 1, len(different)))
        return 1 if different else 0
    print('%d files written' % (len(wanted) + len(made) + 1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
