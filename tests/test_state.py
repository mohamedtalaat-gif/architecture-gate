"""The parameters, the measurement of a tree that was read and the comparison with a baseline, on facts that are written by hand. MIT licence."""
import unittest

from architecture_gate import compare, options, rules, state

P = options.normalize()


def facts(files, edges=(), functions=()):
    """A facts dictionary of the form facts.read gives: edges as (from, to, relation, kinds), functions as (file, qualname, line, complexity)."""
    return {'files': sorted(files), 'edges': [(a, b, rel, tuple(k)) for a, b, rel, k in edges], 'functions': list(functions)}


def edge(a, b, kinds=('module',), relation='explicit'):
    return (a, b, relation, kinds)


class Options(unittest.TestCase):
    def test_the_defaults(self):
        self.assertEqual(P, {'source_roots': ['.'], 'exclude': [], 'max_bytes': 5000000, 'max_complexity': 15, 'max_fan_in': 20, 'max_fan_out': 20, 'folder_depth': 2})

    def test_the_patterns_are_sorted_and_without_repeats(self):
        self.assertEqual(options.normalize(exclude=['b', 'a', 'b'])['exclude'], ['a', 'b'])

    def test_the_source_roots_are_written_in_one_form_and_keep_their_order(self):
        self.assertEqual(options.normalize(source_roots=['src/', './lib', 'src', '.'])['source_roots'], ['src', 'lib', '.'])
        self.assertEqual(options.normalize(source_roots=['a\\b'])['source_roots'], ['a/b'])

    def test_a_source_root_that_leaves_the_root_is_refused(self):
        for bad in ('..', '../x', 'a/../..', '/abs', '', 5, None, 'a\x00b'):
            with self.assertRaises(options.OptionError, msg=repr(bad)):
                options.normalize(source_roots=[bad])

    def test_a_list_is_needed(self):
        for name in ('source_roots', 'exclude'):
            with self.assertRaises(options.OptionError):
                options.normalize(**{name: 'abc'})
            with self.assertRaises(options.OptionError):
                options.normalize(**{name: 5})

    def test_the_numbers_are_checked_at_both_ends(self):
        lim = rules.LIMITS
        for name, low, high in (('max_bytes', lim['min_file_bytes'], lim['max_file_bytes']), ('max_complexity', lim['min_complexity'], lim['max_complexity_value']),
                                ('max_fan_in', lim['min_fan'], lim['max_fan_value']), ('max_fan_out', lim['min_fan'], lim['max_fan_value'])):
            self.assertEqual(options.normalize(**{name: low})[name], low)
            self.assertEqual(options.normalize(**{name: high})[name], high)
            for bad in (low - 1, high + 1, True, 1.5, '5', -1):
                with self.assertRaises(options.OptionError, msg=(name, bad)):
                    options.normalize(**{name: bad})

    def test_the_numbers_of_things_that_are_allowed(self):
        with self.assertRaises(options.OptionError):
            options.normalize(source_roots=[str(i) for i in range(9)])
        with self.assertRaises(options.OptionError):
            options.normalize(exclude=[str(i) for i in range(65)])
        with self.assertRaises(options.OptionError):
            options.normalize(exclude=['x' * 201])
        with self.assertRaises(options.OptionError):
            options.normalize(exclude=[''])
        with self.assertRaises(options.OptionError):
            options.normalize(source_roots=[])
        self.assertEqual(len(options.normalize(exclude=['x' * 200])['exclude'][0]), 200)


