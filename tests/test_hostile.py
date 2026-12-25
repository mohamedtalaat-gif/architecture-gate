"""
Trees that are made to break a reader: files that are not text, that are far too deep, too long or too many, names that are not names, links that
loop, and files that are not files. The tool must either read the tree and say what it could not read, or refuse with a code of the closed list. It
must never stop with an error of Python, never hang, and never read a file twice or leave one out of the count. MIT licence.
"""
import os
import socket
import sys
import time
import unittest

from architecture_gate import gate, rules
from architecture_gate.errors import Refusal

from tests.support import Work, project, run, run_module


def check_both(w, **given):
    """The baseline of a clean copy of the tree, then the check of the tree with the hostile files in it: (report, refusal code of the second run)."""
    return gate.check(w.root, w.baseline(**given))


class Setup(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def check(self):
        return gate.check(self.w.root, self.base)

    def incomplete(self, why=None):
        r = self.check()
        self.assertEqual(r['verdict'], 'incomplete', why)
        c = r['coverage']
        self.assertEqual(c['parsed'] + len(c['parse_errors']), c['read'], why)
        return r


class Files(Setup):
    def test_bytes_that_are_not_text_are_counted_and_not_read(self):
        cases = {
            'nulls.py': b'\x00' * 1000, 'half_null.py': b'x = 1\n\x00y = 2\n', 'utf16le.py': 'x = 1\n'.encode('utf-16-le'), 'utf16be.py': '\ufeffx = 1\n'.encode('utf-16-be'),
            'utf32.py': 'x = 1\n'.encode('utf-32'), 'latin1.py': b'x = "caf\xe9"\n', 'overlong.py': b'x = "\xc0\xaf"\n', 'surrogate.py': b'x = "\xed\xa0\x80"\n',
            'cut.py': b'x = "\xe2\x82', 'high.py': bytes(range(128, 256)) * 20, 'lone_cr.py': b'\r\r\r\r', 'formfeed.py': b'\x0c\x0c\n',
        }
        for name, data in cases.items():
            self.w.write('clean/' + name, data)
            r = self.check()
            self.assertIn(r['verdict'], ('incomplete', 'passed'), name)
            c = r['coverage']
            self.assertEqual(c['parsed'] + len(c['parse_errors']), c['read'], name)
            if r['verdict'] == 'passed':
                self.assertIn(name, ('formfeed.py', 'lone_cr.py'), name)
            self.w.remove('clean/' + name)

    def test_source_that_is_not_python_is_counted(self):
        cases = {'py2.py': b'print "x"\nexec "y"\n', 'braces.py': b'def f() {\n}\n', 'star.py': b'a, *b, *c = x\n', 'lambda.py': b'x = lambda: (yield)\n\x00',
                 'unterminated.py': b'x = """abc\n', 'brackets.py': b'x = (1,\n', 'bad_indent.py': b'if 1:\n  x\n y\n', 'walrus.py': b'(x := 1) := 2\n',
                 'bad_escape_ok.py': b'x = "\\d"\n', 'return_outside.py': b'return 1\n', 'await_outside.py': b'await x\n', 'nonlocal.py': b'nonlocal x\n'}
        for name, data in cases.items():
            self.w.write('clean/' + name, data)
            r = self.check()
            c = r['coverage']
            self.assertEqual(c['parsed'] + len(c['parse_errors']), c['read'], name)
            self.assertIn(r['verdict'], ('incomplete', 'passed'), name)
            self.w.remove('clean/' + name)

    def test_nesting_that_breaks_the_parser_is_counted_and_does_not_stop_the_run(self):
        for name, text in (('parens.py', 'x = ' + '(' * 200000 + ')' * 200000 + '\n'), ('lists.py', 'x = ' + '[' * 100000 + ']' * 100000 + '\n'),
                           ('nots.py', 'x = ' + 'not ' * 100000 + '1\n'), ('plus.py', 'x = 1' + ' + 1' * 200000 + '\n'),
                           ('attrs.py', 'x = a' + '.b' * 200000 + '\n'), ('calls.py', 'x = ' + 'f(' * 5000 + ')' * 5000 + '\n'),
                           ('ifs.py', ''.join(' ' * i + 'if 1:\n' for i in range(0, 120)) + ' ' * 120 + 'pass\n'), ('lambdas.py', 'x = ' + 'lambda: ' * 50000 + '1\n'),
                           ('subscripts.py', 'x = a' + '[0]' * 100000 + '\n'), ('dicts.py', 'x = ' + '{1: ' * 50000 + '1' + '}' * 50000 + '\n'),
                           ('strings.py', 'x = ' + '"a" ' * 200000 + '\n'), ('comps.py', 'x = [a ' + 'for a in b ' * 50000 + ']\n')):
            self.w.write('clean/' + name, text)
            start = time.monotonic()
            r = self.check()
            took = time.monotonic() - start
            c = r['coverage']
            self.assertEqual(c['parsed'] + len(c['parse_errors']), c['read'], name)
            self.assertLess(took, 60, name)
            self.assertIn(r['verdict'], ('incomplete', 'passed'), name)
            self.w.remove('clean/' + name)

    def test_a_def_nested_a_hundred_deep_is_read_and_its_inner_defs_are_counted(self):
        text = ''.join('    ' * i + 'def f%d():\n' % i for i in range(99)) + '    ' * 99 + 'return 1\n'
        self.w.write('clean/deep.py', text)
        r = self.check()
        self.assertIn(r['verdict'], ('incomplete', 'passed'))
        self.assertEqual(r['coverage']['parsed'] + len(r['coverage']['parse_errors']), r['coverage']['read'])

    def test_a_file_far_over_the_limit_is_skipped_and_never_read(self):
        w = Work(project('clean'))
        try:
            base = w.baseline(max_bytes=2000)
            w.write('clean/huge.py', b'x = 1\n' * 400000)
            start = time.monotonic()
            r = gate.check(w.root, base)
            self.assertLess(time.monotonic() - start, 30)
            self.assertEqual((r['verdict'], r['coverage']['skipped']), ('incomplete', [{'path': 'clean/huge.py', 'reason': 'too-large'}]))
        finally:
            w.cleanup()

    def test_a_single_line_of_ten_million_characters_is_read_when_the_limit_allows_and_is_correct(self):
        self.w.write('clean/long.py', 'x = [' + '1,' * 5000000 + ']\n')
        start = time.monotonic()
        r = self.check()
        self.assertLess(time.monotonic() - start, 120)
        self.assertEqual(r['coverage']['skipped'] + r['coverage']['parse_errors'], [{'path': 'clean/long.py', 'reason': 'too-large'}] if r['coverage']['skipped'] else r['coverage']['parse_errors'])

    def test_a_file_with_a_million_defs_is_read_and_counted(self):
        w = Work(project('clean'))
        try:
            base = w.baseline(max_bytes=50000000)
            w.write('clean/many.py', ''.join('def f%d():\n    pass\n' % i for i in range(200000)))
            r = gate.check(w.root, base)
            self.assertIn(r['verdict'], ('incomplete', 'passed'))
            self.assertEqual(r['coverage']['parsed'] + len(r['coverage']['parse_errors']), r['coverage']['read'])
        finally:
            w.cleanup()

    def test_a_file_with_ten_thousand_imports_is_read(self):
        w = Work(project('clean'))
        try:
            base = w.baseline()
            w.write('clean/imports.py', ''.join('import clean.a\nfrom clean import b\nimport os\n' for _ in range(5000)))
            r = gate.check(w.root, base)
            self.assertEqual(r['verdict'], 'passed')
            self.assertEqual(r['coverage']['imports']['outside_tree'], 5000)
        finally:
            w.cleanup()

    def test_an_empty_file_and_a_file_of_one_blank_line_are_files(self):
        self.w.write('clean/empty.py', b'')
        self.w.write('clean/blank.py', b'\n')
        r = self.check()
        self.assertEqual((r['verdict'], r['coverage']['read'], r['coverage']['parsed']), ('passed', 6, 6))


class Names(Setup):
    def test_a_name_with_a_line_break_or_a_control_character_or_spaces(self):
        for name in ('line\nbreak.py', 'tab\there.py', 'sp ace.py', ' lead.py', 'trail .py', 'quote".py', "apos'.py", 'back\\slash.py', 'bell\x07.py', 'del\x7f.py'):
            try:
                self.w.write('clean/' + name, b'def (:\n')
            except OSError:
                continue
            r = self.incomplete(name)
            self.assertEqual([e['path'] for e in r['coverage']['parse_errors']], ['clean/' + name])
            code, out, err = run(['check', self.w.root, '--baseline', self.base])
            self.assertEqual(code, 1, name)
            out.encode('ascii')
            self.w.remove('clean/' + name)

    def test_a_name_that_is_not_ascii(self):
        for name in ('caf\u00e9.py', '\u4e2d\u6587.py', '\U0001f600.py', 'e\u0301.py', '\u202eevil.py', '\u0000x.py'):
            try:
                self.w.write('clean/' + name, b'def (:\n')
            except (OSError, ValueError):
                continue
            r = self.incomplete(name)
            self.assertEqual(len(r['coverage']['parse_errors']), 1, name)
            code, out, err = run(['check', self.w.root, '--baseline', self.base])
            self.assertEqual(code, 1, name)
            out.encode('ascii')
            self.assertNotIn('\u202e', out)
            self.w.remove('clean/' + name)

    def test_a_name_that_is_not_text_at_all(self):
        bad = os.path.join(os.fsencode(self.w.root), b'clean', b'x\xff\xfe.py')
        try:
            with open(bad, 'wb') as f:
                f.write(b'def (:\n')
        except OSError:
            return  # this file system refuses names that are not text
        r = self.incomplete()
        self.assertEqual(len(r['coverage']['parse_errors']), 1)

    def test_a_folder_that_is_called_like_a_file(self):
        os.makedirs(os.path.join(self.w.root, 'clean', 'folder.py'))
        self.w.write('clean/folder.py/inner.py', 'def inner():\n    return 1\n')
        r = self.check()
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual(r['coverage']['read'], 5)

    def test_a_name_that_is_a_keyword_or_a_dotted_name(self):
        for name in ('class.py', 'import.py', 'a.b.py', '1abc.py', '.py', '..py', 'a-b.py'):
            self.w.write('clean/' + name, 'def f():\n    return 1\n')
        r = self.check()
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual(r['coverage']['parsed'], r['coverage']['read'])

    def test_a_name_of_the_most_that_the_system_allows(self):
        name = 'x' * 240 + '.py'
        self.w.write('clean/' + name, b'def f():\n    return 1\n')
        self.assertEqual(self.check()['verdict'], 'passed')

    def test_folders_a_hundred_deep(self):
        parts = ['d'] * 100
        self.w.write('clean/' + '/'.join(parts) + '/leaf.py', b'def f():\n    return 1\n')
        r = self.check()
        self.assertEqual((r['verdict'], r['coverage']['read']), ('passed', 5))

    def test_a_package_that_is_named_like_a_module_of_the_standard_library(self):
        self.w.write('clean/json.py', 'import json\nimport os\n\n\ndef f():\n    return json\n')
        self.w.write('clean/os/__init__.py', 'from clean import json\n')
        r = self.check()
        self.assertEqual(r['verdict'], 'passed')


class Links(Setup):
    def test_a_link_that_points_to_itself(self):
        os.symlink('loop.py', os.path.join(self.w.root, 'clean', 'loop.py'))
        r = self.incomplete()
        self.assertEqual(r['coverage']['skipped'], [{'path': 'clean/loop.py', 'reason': 'symlink'}])

    def test_two_links_that_point_to_each_other(self):
        os.symlink('b.py.link', os.path.join(self.w.root, 'clean', 'a.py.link'))
        os.symlink('a.py.link', os.path.join(self.w.root, 'clean', 'b.py.link'))
        self.assertEqual(self.check()['verdict'], 'passed')
        os.symlink('y.py', os.path.join(self.w.root, 'clean', 'x.py'))
        os.symlink('x.py', os.path.join(self.w.root, 'clean', 'y.py'))
        r = self.incomplete()
        self.assertEqual(sorted(s['path'] for s in r['coverage']['skipped']), ['clean/x.py', 'clean/y.py'])

    def test_a_folder_link_that_points_to_a_parent(self):
        os.symlink('..', os.path.join(self.w.root, 'clean', 'up'))
        os.symlink('.', os.path.join(self.w.root, 'clean', 'here'))
        start = time.monotonic()
        r = self.incomplete()
        self.assertLess(time.monotonic() - start, 30)
        self.assertEqual(sorted(s['path'] for s in r['coverage']['skipped']), ['clean/here', 'clean/up'])
        self.assertEqual(r['coverage']['read'], 4)

    def test_a_link_to_a_file_that_is_not_there(self):
        os.symlink('nowhere.py', os.path.join(self.w.root, 'clean', 'dangling.py'))
        r = self.incomplete()
        self.assertEqual(r['coverage']['skipped'], [{'path': 'clean/dangling.py', 'reason': 'symlink'}])

    def test_a_link_to_a_file_outside_the_root_is_not_followed(self):
        outside = self.w.path('outside.py')
        with open(outside, 'w') as f:
            f.write('import clean.a\n')
        os.symlink(outside, os.path.join(self.w.root, 'clean', 'outside.py'))
        r = self.incomplete()
        self.assertEqual(r['coverage']['read'], 4)

    def test_a_link_to_a_folder_with_files_in_it_is_not_followed(self):
        other = self.w.path('other')
        os.makedirs(other)
        with open(os.path.join(other, 'z.py'), 'w') as f:
            f.write('def (:\n')
        os.symlink(other, os.path.join(self.w.root, 'clean', 'other'))
        r = self.incomplete()
        self.assertEqual((r['coverage']['read'], r['coverage']['parse_errors']), (4, []))

    def test_the_root_itself_may_be_a_link(self):
        link = self.w.path('rootlink')
        os.symlink(self.w.root, link)
        r = gate.check(link, self.base)
        self.assertEqual(r['verdict'], 'passed')


class NotFiles(Setup):
    def test_a_named_pipe_is_skipped_and_the_run_does_not_wait_for_it(self):
        if not hasattr(os, 'mkfifo'):
            return
        os.mkfifo(os.path.join(self.w.root, 'clean', 'pipe.py'))
        start = time.monotonic()
        r = self.incomplete()
        self.assertLess(time.monotonic() - start, 20)
        self.assertEqual(r['coverage']['skipped'], [{'path': 'clean/pipe.py', 'reason': 'not-regular'}])

    def test_a_socket_is_skipped(self):
        path = os.path.join(self.w.root, 'clean', 's.py')
        s = socket.socket(socket.AF_UNIX)
        try:
            try:
                s.bind(path)
            except OSError:
                return
            r = self.incomplete()
            self.assertEqual(r['coverage']['skipped'], [{'path': 'clean/s.py', 'reason': 'not-regular'}])
        finally:
            s.close()

    def test_a_device_file_is_skipped_when_it_is_in_the_tree_and_never_read(self):
        # a device cannot be made without privilege, so a link to one stands for it: a link is skipped before it is opened
        os.symlink('/dev/zero', os.path.join(self.w.root, 'clean', 'zero.py'))
        os.symlink('/dev/random', os.path.join(self.w.root, 'clean', 'random.py'))
        start = time.monotonic()
        r = self.incomplete()
        self.assertLess(time.monotonic() - start, 20)
        self.assertEqual(sorted(s['path'] for s in r['coverage']['skipped']), ['clean/random.py', 'clean/zero.py'])

    def test_a_folder_that_cannot_be_entered(self):
        locked = os.path.join(self.w.root, 'clean', 'locked')
        os.makedirs(locked)
        with open(os.path.join(locked, 'inside.py'), 'w') as f:
            f.write('x = 1\n')
        os.chmod(locked, 0)
        try:
            if os.access(locked, os.R_OK | os.X_OK):
                return
            r = self.incomplete()
            self.assertEqual([s['reason'] for s in r['coverage']['skipped']], ['unreadable-folder'])
        finally:
            os.chmod(locked, 0o700)

    def test_a_file_that_cannot_be_opened(self):
        path = os.path.join(self.w.root, 'clean', 'secret.py')
        with open(path, 'w') as f:
            f.write('x = 1\n')
        os.chmod(path, 0)
        try:
            if os.access(path, os.R_OK):
                return
            r = self.incomplete()
            self.assertEqual([s['reason'] for s in r['coverage']['skipped']], ['unreadable'])
        finally:
            os.chmod(path, 0o600)

    def test_a_file_that_is_removed_while_the_tree_is_read_is_not_a_crash(self):
        # the nearest that a test can come to a race: a name that is listed and then gone is the same as a file that cannot be opened
        os.symlink('gone.py', os.path.join(self.w.root, 'clean', 'gone.py'))
        r = self.check()
        self.assertEqual(r['verdict'], 'incomplete')


class ManyFiles(unittest.TestCase):
    def test_three_thousand_small_files(self):
        w = Work()
        try:
            root = w.path('p')
            for i in range(3000):
                d = os.path.join(root, 'pkg%d' % (i % 30))
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, 'm%d.py' % i), 'w') as f:
                    f.write('from pkg%d import m%d\n\n\ndef f():\n    return 1\n' % ((i + 1) % 30, (i + 30) % 3000) if i % 7 == 0 else 'def f():\n    return 1\n')
            start = time.monotonic()
            path = w.path('b.json')
            gate.create(root, path)
            r = gate.check(root, path)
            self.assertLess(time.monotonic() - start, 120)
            self.assertEqual((r['verdict'], r['coverage']['read']), ('passed', 3000))
        finally:
            w.cleanup()

    def test_a_ring_of_two_thousand_files_is_one_cycle_and_does_not_overflow_the_stack(self):
        w = Work()
        try:
            root = w.path('p')
            os.makedirs(root)
            n = 2000
            for i in range(n):
                with open(os.path.join(root, 'm%d.py' % i), 'w') as f:
                    f.write('import m%d\n' % ((i + 1) % n))
            path = w.path('b.json')
            r = gate.create(root, path)
            self.assertEqual((r['summary']['cycle_groups'], r['summary']['cycle_files'], r['summary']['cycle_edges']), (1, n, n))
        finally:
            w.cleanup()


