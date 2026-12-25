"""The text that the command prints and the JSON that it can print, compared line by line with what is written out here: each number beside the number of
its baseline and not swapped with it, the rows with their kinds and their numbers, the limit of twenty rows to a list and the line that counts the rest, the
names that are cut or escaped, and what is said when an argument is missing. The files that are read are checked for the order of what they hold, and the
reader of the baseline for the reasons that it gives. MIT licence."""
import json
import os
import re
import unittest

from architecture_gate import baseline, facts, gate
from architecture_gate.errors import Refusal

from tests.support import Work, edit_and_rehash, file_bytes, good_baseline, project, run, write_files


def ifs(n):
    """The body of a def of complexity n + 1."""
    return ''.join('    if a == %d:\n        return %d\n' % (i, i) for i in range(n)) + '    return 0\n'


BASE = {
    'x/__init__.py': '', 'x/a.py': 'import x.b\n', 'x/b.py': 'import x.a\n',
    'y/__init__.py': '', 'y/c.py': 'def f(a):\n' + ifs(3), 'y/e.py': 'def k(a):\n' + ifs(3), 'y/h.py': 'X = 1\n',
    'y/u1.py': 'import y.h\n', 'y/u2.py': 'import y.h\n', 'y/u3.py': 'import y.h\n',
}
TREE = dict(BASE)
TREE.update({
    'z/__init__.py': '', 'z/p.py': 'import z.q\n', 'z/q.py': 'import z.r\n', 'z/r.py': 'import z.p\n',
    'x/m.py': 'import y.c\nimport x.a\n', 'y/n.py': 'import x.a\n',
    'w/__init__.py': '', 'w/d1.py': 'def late():\n    import w.d2\n', 'w/d2.py': 'import w.d1\n',
    'y/c.py': 'def f(a):\n' + ifs(1) + '\n\ndef g(a):\n' + ifs(5) + '\n\ndef h(a):\n' + ifs(3) + '\n\ndef h(a):\n' + ifs(4),
    'y/e.py': 'def k(a):\n' + ifs(5),
    'y/u4.py': 'import y.h\n', 'x/big.py': 'import y.u1\nimport y.u2\nimport y.u3\n',
    'x/broken.py': 'def (:\n',
})
OPTIONS = ['--max-complexity', '3', '--max-fan-in', '2', '--max-fan-out', '2', '--folder-depth', '1']
GRAMMAR = re.compile(r'grammar of Python \d+\.\d+')


def plain(text, w):
    return GRAMMAR.sub('grammar of Python 3.x', text.replace(w.dir + os.sep, ''))


def without_not_checked(text):
    return '\n'.join(line for line in text.split('\n') if not line.startswith('  not checked: '))