class Cycles(unittest.TestCase):
    def test_a_module_import_and_a_conditional_import_are_at_module_scope(self):
        for kind in ('module', 'conditional'):
            s = state.measure(facts(['a', 'b'], [edge('a', 'b'), edge('b', 'a', (kind,))]), P)
            self.assertEqual(s['cycles'], [('a', 'b'), ('b', 'a')], kind)

    def test_a_deferred_import_and_a_type_only_import_are_not_at_module_scope(self):
        for kind in ('deferred', 'type-only'):
            s = state.measure(facts(['a', 'b'], [edge('a', 'b'), edge('b', 'a', (kind,))]), P)
            self.assertEqual(s['cycles'], [], kind)

    def test_an_edge_made_by_a_module_import_and_a_deferred_one_is_at_module_scope(self):
        s = state.measure(facts(['a', 'b'], [edge('a', 'b'), edge('b', 'a', ('deferred', 'module'))]), P)
        self.assertEqual(len(s['cycles']), 2)

    def test_an_implicit_edge_counts_like_an_explicit_one(self):
        s = state.measure(facts(['a', 'b'], [edge('a', 'b'), edge('b', 'a', ('module',), 'implicit')]), P)
        self.assertEqual(len(s['cycles']), 2)

    def test_a_cycle_that_deferred_imports_close_is_counted_apart(self):
        s = state.measure(facts(['a', 'b', 'c'], [edge('a', 'b'), edge('b', 'a', ('deferred',)), edge('b', 'c'), edge('c', 'b', ('type-only',))]), P)
        self.assertEqual((s['cycles'], s['deferred_groups'], s['deferred_files']), ([], 1, 2))

    def test_the_groups_of_deferred_imports_include_the_groups_of_module_scope(self):
        s = state.measure(facts(['a', 'b', 'c', 'd'], [edge('a', 'b'), edge('b', 'a'), edge('c', 'd'), edge('d', 'c', ('deferred',))]), P)
        self.assertEqual((len(s['groups']), s['deferred_groups'], s['deferred_files']), (1, 2, 4))

    def test_a_file_that_is_not_in_the_list_of_files_makes_no_group(self):
        s = state.measure(facts(['a'], [edge('a', 'z'), edge('z', 'a')]), P)
        self.assertEqual(s['cycles'], [])