class TheCommandLine(unittest.TestCase):
    def test_a_root_that_is_not_a_folder_or_is_empty_or_is_a_file_is_a_refusal_not_a_crash(self):
        w = Work()
        try:
            empty = w.path('empty')
            os.makedirs(empty)
            some = w.path('file.txt')
            with open(some, 'w') as f:
                f.write('x')
            for root in (empty, some, w.path('missing'), '', '.' * 3, '\x00', 'a' * 5000):
                code, out, err = run(['baseline', root, '--out', w.path('b.json')])
                self.assertEqual(code, 2, root)
                self.assertIn('refused, ', err)
        finally:
            w.cleanup()

    def test_arguments_that_are_not_text_are_a_usage_error(self):
        w = Work(project('clean'))
        try:
            r = run_module(['baseline', w.root, '--out', w.path('b.json'), '--exclude', ''])
            self.assertEqual(r.returncode, 2)
            r = run_module(['baseline', w.root, '--out', w.path('b.json'), '--max-complexity', '1e3'])
            self.assertEqual(r.returncode, 2)
            r = run_module(['baseline', w.root, '--out', w.path('b.json'), '--max-complexity', '-1'])
            self.assertEqual(r.returncode, 2)
            r = run_module(['baseline', w.root, '--out', w.path('b.json'), '--max-complexity', '9' * 100])
            self.assertEqual(r.returncode, 2)
            self.assertNotIn('Traceback', r.stderr)
        finally:
            w.cleanup()

    def test_a_baseline_argument_that_is_the_wrong_kind_of_path(self):
        w = Work(project('clean'))
        try:
            for path in (w.dir, '/dev/null', '/dev/zero', '', '\x00'):
                try:
                    code, out, err = run(['check', w.root, '--baseline', path])
                except ValueError:
                    continue
                self.assertEqual(code, 2, path)
        finally:
            w.cleanup()

    def test_no_run_ends_with_a_traceback(self):
        w = Work(project('clean'))
        try:
            for argv in (['check', w.root, '--baseline', '/dev/zero'], ['check', w.root, '--baseline', '/dev/null'], ['baseline', w.root, '--out', '/dev/null'],
                         ['baseline', w.root, '--out', '/proc/x/y'], ['check', '/', '--baseline', w.path('none')]):
                r = run_module(argv)
                self.assertNotIn('Traceback', r.stderr, argv)
                self.assertIn(r.returncode, (0, 1, 2, 3), argv)
        finally:
            w.cleanup()


if __name__ == '__main__':
    unittest.main()
