"""
What the tests share: the folders of the made-up projects, a way to run the command line, a work folder that is removed again, a way to make a
baseline of a project, and a maker of random projects whose answers are worked out again by tests/reader.py. MIT licence.
"""
import io
import json
import os
import random
import shutil
import tempfile
from contextlib import redirect_stderr, redirect_stdout

from architecture_gate import baseline, cli, gate

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(HERE, 'fixtures')
PROJECTS = os.path.join(FIXTURES, 'projects')
GOLDEN = os.path.join(FIXTURES, 'golden')
BASELINES = os.path.join(FIXTURES, 'baselines')


def project(name):
    return os.path.join(PROJECTS, name)


def file_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def run(argv):
    """(status, stdout, stderr) of the command line."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


class Work:
    """A work folder that is removed again. `root` is a copy of a project, when one is given."""

    def __init__(self, source=None):
        self.dir = tempfile.mkdtemp(prefix='architecture-gate-test')
        self.root = None
        if source:
            self.root = os.path.join(self.dir, 'project')
            shutil.copytree(source, self.root, ignore=shutil.ignore_patterns('__pycache__'))

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(text if isinstance(text, bytes) else text.encode('utf-8'))

    def remove(self, rel):
        os.remove(os.path.join(self.root, *rel.split('/')))

    def baseline(self, name='baseline.json', **given):
        """Writes the baseline of the root, with the parameters given, and returns its path."""
        path = self.path(name)
        gate.create(self.root, path, **given)
        return path

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def good_baseline(name='clean', **given):
    """(bytes, parsed baseline) of one of the projects."""
    w = Work()
    try:
        path = w.path('b.json')
        gate.create(project(name), path, **given)
        data = file_bytes(path)
    finally:
        w.cleanup()
    return data, baseline.loads(data)


def edit(data, f):
    """The bytes of a baseline after the function f has changed its parsed content; the hash is left as it was."""
    body = json.loads(data)
    f(body)
    return baseline.dumps(body)


def rehash(body):
    """Writes the hash of the content into the body, as the tool does."""
    from architecture_gate.report import canonical, sha256_hex
    without = {k: v for k, v in body.items() if k != 'content_sha256'}
    body['content_sha256'] = sha256_hex(canonical(without))
    return body


def edit_and_rehash(data, f):
    """The bytes of a baseline after f has changed it and the hash has been made again: what a person who edits by hand and knows the hash would write."""
    body = json.loads(data)
    f(body)
    rehash(body)
    return baseline.dumps(body)


def random_project(rng, n_files=None, packages=None):
    """
    A random project as {path: text}. The files are in a few packages and import each other in the forms that the tool reads (import, from-import of
    a module, from-import of a name, relative), at module scope, in an if, in a try, in a def and under TYPE_CHECKING, so that cycles of every kind
    occur. Some defs hold branches. Nothing in it is invalid.
    """
    n_files = n_files or rng.randint(3, 14)
    packages = packages or rng.randint(1, 3)
    names = []
    files = {}
    for p in range(packages):
        pkg = 'p%d' % p
        files['%s/__init__.py' % pkg] = rng.choice(['', '', 'X = 1\n'])
        for i in range(rng.randint(1, max(1, n_files // packages))):
            names.append((pkg, 'm%d' % i))
    # a sub-package now and then
    if rng.random() < 0.5:
        files['p0/sub/__init__.py'] = ''
        names.append(('p0.sub', 'leaf'))
    # and more of them, with two or three modules each, so that the folders at the second level import each other too
    for p in range(packages):
        for s in range(rng.choice([0, 0, 1, 2])):
            sub_pkg = 'p%d.s%d' % (p, s)
            files['p%d/s%d/__init__.py' % (p, s)] = ''
            for i in range(rng.randint(1, 3)):
                names.append((sub_pkg, 'n%d' % i))
    modules = sorted(set(names))
    bodies = {m: [] for m in modules}
    for (pkg, mod) in modules:
        for _ in range(rng.randint(0, 4)):
            tp, tm = rng.choice(modules)
            if (tp, tm) == (pkg, mod):
                continue
            form = rng.choice(['from-module', 'import', 'from-name', 'relative', 'import-as'])
            if form == 'from-module':
                stmt = 'from %s import %s' % (tp, tm)
            elif form == 'import':
                stmt = 'import %s.%s' % (tp, tm)
            elif form == 'import-as':
                stmt = 'import %s.%s as alias_%s' % (tp, tm, tm)
            elif form == 'from-name':
                stmt = 'from %s.%s import thing' % (tp, tm)
            else:
                if pkg == tp:
                    stmt = 'from . import %s' % tm
                else:
                    stmt = 'from %s import %s' % (tp, tm)
            where = rng.choice(['module', 'module', 'if', 'try', 'def', 'typing', 'with', 'class'])
            if where == 'module':
                bodies[(pkg, mod)].append(stmt + '\n')
            elif where == 'if':
                bodies[(pkg, mod)].append('if FLAG:\n    %s\n' % stmt)
            elif where == 'try':
                bodies[(pkg, mod)].append('try:\n    %s\nexcept ImportError:\n    pass\n' % stmt)
            elif where == 'def':
                bodies[(pkg, mod)].append('def late%d():\n    %s\n' % (len(bodies[(pkg, mod)]), stmt))
            elif where == 'typing':
                bodies[(pkg, mod)].append('if TYPE_CHECKING:\n    %s\n' % stmt)
            elif where == 'with':
                bodies[(pkg, mod)].append('with ctx():\n    %s\n' % stmt)
            else:
                bodies[(pkg, mod)].append('class K%d:\n    %s\n' % (len(bodies[(pkg, mod)]), stmt))
        for k in range(rng.randint(0, 3)):
            n = rng.choice([0, 1, 3, 10, 14, 15, 16, 20])
            bodies[(pkg, mod)].append('def f%d(a):\n%s    return 0\n' % (k, ''.join('    if a == %d:\n        return %d\n' % (i, i) for i in range(n))))
    for (pkg, mod), parts in bodies.items():
        head = 'from typing import TYPE_CHECKING\n\nFLAG = 1\n\n\ndef ctx():\n    return None\n\n\n'
        files['%s/%s.py' % (pkg.replace('.', '/'), mod)] = head + '\n'.join(parts)
    return files


def make_random(seed, **kw):
    return random_project(random.Random(seed), **kw)


def write_files(base, files):
    for rel, text in files.items():
        path = os.path.join(base, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(text if isinstance(text, bytes) else text.encode('utf-8'))


def module_env(**extra):
    """The environment of a program started from a test: the package of this folder first on the path, whatever else the test run has."""
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join([ROOT] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p])
    env.update(extra)
    return env


def run_module(argv, cwd=None, **extra):
    """The command line in a new process: the completed process, with text output."""
    import subprocess
    import sys
    return subprocess.run([sys.executable, '-m', 'architecture_gate'] + list(argv), capture_output=True, text=True, env=module_env(**extra), cwd=cwd)