class FolderCycles(unittest.TestCase):
    def two_folders(self, kinds_ab=('module',), kinds_ba=('module',)):
        files = ['p/x/a.py', 'p/x/b.py', 'p/y/c.py', 'p/y/d.py']
        return facts(files, [edge('p/x/a.py', 'p/y/c.py', kinds_ab), edge('p/y/d.py', 'p/x/b.py', kinds_ba)])

    def test_the_folder_of_a_file_is_the_first_parts_of_the_folder_that_holds_it(self):
        self.assertEqual(state.folder_of('p/x/a.py', 2), 'p/x')
        self.assertEqual(state.folder_of('p/x/q/a.py', 2), 'p/x')
        self.assertEqual(state.folder_of('p/x/q/a.py', 3), 'p/x/q')
        self.assertEqual(state.folder_of('p/x/a.py', 1), 'p')
        self.assertEqual(state.folder_of('p/x/a.py', 8), None)

    def test_a_file_that_stands_above_the_depth_has_no_folder(self):
        self.assertIsNone(state.folder_of('a.py', 1))
        self.assertIsNone(state.folder_of('p/a.py', 2))
        self.assertEqual(state.folder_of('p/a.py', 1), 'p')

    def test_two_folders_that_import_each_other_at_module_scope_are_a_cycle_with_no_cycle_of_files(self):
        s = state.measure(self.two_folders(), P)
        self.assertEqual(s['cycles'], [])
        self.assertEqual(s['folder_cycles'], [('p/x', 'p/y'), ('p/y', 'p/x')])
        self.assertEqual(s['folder_groups'], [['p/x', 'p/y']])

    def test_a_cycle_of_folders_that_only_deferred_imports_close_is_counted_apart(self):
        for kinds in (('deferred',), ('type-only',)):
            s = state.measure(self.two_folders(kinds_ba=kinds), P)
            self.assertEqual(s['folder_cycles'], [], kinds)
        s = state.measure(self.two_folders(kinds_ba=('deferred',)), P)
        self.assertEqual((s['folder_deferred_groups'], s['folder_deferred_folders']), (1, 2))
        s = state.measure(self.two_folders(kinds_ba=('type-only',)), P)
        self.assertEqual((s['folder_deferred_groups'], s['folder_deferred_folders']), (0, 0))

    def test_a_conditional_import_is_at_module_scope_for_folders_too(self):
        s = state.measure(self.two_folders(kinds_ba=('conditional',)), P)
        self.assertEqual(len(s['folder_cycles']), 2)

    def test_an_import_between_two_files_of_one_folder_is_no_edge_of_folders(self):
        s = state.measure(facts(['p/x/a.py', 'p/x/b.py'], [edge('p/x/a.py', 'p/x/b.py'), edge('p/x/b.py', 'p/x/a.py')]), P)
        self.assertEqual((s['cycles'], s['folder_cycles'], s['folder_groups']), ([('p/x/a.py', 'p/x/b.py'), ('p/x/b.py', 'p/x/a.py')], [], []))

    def test_an_import_of_a_file_without_a_folder_is_no_edge_of_folders(self):
        files = ['p/top.py', 'p/x/a.py', 'p/y/c.py']
        s = state.measure(facts(files, [edge('p/x/a.py', 'p/top.py'), edge('p/top.py', 'p/x/a.py'), edge('p/top.py', 'p/y/c.py'), edge('p/y/c.py', 'p/top.py')]), P)
        self.assertEqual(s['folder_cycles'], [])
        self.assertEqual(len(s['cycles']), 4)

    def test_the_depth_decides_which_folders_are_the_nodes(self):
        files = ['p/x/m/a.py', 'p/x/n/b.py', 'p/y/c.py']
        data = facts(files, [edge('p/x/m/a.py', 'p/y/c.py'), edge('p/y/c.py', 'p/x/n/b.py')])
        self.assertEqual(state.measure(data, options.normalize(folder_depth=1))['folder_cycles'], [])
        self.assertEqual(state.measure(data, options.normalize(folder_depth=2))['folder_cycles'], [('p/x', 'p/y'), ('p/y', 'p/x')])
        self.assertEqual(state.measure(data, options.normalize(folder_depth=3))['folder_cycles'], [])

    def test_a_folder_that_is_in_no_file_of_the_list_makes_no_group(self):
        s = state.measure(facts(['p/x/a.py'], [edge('p/x/a.py', 'p/y/c.py'), edge('p/y/c.py', 'p/x/a.py')]), P)
        self.assertEqual(s['folder_cycles'], [])

    def test_the_summary_counts_the_folders_the_groups_and_the_edges(self):
        s = state.measure(self.two_folders(), P)
        t = state.summary(s, P)
        self.assertEqual((t['folder_cycle_groups'], t['folder_cycle_folders'], t['folder_cycle_edges']), (1, 2, 2))
        self.assertEqual((t['folder_deferred_groups'], t['folder_deferred_folders']), (1, 2))

    def test_three_folders_in_a_ring_are_one_group_of_three_edges(self):
        files = ['p/a/1.py', 'p/b/2.py', 'p/c/3.py']
        s = state.measure(facts(files, [edge('p/a/1.py', 'p/b/2.py'), edge('p/b/2.py', 'p/c/3.py'), edge('p/c/3.py', 'p/a/1.py')]), P)
        self.assertEqual((len(s['folder_groups']), len(s['folder_cycles'])), (1, 3))
        self.assertEqual(state.summary(s, P)['folder_cycle_folders'], 3)


class Budget(unittest.TestCase):
    def test_a_def_is_over_the_budget_when_its_complexity_is_greater_than_the_limit(self):
        fn = [('f.py', 'at', 1, 15), ('f.py', 'over', 5, 16), ('f.py', 'under', 9, 14)]
        s = state.measure(facts(['f.py'], functions=fn), P)
        self.assertEqual(s['offenders'], {('f.py', 'over', 1): 16})
        s = state.measure(facts(['f.py'], functions=fn), options.normalize(max_complexity=14))
        self.assertEqual(s['offenders'], {('f.py', 'at', 1): 15, ('f.py', 'over', 1): 16})

    def test_two_defs_of_one_name_are_told_apart_by_their_place(self):
        fn = [('f.py', 'x', 1, 20), ('f.py', 'x', 30, 5), ('f.py', 'x', 50, 21), ('g.py', 'x', 1, 22)]
        s = state.measure(facts(['f.py', 'g.py'], functions=fn), P)
        self.assertEqual(s['offenders'], {('f.py', 'x', 1): 20, ('f.py', 'x', 3): 21, ('g.py', 'x', 1): 22})

    def test_the_summary_adds_up_what_is_over(self):
        fn = [('f.py', 'a', 1, 20), ('f.py', 'b', 30, 17), ('f.py', 'c', 50, 3)]
        s = state.measure(facts(['f.py'], functions=fn), P)
        self.assertEqual(state.summary(s, P)['excess'], 7)
        self.assertEqual(state.summary(s, P)['offenders'], 2)
        self.assertEqual(state.summary(s, P)['functions'], 3)


