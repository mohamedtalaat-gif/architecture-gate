"""
The numbers of the tool against numbers that are counted by hand and against a reader that shares no code with it. The tolerance is none: every number
is an integer that is counted, and a difference of one is a difference. MIT licence.
"""
import os
import unittest

from architecture_gate import facts, options, state

from tests import reader
from tests.support import PROJECTS, project

# counted by hand from the files of tests/fixtures/projects (see scripts/make_fixtures.py for what each project is)
HAND = {
    'clean': {'files': 4, 'functions': 3, 'module_scope_edges': 2, 'cycle_groups': 0, 'cycle_files': 0, 'cycle_edges': 0, 'deferred_groups': 0, 'offenders': 0},
    'clean_cycle': {'files': 4, 'functions': 3, 'module_scope_edges': 3, 'cycle_groups': 1, 'cycle_files': 3, 'cycle_edges': 3, 'deferred_groups': 1, 'offenders': 0},
    'cycle2': {'files': 3, 'functions': 2, 'module_scope_edges': 2, 'cycle_groups': 1, 'cycle_files': 2, 'cycle_edges': 2, 'deferred_groups': 1, 'offenders': 0},
    'cycle3': {'files': 5, 'functions': 4, 'module_scope_edges': 4, 'cycle_groups': 1, 'cycle_files': 3, 'cycle_edges': 3, 'deferred_groups': 1, 'offenders': 0},
    'deferred': {'files': 3, 'functions': 2, 'module_scope_edges': 1, 'cycle_groups': 0, 'cycle_files': 0, 'cycle_edges': 0, 'deferred_groups': 1, 'offenders': 0},
    'typeonly': {'files': 3, 'functions': 2, 'module_scope_edges': 1, 'cycle_groups': 0, 'cycle_files': 0, 'cycle_edges': 0, 'deferred_groups': 0, 'offenders': 0},
    'conditional': {'files': 3, 'functions': 2, 'module_scope_edges': 2, 'cycle_groups': 1, 'cycle_files': 2, 'cycle_edges': 2, 'deferred_groups': 1, 'offenders': 0},
    'implicit': {'files': 4, 'functions': 2, 'module_scope_edges': 3, 'cycle_groups': 1, 'cycle_files': 2, 'cycle_edges': 2, 'deferred_groups': 1, 'offenders': 0},
    'relative': {'files': 4, 'functions': 2, 'module_scope_edges': 2, 'cycle_groups': 0, 'cycle_files': 0, 'cycle_edges': 0, 'deferred_groups': 0, 'offenders': 0},
    'budget': {'files': 2, 'functions': 9, 'module_scope_edges': 0, 'cycle_groups': 0, 'cycle_files': 0, 'cycle_edges': 0, 'deferred_groups': 0, 'offenders': 6},
    'hubs': {'files': 47, 'functions': 46, 'module_scope_edges': 44, 'cycle_groups': 0, 'cycle_files': 0, 'cycle_edges': 0, 'deferred_groups': 0, 'offenders': 0},
}

# the complexity of each def of the budget project, counted by hand: one, and one for each if, for, while, and, elif and clause of a comprehension
BUDGET_COMPLEXITY = {'exactly_15': 15, 'over_by_one': 16, 'very_complex': 25, 'mixed': 8, 'outer': 1, 'outer.<locals>.inner': 21, 'Holder.method': 20}


def read_state(name, **given):
    params = options.normalize(**given)
    f = facts.read(project(name), params['source_roots'], params['exclude'], params['max_bytes'])
    return state.measure(f, params), params, f


