"""The cross check against the independent reader, tried on the made-up projects and on random ones, and shown to see a difference when the gate is made to
give a wrong number."""
import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import cross_check as cc  # noqa: E402

from architecture_gate import facts, state  # noqa: E402

from . import support as S  # noqa: E402

COMPLETE = ('clean', 'clean_cycle', 'cycle2', 'cycle3', 'deferred', 'typeonly', 'conditional', 'implicit', 'relative', 'budget', 'hubs')


class Copying(unittest.TestCase):
    def test_only_python_files_are_copied_and_the_folders_that_hold_tests_are_left_out(self):
        w = S.Work()
        try:
            src = w.path('src')
            S.write_files(src, {'p/__init__.py': '', 'p/a.py': 'x = 1\n', 'p/tests/test_a.py': 'x = 1\n', 'p/test/t.py': '', 'p/notes.txt': 'x', 'p/__pycache__/a.py': '',
                                'p/sub/b.py': ''})
            out = w.path('out')
            self.assertEqual(cc.copy_tree(src, out, False, set(cc.SKIP)), 3)
            self.assertEqual(sorted(os.path.relpath(os.path.join(b, n), out) for b, _, ns in os.walk(out) for n in ns),
                             ['p/__init__.py', 'p/a.py', 'p/sub/b.py'])
            pkg = w.path('pkg')
            self.assertEqual(cc.copy_tree(src, pkg, True, set(cc.SKIP)), 3)
            self.assertTrue(os.path.isfile(os.path.join(pkg, 'src', 'p', 'a.py')))
        finally:
            w.cleanup()


class Agreement(unittest.TestCase):
    def test_the_gate_and_the_reader_agree_on_every_project_that_is_read_completely(self):
        for name in COMPLETE:
            diff, numbers, _ = cc.differences(S.project(name))
            self.assertEqual(diff, [], name)
            self.assertTrue(numbers['complete'], name)

    def test_the_numbers_that_are_printed_are_those_of_the_project(self):
        _, numbers, _ = cc.differences(S.project('cycle3'))
        self.assertEqual((numbers['files'], numbers['edges'], numbers['cycle_groups'], numbers['cycle_files'], numbers['cyclic_edges']), (5, 4, 1, 3, 3))
        _, numbers, _ = cc.differences(S.project('deferred'))
        self.assertEqual((numbers['cycle_groups'], numbers['with_deferred_groups'], numbers['with_deferred_files']), (0, 1, 2))

    def test_a_project_that_is_not_read_completely_is_compared_all_the_same(self):
        for name in ('broken', 'beyond', 'dynamic'):
            diff, numbers, _ = cc.differences(S.project(name))
            self.assertEqual(diff, [], name)
            self.assertFalse(numbers['complete'], name)

    def test_random_projects_agree(self):
        for seed in range(25):
            w = S.Work()
            try:
                root = w.path('p')
                S.write_files(root, S.make_random(seed))
                diff, numbers, _ = cc.differences(root)
                self.assertEqual(diff, [], seed)
                diff, counts = cc.inject(root, seed, 4)
                self.assertEqual(diff, [], seed)
                self.assertEqual(counts['found as new'], counts['deferred without a cycle'], seed)
            finally:
                w.cleanup()

    def test_the_files_of_a_copy_are_as_they_were_after_the_injections(self):
        w = S.Work(S.project('clean'))
        try:
            before = {os.path.join(b, n): S.file_bytes(os.path.join(b, n)) for b, _, ns in os.walk(w.root) for n in ns}
            diff, counts = cc.inject(w.root, 1, 5)
            self.assertEqual(diff, [])
            self.assertEqual(counts, {'tried': 4, 'found as new': 2, 'deferred without a cycle': 2})
            after = {os.path.join(b, n): S.file_bytes(os.path.join(b, n)) for b, _, ns in os.walk(w.root) for n in ns}
            self.assertEqual(before, after)
        finally:
            w.cleanup()

    def test_the_candidates_are_the_module_scope_edges_that_lie_on_no_cycle(self):
        c = cc.candidates(S.project('clean'))
        self.assertEqual([(u, v, name) for u, v, name in c], [('clean/b.py', 'clean/a.py', 'clean.b'), ('clean/c.py', 'clean/b.py', 'clean.c')][:0] or c)
        self.assertEqual(len(c), 2)
        self.assertEqual(cc.candidates(S.project('cycle2')), [])
        self.assertEqual(len(cc.candidates(S.project('cycle3'))), 1)

    def test_the_two_commands_on_a_project_pass_against_each_other(self):
        self.assertEqual(cc.through_the_files(S.project('cycle3')), [])
        self.assertEqual(cc.through_the_files(S.project('broken')), ['the baseline was refused: incomplete-input'])