class Hubs(unittest.TestCase):
    def fan(self, n_in, n_out, **given):
        files = ['hub.py'] + ['i%d.py' % i for i in range(n_in)] + ['o%d.py' % i for i in range(n_out)]
        edges = [edge('i%d.py' % i, 'hub.py') for i in range(n_in)] + [edge('hub.py', 'o%d.py' % i) for i in range(n_out)]
        return state.measure(facts(files, edges), options.normalize(**given))

    def test_a_file_is_a_hub_when_more_files_import_it_than_the_limit(self):
        self.assertEqual(self.fan(20, 0)['fan_in'], {})
        self.assertEqual(self.fan(21, 0)['fan_in'], {'hub.py': 21})
        self.assertEqual(self.fan(21, 0, max_fan_in=21)['fan_in'], {})
        self.assertEqual(self.fan(22, 0, max_fan_in=21)['fan_in'], {'hub.py': 22})

    def test_a_file_is_a_hub_when_it_imports_more_files_than_the_limit(self):
        self.assertEqual(self.fan(0, 20)['fan_out'], {})
        self.assertEqual(self.fan(0, 21)['fan_out'], {'hub.py': 21})
        self.assertEqual(self.fan(0, 3, max_fan_out=2)['fan_out'], {'hub.py': 3})

    def test_only_explicit_edges_are_counted(self):
        files = ['hub.py'] + ['i%d.py' % i for i in range(25)]
        edges = [edge('i%d.py' % i, 'hub.py', relation='implicit') for i in range(25)]
        s = state.measure(facts(files, edges), P)
        self.assertEqual(s['fan_in'], {})

    def test_every_kind_of_import_is_counted(self):
        kinds = ['module', 'conditional', 'deferred', 'type-only']
        files = ['hub.py'] + ['i%d.py' % i for i in range(24)]
        edges = [edge('i%d.py' % i, 'hub.py', (kinds[i % 4],)) for i in range(24)]
        self.assertEqual(state.measure(facts(files, edges), P)['fan_in'], {'hub.py': 24})

    def test_the_two_counts_are_kept_apart(self):
        s = self.fan(21, 21)
        self.assertEqual((s['fan_in'], s['fan_out']), ({'hub.py': 21}, {'hub.py': 21}))