class ByHand(unittest.TestCase):
    def test_the_numbers_of_every_project_are_the_numbers_that_were_counted(self):
        for name, want in HAND.items():
            s, params, _ = read_state(name)
            got = state.summary(s, params)
            for key, value in want.items():
                self.assertEqual(got[key], value, (name, key))

    def test_the_complexity_of_each_def_of_the_budget_project(self):
        f = facts.read(project('budget'), ['.'], [], 5000000)
        got = {q: c for _, q, _, c in f['functions']}
        for q, c in BUDGET_COMPLEXITY.items():
            self.assertEqual(got[q], c, q)
        self.assertEqual(sorted(c for _, q, _, c in f['functions'] if q == 'twice'), [16, 17])

    def test_the_offenders_of_the_budget_project_with_the_limit_of_fifteen(self):
        s, _, _ = read_state('budget')
        self.assertEqual(s['offenders'], {('budget/fns.py', 'Holder.method', 1): 20, ('budget/fns.py', 'outer.<locals>.inner', 1): 21, ('budget/fns.py', 'over_by_one', 1): 16,
                                          ('budget/fns.py', 'twice', 1): 16, ('budget/fns.py', 'twice', 2): 17, ('budget/fns.py', 'very_complex', 1): 25})

    def test_the_limit_is_a_strict_one_at_every_value_between_fourteen_and_twenty_six(self):
        for limit in range(14, 27):
            s, _, _ = read_state('budget', max_complexity=limit)
            self.assertEqual(sorted(s['offenders'].values()), sorted(c for c in (15, 16, 16, 17, 20, 21, 25) if c > limit), limit)

    def test_the_hubs_of_the_hubs_project_at_every_limit_around_the_counts(self):
        for limit in (20, 21, 22, 23):
            s, _, _ = read_state('hubs', max_fan_in=limit, max_fan_out=limit)
            self.assertEqual(s['fan_in'], {'hubs/core.py': 22} if limit < 22 else {}, limit)
            self.assertEqual(s['fan_out'], {'hubs/wide.py': 22} if limit < 22 else {}, limit)

    def test_the_cycles_of_each_project_are_the_files_that_were_counted(self):
        want = {'clean_cycle': ['clean/a.py', 'clean/b.py', 'clean/c.py'], 'cycle2': ['cycle2/a.py', 'cycle2/b.py'],
                'cycle3': ['cycle3/a.py', 'cycle3/b.py', 'cycle3/c.py'], 'conditional': ['conditional/a.py', 'conditional/b.py'],
                'implicit': ['top/other.py', 'top/sub/__init__.py'], 'clean': [], 'deferred': [], 'typeonly': [], 'relative': []}
        for name, files in want.items():
            s, _, _ = read_state(name)
            self.assertEqual(s['groups'], [files] if files else [], name)

    def test_the_cycle_that_only_deferred_imports_close_is_counted_apart(self):
        s, _, _ = read_state('deferred')
        self.assertEqual((s['cycles'], s['deferred_groups'], s['deferred_files']), ([], 1, 2))

    def test_a_cycle_under_type_checking_is_counted_nowhere(self):
        s, _, _ = read_state('typeonly')
        self.assertEqual((s['cycles'], s['deferred_groups']), ([], 0))

    def test_the_two_forms_of_a_from_import_of_a_package_are_told_apart(self):
        # from clean import b: the package clean runs first, but it encloses the importer, so it is not an edge
        f = facts.read(project('clean'), ['.'], [], 5000000)
        self.assertEqual(sorted((a, b, rel) for a, b, rel, _ in f['edges']), [('clean/a.py', 'clean/b.py', 'explicit'), ('clean/b.py', 'clean/c.py', 'explicit')])
        # from lib import a, written in a file outside the package: the package lib is imported first
        f = facts.read(project('srclayout'), ['src'], [], 5000000)
        self.assertEqual(sorted((a, b, rel) for a, b, rel, _ in f['edges']),
                         [('main.py', 'src/lib/__init__.py', 'implicit'), ('main.py', 'src/lib/a.py', 'explicit'), ('src/lib/a.py', 'src/lib/b.py', 'explicit')])


class AgainstTheReader(unittest.TestCase):
    def same(self, name, **given):
        params = options.normalize(**given)
        root = project(name)
        f = facts.read(root, params['source_roots'], params['exclude'], params['max_bytes'])
        got = state.measure(f, params)
        want = reader.expected_state(root, params['source_roots'], params['max_complexity'], params['max_fan_in'], params['max_fan_out'], params['folder_depth'])
        for key in ('cycles', 'groups', 'deferred_groups', 'deferred_files', 'folder_cycles', 'folder_groups', 'folder_deferred_groups', 'folder_deferred_folders', 'offenders', 'fan_in', 'fan_out', 'files'):
            self.assertEqual(got[key], want[key], (name, key, given))

    def test_every_project_gives_the_state_that_the_reader_works_out(self):
        for name in sorted(os.listdir(PROJECTS)):
            if name in ('broken', 'beyond', 'dynamic'):
                continue
            self.same(name)
            self.same(name, max_complexity=3, max_fan_in=1, max_fan_out=1)
            self.same(name, max_complexity=1, max_fan_in=2, max_fan_out=2)
            for depth in (1, 2, 3, 8):
                self.same(name, folder_depth=depth)

    def test_the_source_layout_with_its_source_root(self):
        self.same('srclayout', source_roots=['src'])

    def test_the_edges_and_the_kinds_of_every_project_are_those_of_the_reader(self):
        for name in sorted(os.listdir(PROJECTS)):
            if name in ('broken', 'srclayout', 'beyond', 'dynamic'):
                continue
            f = facts.read(project(name), ['.'], [], 5000000)
            mine = {(a, b): (rel, set(k)) for a, b, rel, k in f['edges']}
            theirs = {e: (v['relation'], v['kinds']) for e, v in reader.read(project(name))['edges'].items()}
            self.assertEqual(mine, theirs, name)

    def test_the_complexity_of_every_def_of_every_project_is_that_of_the_reader(self):
        for name in sorted(os.listdir(PROJECTS)):
            if name in ('broken', 'beyond', 'dynamic'):
                continue
            f = facts.read(project(name), ['.'], [], 5000000)
            mine = {(file, q, line): c for file, q, line, c in f['functions']}
            theirs = {(file, q, line): c for file, ds in reader.read(project(name))['defs'].items() for q, line, c in ds}
            self.assertEqual(mine, theirs, name)


