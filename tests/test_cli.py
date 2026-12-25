"""The command line: the exit statuses, the text that is printed, the JSON, the files that are written, and what is said when a run is refused. MIT licence."""
import json
import os
import subprocess
import sys
import unittest

from architecture_gate import cli, rules
from architecture_gate.report import canonical

from tests.support import ROOT, Work, file_bytes, project, run


class Status(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.path('b.json')
        self.assertEqual(run(['baseline', self.w.root, '--out', self.base])[0], 0)

    def test_a_tree_that_is_as_the_baseline_has_it_exits_0(self):
        code, out, err = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual((code, err), (0, ''))
        self.assertIn(': passed\n', out)

    def test_something_worse_exits_3(self):
        self.w.write('clean/c.py', 'from clean import a\n\n\ndef leaf(x):\n    return a.run\n')
        code, out, err = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual((code, err), (3, ''))
        self.assertIn(': failed\n', out)
        self.assertIn('worse: new cyclic edge: clean/a.py -> clean/b.py', out)

    def test_something_skipped_and_nothing_worse_exits_1(self):
        self.w.write('clean/bad.py', 'def (:\n')
        code, out, err = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual((code, err), (1, ''))
        self.assertIn(': incomplete\n', out)
        self.assertIn('not parsed: clean/bad.py: syntax-error, line 1', out)

    def test_a_refused_run_exits_2_and_says_why_on_the_error_stream(self):
        code, out, err = run(['check', self.w.path('nowhere'), '--baseline', self.base])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('refused, root-missing: the root does not exist', err)
        code, out, err = run(['check', self.w.root, '--baseline', self.w.path('none.json')])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('refused, baseline-missing', err)

    def test_a_wrong_command_exits_2(self):
        for argv in ([], ['check'], ['check', self.w.root], ['baseline', self.w.root], ['nonsense'], ['check', self.w.root, '--baseline'],
                     ['baseline', self.w.root, '--out', self.w.path('x.json'), '--max-complexity', 'many'], ['check', self.w.root, '--baseline', self.base, '--bogus']):
            code, out, err = run(argv)
            self.assertEqual(code, 2, argv)
            self.assertEqual(out, '', argv)
            self.assertTrue(err, argv)

    def test_the_version_is_printed_and_exits_0(self):
        self.assertEqual(run(['--version']), (0, 'architecture-gate 1.0.0\n', ''))

    def test_help_exits_0(self):
        code, out, _ = run(['--help'])
        self.assertEqual(code, 0)
        code, out, _ = run(['baseline', '--help'])
        self.assertEqual(code, 0)

    def test_the_four_statuses_are_the_ones_that_are_written_down(self):
        self.assertEqual((cli.EXIT_OK, cli.EXIT_INCOMPLETE, cli.EXIT_USAGE, cli.EXIT_FAILED), (0, 1, 2, 3))


class Printing(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('cycle3'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.path('b.json')

    def test_the_baseline_run_says_what_was_written(self):
        code, out, err = run(['baseline', self.w.root, '--out', self.base])
        self.assertEqual((code, err), (0, ''))
        self.assertIn('baseline written to', out)
        self.assertIn('5 files read, 5 parsed', out)
        self.assertIn('cycles at module scope: 1 group of 3 files, 3 cyclic edges', out)
        self.assertIn('complexity over 15: 0 defs, excess 0', out)
        self.assertIn('fan-in over 20: 0 files; fan-out over 20: 0 files', out)
        self.assertIn('input ', out)
        self.assertIn('baseline %s, %d bytes' % (json.loads(file_bytes(self.base))['content_sha256'], len(file_bytes(self.base))), out)

    def test_every_report_lists_what_it_does_not_check(self):
        _, out, _ = run(['baseline', self.w.root, '--out', self.base])
        self.assertEqual(out.count('  not checked: '), len(rules.NOT_CHECKED))
        _, out, _ = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual(out.count('  not checked: '), len(rules.NOT_CHECKED))
        for n in rules.NOT_CHECKED:
            self.assertIn(n['item'], out)

    def test_the_check_prints_the_numbers_beside_those_of_the_baseline(self):
        run(['baseline', self.w.root, '--out', self.base, '--max-complexity', '3', '--max-fan-in', '1', '--max-fan-out', '1'])
        code, out, _ = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual(code, 0)
        self.assertIn('cycles at module scope: 1 group of 3 files, 3 cyclic edges (baseline: 1 group of 3 files, 3 cyclic edges)', out)
        self.assertIn('with deferred imports: 1 group of 3 files (baseline: 1 group of 3 files); folders: 0 groups of 0 folders (baseline: 0 groups of 0 folders); not a failure', out)
        self.assertIn('complexity over 3: 0 defs, excess 0 (baseline: 0 defs, excess 0)', out)
        self.assertIn('fan-in over 1: 1 file (baseline: 1 file); fan-out over 1: 0 files (baseline: 0 files)', out)

    def test_nothing_is_printed_more_than_twenty_times_and_the_rest_is_counted(self):
        w = Work(project('hubs'))
        try:
            path = w.path('b.json')
            run(['baseline', w.root, '--out', path, '--max-fan-in', '1000', '--max-fan-out', '1000'])
            run(['baseline', w.root, '--out', path, '--replace', '--max-fan-in', '1000', '--max-fan-out', '1000'])
            for i in range(30):
                w.write('hubs/extra%02d.py' % i, 'def (:\n')
            code, out, _ = run(['check', w.root, '--baseline', path])
            self.assertEqual(code, 1)
            self.assertEqual(out.count('  not parsed: hubs/extra'), 20)
            self.assertIn('  not parsed: 10 more\n', out)
        finally:
            w.cleanup()

    def test_a_name_that_is_not_ascii_is_printed_as_an_escape(self):
        self.w.write('cycle3/caf\u00e9.py', 'def (:\n')
        run(['baseline', self.w.root, '--out', self.base, '--exclude', 'caf*'])
        code, out, err = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual(code, 0)
        w = Work(project('clean'))
        try:
            run(['baseline', w.root, '--out', w.path('b.json')])
            w.write('clean/caf\u00e9.py', 'def (:\n')
            code, out, err = run(['check', w.root, '--baseline', w.path('b.json')])
            self.assertEqual(code, 1)
            self.assertIn('clean/caf\\xe9.py', out)
            out.encode('ascii')
        finally:
            w.cleanup()

    def test_a_name_that_is_not_text_is_printed_too(self):
        w = Work(project('clean'))
        try:
            run(['baseline', w.root, '--out', w.path('b.json')])
            bad = os.path.join(os.fsencode(w.root), b'clean', b'x\xff.py')
            try:
                with open(bad, 'wb') as f:
                    f.write(b'def (:\n')
            except OSError:
                return  # a file system that refuses a name that is not text (this Mac does) has nothing to print
            code, out, err = run(['check', w.root, '--baseline', w.path('b.json')])
            self.assertEqual(code, 1)
            self.assertIn('clean/x\\udcff.py', out)
            out.encode('ascii')
        finally:
            w.cleanup()

    def test_the_json_is_the_report(self):
        run(['baseline', self.w.root, '--out', self.base])
        code, out, _ = run(['check', self.w.root, '--baseline', self.base, '--json'])
        doc = json.loads(out)
        self.assertEqual((code, doc['verdict'], doc['command'], doc['format']), (0, 'passed', 'check', rules.REPORT_FORMAT))
        code, out, _ = run(['baseline', self.w.root, '--out', self.w.path('c.json'), '--json'])
        doc = json.loads(out)
        self.assertEqual((code, doc['command'], doc['written']['bytes']), (0, 'baseline', len(file_bytes(self.w.path('c.json')))))

    def test_the_report_file_is_the_canonical_form_of_the_report(self):
        run(['baseline', self.w.root, '--out', self.base])
        out = self.w.path('report.json')
        code, text, _ = run(['check', self.w.root, '--baseline', self.base, '--json', '--out', out])
        self.assertEqual(code, 0)
        self.assertEqual(file_bytes(out), canonical(json.loads(text)) + b'\n')

    def test_what_a_replacement_accepts_is_listed(self):
        run(['baseline', self.w.root, '--out', self.base])
        self.w.write('cycle3/d.py', 'from cycle3 import a\n\n\ndef fd():\n    return a.fa\n\n\ndef late():\n    return 1\n')
        self.w.write('cycle3/a.py', 'from cycle3 import b, d\n\n\ndef fa():\n    return b.fb\n')
        code, out, err = run(['baseline', self.w.root, '--out', self.base, '--replace'])
        self.assertEqual((code, err), (0, ''))
        self.assertIn('what the new one accepts: 2', out)
        self.assertIn('accepted: new cyclic edge: cycle3/a.py -> cycle3/d.py', out)

    def test_a_replacement_that_could_not_be_compared_says_so(self):
        run(['baseline', self.w.root, '--out', self.base])
        code, out, _ = run(['baseline', self.w.root, '--out', self.base, '--replace', '--max-complexity', '7'])
        self.assertEqual(code, 0)
        self.assertIn('replaced a baseline that was not compared (the parameters differ)', out)

    def test_a_baseline_that_exists_is_not_replaced_without_the_word(self):
        run(['baseline', self.w.root, '--out', self.base])
        before = file_bytes(self.base)
        code, out, err = run(['baseline', self.w.root, '--out', self.base])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('refused, baseline-exists', err)
        self.assertEqual(file_bytes(self.base), before)

    def test_an_incomplete_tree_gets_no_baseline_and_the_refusal_says_which_file(self):
        code, out, err = run(['baseline', project('broken'), '--out', self.base])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('refused, incomplete-input', err)
        self.assertIn('first: broken/syntax.py: syntax-error', err)
        self.assertFalse(os.path.exists(self.base))

    def test_options_of_the_baseline_are_kept(self):
        code, _, _ = run(['baseline', self.w.root, '--out', self.base, '--exclude', 'd.py', '--exclude', 'c.py', '--max-complexity', '9', '--max-fan-in', '3', '--max-fan-out', '4',
                          '--max-bytes', '2000', '--source-root', '.'])
        self.assertEqual(code, 0)
        p = json.loads(file_bytes(self.base))['provenance']['parameters']
        self.assertEqual(p, {'exclude': ['c.py', 'd.py'], 'folder_depth': 2, 'max_bytes': 2000, 'max_complexity': 9, 'max_fan_in': 3, 'max_fan_out': 4, 'source_roots': ['.']})

    def test_a_bad_option_is_a_refusal_with_the_option_named(self):
        code, out, err = run(['baseline', self.w.root, '--out', self.base, '--max-complexity', '0'])
        self.assertEqual((code, out), (2, ''))
        self.assertIn('refused, bad-option', err)
        self.assertIn('option: max_complexity', err)


class FolderCycles(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('folders'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.path('b.json')

    def test_the_baseline_run_prints_the_cycles_of_files_and_those_of_folders_on_two_lines(self):
        code, out, err = run(['baseline', self.w.root, '--out', self.base])
        self.assertEqual((code, err), (0, ''))
        self.assertIn('  cycles at module scope: 0 groups of 0 files, 0 cyclic edges; with deferred imports 0 groups of 0 files\n', out)
        self.assertIn('  folder cycles at module scope: 1 group of 2 folders, 2 cyclic edges; with deferred imports 2 groups of 4 folders\n', out)

    def test_the_check_prints_the_folder_numbers_beside_those_of_the_baseline(self):
        run(['baseline', self.w.root, '--out', self.base])
        code, out, _ = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual(code, 0)
        self.assertIn('folder cycles at module scope: 1 group of 2 folders, 2 cyclic edges (baseline: 1 group of 2 folders, 2 cyclic edges)', out)
        self.assertIn('folders: 2 groups of 4 folders (baseline: 2 groups of 4 folders); not a failure', out)

    def test_a_new_cycle_of_folders_exits_3_and_names_the_two_folders(self):
        run(['baseline', self.w.root, '--out', self.base])
        self.w.write('fold/gamma/a3.py', 'def fa3():\n    return 3\n')
        self.w.write('fold/delta/e1.py', 'from fold.gamma import a3\n\n\ndef fe():\n    return a3.fa3\n')
        code, out, err = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual((code, err), (3, ''))
        self.assertIn(': failed\n', out)
        self.assertIn('worse: new cyclic folder edge: fold/gamma -> fold/delta', out)
        self.assertIn('worse: new cyclic folder edge: fold/delta -> fold/gamma', out)
        self.assertIn('worse: 2, better or gone: 0', out)
        self.assertIn('folder cycles at module scope: 2 groups of 4 folders, 4 cyclic edges (baseline: 1 group of 2 folders, 2 cyclic edges)', out)

    def test_a_cycle_of_folders_that_is_gone_is_printed_as_a_change(self):
        run(['baseline', self.w.root, '--out', self.base])
        self.w.write('fold/beta/y.py', 'def fy():\n    return 1\n')
        code, out, _ = run(['check', self.w.root, '--baseline', self.base])
        self.assertEqual(code, 0)
        self.assertIn('changed: gone cyclic folder edge: fold/alpha -> fold/beta', out)
        self.assertIn('folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges (baseline: 1 group of 2 folders, 2 cyclic edges)', out)
        self.assertIn('folders: 1 group of 2 folders (baseline: 2 groups of 4 folders); not a failure', out)

    def test_the_depth_is_an_option_of_the_baseline_and_is_kept(self):
        code, out, _ = run(['baseline', self.w.root, '--out', self.base, '--folder-depth', '1'])
        self.assertEqual(code, 0)
        self.assertIn('folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges; with deferred imports 0 groups of 0 folders', out)
        self.assertEqual(json.loads(file_bytes(self.base))['provenance']['parameters']['folder_depth'], 1)

    def test_a_depth_out_of_range_is_a_refusal_with_the_option_named(self):
        for bad in ('0', '9', '-1'):
            code, out, err = run(['baseline', self.w.root, '--out', self.base, '--folder-depth', bad])
            self.assertEqual((code, out), (2, ''), bad)
            self.assertIn('refused, bad-option', err)
            self.assertIn('option: folder_depth', err)
        code, _, _ = run(['baseline', self.w.root, '--out', self.base, '--folder-depth', 'deep'])
        self.assertEqual(code, 2)

    def test_the_json_report_has_the_groups_of_folders(self):
        run(['baseline', self.w.root, '--out', self.base])
        code, out, _ = run(['check', self.w.root, '--baseline', self.base, '--json'])
        self.assertEqual(code, 0)
        r = json.loads(out)
        self.assertEqual(r['folder_groups'], [{'cyclic_edges': 2, 'folders': ['fold/alpha', 'fold/beta'], 'new_edges': 0}])


class AsAProgram(unittest.TestCase):
    """The command as a program, in a new process, as a workflow runs it."""

    def run_module(self, *argv, cwd=None):
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([ROOT] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p])
        return subprocess.run([sys.executable, '-m', 'architecture_gate'] + list(argv), capture_output=True, text=True, env=env, cwd=cwd)

    def test_the_module_runs_and_gives_the_status(self):
        w = Work(project('clean'))
        try:
            base = w.path('b.json')
            r = self.run_module('baseline', w.root, '--out', base)
            self.assertEqual((r.returncode, r.stderr), (0, ''))
            r = self.run_module('check', w.root, '--baseline', base)
            self.assertEqual((r.returncode, r.stderr), (0, ''))
            w.write('clean/c.py', 'from clean import a\n\n\ndef leaf(x):\n    return a.run\n')
            r = self.run_module('check', w.root, '--baseline', base)
            self.assertEqual(r.returncode, 3)
            r = self.run_module('check', w.root)
            self.assertEqual(r.returncode, 2)
        finally:
            w.cleanup()

    def test_relative_paths_and_the_working_folder_make_no_difference(self):
        w = Work(project('clean'))
        try:
            base = w.path('b.json')
            self.run_module('baseline', 'project', '--out', 'b.json', cwd=w.dir)
            first = file_bytes(base)
            r = self.run_module('check', '.', '--baseline', '../b.json', '--json', cwd=w.root)
            self.assertEqual(r.returncode, 0)
            second = self.run_module('baseline', w.root, '--out', base, '--replace')
            self.assertEqual(second.returncode, 0)
            self.assertEqual(file_bytes(base), first)
        finally:
            w.cleanup()

    def test_the_version_through_the_module(self):
        r = self.run_module('--version')
        self.assertEqual((r.returncode, r.stdout), (0, 'architecture-gate 1.0.0\n'))


if __name__ == '__main__':
    unittest.main()
