"""
What must not change the answer: where the tree is, what the root folder is called, the order in which the files were made, the order of the options,
the hash seed of the interpreter, the number of threads that run at once, the time zone and the language of the machine, comments, blank lines and the
kind of line break. Rotation and translation of coordinates do not apply: the tool reads no coordinates. The nearest cases are the place of the tree
and the order of its files, and both are here. MIT licence.
"""
import json
import os
import random
import shutil
import tempfile
import threading
import unittest

from architecture_gate import baseline, gate
from architecture_gate.report import canonical

from tests.support import Work, file_bytes, make_random, project, run_module, write_files


def baseline_bytes(root, **given):
    w = Work()
    try:
        path = w.path('b.json')
        gate.create(root, path, **given)
        return file_bytes(path)
    finally:
        w.cleanup()


def without_input(data):
    """The body of a baseline without the hash of the input and the hash of the content: what is left when only the files' bytes differ."""
    body = json.loads(data)
    body['provenance'].pop('input_sha256')
    body.pop('content_sha256')
    return body


def without_params(data):
    body = without_input(data)
    body['provenance'].pop('parameters')
    return body


class Place(unittest.TestCase):
    def test_a_copy_at_another_place_gives_the_same_bytes(self):
        for name in ('cycle3', 'budget', 'hubs', 'implicit', 'folders'):
            first = baseline_bytes(project(name))
            w = Work()
            try:
                for where in ('copy', 'a/b/c/d', 'x y', 'caf\u00e9'):
                    dest = os.path.join(w.dir, *where.split('/'))
                    shutil.copytree(project(name), dest, ignore=shutil.ignore_patterns('__pycache__'))
                    self.assertEqual(baseline_bytes(dest), first, (name, where))
            finally:
                w.cleanup()

    def test_the_name_of_the_root_is_not_in_the_output(self):
        w = Work()
        try:
            dest = os.path.join(w.dir, 'a-very-special-root-name')
            shutil.copytree(project('cycle3'), dest, ignore=shutil.ignore_patterns('__pycache__'))
            self.assertNotIn(b'a-very-special-root-name', baseline_bytes(dest))
            path = w.path('b.json')
            gate.create(dest, path)
            self.assertNotIn('a-very-special-root-name', repr(gate.check(dest, path)))
        finally:
            w.cleanup()

    def test_a_root_given_with_a_trailing_slash_or_a_dot_segment_gives_the_same_bytes(self):
        first = baseline_bytes(project('cycle3'))
        self.assertEqual(baseline_bytes(project('cycle3') + os.sep), first)
        self.assertEqual(baseline_bytes(os.path.join(project('cycle3'), '.')), first)
        self.assertEqual(baseline_bytes(os.path.join(project('cycle3'), '..', 'cycle3')), first)

    def test_a_root_reached_through_a_link_gives_the_same_bytes(self):
        w = Work()
        try:
            link = w.path('link')
            os.symlink(project('cycle3'), link)
            self.assertEqual(baseline_bytes(link), baseline_bytes(project('cycle3')))
        finally:
            w.cleanup()