class TheReaderItself(unittest.TestCase):
    """The reader is the reference, so it is tried against the cases that the definitions write down."""

    def complexity(self, source):
        import ast
        tree = ast.parse(source)
        return {q: c for q, _, c in reader.defs(tree)}

    def test_a_def_that_has_nothing_in_it_is_one(self):
        self.assertEqual(self.complexity('def f():\n    pass\n'), {'f': 1})

    def test_each_branch_loop_and_clause_is_one(self):
        src = ('def f(a, b):\n    if a:\n        pass\n    elif b:\n        pass\n    for i in a:\n        pass\n    while b:\n        break\n'
               '    try:\n        pass\n    except ValueError:\n        pass\n    except KeyError:\n        pass\n    return 1 if a else 2\n')
        self.assertEqual(self.complexity(src), {'f': 1 + 1 + 1 + 1 + 1 + 2 + 1})

    def test_and_and_or_count_the_operands_beyond_the_first(self):
        self.assertEqual(self.complexity('def f(a, b, c):\n    return a and b or c\n'), {'f': 1 + 1 + 1})
        self.assertEqual(self.complexity('def f(a, b, c, d):\n    return a and b and c and d\n'), {'f': 1 + 3})

    def test_a_comprehension_counts_each_for_and_each_if(self):
        self.assertEqual(self.complexity('def f(a):\n    return [x for x in a for y in x if y if x]\n'), {'f': 1 + 2 + 2})

    def test_a_case_counts_when_it_has_a_guard_or_a_pattern_that_can_fail(self):
        src = 'def f(a):\n    match a:\n        case 0:\n            pass\n        case 1 if a:\n            pass\n        case [x, y]:\n            pass\n        case _:\n            pass\n'
        self.assertEqual(self.complexity(src), {'f': 1 + 3})
        src = 'def f(a):\n    match a:\n        case x:\n            pass\n'
        self.assertEqual(self.complexity(src), {'f': 1})

    def test_the_body_of_a_nested_def_does_not_count_for_the_one_around_it_but_its_defaults_do(self):
        src = 'def f(a):\n    def g(b=1 if a else 2):\n        if b:\n            pass\n    return g\n'
        self.assertEqual(self.complexity(src), {'f': 1 + 1, 'f.<locals>.g': 1 + 1})

    def test_a_lambda_counts_for_the_def_that_holds_it(self):
        self.assertEqual(self.complexity('def f(a):\n    return lambda x: x if a else 0\n'), {'f': 1 + 1})

    def test_an_annotation_does_not_count(self):
        self.assertEqual(self.complexity('def f(a):\n    x: (int if a else str) = 1\n    return x\n'), {'f': 1})

    def test_a_class_inside_a_def_is_in_the_qualified_name(self):
        src = 'def f():\n    class K:\n        def m(self):\n            pass\n'
        self.assertEqual(sorted(self.complexity(src)), ['f', 'f.<locals>.K.m'])

    def test_the_kinds_of_an_import_by_where_it_stands(self):
        import ast
        src = ('import a\nif x:\n    import b\ntry:\n    import c\nexcept E:\n    pass\nwith w:\n    import d\n'
               'def f():\n    import e\nif TYPE_CHECKING:\n    import g\nelse:\n    import h\nclass K:\n    import i\n'
               'if typing.TYPE_CHECKING:\n    def g():\n        import j\n')
        kinds = {n.names[0].name: k for _, _, n, k in reader.statements(ast.parse(src))}
        self.assertEqual(kinds, {'a': 'module', 'b': 'conditional', 'c': 'conditional', 'd': 'module', 'e': 'deferred', 'g': 'type-only', 'h': 'conditional',
                                 'i': 'module', 'j': 'type-only'})

    def test_the_groups_are_those_of_a_ring_and_a_chain(self):
        groups, cyc = reader.cycles(list('abcd'), [('a', 'b'), ('b', 'c'), ('c', 'a'), ('c', 'd')])
        self.assertEqual((groups, cyc), ([['a', 'b', 'c']], [('a', 'b'), ('b', 'c'), ('c', 'a')]))


if __name__ == '__main__':
    unittest.main()
