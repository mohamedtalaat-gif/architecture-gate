"""
The two runs from end to end on the made-up projects: that a tree is passed against its own baseline, that a new cycle at module scope, a def that
is worse and a hub that is more of one are failed, that a cycle closed in a function or under TYPE_CHECKING is not, that anything skipped is
incomplete, and that neither run writes anything it was not asked to. MIT licence.
"""
import json
import os
import sys
import unittest

from architecture_gate import baseline, gate, rules
from architecture_gate.errors import Refusal
from architecture_gate.report import rules_sha256

from tests.support import PROJECTS, Work, file_bytes, project


def snapshot(folder):
    """{relative path: (size, mtime_ns, bytes)} of every file under the folder."""
    out = {}
    for base, _, names in os.walk(folder):
        for n in names:
            full = os.path.join(base, n)
            st = os.stat(full)
            out[os.path.relpath(full, folder)] = (st.st_size, st.st_mtime_ns, file_bytes(full))
    return out


def changes(report, check=None, change=None):
    return [r for r in report['changes'] if (check is None or r['check'] == check) and (change is None or r['change'] == change)]


class Passing(unittest.TestCase):
    def test_every_project_that_is_read_completely_passes_against_its_own_baseline(self):
        for name in sorted(os.listdir(PROJECTS)):
            if name in ('broken', 'beyond', 'dynamic'):
                continue
            w = Work(project(name))
            try:
                path = w.baseline()
                r = gate.check(w.root, path)
                self.assertEqual((r['verdict'], r['changes'], r['summary']['failing']), ('passed', [], 0), name)
            finally:
                w.cleanup()

    def test_a_baseline_may_be_used_for_a_copy_of_the_tree_at_another_place(self):
        w = Work(project('cycle3'))
        v = Work(project('cycle3'))
        try:
            path = w.baseline()
            self.assertEqual(gate.check(v.root, path)['verdict'], 'passed')
        finally:
            w.cleanup()
            v.cleanup()