class Compare(unittest.TestCase):
    def st(self, **kw):
        base = {'cycles': [], 'folder_cycles': [], 'offenders': {}, 'fan_in': {}, 'fan_out': {}}
        base.update(kw)
        return base

    def test_nothing_changed_gives_no_rows(self):
        s = self.st(cycles=[('a', 'b'), ('b', 'a')], offenders={('f', 'q', 1): 20}, fan_in={'h': 30})
        self.assertEqual(compare.compare(s, s), [])

    def test_a_new_cyclic_edge_of_folders_is_new_and_fails(self):
        rows = compare.compare(self.st(), self.st(folder_cycles=[('p/x', 'p/y'), ('p/y', 'p/x')]))
        self.assertEqual([(r['check'], r['change'], r['from'], r['to']) for r in rows],
                         [('folder-cycles', 'new', 'p/x', 'p/y'), ('folder-cycles', 'new', 'p/y', 'p/x')])
        self.assertEqual(compare.verdict(rows, True), 'failed')

    def test_a_cyclic_edge_of_folders_that_is_gone_does_not_fail(self):
        rows = compare.compare(self.st(folder_cycles=[('p/x', 'p/y'), ('p/y', 'p/x')]), self.st())
        self.assertEqual({(r['check'], r['change']) for r in rows}, {('folder-cycles', 'gone')})
        self.assertEqual(compare.verdict(rows, True), 'passed')

    def test_the_edges_of_files_and_of_folders_are_not_mixed(self):
        rows = compare.compare(self.st(cycles=[('a', 'b'), ('b', 'a')]), self.st(folder_cycles=[('a', 'b'), ('b', 'a')]))
        self.assertEqual(sorted((r['check'], r['change']) for r in rows), [('cycles', 'gone')] * 2 + [('folder-cycles', 'new')] * 2)

    def test_the_rows_of_files_come_before_those_of_folders_and_those_before_the_rest(self):
        now = self.st(cycles=[('a', 'b'), ('b', 'a')], folder_cycles=[('p', 'q'), ('q', 'p')], offenders={('f', 'q', 1): 20}, fan_in={'h': 30})
        rows = compare.compare(self.st(), now)
        self.assertEqual([r['check'] for r in rows], ['cycles', 'cycles', 'folder-cycles', 'folder-cycles', 'complexity', 'fan-in'])

    def test_a_new_cyclic_edge_is_new_and_fails(self):
        rows = compare.compare(self.st(), self.st(cycles=[('a', 'b'), ('b', 'a')]))
        self.assertEqual([(r['check'], r['change'], r['from'], r['to']) for r in rows], [('cycles', 'new', 'a', 'b'), ('cycles', 'new', 'b', 'a')])
        self.assertEqual(len(compare.failures(rows)), 2)
        self.assertEqual(compare.verdict(rows, True), 'failed')

    def test_a_cyclic_edge_that_is_gone_is_a_change_and_does_not_fail(self):
        rows = compare.compare(self.st(cycles=[('a', 'b'), ('b', 'a')]), self.st())
        self.assertEqual({r['change'] for r in rows}, {'gone'})
        self.assertEqual(compare.failures(rows), [])
        self.assertEqual(compare.verdict(rows, True), 'passed')

    def test_an_offender_that_is_not_in_the_baseline_is_new(self):
        rows = compare.compare(self.st(), self.st(offenders={('f', 'q', 1): 16}))
        self.assertEqual([(r['change'], r['was'], r['now']) for r in rows], [('new', None, 16)])

    def test_an_offender_with_more_complexity_is_worse_and_with_less_is_better(self):
        base = self.st(offenders={('f', 'q', 1): 20, ('f', 'r', 1): 30})
        rows = compare.compare(base, self.st(offenders={('f', 'q', 1): 21, ('f', 'r', 1): 29}))
        self.assertEqual([(r['qualname'], r['change']) for r in rows], [('q', 'worse'), ('r', 'better')])
        self.assertEqual([r['qualname'] for r in compare.failures(rows)], ['q'])

    def test_an_offender_that_has_the_same_complexity_is_no_change(self):
        s = self.st(offenders={('f', 'q', 1): 20})
        self.assertEqual(compare.compare(s, dict(s)), [])

    def test_an_offender_that_is_not_there_any_more_is_gone(self):
        rows = compare.compare(self.st(offenders={('f', 'q', 1): 20}), self.st())
        self.assertEqual([(r['change'], r['was'], r['now']) for r in rows], [('gone', 20, None)])

    def test_hubs_are_new_worse_better_or_gone_in_the_same_way(self):
        base = self.st(fan_in={'a': 25, 'b': 25, 'c': 25}, fan_out={'x': 30})
        now = self.st(fan_in={'a': 26, 'b': 24, 'd': 22}, fan_out={'x': 30, 'y': 21})
        rows = compare.compare(base, now)
        got = [(r['check'], r['file'], r['change']) for r in rows]
        self.assertEqual(got, [('fan-in', 'a', 'worse'), ('fan-in', 'b', 'better'), ('fan-in', 'c', 'gone'), ('fan-in', 'd', 'new'), ('fan-out', 'y', 'new')])
        self.assertEqual(len(compare.failures(rows)), 3)

    def test_the_rows_are_in_the_order_of_the_checks(self):
        base = self.st()
        now = self.st(cycles=[('a', 'b'), ('b', 'a')], offenders={('f', 'q', 1): 20}, fan_in={'h': 30}, fan_out={'o': 30})
        self.assertEqual([r['check'] for r in compare.compare(base, now)], ['cycles', 'cycles', 'complexity', 'fan-in', 'fan-out'])

    def test_the_verdict_is_failed_before_incomplete_before_passed(self):
        bad = compare.compare(self.st(), self.st(fan_in={'h': 30}))
        none = []
        self.assertEqual(compare.verdict(bad, False), 'failed')
        self.assertEqual(compare.verdict(bad, True), 'failed')
        self.assertEqual(compare.verdict(none, False), 'incomplete')
        self.assertEqual(compare.verdict(none, True), 'passed')


if __name__ == '__main__':
    unittest.main()