class Scenario(unittest.TestCase):
    """A tree that is worse than its baseline in every way, and the same tree with the baseline that was made of it."""

    def setUp(self):
        self.w = Work()
        self.addCleanup(self.w.cleanup)
        write_files(self.w.path('base'), BASE)
        write_files(self.w.path('tree'), TREE)
        self.base = self.w.path('b.json')

    def test_the_text_of_the_baseline_run(self):
        code, out, err = run(['baseline', self.w.path('base'), '--out', self.base] + OPTIONS)
        self.assertEqual((code, err), (0, ''))
        p = json.loads(run(['baseline', self.w.path('base'), '--out', self.w.path('again.json'), '--json'] + OPTIONS)[1])
        self.assertEqual(without_not_checked(plain(out, self.w)), '\n'.join([
            'base: baseline written to b.json',
            '  10 files read, 10 parsed (grammar of Python 3.x); 5 imports in the tree, 0 outside it',
            '  cycles at module scope: 1 group of 2 files, 2 cyclic edges; with deferred imports 1 group of 2 files',
            '  folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges; with deferred imports 0 groups of 0 folders',
            '  complexity over 3: 2 defs, excess 2',
            '  fan-in over 2: 1 file; fan-out over 2: 0 files',
            '  input %s' % p['provenance']['input_sha256'],
            '  baseline %s, %d bytes' % (p['written']['sha256'], len(file_bytes(self.base))),
            '']))

    def test_the_text_of_the_check_has_every_number_of_the_tree_beside_that_of_the_baseline(self):
        self.assertEqual(run(['baseline', self.w.path('base'), '--out', self.base] + OPTIONS)[0], 0)
        code, out, err = run(['check', self.w.path('tree'), '--baseline', self.base])
        self.assertEqual((code, err), (3, ''))
        r = json.loads(run(['check', self.w.path('tree'), '--baseline', self.base, '--json'])[1])
        self.assertEqual(without_not_checked(plain(out, self.w)), '\n'.join([
            'tree: failed',
            '  22 files read, 21 parsed (grammar of Python 3.x); 17 imports in the tree, 0 outside it',
            '  not parsed: x/broken.py: syntax-error, line 1',
            '  cycles at module scope: 2 groups of 5 files, 5 cyclic edges (baseline: 1 group of 2 files, 2 cyclic edges)',
            '  folder cycles at module scope: 1 group of 2 folders, 2 cyclic edges (baseline: 0 groups of 0 folders, 0 cyclic edges)',
            '  with deferred imports: 3 groups of 7 files (baseline: 1 group of 2 files); folders: 1 group of 2 folders (baseline: 0 groups of 0 folders); not a failure',
            '  complexity over 3: 4 defs, excess 9 (baseline: 2 defs, excess 2)',
            '  fan-in over 2: 2 files (baseline: 1 file); fan-out over 2: 1 file (baseline: 0 files)',
            '  worse: 12, better or gone: 1',
            '    worse: new cyclic edge: z/p.py -> z/q.py',
            '    worse: new cyclic edge: z/q.py -> z/r.py',
            '    worse: new cyclic edge: z/r.py -> z/p.py',
            '    worse: new cyclic folder edge: x -> y',
            '    worse: new cyclic folder edge: y -> x',
            '    worse: new offender: y/c.py g, complexity 6',
            '    worse: new offender: y/c.py h, complexity 4',
            '    worse: new offender: y/c.py h (number 2 of that name), complexity 5',
            '    worse: worse offender: y/e.py k, complexity 6, 4 in the baseline',
            '    worse: new fan-in hub: x/a.py, 3',
            '    worse: worse fan-in hub: y/h.py, 4, 3 in the baseline',
            '    worse: new fan-out hub: x/big.py, 3',
            '    changed: gone from the offenders: y/c.py f (complexity 4 in the baseline)',
            '  input %s' % r['provenance']['input_sha256'],
            '  baseline %s' % r['provenance']['baseline_sha256'],
            '']))
        self.assertNotEqual(r['provenance']['input_sha256'], r['provenance']['baseline_sha256'])

    def test_what_is_gone_or_better_is_printed_as_a_change_with_its_number_in_the_baseline(self):
        # the baseline of the whole tree is the baseline of a tree that has more of everything, so the check of the smaller one against it only lists what is gone
        write_files(self.w.path('whole'), {k: v for k, v in TREE.items() if k != 'x/broken.py'})
        self.assertEqual(run(['baseline', self.w.path('whole'), '--out', self.w.path('whole.json')] + OPTIONS)[0], 0)
        code, out, err = run(['check', self.w.path('base'), '--baseline', self.w.path('whole.json')])
        self.assertEqual((code, err), (3, ''))
        lines = plain(out, self.w).split('\n')
        i = lines.index('  worse: 1, better or gone: 12')
        self.assertEqual(lines[i - 5:i + 15], [
            '  cycles at module scope: 1 group of 2 files, 2 cyclic edges (baseline: 2 groups of 5 files, 5 cyclic edges)',
            '  folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges (baseline: 1 group of 2 folders, 2 cyclic edges)',
            '  with deferred imports: 1 group of 2 files (baseline: 3 groups of 7 files); folders: 0 groups of 0 folders (baseline: 1 group of 2 folders); not a failure',
            '  complexity over 3: 2 defs, excess 2 (baseline: 4 defs, excess 9)',
            '  fan-in over 2: 1 file (baseline: 2 files); fan-out over 2: 0 files (baseline: 1 file)',
            '  worse: 1, better or gone: 12',
            '    worse: new offender: y/c.py f, complexity 4',
            '    changed: gone cyclic edge: z/p.py -> z/q.py',
            '    changed: gone cyclic edge: z/q.py -> z/r.py',
            '    changed: gone cyclic edge: z/r.py -> z/p.py',
            '    changed: gone cyclic folder edge: x -> y',
            '    changed: gone cyclic folder edge: y -> x',
            '    changed: gone from the offenders: y/c.py g (complexity 6 in the baseline)',
            '    changed: gone from the offenders: y/c.py h (complexity 4 in the baseline)',
            '    changed: gone from the offenders: y/c.py h (number 2 of that name) (complexity 5 in the baseline)',
            '    changed: better offender: y/e.py k, complexity 4, 6 in the baseline',
            '    changed: gone from the fan-in hubs: x/a.py (3 in the baseline)',
            '    changed: better fan-in hub: y/h.py, 3, 4 in the baseline',
            '    changed: gone from the fan-out hubs: x/big.py (3 in the baseline)',
            lines[i + 14]])
        self.assertTrue(lines[i + 14].startswith('  input '))