class Cycles(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_an_import_that_closes_a_cycle_at_module_scope_fails(self):
        self.w.write('clean/c.py', 'from clean import a\n\n\ndef leaf(x):\n    return a.run\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'failed')
        self.assertEqual([(c['change'], c['from'], c['to']) for c in changes(r, 'cycles')],
                         [('new', 'clean/a.py', 'clean/b.py'), ('new', 'clean/b.py', 'clean/c.py'), ('new', 'clean/c.py', 'clean/a.py')])
        self.assertEqual(r['groups'], [{'files': ['clean/a.py', 'clean/b.py', 'clean/c.py'], 'cyclic_edges': 3, 'new_edges': 3}])

    def test_an_import_inside_a_def_does_not(self):
        self.w.write('clean/c.py', 'def leaf(x):\n    from clean import a\n    return a.run\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual((r['verdict'], r['changes'], r['summary']['cycle_groups']), ('passed', [], 0))
        self.assertEqual((r['summary']['deferred_groups'], r['summary']['deferred_files'], r['baseline']['deferred_groups']), (1, 3, 0))

    def test_an_import_under_type_checking_does_not(self):
        self.w.write('clean/c.py', 'from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from clean import a\n\n\ndef leaf(x):\n    return x\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual((r['verdict'], r['summary']['deferred_groups']), ('passed', 0))

    def test_an_import_in_a_try_does(self):
        self.w.write('clean/c.py', 'try:\n    from clean import a\nexcept ImportError:\n    a = None\n\n\ndef leaf(x):\n    return a\n')
        self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'failed')

    def test_an_import_in_an_if_a_with_and_a_class_body_does(self):
        for text in ('if 1:\n    from clean import a\n', 'with open(__file__):\n    from clean import a\n', 'class K:\n    from clean import a\n',
                     'for i in range(1):\n    from clean import a\n', 'while 0:\n    from clean import a\n', 'match 1:\n    case 1:\n        from clean import a\n'):
            self.w.write('clean/c.py', text + '\n\ndef leaf(x):\n    return x\n')
            self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'failed', text)

    def test_an_import_in_the_else_of_type_checking_does(self):
        self.w.write('clean/c.py', 'from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    pass\nelse:\n    from clean import a\n\n\ndef leaf(x):\n    return x\n')
        self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'failed')

    def test_a_cycle_that_the_baseline_holds_does_not_fail_and_a_second_one_does(self):
        w = Work(project('cycle3'))
        try:
            path = w.baseline()
            self.assertEqual(gate.check(w.root, path)['verdict'], 'passed')
            w.write('cycle3/d.py', 'from cycle3 import a\n\n\ndef fd():\n    return a.fa\n\n\ndef late():\n    return 1\n')
            self.assertEqual(gate.check(w.root, path)['verdict'], 'passed')
            w.write('cycle3/a.py', 'from cycle3 import b, d\n\n\ndef fa():\n    return b.fb\n')
            r = gate.check(w.root, path)
            self.assertEqual(r['verdict'], 'failed')
            self.assertEqual([(c['from'], c['to']) for c in changes(r, 'cycles', 'new')], [('cycle3/a.py', 'cycle3/d.py'), ('cycle3/d.py', 'cycle3/a.py')])
            self.assertEqual(r['groups'][0]['new_edges'], 2)
        finally:
            w.cleanup()

    def test_a_cycle_that_is_broken_is_a_change_and_the_gate_passes(self):
        w = Work(project('cycle3'))
        try:
            path = w.baseline()
            w.write('cycle3/c.py', 'def fc():\n    return 1\n')
            r = gate.check(w.root, path)
            self.assertEqual(r['verdict'], 'passed')
            self.assertEqual({c['change'] for c in changes(r, 'cycles')}, {'gone'})
            self.assertEqual((r['summary']['cycle_groups'], r['baseline']['cycle_groups']), (0, 1))
        finally:
            w.cleanup()

    def test_a_cycle_that_only_the_init_file_of_a_package_makes_is_seen(self):
        w = Work(project('implicit'))
        try:
            w.write('top/sub/__init__.py', '')
            path = w.baseline()
            w.write('top/sub/__init__.py', 'from top import other\n')
            r = gate.check(w.root, path)
            self.assertEqual(r['verdict'], 'failed')
            self.assertEqual([(c['from'], c['to']) for c in changes(r, 'cycles', 'new')],
                             [('top/other.py', 'top/sub/__init__.py'), ('top/sub/__init__.py', 'top/other.py')])
        finally:
            w.cleanup()

    def test_a_cycle_made_by_a_file_that_is_moved_is_new(self):
        w = Work(project('cycle3'))
        try:
            path = w.baseline()
            for name in 'abc':
                w.write('cycle3/%s.py' % name, file_bytes(os.path.join(w.root, 'cycle3', name + '.py')).replace(b'cycle3 import a', b'cycle3 import z').replace(b'a.fa', b'z.fz'))
            os.rename(os.path.join(w.root, 'cycle3', 'a.py'), os.path.join(w.root, 'cycle3', 'z.py'))
            w.write('cycle3/b.py', 'from cycle3 import c\n\n\ndef fb():\n    return c.fc\n')
            w.write('cycle3/z.py', 'from cycle3 import b\n\n\ndef fz():\n    return b.fb\n')
            w.write('cycle3/d.py', 'def fd():\n    return 1\n')
            r = gate.check(w.root, path)
            self.assertEqual(r['verdict'], 'failed')
            self.assertTrue(all(c['change'] in ('new', 'gone') for c in changes(r, 'cycles')))
            self.assertTrue(changes(r, 'cycles', 'new'))
        finally:
            w.cleanup()


class FolderCycles(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('folders'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_the_cycle_of_folders_that_the_baseline_holds_does_not_fail(self):
        r = gate.check(self.w.root, self.base)
        self.assertEqual((r['verdict'], r['changes']), ('passed', []))
        self.assertEqual(r['groups'], [])
        self.assertEqual(r['folder_groups'], [{'folders': ['fold/alpha', 'fold/beta'], 'cyclic_edges': 2, 'new_edges': 0}])
        s = r['summary']
        self.assertEqual((s['folder_cycle_groups'], s['folder_cycle_folders'], s['folder_cycle_edges'], s['folder_deferred_groups'], s['folder_deferred_folders']),
                         (1, 2, 2, 2, 4))
        self.assertEqual((s['cycle_groups'], s['deferred_groups']), (0, 0))

    def test_a_second_cycle_of_folders_at_module_scope_fails_though_no_file_is_in_a_cycle(self):
        self.w.write('fold/gamma/a3.py', 'def fa3():\n    return 3\n')
        self.w.write('fold/delta/e1.py', 'from fold.gamma import a3\n\n\ndef fe():\n    return a3.fa3\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'failed')
        self.assertEqual([(c['change'], c['from'], c['to']) for c in changes(r, 'folder-cycles')],
                         [('new', 'fold/delta', 'fold/gamma'), ('new', 'fold/gamma', 'fold/delta')])
        self.assertEqual(changes(r, 'cycles'), [])
        self.assertEqual(r['folder_groups'][1], {'folders': ['fold/delta', 'fold/gamma'], 'cyclic_edges': 2, 'new_edges': 2})
        self.assertEqual(r['summary']['failing'], 2)

    def test_the_same_import_inside_a_def_does_not(self):
        self.w.write('fold/gamma/a3.py', 'def fa3():\n    return 3\n')
        self.w.write('fold/delta/e1.py', 'def fe():\n    from fold.gamma import a3\n    return a3.fa3\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual((r['verdict'], r['changes']), ('passed', []))

    def test_the_same_import_under_type_checking_does_not(self):
        self.w.write('fold/gamma/a3.py', 'def fa3():\n    return 3\n')
        self.w.write('fold/delta/e1.py', 'from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from fold.gamma import a3\n\n\ndef fe():\n    return 1\n')
        self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'passed')

    def test_a_cycle_of_folders_that_is_broken_is_a_change_and_the_gate_passes(self):
        self.w.write('fold/beta/y.py', 'def fy():\n    return 1\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual({(c['check'], c['change']) for c in r['changes']}, {('folder-cycles', 'gone')})
        self.assertEqual((r['summary']['folder_cycle_groups'], r['baseline']['folder_cycle_groups']), (0, 1))

    def test_a_cycle_of_folders_that_only_a_deferred_import_closes_is_not_a_failure(self):
        self.w.write('fold/beta/y.py', 'def fy():\n    from fold.alpha import b\n    return b.fb\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual(r['summary']['folder_deferred_groups'], 2)

    def test_the_depth_of_the_baseline_is_the_one_that_the_check_uses(self):
        path = self.w.baseline('deep.json', folder_depth=1)
        body, _ = gate.read_baseline(path)
        self.assertEqual(body['provenance']['parameters']['folder_depth'], 1)
        self.assertEqual(body['folder_cycles'], [])
        self.w.write('fold/gamma/a3.py', 'def fa3():\n    return 3\n')
        self.w.write('fold/delta/e1.py', 'from fold.gamma import a3\n\n\ndef fe():\n    return a3.fa3\n')
        r = gate.check(self.w.root, path)
        self.assertEqual((r['verdict'], r['summary']['folder_cycle_groups']), ('passed', 0))
        self.assertEqual(r['provenance']['parameters']['folder_depth'], 1)

    def test_a_file_that_is_renamed_inside_its_folder_leaves_the_cycle_of_folders_as_it_was(self):
        self.w.remove('fold/beta/y.py')
        self.w.write('fold/beta/z.py', 'from fold.alpha import b\n\n\ndef fz():\n    return b.fb\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual((r['verdict'], changes(r, 'folder-cycles')), ('passed', []))

    def test_a_file_that_is_moved_to_another_folder_moves_the_edge_of_folders_with_it(self):
        self.w.remove('fold/beta/y.py')
        self.w.write('fold/gamma/y.py', 'from fold.alpha import b\n\n\ndef fy():\n    return b.fb\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual({(c['change'], c['from'], c['to']) for c in changes(r, 'folder-cycles')},
                         {('gone', 'fold/alpha', 'fold/beta'), ('gone', 'fold/beta', 'fold/alpha')})


class Budget(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('budget'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()
        self.path = os.path.join(self.w.root, 'budget', 'fns.py')

    def rewrite(self, f):
        with open(self.path, encoding='utf-8') as fh:
            text = fh.read()
        self.w.write('budget/fns.py', f(text))

    def test_a_def_that_goes_over_the_limit_fails(self):
        self.rewrite(lambda t: t.replace('    if a == 14:\n        return 14\n    return 0\n\n\ndef over_by_one', '    if a == 14:\n        return 14\n    if a == 15:\n        return 15\n    return 0\n\n\ndef over_by_one', 1))
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'failed')
        self.assertEqual([(c['qualname'], c['change'], c['was'], c['now']) for c in changes(r, 'complexity')], [('exactly_15', 'new', None, 16)])

    def test_a_def_that_is_over_by_more_fails(self):
        self.rewrite(lambda t: t.replace('def over_by_one(a):\n', 'def over_by_one(a):\n    if a == 99:\n        return 99\n', 1))
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['qualname'], c['change'], c['was'], c['now']) for c in changes(r, 'complexity')], [('over_by_one', 'worse', 16, 17)])
        self.assertEqual(r['verdict'], 'failed')

    def drop(self, text, name):
        """The text without the def of that name, which ends where the next two empty lines begin."""
        start = text.index('def %s(' % name)
        end = text.find('\n\n\n', start)
        return text[:start] + text[end + 3:] if end >= 0 else text[:start]

    def test_a_def_that_is_gone_passes(self):
        self.rewrite(lambda t: self.drop(t, 'very_complex'))
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual([(c['qualname'], c['change']) for c in changes(r, 'complexity')], [('very_complex', 'gone')])
        self.assertEqual(r['summary']['offenders'], 5)

    def test_a_def_that_is_a_little_better_is_better(self):
        self.rewrite(lambda t: t.replace('    if a == 24:\n        return 24\n', '', 1))
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['qualname'], c['change'], c['was'], c['now']) for c in changes(r, 'complexity')], [('very_complex', 'better', 25, 24)])
        self.assertEqual(r['verdict'], 'passed')

    def test_a_new_def_over_the_limit_fails(self):
        self.rewrite(lambda t: t + '\n\ndef another(a):\n' + ''.join('    if a == %d:\n        return 1\n' % i for i in range(16)) + '    return 0\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['qualname'], c['change'], c['now']) for c in changes(r, 'complexity')], [('another', 'new', 17)])
        self.assertEqual(r['verdict'], 'failed')

    def test_a_def_that_is_only_renamed_is_a_new_one_and_the_old_is_gone(self):
        self.rewrite(lambda t: t.replace('def very_complex(', 'def very_complicated(', 1))
        r = gate.check(self.w.root, self.base)
        self.assertEqual(sorted((c['qualname'], c['change']) for c in changes(r, 'complexity')), [('very_complex', 'gone'), ('very_complicated', 'new')])
        self.assertEqual(r['verdict'], 'failed')

    def test_the_second_of_two_defs_with_one_name_is_told_from_the_first(self):
        text = file_bytes(self.path).decode('utf-8')
        marker = text.rindex('def twice(a):\n') + len('def twice(a):\n')
        self.w.write('budget/fns.py', text[:marker] + '    if a == 99:\n        return 99\n' + text[marker:])
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['qualname'], c['nth'], c['change'], c['was'], c['now']) for c in changes(r, 'complexity')], [('twice', 2, 'worse', 17, 18)])
        self.assertEqual(r['verdict'], 'failed')

    def test_the_inner_def_counts_for_itself_and_not_for_the_one_around_it(self):
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'passed')
        body, _ = gate.read_baseline(self.base)
        names = {o['qualname'] for o in body['offenders']}
        self.assertIn('outer.<locals>.inner', names)
        self.assertNotIn('outer', names)

    def test_the_limit_is_the_one_of_the_baseline(self):
        w = Work(project('budget'))
        try:
            path = w.baseline(max_complexity=20)
            body, _ = gate.read_baseline(path)
            # Holder.method has exactly 20, which is not over the limit of 20
            self.assertEqual({o['qualname'] for o in body['offenders']}, {'outer.<locals>.inner', 'very_complex'})
            text = file_bytes(os.path.join(w.root, 'budget', 'fns.py')).decode('utf-8')
            w.write('budget/fns.py', text.replace('def over_by_one(a):\n', 'def over_by_one(a):\n' + ''.join('    if a == %d:\n        return 6\n' % i for i in range(5, 9)), 1))
            r = gate.check(w.root, path)
            self.assertEqual((r['verdict'], r['changes']), ('passed', []))
            w.write('budget/fns.py', text.replace('def over_by_one(a):\n', 'def over_by_one(a):\n' + ''.join('    if a == %d:\n        return 6\n' % i for i in range(5, 10)), 1))
            r = gate.check(w.root, path)
            self.assertEqual([(c['qualname'], c['change'], c['now']) for c in changes(r, 'complexity')], [('over_by_one', 'new', 21)])
        finally:
            w.cleanup()