class Order(unittest.TestCase):
    def test_files_made_in_any_order_give_the_same_bytes(self):
        for seed in range(12):
            files = make_random(seed)
            names = sorted(files)
            outs = set()
            for k in range(4):
                order = list(names)
                random.Random(k * 100 + seed).shuffle(order)
                w = Work()
                try:
                    root = w.path('p')
                    os.makedirs(root)
                    write_files(root, {n: files[n] for n in order})
                    outs.add(baseline_bytes(root))
                finally:
                    w.cleanup()
            self.assertEqual(len(outs), 1, seed)

    def test_the_times_of_the_files_do_not_matter(self):
        w = Work(project('budget'))
        try:
            first = baseline_bytes(w.root)
            for i, (base, _, names) in enumerate(os.walk(w.root)):
                for n in names:
                    os.utime(os.path.join(base, n), (1000 + i, 5000000 - i))
            self.assertEqual(baseline_bytes(w.root), first)
        finally:
            w.cleanup()

    def test_the_order_of_the_options_does_not_matter(self):
        first = baseline_bytes(project('hubs'), exclude=['x1*', 'x2*', 'x3*'], source_roots=['.'])
        self.assertEqual(baseline_bytes(project('hubs'), exclude=['x3*', 'x1*', 'x2*', 'x1*']), first)
        w = Work(project('srclayout'))
        try:
            # the order of the source roots is a search order, so it is kept; the spelling and a root that is given twice are not
            a = baseline_bytes(w.root, source_roots=['src', '.'])
            c = baseline_bytes(w.root, source_roots=['src/', './', 'src'])
            self.assertEqual(a, c)
            b = baseline_bytes(w.root, source_roots=['.', 'src'])
            self.assertEqual(without_params(a), without_params(b))
            self.assertEqual(json.loads(b)['provenance']['parameters']['source_roots'], ['.', 'src'])
        finally:
            w.cleanup()

    def test_the_order_of_the_rows_is_the_order_of_the_bytes_of_the_names(self):
        w = Work()
        try:
            root = w.path('p')
            os.makedirs(root)
            write_files(root, {'B.py': 'def a(x):\n' + ''.join('    if x == %d:\n        return 1\n' % i for i in range(16)), 'a.py': 'def a(x):\n' + ''.join('    if x == %d:\n        return 1\n' % i for i in range(16)),
                               '_.py': 'def a(x):\n' + ''.join('    if x == %d:\n        return 1\n' % i for i in range(16))})
            body = json.loads(baseline_bytes(root))
            self.assertEqual([o['file'] for o in body['offenders']], ['B.py', '_.py', 'a.py'])
        finally:
            w.cleanup()


class FolderOrder(unittest.TestCase):
    def test_the_rows_of_folders_are_in_the_order_of_the_bytes_of_the_names(self):
        w = Work()
        try:
            root = w.path('p')
            os.makedirs(root)
            write_files(root, {
                'p/B/x.py': 'from p._ import y\n', 'p/_/y.py': 'from p.a import z\n', 'p/a/z.py': 'from p.B import x\n',
                'p/B/__init__.py': '', 'p/_/__init__.py': '', 'p/a/__init__.py': '', 'p/__init__.py': ''})
            body = json.loads(baseline_bytes(root))
            self.assertEqual(body['folder_cycles'], [['p/B', 'p/_'], ['p/_', 'p/a'], ['p/a', 'p/B']])
            self.assertEqual(body['cycles'], [['p/B/x.py', 'p/_/y.py'], ['p/_/y.py', 'p/a/z.py'], ['p/a/z.py', 'p/B/x.py']])
        finally:
            w.cleanup()

    def test_the_folders_are_the_same_wherever_the_tree_lies_and_in_any_order_of_the_files(self):
        files = {'a/b/x.py': 'from a.c import y\n', 'a/c/y.py': 'from a.b import x\n', 'a/b/__init__.py': '', 'a/c/__init__.py': '', 'a/__init__.py': ''}
        outs = set()
        for k in range(5):
            order = sorted(files)
            random.Random(k).shuffle(order)
            w = Work()
            try:
                root = w.path('where', 'deep', 'er') if k % 2 else w.path('here')
                os.makedirs(root)
                write_files(root, {n: files[n] for n in order})
                outs.add(baseline_bytes(root))
            finally:
                w.cleanup()
        self.assertEqual(len(outs), 1)