class Replacing(unittest.TestCase):
    def setUp(self):
        self.w = Work()
        self.addCleanup(self.w.cleanup)
        write_files(self.w.path('base'), BASE)
        write_files(self.w.path('tree'), {k: v for k, v in TREE.items() if k != 'x/broken.py'})
        self.base = self.w.path('b.json')
        self.assertEqual(run(['baseline', self.w.path('base'), '--out', self.base] + OPTIONS)[0], 0)
        self.old = baseline.loads(file_bytes(self.base))['content_sha256']

    def test_what_a_replacement_accepts_is_listed_with_the_hash_of_the_baseline_that_it_replaces(self):
        code, out, err = run(['baseline', self.w.path('tree'), '--out', self.base, '--replace'] + OPTIONS)
        self.assertEqual((code, err), (0, ''))
        text = plain(out, self.w).split('\n')
        i = text.index('  replaced the baseline %s; what the new one accepts: 12' % self.old)
        self.assertEqual(text[i + 1:i + 13], [
            '    accepted: new cyclic edge: z/p.py -> z/q.py',
            '    accepted: new cyclic edge: z/q.py -> z/r.py',
            '    accepted: new cyclic edge: z/r.py -> z/p.py',
            '    accepted: new cyclic folder edge: x -> y',
            '    accepted: new cyclic folder edge: y -> x',
            '    accepted: new offender: y/c.py g, complexity 6',
            '    accepted: new offender: y/c.py h, complexity 4',
            '    accepted: new offender: y/c.py h (number 2 of that name), complexity 5',
            '    accepted: worse offender: y/e.py k, complexity 6, 4 in the baseline',
            '    accepted: new fan-in hub: x/a.py, 3',
            '    accepted: worse fan-in hub: y/h.py, 4, 3 in the baseline',
            '    accepted: new fan-out hub: x/big.py, 3'])
        self.assertTrue(text[i + 13].startswith('  input '))

    def test_a_replacement_that_could_not_be_compared_says_why_and_gives_the_hash_of_the_old_baseline(self):
        code, out, err = run(['baseline', self.w.path('tree'), '--out', self.base, '--replace', '--max-complexity', '5'])
        self.assertEqual((code, err), (0, ''))
        self.assertIn('  replaced a baseline that was not compared (the parameters differ), its hash was %s\n' % self.old, out)
        with open(self.base, 'wb') as f:
            f.write(b'{"tool": "architecture-gate", "format": "architecture-baseline/1"}')
        code, out, err = run(['baseline', self.w.path('tree'), '--out', self.base, '--replace'])
        self.assertEqual((code, err), (0, ''))
        self.assertIn('  replaced a baseline that was not compared (baseline-malformed)\n', out)


class TwentyRows(unittest.TestCase):
    def ring(self, n):
        return {'r%d.py' % i: 'import r%d\n' % ((i + 1) % n) for i in range(n)}

    def check(self, files, **given):
        w = Work()
        self.addCleanup(w.cleanup)
        write_files(w.path('base'), {'a.py': 'X = 1\n'})
        write_files(w.path('tree'), files)
        base = w.path('b.json')
        self.assertEqual(run(['baseline', w.path('base'), '--out', base])[0], 0)
        return run(['check', w.path('tree'), '--baseline', base])

    def test_twenty_rows_of_changes_are_all_shown_and_twenty_one_are_counted(self):
        code, out, err = self.check(self.ring(20))
        self.assertEqual(code, 3)
        self.assertEqual(len(re.findall(r'^    worse: new cyclic edge: ', out, re.M)), 20)
        self.assertNotRegex(out, r'(?m)^    worse: \d+ more$')
        code, out, err = self.check(self.ring(21))
        self.assertEqual(len(re.findall(r'^    worse: new cyclic edge: ', out, re.M)), 20)
        self.assertIn('\n    worse: 1 more\n', out)
        self.assertIn('  worse: 21, better or gone: 0\n', out)

    def test_twenty_rows_of_what_was_not_read_are_all_shown_and_twenty_one_are_counted(self):
        for n, more in ((20, False), (21, True)):
            files = {'a.py': 'X = 1\n'}
            files.update({'bad%d.py' % i: 'def (:\n' for i in range(n)})
            code, out, err = self.check(files)
            self.assertEqual(code, 1)
            self.assertEqual(len(re.findall(r'^  not parsed: bad\d+\.py: syntax-error, line 1$', out, re.M)), 20, n)
            self.assertEqual('  not parsed: 1 more\n' in out, more, n)
            self.assertNotIn('  not parsed: 0 more', out)

    def test_twenty_rows_that_a_replacement_accepts_are_shown_and_twenty_one_are_counted(self):
        for n, more in ((20, False), (21, True)):
            w = Work()
            self.addCleanup(w.cleanup)
            write_files(w.path('base'), {'a.py': 'X = 1\n'})
            write_files(w.path('tree'), self.ring(n))
            base = w.path('b.json')
            self.assertEqual(run(['baseline', w.path('base'), '--out', base])[0], 0)
            code, out, err = run(['baseline', w.path('tree'), '--out', base, '--replace'])
            self.assertEqual((code, err), (0, ''))
            self.assertEqual(len(re.findall(r'^    accepted: new cyclic edge: ', out, re.M)), 20, n)
            self.assertEqual('    accepted: 1 more\n' in out, more, n)
            self.assertIn('what the new one accepts: %d\n' % n, out)