class Hubs(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('hubs'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline(max_fan_in=22, max_fan_out=22)

    def test_a_file_that_is_imported_by_one_more_file_is_a_hub(self):
        self.w.write('hubs/imp23.py', 'from hubs import core\n\n\ndef f23():\n    return core.core\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['check'], c['file'], c['change'], c['was'], c['now']) for c in r['changes']], [('fan-in', 'hubs/core.py', 'new', None, 23)])
        self.assertEqual(r['verdict'], 'failed')

    def test_a_file_that_imports_one_more_file_is_a_hub(self):
        self.w.write('hubs/wide.py', file_bytes(os.path.join(self.w.root, 'hubs', 'wide.py')).decode('utf-8') + 'from hubs import imp01\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['check'], c['file'], c['change']) for c in r['changes']], [('fan-out', 'hubs/wide.py', 'new')])
        self.assertEqual(r['verdict'], 'failed')

    def test_a_hub_that_grows_is_worse_and_one_that_shrinks_is_better(self):
        w = Work(project('hubs'))
        try:
            path = w.baseline(max_fan_in=20, max_fan_out=20)
            w.write('hubs/imp22.py', 'def f22():\n    return 1\n')
            r = gate.check(w.root, path)
            self.assertEqual([(c['check'], c['change'], c['was'], c['now']) for c in r['changes']], [('fan-in', 'better', 22, 21)])
            self.assertEqual(r['verdict'], 'passed')
            w.write('hubs/imp22.py', 'from hubs import core, leaf01\n\n\ndef f22():\n    return core.core\n')
            w.write('hubs/imp21.py', 'from hubs import core, leaf01\n\n\ndef f21():\n    return core.core\n')
            w.write('hubs/imp20.py', 'from hubs import core, leaf01\n\n\ndef f20():\n    return core.core\n')
            w.write('hubs/imp19.py', 'from hubs import core, leaf01\n\n\ndef f19():\n    return core.core\n')
            w.write('hubs/imp23.py', 'from hubs import core\n')
            r = gate.check(w.root, path)
            self.assertEqual([(c['check'], c['change'], c['was'], c['now']) for c in r['changes']], [('fan-in', 'worse', 22, 23)])
            self.assertEqual(r['verdict'], 'failed')
        finally:
            w.cleanup()

    def test_a_file_that_stops_being_a_hub_is_gone(self):
        self.w.remove('hubs/imp01.py')
        r = gate.check(self.w.root, self.base)
        self.assertEqual([(c['check'], c['change'], c['was'], c['now']) for c in r['changes']], [])
        w = Work(project('hubs'))
        try:
            path = w.baseline(max_fan_in=21, max_fan_out=21)
            w.remove('hubs/imp01.py')
            r = gate.check(w.root, path)
            self.assertEqual([(c['check'], c['change'], c['was'], c['now']) for c in r['changes']], [('fan-in', 'gone', 22, None)])
            self.assertEqual(r['verdict'], 'passed')
        finally:
            w.cleanup()


class Incomplete(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_a_file_that_does_not_parse_makes_the_verdict_incomplete(self):
        self.w.write('clean/bad.py', 'def (:\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'incomplete')
        self.assertEqual(r['coverage']['parse_errors'], [{'path': 'clean/bad.py', 'code': 'syntax-error', 'line': 1}])
        self.assertEqual(r['changes'], [])

    def test_every_kind_of_file_that_cannot_be_read_does(self):
        cases = {'nulls.py': b'x = 1\n\x00\n', 'utf16.py': 'x = 1\n'.encode('utf-16'), 'latin.py': b'x = "\xe9"\n', 'coding.py': b'# coding: nonesuch\nx = 1\n',
                 'python2.py': b'print "hello"\n', 'indent.py': b'if 1:\nx = 1\n', 'tabs.py': b'if 1:\n\tx = 1\n        y = 2\n'}
        for name, data in cases.items():
            self.w.write('clean/' + name, data)
            r = gate.check(self.w.root, self.base)
            self.assertEqual(r['verdict'], 'incomplete', name)
            self.assertEqual([e['path'] for e in r['coverage']['parse_errors']], ['clean/' + name], name)
            self.w.remove('clean/' + name)

    def test_a_link_named_like_a_python_file_is_skipped_and_counted(self):
        os.symlink(os.path.join(self.w.root, 'clean', 'a.py'), os.path.join(self.w.root, 'clean', 'link.py'))
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'incomplete')
        self.assertEqual(r['coverage']['skipped'], [{'path': 'clean/link.py', 'reason': 'symlink'}])

    def test_a_link_to_a_folder_is_skipped_and_counted(self):
        os.symlink(self.w.dir, os.path.join(self.w.root, 'clean', 'outside'))
        r = gate.check(self.w.root, self.base)
        self.assertEqual((r['verdict'], r['coverage']['skipped']), ('incomplete', [{'path': 'clean/outside', 'reason': 'symlink'}]))

    def test_a_file_that_is_too_large_is_skipped(self):
        w = Work(project('clean'))
        try:
            path = w.baseline(max_bytes=1000)
            w.write('clean/big.py', b'x = 1\n' + b'# ' + b'x' * 2000 + b'\n')
            r = gate.check(w.root, path)
            self.assertEqual((r['verdict'], r['coverage']['skipped']), ('incomplete', [{'path': 'clean/big.py', 'reason': 'too-large'}]))
        finally:
            w.cleanup()

    def test_a_folder_that_cannot_be_listed_is_skipped(self):
        os.makedirs(os.path.join(self.w.root, 'clean', 'locked'))
        os.chmod(os.path.join(self.w.root, 'clean', 'locked'), 0)
        try:
            if os.access(os.path.join(self.w.root, 'clean', 'locked'), os.R_OK):
                return
            r = gate.check(self.w.root, self.base)
            self.assertEqual((r['verdict'], [s['reason'] for s in r['coverage']['skipped']]), ('incomplete', ['unreadable-folder']))
        finally:
            os.chmod(os.path.join(self.w.root, 'clean', 'locked'), 0o700)

    def test_an_import_that_goes_above_the_top_makes_the_verdict_incomplete(self):
        self.w.write('clean/up.py', 'from ... import x\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'incomplete')
        self.assertEqual(r['coverage']['unresolved_imports'], [{'file': 'clean/up.py', 'line': 1, 'reason': 'relative-beyond-top'}])

    def test_a_dynamic_import_that_is_relative_makes_the_verdict_incomplete(self):
        self.w.write('clean/dyn.py', 'import importlib\n\nm = importlib.import_module(".a")\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'incomplete')
        self.assertEqual([u['reason'] for u in r['coverage']['unresolved_imports']], ['dynamic-argument'])

    def test_imports_of_modules_outside_the_tree_do_not(self):
        self.w.write('clean/ext.py', 'import os\nimport json\nfrom collections import abc\nimport numpy\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'passed')
        self.assertEqual(r['coverage']['imports']['outside_tree'], 4)

    def test_a_failure_is_reported_even_when_something_was_skipped(self):
        self.w.write('clean/bad.py', 'def (:\n')
        self.w.write('clean/c.py', 'from clean import a\n\n\ndef leaf(x):\n    return a.run\n')
        r = gate.check(self.w.root, self.base)
        self.assertEqual(r['verdict'], 'failed')
        self.assertEqual(len(r['coverage']['parse_errors']), 1)

    def test_a_cycle_that_runs_through_a_file_that_does_not_parse_is_not_seen_and_is_said(self):
        w = Work(project('cycle3'))
        try:
            path = w.baseline()
            w.write('cycle3/c.py', 'def fc(:\n')
            r = gate.check(w.root, path)
            self.assertEqual(r['verdict'], 'incomplete')
            self.assertEqual({c['change'] for c in changes(r, 'cycles')}, {'gone'})
        finally:
            w.cleanup()

    def test_nothing_that_is_skipped_can_make_a_tree_look_worse(self):
        w = Work(project('budget'))
        try:
            path = w.baseline()
            w.write('budget/other.py', 'def (:\n')
            r = gate.check(w.root, path)
            self.assertEqual((r['verdict'], r['summary']['failing']), ('incomplete', 0))
        finally:
            w.cleanup()

    def test_a_baseline_is_not_made_from_a_tree_that_was_not_read_completely(self):
        for name in ('broken', 'beyond', 'dynamic'):
            w = Work()
            try:
                with self.assertRaises(Refusal) as c:
                    gate.create(project(name), w.path('b.json'))
                self.assertEqual(c.exception.code, 'incomplete-input', name)
                self.assertFalse(os.path.exists(w.path('b.json')))
            finally:
                w.cleanup()

    def test_the_refusal_of_an_incomplete_tree_says_how_much_and_what(self):
        w = Work()
        try:
            with self.assertRaises(Refusal) as c:
                gate.create(project('broken'), w.path('b.json'))
            d = c.exception.detail
            self.assertEqual((d['skipped'], d['not_parsed'], d['unresolved_imports']), (0, 2, 0))
            self.assertEqual(sorted(d['first']), ['broken/nulls.py: null-bytes', 'broken/syntax.py: syntax-error'])
        finally:
            w.cleanup()


class TheReport(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_the_report_holds_what_a_reader_needs(self):
        r = gate.check(self.w.root, self.base)
        self.assertEqual(sorted(r), ['baseline', 'changes', 'command', 'coverage', 'folder_groups', 'format', 'groups', 'not_checked', 'provenance', 'summary', 'tool', 'verdict', 'version'])
        self.assertEqual((r['tool'], r['version'], r['format'], r['command']), ('architecture-gate', '1.0.0', 'architecture-gate-report/1', 'check'))
        self.assertEqual(r['not_checked'], rules.NOT_CHECKED)

    def test_the_provenance_has_the_hashes_and_the_parameters_of_the_baseline(self):
        r = gate.check(self.w.root, self.base)
        body, _ = gate.read_baseline(self.base)
        p = r['provenance']
        self.assertEqual(sorted(p), ['baseline_sha256', 'code_facts_rules_sha256', 'code_facts_version', 'input_sha256', 'parameters', 'rules_sha256', 'tool_version'])
        self.assertEqual((p['baseline_sha256'], p['rules_sha256'], p['parameters']), (body['content_sha256'], rules_sha256(), body['provenance']['parameters']))
        self.assertEqual(p['input_sha256'], body['provenance']['input_sha256'])

    def test_the_input_hash_changes_with_one_byte_of_one_file(self):
        before = gate.check(self.w.root, self.base)['provenance']['input_sha256']
        self.w.write('clean/c.py', 'def leaf(x):\n    return x  \n')
        after = gate.check(self.w.root, self.base)
        self.assertNotEqual(before, after['provenance']['input_sha256'])
        self.assertEqual(after['verdict'], 'passed')

    def test_the_coverage_counts_what_was_read(self):
        c = gate.check(self.w.root, self.base)['coverage']
        self.assertEqual((c['read'], c['parsed'], c['imports']), (4, 4, {'in_tree': 2, 'outside_tree': 0, 'unresolved': 0}))
        self.assertEqual((c['skipped'], c['parse_errors'], c['unresolved_imports']), ([], [], []))

    def test_the_report_has_no_path_of_the_machine(self):
        text = repr(gate.check(self.w.root, self.base))
        self.assertNotIn(self.w.dir, text)
        self.assertNotIn(os.path.basename(self.w.dir), text)

    def test_the_report_is_the_same_on_a_second_run(self):
        from architecture_gate.report import canonical
        self.assertEqual(canonical(gate.check(self.w.root, self.base)), canonical(gate.check(self.w.root, self.base)))

    def test_the_golden_report_is_what_the_tool_writes(self):
        from architecture_gate.report import canonical
        v = Work(project('clean_cycle'))
        try:
            r = gate.check(v.root, self.base)
            golden = file_bytes(os.path.join(PROJECTS, '..', 'golden', 'clean_cycle-against-clean.report.json'))
            # the report names the grammar of the Python that read the files, so the golden file holds the one that it was made with
            self.assertEqual(r['coverage']['grammar'], '%d.%d' % sys.version_info[:2])
            r['coverage']['grammar'] = json.loads(golden)['coverage']['grammar']
            self.assertEqual(canonical(r) + b'\n', golden)
        finally:
            v.cleanup()

    def test_the_report_is_written_when_it_is_asked_for_and_is_the_report(self):
        from architecture_gate.report import canonical
        out = self.w.path('report.json')
        r = gate.check(self.w.root, self.base, out)
        self.assertEqual(file_bytes(out), canonical(r) + b'\n')

    def test_the_report_may_not_be_written_over_the_baseline(self):
        before = file_bytes(self.base)
        with self.assertRaises(Refusal) as c:
            gate.check(self.w.root, self.base, self.base)
        self.assertEqual(c.exception.code, 'output-unwritable')
        self.assertEqual(file_bytes(self.base), before)

    def test_the_report_may_not_be_written_over_the_baseline_by_another_name(self):
        link = self.w.path('link.json')
        os.symlink(self.base, link)
        with self.assertRaises(Refusal) as c:
            gate.check(self.w.root, self.base, link)
        self.assertEqual(c.exception.code, 'output-unwritable')

    def test_a_report_that_cannot_be_written_is_a_refusal(self):
        with self.assertRaises(Refusal) as c:
            gate.check(self.w.root, self.base, self.w.path('no-folder', 'r.json'))
        self.assertEqual(c.exception.code, 'output-unwritable')


class Writes(unittest.TestCase):
    def test_a_check_writes_nothing_into_the_tree_or_beside_the_baseline(self):
        w = Work(project('cycle3'))
        try:
            path = w.baseline()
            tree, here = snapshot(w.root), snapshot(w.dir)
            for _ in range(3):
                gate.check(w.root, path)
            self.assertEqual(snapshot(w.root), tree)
            self.assertEqual(snapshot(w.dir), here)
        finally:
            w.cleanup()

    def test_a_baseline_run_writes_the_one_file_and_nothing_into_the_tree(self):
        w = Work(project('cycle3'))
        try:
            tree = snapshot(w.root)
            before = set(os.listdir(w.dir))
            gate.create(w.root, w.path('b.json'))
            self.assertEqual(snapshot(w.root), tree)
            self.assertEqual(set(os.listdir(w.dir)) - before, {'b.json'})
        finally:
            w.cleanup()

    def test_a_refused_run_leaves_the_baseline_as_it_was(self):
        w = Work(project('clean'))
        try:
            path = w.baseline()
            before = snapshot(w.dir)
            w.write('clean/bad.py', 'def (:\n')
            with self.assertRaises(Refusal):
                gate.create(w.root, path, replace=True)
            self.assertEqual(snapshot(w.dir)['baseline.json'], before['baseline.json'])
        finally:
            w.cleanup()


class Refusals(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def code(self, f, *a, **kw):
        with self.assertRaises(Refusal) as c:
            f(*a, **kw)
        self.assertIn(c.exception.code, rules.CODES)
        return c.exception.code

    def test_a_root_that_does_not_exist_or_is_not_a_folder(self):
        self.assertEqual(self.code(gate.check, self.w.path('nowhere'), self.base), 'root-missing')
        self.assertEqual(self.code(gate.check, self.base, self.base), 'root-not-folder')

    def test_a_folder_without_python_files(self):
        os.makedirs(self.w.path('empty'))
        self.assertEqual(self.code(gate.check, self.w.path('empty'), self.base), 'no-python-files')

    def test_a_baseline_that_is_missing(self):
        self.assertEqual(self.code(gate.check, self.w.root, self.w.path('none.json')), 'baseline-missing')

    def test_a_source_root_that_is_not_in_the_root(self):
        self.assertEqual(self.code(gate.create, self.w.root, self.w.path('x.json'), source_roots=['nowhere']), 'source-root-outside')

    def test_options_that_are_not_allowed(self):
        for kw in ({'max_complexity': 0}, {'max_fan_in': 10 ** 6}, {'max_bytes': 5}, {'exclude': ['']}, {'source_roots': ['..']}):
            self.assertEqual(self.code(gate.create, self.w.root, self.w.path('x.json'), **kw), 'bad-option', kw)
        self.assertFalse(os.path.exists(self.w.path('x.json')))

    def test_a_baseline_that_is_not_made_by_this_tool_is_never_written_over(self):
        for text in (b'# a readme\n', b'{}', b'[]', b'{"format": "other/1"}', b'{"format": "architecture-baseline/1", "tool": "other"}', b'\xff\xfe\x00', b''):
            path = self.w.path('other.txt')
            with open(path, 'wb') as f:
                f.write(text)
            self.assertEqual(self.code(gate.create, self.w.root, path, replace=True), 'not-a-baseline', text)
            self.assertEqual(file_bytes(path), text)

    def test_a_baseline_is_never_written_over_without_the_word(self):
        before = file_bytes(self.base)
        self.assertEqual(self.code(gate.create, self.w.root, self.base), 'baseline-exists')
        self.assertEqual(file_bytes(self.base), before)

    def test_a_folder_a_link_and_a_missing_folder_are_not_written_over(self):
        self.assertEqual(self.code(gate.create, self.w.root, self.w.dir, replace=True), 'output-unwritable')
        link = self.w.path('link.json')
        os.symlink(self.base, link)
        before = file_bytes(self.base)
        self.assertEqual(self.code(gate.create, self.w.root, link, replace=True), 'output-unwritable')
        self.assertTrue(os.path.islink(link))
        self.assertEqual(file_bytes(self.base), before)
        self.assertEqual(self.code(gate.create, self.w.root, self.w.path('nowhere', 'b.json')), 'output-unwritable')

    def test_a_dangling_link_is_not_followed(self):
        link = self.w.path('dangling.json')
        os.symlink(self.w.path('target-that-is-not-there.json'), link)
        self.assertEqual(self.code(gate.create, self.w.root, link), 'baseline-exists')
        self.assertFalse(os.path.exists(self.w.path('target-that-is-not-there.json')))


class Replacing(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_a_baseline_is_replaced_when_the_word_is_given_and_what_it_accepts_is_listed(self):
        self.w.write('clean/c.py', 'from clean import a\n\n\ndef leaf(x):\n    return a.run\n')
        r = gate.create(self.w.root, self.base, replace=True)
        old = r['replaced']
        self.assertTrue(old['compared'])
        self.assertEqual(len([x for x in old['rows'] if x['change'] == 'new']), 3)
        self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'passed')
        self.assertEqual(r['written']['sha256'], baseline.loads(file_bytes(self.base))['content_sha256'])

    def test_a_baseline_with_other_parameters_is_replaced_and_not_compared(self):
        r = gate.create(self.w.root, self.base, replace=True, max_complexity=5)
        self.assertEqual((r['replaced']['compared'], r['replaced']['why']), (False, 'the parameters differ'))
        self.assertIsNotNone(r['replaced']['sha256'])

    def test_a_baseline_that_cannot_be_read_any_more_is_replaced_and_the_reason_is_given(self):
        data = file_bytes(self.base)
        with open(self.base, 'wb') as f:
            f.write(data.replace(b'"offenders"', b'"offenders"', 1).replace(b'"tool_version":"1.0.0"', b'"tool_version":"1.0.1"'))
        r = gate.create(self.w.root, self.base, replace=True)
        self.assertEqual((r['replaced']['compared'], r['replaced']['why']), (False, 'baseline-altered'))
        self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'passed')

    def test_the_replaced_baseline_of_an_unchanged_tree_is_the_same_bytes(self):
        before = file_bytes(self.base)
        r = gate.create(self.w.root, self.base, replace=True)
        self.assertEqual(file_bytes(self.base), before)
        self.assertEqual((r['replaced']['compared'], r['replaced']['rows']), (True, []))

    def test_replace_on_a_file_that_is_not_there_writes_it(self):
        path = self.w.path('new.json')
        r = gate.create(self.w.root, path, replace=True)
        self.assertIsNone(r['replaced'])
        self.assertTrue(os.path.isfile(path))

    def test_no_temporary_file_is_left_behind(self):
        gate.create(self.w.root, self.base, replace=True)
        self.assertEqual(sorted(os.listdir(self.w.dir)), ['baseline.json', 'project'])


class Parameters(unittest.TestCase):
    def test_a_pattern_leaves_files_out_of_both_runs(self):
        w = Work(project('clean'))
        try:
            w.write('clean/skipme.py', 'def (:\n')
            with self.assertRaises(Refusal):
                gate.create(w.root, w.path('b.json'))
            path = w.baseline(exclude=['skipme.py'])
            r = gate.check(w.root, path)
            self.assertEqual((r['verdict'], r['coverage']['excluded']['user-pattern'], r['coverage']['read']), ('passed', 1, 4))
        finally:
            w.cleanup()

    def test_a_source_root_is_kept_in_the_baseline_and_used_by_the_check(self):
        w = Work(project('srclayout'))
        try:
            path = w.baseline(source_roots=['src'])
            r = gate.check(w.root, path)
            self.assertEqual((r['verdict'], r['coverage']['imports']['in_tree'], r['provenance']['parameters']['source_roots']), ('passed', 2, ['src']))
            plain = w.baseline('plain.json')
            self.assertEqual(gate.check(w.root, plain)['coverage']['imports']['outside_tree'], 2)
        finally:
            w.cleanup()


class Library(unittest.TestCase):
    """What the runs do when code-facts, which reads the code, refuses or is not the one that this tool was written against."""

    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_every_refusal_of_code_facts_is_passed_on_with_its_code_and_its_values(self):
        import code_facts
        original = code_facts.analyze
        codes = ('root-missing', 'root-not-folder', 'root-unreadable', 'no-python-files', 'too-many-files', 'tree-too-large', 'bad-option', 'source-root-outside',
                 'too-many-options', 'preflight-failed')
        try:
            for code in codes:
                def refuse(*a, _code=code, **kw):
                    raise code_facts.Refusal(_code, found=7)
                code_facts.analyze = refuse
                with self.assertRaises(Refusal) as c:
                    gate.check(self.w.root, self.base)
                self.assertEqual((c.exception.code, c.exception.detail), (code, {'found': 7}))
                with self.assertRaises(Refusal) as c:
                    gate.create(self.w.root, self.w.path('x.json'))
                self.assertEqual(c.exception.code, code)
                self.assertFalse(os.path.exists(self.w.path('x.json')))
        finally:
            code_facts.analyze = original
        self.assertEqual(set(codes), set(list(rules.CODES)[:10]))

    def test_the_order_in_which_code_facts_lists_things_does_not_reach_the_result(self):
        import random
        import code_facts
        from architecture_gate import facts as facts_module
        w = Work()
        self.addCleanup(w.cleanup)
        w.root = w.path('p')
        os.makedirs(w.root)
        w.write('a.py', 'import b\nimport c\n\n\n\n\n\n\n\nfrom ... import x\n\n\ndef f():\n    return 1\n')
        w.write('b.py', 'import c\nfrom ... import y\n\n\ndef g(a):\n    if a:\n        return 1\n    return 2\n')
        w.write('c.py', 'import a\nfrom .... import z\n')
        w.write('d.py', '# ' + 'x' * 1500 + '\n')
        w.write('e.py', '# ' + 'x' * 1600 + '\n')
        w.write('f.py', 'def (:\n')
        w.write('g.py', 'x = (\n')
        original = code_facts.analyze
        order = {'mode': None}

        def shuffled(*args, **kw):
            report = original(*args, **kw)
            if order['mode'] is None:
                return report
            rng = random.Random(order['mode'])
            for name in ('files', 'edges', 'functions', 'imports'):
                rng.shuffle(report[name])
            for name in ('skipped', 'parse_errors'):
                rng.shuffle(report['coverage'][name])
            return report
        try:
            code_facts.analyze = shuffled
            plain = facts_module.read(w.root, ['.'], [], 1000)
            self.assertEqual(len(plain['coverage']['skipped']), 2)
            self.assertEqual(len(plain['coverage']['parse_errors']), 2)
            self.assertEqual(len(plain['coverage']['unresolved_imports']), 3)
            self.assertEqual([(u['file'], u['line']) for u in plain['coverage']['unresolved_imports']], [('a.py', 10), ('b.py', 2), ('c.py', 2)])
            self.assertEqual(plain['files'], sorted(plain['files']))
            self.assertGreater(len(plain['edges']), 2)
            for seed in range(12):
                order['mode'] = seed
                self.assertEqual(facts_module.read(w.root, ['.'], [], 1000), plain, seed)
        finally:
            code_facts.analyze = original

    def test_a_root_that_cannot_be_listed(self):
        os.chmod(self.w.root, 0)
        try:
            if os.access(self.w.root, os.R_OK):
                return
            with self.assertRaises(Refusal) as c:
                gate.check(self.w.root, self.base)
            self.assertEqual(c.exception.code, 'root-unreadable')
        finally:
            os.chmod(self.w.root, 0o700)

    def with_limit(self, name, value, small):
        """A baseline of a small tree made while code-facts has the limit changed, the way that a build with another limit would have made it; the check of
        the larger tree then meets the limit. The rules that the baseline holds are those of the changed code-facts, so that the check reaches the limit."""
        import contextlib
        from code_facts import report as cf_report, rules as cf

        @contextlib.contextmanager
        def patched():
            old_limit, old_pin = cf.LIMITS[name], rules.CODE_FACTS
            cf.LIMITS[name] = value
            rules.CODE_FACTS = {'version': old_pin['version'], 'rules_sha256': cf_report.rules_sha256()}
            try:
                yield
            finally:
                cf.LIMITS[name], rules.CODE_FACTS = old_limit, old_pin
        return patched()

    def test_a_tree_with_more_files_than_the_limit_of_code_facts(self):
        small = Work(project('cycle2'))
        self.addCleanup(small.cleanup)
        with self.with_limit('max_files', 3, small):
            path = small.baseline()
            with self.assertRaises(Refusal) as c:
                gate.check(self.w.root, path)
            self.assertEqual(c.exception.code, 'too-many-files')

    def test_a_tree_that_is_larger_than_the_limit_of_code_facts(self):
        small = Work(project('cycle2'))
        self.addCleanup(small.cleanup)
        total = sum(os.path.getsize(os.path.join(b, n)) for b, _, ns in os.walk(small.root) for n in ns)
        with self.with_limit('max_total_bytes', total + 1, small):
            path = small.baseline()
            with self.assertRaises(Refusal) as c:
                gate.check(self.w.root, path)
            self.assertEqual(c.exception.code, 'tree-too-large')

    def test_more_source_roots_than_the_limit_are_refused_by_the_options_first(self):
        with self.assertRaises(Refusal) as c:
            gate.create(self.w.root, self.w.path('x.json'), source_roots=[str(i) for i in range(9)])
        self.assertEqual(c.exception.code, 'bad-option')

    def test_a_code_facts_that_is_another_version_is_refused_by_both_runs_and_by_the_command_line(self):
        import code_facts
        old = code_facts.__version__
        code_facts.__version__ = '1.0.9'
        try:
            for call in (lambda: gate.check(self.w.root, self.base), lambda: gate.create(self.w.root, self.w.path('x.json'))):
                with self.assertRaises(Refusal) as c:
                    call()
                self.assertEqual(c.exception.code, 'code-facts-differs')
            from tests.support import run
            code, out, err = run(['check', self.w.root, '--baseline', self.base])
            self.assertEqual((code, out), (2, ''))
            self.assertIn('refused, code-facts-differs: ' + rules.CODES['code-facts-differs'], err)
            self.assertIn('found_version: 1.0.9', err)
        finally:
            code_facts.__version__ = old
        self.assertFalse(os.path.exists(self.w.path('x.json')))

    def test_a_code_facts_that_cannot_be_imported_is_refused_by_both_runs(self):
        import builtins
        import sys
        saved = {k: v for k, v in sys.modules.items() if k == 'code_facts' or k.startswith('code_facts.')}
        for k in saved:
            del sys.modules[k]
        real = builtins.__import__

        def refuse(name, *a, **kw):
            if name == 'code_facts' or name.startswith('code_facts.'):
                raise ImportError(name)
            return real(name, *a, **kw)
        builtins.__import__ = refuse
        try:
            for call in (lambda: gate.check(self.w.root, self.base), lambda: gate.create(self.w.root, self.w.path('x.json'))):
                with self.assertRaises(Refusal) as c:
                    call()
                self.assertEqual(c.exception.code, 'code-facts-missing')
        finally:
            builtins.__import__ = real
            sys.modules.update(saved)
        self.assertEqual(gate.check(self.w.root, self.base)['verdict'], 'passed')


if __name__ == '__main__':
    unittest.main()