class SameState(unittest.TestCase):
    """Edits that leave the state as it was: the baseline differs in the hash of the input and in nothing else."""

    def edited(self, name, change):
        w = Work(project(name))
        try:
            before = baseline_bytes(w.root)
            for base, _, names in os.walk(w.root):
                for n in names:
                    if n.endswith('.py'):
                        path = os.path.join(base, n)
                        data = file_bytes(path)
                        with open(path, 'wb') as f:
                            f.write(change(data))
            after = baseline_bytes(w.root)
        finally:
            w.cleanup()
        return before, after

    def test_a_comment_and_blank_lines_change_the_hash_of_the_input_and_nothing_else(self):
        for name in ('cycle3', 'budget', 'hubs', 'conditional', 'implicit', 'folders'):
            before, after = self.edited(name, lambda d: b'# a comment at the top\n\n\n' + d + b'\n\n# and one at the end\n')
            self.assertNotEqual(before, after, name)
            self.assertEqual(without_input(before), without_input(after), name)
            self.assertNotEqual(json.loads(before)['provenance']['input_sha256'], json.loads(after)['provenance']['input_sha256'])

    def test_a_comment_in_every_line_does_not_change_the_state(self):
        before, after = self.edited('budget', lambda d: b''.join(l.rstrip(b'\n') + b'  # note\n' if l.strip() else l for l in d.splitlines(True)))
        self.assertEqual(without_input(before), without_input(after))

    def test_the_line_break_of_windows_does_not_change_the_state(self):
        for name in ('cycle3', 'budget', 'deferred', 'folders'):
            before, after = self.edited(name, lambda d: d.replace(b'\n', b'\r\n'))
            self.assertEqual(without_input(before), without_input(after), name)

    def test_the_line_break_of_old_macs_does_not_change_the_state_of_a_file_that_python_reads_so(self):
        before, after = self.edited('deferred', lambda d: d.replace(b'\n', b'\r'))
        self.assertEqual(without_input(before), without_input(after))

    def test_tabs_for_spaces_do_not_change_the_state(self):
        before, after = self.edited('budget', lambda d: d.replace(b'    ', b'\t'))
        self.assertEqual(without_input(before), without_input(after))

    def test_a_byte_order_mark_does_not_change_the_state(self):
        before, after = self.edited('cycle3', lambda d: b'\xef\xbb\xbf' + d)
        self.assertEqual(without_input(before), without_input(after))

    def test_a_file_that_is_not_python_does_not_change_anything(self):
        w = Work(project('cycle3'))
        try:
            before = baseline_bytes(w.root)
            for name, data in (('README.md', b'# notes\n'), ('data.json', b'{}'), ('x.pyc', b'\x00\x01'), ('script.sh', b'#!/bin/sh\n'), ('cycle3/data.txt', b'x'),
                               ('cycle3/mod.pyi', b'def f(): ...\n'), ('cycle3/PY.PY', b'def (:\n'), ('.hidden', b'x')):
                w.write(name, data)
            self.assertEqual(baseline_bytes(w.root), before)
        finally:
            w.cleanup()

    def test_a_cache_folder_does_not_change_anything(self):
        w = Work(project('cycle3'))
        try:
            before = baseline_bytes(w.root)
            w.write('cycle3/__pycache__/a.cpython-313.pyc', b'\x00')
            w.write('cycle3/__pycache__/junk.py', b'def (:\n')
            w.write('.git/hooks/x.py', b'def (:\n')
            w.write('node_modules/x/y.py', b'def (:\n')
            self.assertEqual(baseline_bytes(w.root), before)
        finally:
            w.cleanup()

    def test_an_edit_inside_a_def_that_adds_no_branch_does_not_change_the_state(self):
        before, after = self.edited('budget', lambda d: d.replace(b'return 0', b'return 12345'))
        self.assertEqual(without_input(before), without_input(after))

    def test_a_def_moved_down_the_file_is_the_same_def(self):
        before, after = self.edited('budget', lambda d: b'\n' * 40 + d)
        self.assertEqual(without_input(before), without_input(after))