class LeftOut(unittest.TestCase):
    def test_a_rule_that_left_out_no_file_is_not_listed_and_a_rule_that_did_is_listed_with_its_number(self):
        w = Work()
        self.addCleanup(w.cleanup)
        write_files(w.path('t'), {'a.py': 'X = 1\n', 'skip/b.py': 'X = 1\n', 'skip/c.py': 'X = 1\n'})
        code, out, err = run(['baseline', w.path('t'), '--out', w.path('b.json'), '--exclude', 'skip', '--exclude', 'nothing-is-called-this'])
        self.assertEqual((code, err), (0, ''))
        lines = [line for line in out.split('\n') if line.startswith('  left out by rule')]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines, ['  left out by rule: user-pattern 1'])
        code, out, err = run(['baseline', w.path('t'), '--out', w.path('c.json'), '--exclude', 'nothing-is-called-this'])
        self.assertNotIn('left out by rule', out)


class Json(unittest.TestCase):
    def setUp(self):
        self.w = Work()
        self.addCleanup(self.w.cleanup)
        write_files(self.w.path('base'), {'a.py': 'X = 1\n'})
        write_files(self.w.path('tree'), {'a.py': 'X = 1\n', '\u00e9.py': 'def f(a):\n' + ifs(20)})
        self.base = self.w.path('b.json')

    def test_the_json_of_a_check_is_ascii_sorted_and_ends_with_a_line_break(self):
        self.assertEqual(run(['baseline', self.w.path('base'), '--out', self.base])[0], 0)
        code, out, err = run(['check', self.w.path('tree'), '--baseline', self.base, '--json'])
        self.assertEqual((code, err), (3, ''))
        out.encode('ascii')
        self.assertIn('\\u00e9.py', out)
        self.assertTrue(out.endswith('}\n') and not out.endswith('}\n\n'))
        self.assertEqual(out, json.dumps(json.loads(out), sort_keys=True, indent=2, ensure_ascii=True) + '\n')

    def test_the_json_of_the_baseline_run_is_ascii_sorted_and_ends_with_a_line_break(self):
        code, out, err = run(['baseline', self.w.path('tree'), '--out', self.base, '--json'])
        self.assertEqual((code, err), (0, ''))
        out.encode('ascii')
        self.assertTrue(out.endswith('}\n') and not out.endswith('}\n\n'))
        self.assertEqual(out, json.dumps(json.loads(out), sort_keys=True, indent=2, ensure_ascii=True) + '\n')
        self.assertEqual(list(json.loads(out)), sorted(json.loads(out)))
        self.assertEqual(list(json.loads(out)['provenance']['parameters']), sorted(json.loads(out)['provenance']['parameters']))
        self.assertEqual(list(json.loads(out)), ['command', 'coverage', 'format', 'not_checked', 'provenance', 'replaced', 'summary', 'tool', 'version', 'written'])


class Arguments(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)

    def test_a_check_without_a_baseline_and_a_baseline_run_without_a_file_are_said_to_lack_the_argument(self):
        code, out, err = run(['check', self.w.root])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('the following arguments are required: --baseline', err)
        code, out, err = run(['baseline', self.w.root])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('the following arguments are required: --out', err)

    def test_help_ends_with_status_0_and_a_wrong_option_with_status_2(self):
        self.assertEqual(run(['--help'])[0], 0)
        self.assertEqual(run(['check', '--help'])[0], 0)
        self.assertEqual(run(['check', self.w.root, '--baseline', 'x', '--bogus'])[0], 2)
        self.assertEqual(run(['check', self.w.root, '--baseline', 'x', '--json=yes'])[0], 2)