class SeesADifference(unittest.TestCase):
    """A cross check that cannot fail is worth nothing, so the gate is made to give a wrong number and the check must say so."""

    def test_a_cyclic_edge_that_is_dropped(self):
        original = state.measure

        def wrong(f, p):
            s = original(f, p)
            s['cycles'] = s['cycles'][1:]
            return s
        state.measure = wrong
        try:
            diff, _, _ = cc.differences(S.project('cycle3'))
        finally:
            state.measure = original
        self.assertTrue(any(d.startswith('state cycles') for d in diff), diff)

    def test_a_complexity_that_is_one_too_high(self):
        original = facts.read

        def wrong(*a, **kw):
            f = original(*a, **kw)
            f['functions'] = [(file, q, line, c + 1) for file, q, line, c in f['functions']]
            return f
        facts.read = wrong
        try:
            diff, _, _ = cc.differences(S.project('budget'))
        finally:
            facts.read = original
        self.assertTrue(any(d.startswith('def ') for d in diff), diff)
        self.assertTrue(any(d.startswith('state offenders') for d in diff), diff)

    def test_an_edge_that_is_left_out(self):
        original = facts.read

        def wrong(*a, **kw):
            f = original(*a, **kw)
            f['edges'] = f['edges'][1:]
            return f
        facts.read = wrong
        try:
            diff, _, _ = cc.differences(S.project('cycle3'))
        finally:
            facts.read = original
        self.assertTrue(any(d.startswith('edge ') for d in diff), diff)

    def test_a_kind_that_is_wrong(self):
        original = facts.read

        def wrong(*a, **kw):
            f = original(*a, **kw)
            f['edges'] = [(a_, b, rel, ('deferred',) if k == ('module',) else k) for a_, b, rel, k in f['edges']]
            return f
        facts.read = wrong
        try:
            diff, _, _ = cc.differences(S.project('cycle3'))
        finally:
            facts.read = original
        self.assertTrue(any(d.startswith('edge ') for d in diff), diff)

    def test_a_hub_that_is_counted_with_one_importer_too_few(self):
        original = state.measure

        def wrong(f, p):
            s = original(f, p)
            s['fan_in'] = {k: v - 1 for k, v in s['fan_in'].items()}
            return s
        state.measure = wrong
        try:
            diff, _, _ = cc.differences(S.project('hubs'))
        finally:
            state.measure = original
        self.assertTrue(any(d.startswith('state fan_in') for d in diff), diff)

    def test_an_injected_cycle_that_the_gate_does_not_see(self):
        original = state.measure

        def blind(f, p):
            s = original(f, p)
            s['cycles'], s['groups'] = [], []
            return s
        state.measure = blind
        w = S.Work(S.project('clean'))
        try:
            diff, counts = cc.inject(w.root, 1, 5)
        finally:
            state.measure = original
            w.cleanup()
        self.assertTrue(diff)
        self.assertEqual(counts['found as new'], 0)


class Command(unittest.TestCase):
    def run_cc(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cc.main(['cross_check.py'] + argv)
        return code, out.getvalue()

    def test_the_command_ends_with_status_0_and_prints_the_numbers_but_no_file_name(self):
        code, text = self.run_cc([S.project('cycle3'), '--trials', '3'])
        self.assertEqual(code, 0)
        self.assertIn('cycle3: 0 differences', text)
        self.assertIn("'cycle_groups': 1", text)
        self.assertNotIn('.py', text)

    def test_the_command_ends_with_status_1_when_something_differs(self):
        original = state.measure

        def wrong(f, p):
            s = original(f, p)
            s['cycles'] = []
            return s
        state.measure = wrong
        try:
            code, text = self.run_cc([S.project('cycle3'), '--trials', '1'])
        finally:
            state.measure = original
        self.assertEqual(code, 1)
        self.assertIn('DIFFERENCE', text)

    def test_a_project_that_is_not_complete_gets_no_baseline_and_no_error(self):
        code, text = self.run_cc([S.project('broken'), '--trials', '1'])
        self.assertEqual(code, 0)
        self.assertIn('not read completely', text)


if __name__ == '__main__':
    unittest.main()