class Machine(unittest.TestCase):
    def test_the_hash_seed_of_the_interpreter_does_not_matter(self):
        w = Work(project('cycle3'))
        try:
            outs = set()
            for i, seed in enumerate(('0', '1', '2', '4294967295', 'random', 'random')):
                path = w.path('b-%d.json' % i)
                r = run_module(['baseline', w.root, '--out', path], PYTHONHASHSEED=seed)
                self.assertEqual((r.returncode, r.stderr), (0, ''), seed)
                outs.add(file_bytes(path))
            self.assertEqual(len(outs), 1)
            self.assertEqual(outs.pop(), baseline_bytes(w.root))
        finally:
            w.cleanup()

    def test_the_hash_seed_does_not_change_the_check(self):
        w = Work(project('cycle3'))
        try:
            base = w.baseline()
            w.write('cycle3/d.py', 'from cycle3 import a\n\n\ndef fd():\n    return a.fa\n')
            w.write('cycle3/a.py', 'from cycle3 import b, d\n\n\ndef fa():\n    return b.fb\n')
            outs = {run_module(['check', w.root, '--baseline', base, '--json'], PYTHONHASHSEED=s).stdout for s in ('0', '7', 'random', 'random')}
            self.assertEqual(len(outs), 1)
        finally:
            w.cleanup()

    def test_the_time_zone_and_the_language_do_not_matter(self):
        w = Work(project('budget'))
        try:
            outs = set()
            for tz, lang in (('UTC', 'C'), ('Asia/Tokyo', 'de_DE.UTF-8'), ('America/Los_Angeles', 'tr_TR.UTF-8'), ('Pacific/Kiritimati', 'POSIX')):
                path = w.path('b-%s.json' % tz.replace('/', '-'))
                r = run_module(['baseline', w.root, '--out', path], TZ=tz, LANG=lang, LC_ALL=lang)
                self.assertEqual(r.returncode, 0, (tz, lang, r.stderr))
                outs.add(file_bytes(path))
            self.assertEqual(len(outs), 1)
        finally:
            w.cleanup()

    def test_the_working_folder_does_not_matter(self):
        w = Work(project('budget'))
        try:
            outs = set()
            for cwd in (w.dir, w.root, '/', tempfile.gettempdir()):
                path = w.path('b-%d.json' % len(outs))
                r = run_module(['baseline', w.root, '--out', path], cwd=cwd)
                self.assertEqual(r.returncode, 0, r.stderr)
                outs.add(file_bytes(path))
                os.remove(path)
            self.assertEqual(len(outs), 1)
        finally:
            w.cleanup()

    def test_many_threads_at_once_give_the_same_bytes(self):
        w = Work(project('cycle3'))
        try:
            base = w.baseline()
            w.write('cycle3/d.py', 'from cycle3 import a\n\n\ndef fd():\n    return a.fa\n')
            w.write('cycle3/a.py', 'from cycle3 import b, d\n\n\ndef fa():\n    return b.fb\n')
            want = canonical(gate.check(w.root, base))
            out, errors = [], []

            def work():
                try:
                    for _ in range(5):
                        out.append(canonical(gate.check(w.root, base)))
                except Exception as e:  # reported below
                    errors.append(repr(e))
            threads = [threading.Thread(target=work) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.assertEqual((len(out), set(out)), (30, {want}))
        finally:
            w.cleanup()

    def test_several_programs_at_once_give_the_same_bytes(self):
        import subprocess
        import sys
        from tests.support import module_env
        w = Work(project('cycle3'))
        try:
            procs = []
            for i in range(4):
                procs.append(subprocess.Popen([sys.executable, '-m', 'architecture_gate', 'baseline', w.root, '--out', w.path('b%d.json' % i)],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=module_env(PYTHONHASHSEED='random')))
            for p in procs:
                p.wait()
                self.assertEqual(p.returncode, 0, p.stderr.read())
                p.stderr.close()
            self.assertEqual(len({file_bytes(w.path('b%d.json' % i)) for i in range(4)}), 1)
        finally:
            w.cleanup()

    def test_a_run_twice_gives_the_same_bytes(self):
        w = Work(project('hubs'))
        try:
            base = w.baseline(max_fan_in=21, max_fan_out=21)
            self.assertEqual(canonical(gate.check(w.root, base)), canonical(gate.check(w.root, base)))
            self.assertEqual(file_bytes(base), baseline_bytes(w.root, max_fan_in=21, max_fan_out=21))
        finally:
            w.cleanup()


class TheGoldenFilesTravel(unittest.TestCase):
    def test_a_baseline_made_in_one_place_is_read_and_used_in_another(self):
        w = Work(project('cycle3'))
        v = Work(project('cycle3'))
        try:
            base = w.baseline()
            moved = v.path('elsewhere', 'b.json')
            os.makedirs(os.path.dirname(moved))
            shutil.copyfile(base, moved)
            self.assertEqual(file_bytes(moved), file_bytes(base))
            r = gate.check(v.root, moved)
            self.assertEqual((r['verdict'], r['changes']), ('passed', []))
            self.assertEqual(baseline.loads(file_bytes(moved)), json.loads(file_bytes(base)))
        finally:
            w.cleanup()
            v.cleanup()


if __name__ == '__main__':
    unittest.main()