class Names(unittest.TestCase):
    def test_a_name_of_80_characters_is_kept_whole_and_one_of_81_is_cut_to_80(self):
        w = Work(project('clean'))
        self.addCleanup(w.cleanup)
        for n, kept in ((80, 80), (81, 80)):
            name = ('n' * n)
            with self.assertRaises(Refusal) as c:
                gate.check(w.root, w.path(name))
            self.assertEqual((c.exception.code, c.exception.detail['file']), ('baseline-missing', 'n' * kept))


class WhatIsSaidWhenSomethingWasSkipped(unittest.TestCase):
    def test_the_refusal_names_the_files_that_were_skipped_and_the_imports_that_were_not_turned_into_edges(self):
        w = Work()
        self.addCleanup(w.cleanup)
        write_files(w.path('t'), {'m/__init__.py': '', 'm/a.py': 'import importlib\nname = 1\nfrom ... import y\n\nimportlib.import_module(".c")\n', 'm/real.py': 'X = 1\n',
                                  'm/bad.py': 'def (:\n'})
        os.symlink(w.path('t', 'm', 'real.py'), w.path('t', 'm', 'l.py'))
        code, out, err = run(['baseline', w.path('t'), '--out', w.path('b.json')])
        self.assertEqual((code, out), (2, ''))
        lines = plain(err, w).split('\n')
        self.assertEqual(lines[1:], ['  first: m/l.py: symlink', '  first: m/bad.py: syntax-error', '  first: m/a.py line 3: relative-beyond-top',
                                     '  first: m/a.py line 5: dynamic-argument', '  not_parsed: 1', '  skipped: 1', '  unresolved_imports: 2', ''])


class FactsInOrder(unittest.TestCase):
    def read(self, files):
        w = Work()
        self.addCleanup(w.cleanup)
        write_files(w.path('t'), files)
        return facts.read(w.path('t'), ['.'], [], 5000000)

    def test_the_imports_that_are_not_edges_are_in_the_order_of_their_lines(self):
        f = self.read({'m/__init__.py': '', 'm/a.py': 'import importlib\nname = 1\nfrom ... import y\n\nimportlib.import_module(".c")\n'})
        self.assertEqual([(u['line'], u['reason']) for u in f['coverage']['unresolved_imports']], [(3, 'relative-beyond-top'), (5, 'dynamic-argument')])

    def test_the_edges_are_in_the_order_of_the_file_that_imports_and_then_the_file_that_is_imported(self):
        f = self.read({'a.py': 'import c\n', 'b.py': 'import a\n', 'c.py': 'X = 1\n'})
        self.assertEqual([(e[0], e[1]) for e in f['edges']], [('a.py', 'c.py'), ('b.py', 'a.py')])

    def test_the_defs_of_a_file_are_in_the_order_of_their_lines_and_not_of_their_names(self):
        f = self.read({'z.py': 'def zed(a):\n    return 1\n\n\ndef alpha(a):\n    return 2\n'})
        self.assertEqual([(d[0], d[1], d[2]) for d in f['functions']], [('z.py', 'zed', 1), ('z.py', 'alpha', 5)])


class WhyABaselineIsRefused(unittest.TestCase):
    def setUp(self):
        self.data, self.body = good_baseline('clean')

    def code(self, data):
        with self.assertRaises(Refusal) as c:
            baseline.loads(data)
        return c.exception

    def test_a_byte_order_mark_is_named(self):
        e = self.code(b'\xef\xbb\xbf' + self.data)
        self.assertEqual(e.code, 'baseline-not-json')
        self.assertIn('byte order mark', e.detail['problem'])

    def test_the_version_of_code_facts_must_be_a_version(self):
        for bad in ('1.0 1', '', 'x' * 33, 7):
            def change(b, bad=bad):
                b['provenance']['code_facts_version'] = bad
            e = self.code(edit_and_rehash(self.data, change))
            self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'provenance.code_facts_version'), bad)

    def test_the_refusal_for_other_rules_says_whether_the_rules_of_this_tool_are_the_ones_that_differ(self):
        def other_tool(b):
            b['provenance']['rules_sha256'] = '0' * 64

        def other_library(b):
            b['provenance']['code_facts_version'] = '9.9.9'
        e = self.code(edit_and_rehash(self.data, other_tool))
        self.assertEqual((e.code, e.detail['rules_match']), ('baseline-rules-differ', False))
        e = self.code(edit_and_rehash(self.data, other_library))
        self.assertEqual((e.code, e.detail['rules_match']), ('baseline-rules-differ', True))
        self.assertEqual(e.detail['baseline_code_facts_version'], '9.9.9')


if __name__ == '__main__':
    unittest.main()
