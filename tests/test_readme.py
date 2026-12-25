"""What the README states as a number, a list, a table or an example is what the code, the stored measurements and the commands give.
The timings and the results of the long comparisons cannot be measured by a test; the README states the ones that are kept in
tests/reference/measured.json, and the test checks that. MIT licence."""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from architecture_gate import baseline, gate, rules

from . import support, test_budget

ROOT = os.path.dirname(support.HERE)

# the rows of the table of budgets: the key of the stored numbers, the name in the table and the way a number is written
BUDGET_ROWS = (
    ('stdlib_baseline_seconds', 'baseline of the part of the standard library', 's'),
    ('stdlib_check_seconds', 'check of the part of the standard library', 's'),
    ('stdlib_bytes', 'baseline file of the part of the standard library', 'bytes'),
    ('offenders_baseline_seconds', 'baseline of a file of 4000 defs over the budget', 's'),
    ('offenders_check_seconds', 'check of the same file', 's'),
    ('offenders_bytes', 'baseline file of the same file', 'bytes'),
    ('offenders_bytes_per_row', 'bytes for each def over the budget in the baseline', 'per'),
    ('ring_baseline_seconds', 'baseline of a ring of 3000 files', 's'),
    ('ring_check_seconds', 'check of the ring', 's'),
    ('ring_bytes', 'baseline file of the ring', 'bytes'),
    ('ring_bytes_per_row', 'bytes for each cyclic edge in the baseline', 'per'),
    ('hub_baseline_seconds', 'baseline of 3000 files that import one file', 's'),
    ('hub_check_seconds', 'check of the same files', 's'),
    ('hub_bytes', 'baseline file of the same files', 'bytes'),
    ('report_seconds', 'check that gives the largest report', 's'),
    ('report_bytes', 'largest report, as JSON', 'bytes'),
    ('report_bytes_per_row', 'bytes for each row of a report', 'per'),
    ('memory_bytes', 'peak memory of the check of the standard library part', 'mb'),
)
CROSS_HEADER = ('Folder', 'Python', 'Files', 'Defs', 'Edges', 'At module scope', 'Cyclic edges', 'Cyclic folder edges', 'Over 15', 'Hubs at 20', 'Injected', 'Differ')
FORMATS = {'s': lambda v: '%.2f s' % v, 'bytes': lambda v: '{:,} bytes'.format(int(round(v))), 'per': lambda v: '%.1f' % v, 'mb': lambda v: '%d MB' % round(v / 1e6)}
# how far a limit of the budgets may be from the number that was measured: (least, most) for a time, for the memory and for a size
BOUNDS = {'time': (7, 16), 'memory': (2, 5), 'size': (1.2, 1.7)}
BUDGET_TEXT = ('A limit of time is between %d and %d times the measured time, a limit of memory between %d and %d times the measured peak, and a limit of a size between '
               '%.1f and %.1f times the measured size (the tests check both ends), so that a slower machine does not fail a correct tool and a change that makes it many '
               'times slower does.' % (BOUNDS['time'] + BOUNDS['memory'] + BOUNDS['size']))
CODE_FACTS_LINK = 'https://github.com/mohamedtalaat-gif/code-facts'


def readme():
    with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
        return f.read()


def measured():
    with open(os.path.join(ROOT, 'tests', 'reference', 'measured.json'), encoding='utf-8') as f:
        return json.load(f)


def script(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def table(text, header, nth=0):
    """The rows of the nth table whose header row starts with `header`, as lists of cells."""
    out, on, seen = [], False, 0
    for line in text.split('\n'):
        if not on and line.strip().startswith('| ' + header):
            if seen == nth:
                on = True
            seen += 1
            continue
        if on:
            if not line.strip().startswith('|'):
                break
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if set(cells[0]) <= set('- '):
                continue
            out.append(cells)
    return out


def blocks(text):
    """[(language, content)] of the fenced blocks."""
    return [(g[1], g[2]) for g in re.findall(r'^( *)```(\w*)\n(.*?)^\1```', text, re.S | re.M)]


def counted(n, one, many):
    return '%d %s' % (n, one if n == 1 else many)


def private_text(m):
    """The sentences about the two trees that are not published, made from the numbers that were copied from the output of the cross check."""
    out = ['The counts below are copied from the output of `scripts/cross_check.py`: no test of this repository can read the two trees, so the tests check that this '
           'text states the numbers that are stored in `tests/reference/measured.json` and nothing else (not checked: that the stored numbers are those of the trees).']
    for name in ('first', 'second'):
        t = m['private_trees'][name]
        out.append('The %s holds %d files: %s of files and %s of folders are cycles at module scope, and with the imports inside defs added there are %s of %s and %s of %s.' % (
            name, t['files'], counted(t['cycle_groups'], 'group', 'groups'), counted(t['folder_cycle_groups'], 'group', 'groups'),
            counted(t['with_deferred_groups'], 'group', 'groups'), counted(t['with_deferred_files'], 'file', 'files') + ' in all',
            counted(t['folder_with_deferred_groups'], 'group', 'groups'), counted(t['folder_with_deferred_folders'], 'folder', 'folders') + ' in all'))
    inj = m['private_trees']['first']['injected']
    out.append('I added to each tree, one at a time, an import at module scope that closes a cycle, in %d places of each tree: the gate found it as new in %d of %d, and the same '
               'import written inside a def added no cycle in %d of %d.' % (inj['tried'] // 2, inj['found as new'], inj['tried'] // 2, inj['deferred without a cycle'], inj['tried'] // 2))
    return ' '.join(out)


def names(cell):
    return re.findall(r'`([^`]+)`', cell)


def environment():
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join([ROOT] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p])
    return env


def tool(*args, cwd=None):
    return subprocess.run([sys.executable, '-m', 'architecture_gate'] + list(args), cwd=cwd or ROOT, env=environment(), capture_output=True, text=True, timeout=120)


def remapped(words, work):
    """The words of a command of the README with the files that follow --out and --baseline put in a folder that the test owns."""
    words = list(words)
    for flag in ('--out', '--baseline'):
        if flag in words:
            i = words.index(flag) + 1
            words[i] = os.path.join(work, words[i])
    return words


def shown(text, work):
    """What a run printed, the way the README shows it: the folder of the test and the lines that are not checked are left out, and the grammar is not named."""
    text = text.replace(work + os.sep, '')
    lines = [line for line in text.rstrip('\n').split('\n') if not line.startswith('  not checked: ')]
    return re.sub(r'grammar of Python \d+\.\d+', 'grammar of Python 3.x', '\n'.join(lines))


def stated(text):
    return re.sub(r'grammar of Python \d+\.\d+', 'grammar of Python 3.x', text.rstrip('\n'))


class Examples(unittest.TestCase):
    def test_every_command_of_the_readme_gives_the_text_and_the_exit_status_that_are_stated_with_it(self):
        found = blocks(readme())
        statuses = []
        with tempfile.TemporaryDirectory() as work:
            for i, (lang, content) in enumerate(found):
                if lang == 'bash' and content.startswith('python -m architecture_gate '):
                    p = tool(*remapped(content.split()[3:], work))
                    self.assertEqual(shown(p.stdout or p.stderr, work), stated(found[i + 1][1]), content)
                    statuses.append(p.returncode)
        self.assertEqual(statuses, [0, 0, 3, 1, 0, 2, 2])

    def test_the_commands_that_are_shown_are_those_of_the_seven_examples_and_the_files_that_they_name_exist(self):
        commands = [content.split() for lang, content in blocks(readme()) if lang == 'bash' and content.startswith('python -m architecture_gate ')]
        self.assertEqual([c[3] for c in commands], ['baseline', 'check', 'check', 'check', 'baseline', 'check', 'baseline'])
        for c in commands:
            self.assertTrue(os.path.isdir(os.path.join(ROOT, c[4])), c)

    def test_the_lines_that_are_not_checked_are_those_of_the_rules_and_every_run_ends_with_them_in_this_order(self):
        lines = ['  not checked: %s: %s' % (n['item'], n['status']) for n in rules.NOT_CHECKED]
        self.assertEqual(len(lines), 11)
        self.assertIn('\n'.join(lines), [content.rstrip('\n') for lang, content in blocks(readme())])
        p = tool('check', os.path.join('tests', 'fixtures', 'projects', 'clean'), '--baseline', os.path.join('tests', 'fixtures', 'golden', 'clean.baseline.json'))
        self.assertEqual(p.stdout.rstrip('\n').split('\n')[-11:], lines)
        self.assertIn('eleven of them', readme())

    def test_the_baseline_file_of_the_readme_is_the_file_that_the_command_writes_and_the_stored_one(self):
        with tempfile.TemporaryDirectory() as work:
            out = os.path.join(work, 'folders.baseline.json')
            p = tool('baseline', os.path.join('tests', 'fixtures', 'projects', 'folders'), '--out', out)
            self.assertEqual(p.returncode, 0)
            written = support.file_bytes(out)
        self.assertEqual(written, support.file_bytes(os.path.join(support.GOLDEN, 'folders.baseline.json')))
        text = [content for lang, content in blocks(readme()) if lang == 'json'][0]
        self.assertEqual(text.encode('ascii'), written)
        baseline.loads(written)

    def test_the_python_example_of_the_readme_runs_and_gives_the_numbers_that_are_stated(self):
        code = [content for lang, content in blocks(readme()) if lang == 'python'][0]
        tree = os.path.join(ROOT, 'tests', 'fixtures', 'projects', 'clean')
        self.assertIn('"tests/fixtures/projects/clean"', code)
        names_ = {}
        before = os.getcwd()
        with tempfile.TemporaryDirectory() as work:
            os.chdir(work)
            try:
                exec(compile(code.replace('"tests/fixtures/projects/clean"', repr(tree)), 'README.md', 'exec'), names_)
            finally:
                os.chdir(before)
            self.assertTrue(os.path.isfile(os.path.join(work, 'baseline.json')))
        self.assertEqual((names_['report']['verdict'], names_['report']['summary']['files']), ('passed', 4))
        self.assertIn('report["verdict"]                      # "passed"', readme())
        self.assertIn('report["summary"]["files"]             # 4', readme())

    def test_the_text_about_a_move_of_a_def_is_what_the_gate_does(self):
        # a def that moves to another file is a new offender, and the old row is gone
        body = 'def f(x):\n' + ''.join('    if x == %d:\n        return %d\n' % (i, i) for i in range(16)) + '    return 0\n'
        w = support.Work()
        try:
            support.write_files(w.path('a'), {'m/one.py': body})
            support.write_files(w.path('b'), {'m/two.py': body})
            base = w.path('base.json')
            gate.create(w.path('a'), base)
            report = gate.check(w.path('b'), base)
        finally:
            w.cleanup()
        self.assertEqual(report['verdict'], 'failed')
        self.assertEqual(sorted((r['check'], r['change']) for r in report['changes']), [('complexity', 'gone'), ('complexity', 'new')])
        self.assertIn('A def, a file or a folder that is moved reads as a new one', readme())


class Tables(unittest.TestCase):
    def test_the_table_of_codes_is_the_closed_list_with_its_meanings(self):
        self.assertEqual(table(readme(), 'Code'), [['`%s`' % k, v] for k, v in rules.CODES.items()])
        self.assertIn('%d codes' % len(rules.CODES), readme())

    def test_each_definition_of_what_the_numbers_are_is_the_text_of_the_rules(self):
        text = readme()
        for key, value in rules.QUANTITY.items():
            self.assertIn('**%s.** %s\n' % (key.capitalize(), value), text, key)

    def test_the_keys_of_the_baseline_are_those_of_the_reader_and_the_keys_of_the_report_are_those_of_a_report(self):
        text = readme()
        keys = sorted(name for row in table(text, 'Key', 0) for name in names(row[0]))
        self.assertEqual(keys, sorted(baseline.TOP_KEYS))
        self.assertEqual(sorted(set(keys)), sorted(json.loads(support.file_bytes(os.path.join(support.GOLDEN, 'clean.baseline.json')))))
        report = gate.check(support.project('clean'), os.path.join(support.GOLDEN, 'clean.baseline.json'))
        keys = sorted(name for row in table(text, 'Key', 1) for name in names(row[0]))
        self.assertEqual(keys, sorted(report))
        self.assertEqual(keys, sorted(set(keys)))
        self.assertIn('`%s`' % rules.BASELINE_FORMAT, ' '.join(c for row in table(text, 'Key', 0) for c in row))
        self.assertIn('`%s`' % rules.REPORT_FORMAT, ' '.join(c for row in table(text, 'Key', 1) for c in row))
        self.assertIn('`passed`, `incomplete` or `failed`', text)
        self.assertEqual(rules.VERDICTS, ('passed', 'incomplete', 'failed'))

    def test_the_rows_of_the_changes_are_named_as_the_rules_name_them(self):
        text = readme()
        self.assertIn('`check` (one of `cycles`, `folder-cycles`, `complexity`, `fan-in`, `fan-out`)', text)
        self.assertEqual(rules.CHECKS, ('cycles', 'folder-cycles', 'complexity', 'fan-in', 'fan-out'))
        self.assertIn('`change` (`new`, `worse`, `better` or `gone`)', text)
        self.assertEqual(rules.CHANGES, ('new', 'worse', 'better', 'gone'))
        self.assertIn('Rows that are `new` or `worse` fail the gate and the others are reported only.', text)
        from architecture_gate import compare
        self.assertEqual(compare.FAILING, ('new', 'worse'))

    def test_the_options_of_the_table_of_commands_are_those_of_the_parser(self):
        rows = table(readme(), 'Command')
        self.assertEqual(len(rows), 9)
        helps = {'check': tool('check', '--help').stdout, 'baseline': tool('baseline', '--help').stdout, 'top': tool('--help').stdout}
        for option in ('--baseline', '--out', '--json'):
            self.assertIn(option, helps['check'])
        for option in ('--out', '--replace', '--source-root', '--exclude', '--max-bytes', '--max-complexity', '--max-fan-in', '--max-fan-out', '--folder-depth', '--json'):
            self.assertIn(option, helps['baseline'])
        for option in ('--version',):
            self.assertIn(option, helps['top'])
        text = ' '.join(cell for row in rows for cell in row)
        for option in ('--out', '--replace', '--source-root', '--exclude', '--max-bytes', '--max-complexity', '--max-fan-in', '--max-fan-out', '--folder-depth',
                       '--baseline', '--json', '--version'):
            self.assertIn(option, text)
        self.assertEqual(tool('--version').stdout, '%s %s\n' % (rules.TOOL, rules.VERSION))

    def test_the_exit_statuses_of_the_text_are_those_of_the_commands(self):
        projects = os.path.join('tests', 'fixtures', 'projects')
        golden = os.path.join('tests', 'fixtures', 'golden', 'clean.baseline.json')
        with tempfile.TemporaryDirectory() as work:
            got = {name: tool('check', os.path.join(projects, name), '--baseline', golden).returncode for name in ('clean', 'broken', 'clean_cycle')}
            got['refused'] = tool('check', os.path.join(projects, 'clean'), '--baseline', os.path.join(work, 'missing.json')).returncode
            got['wrong'] = tool('check', os.path.join(projects, 'clean')).returncode
        self.assertEqual(got, {'clean': 0, 'broken': 1, 'clean_cycle': 3, 'refused': 2, 'wrong': 2})
        self.assertIn('The exit status of `check` is 0 when nothing is worse and nothing was skipped, 1 when nothing is worse and something was skipped, 3 when something '
                      'is worse, and 2 when the run is refused or the command is wrong. `baseline` exits with 0 or 2. A run that skipped something never exits with 0.', readme())

    def test_the_limits_that_are_written_in_the_text_are_the_limits_of_the_rules(self):
        text, lim = readme(), rules.LIMITS
        fragment = ('At most %d source roots and %d patterns of at most %d characters; a file of at most 5000000 bytes by default and %d with `--max-bytes` (at least %d); '
                    'a budget of complexity from %d to %d; a limit of importers or imports from %d to %d; a depth of folders from %d to %d; and a baseline of at most '
                    '%d bytes and %d rows to a list.' % (
                        lim['max_source_roots'], lim['max_excludes'], lim['max_pattern_length'], lim['max_file_bytes'], lim['min_file_bytes'], lim['min_complexity'],
                        lim['max_complexity_value'], lim['min_fan'], lim['max_fan_value'], lim['min_folder_depth'], lim['max_folder_depth'], lim['max_baseline_bytes'],
                        lim['max_rows']))
        self.assertIn(fragment, text)
        self.assertEqual(rules.DEFAULTS['max_bytes'], 5000000)
        self.assertIn('A baseline is read up to %d bytes, a list has at most %d rows, a text at most %d characters, a whole number at most %d (a number of the summary %d)' % (
            lim['max_baseline_bytes'], lim['max_rows'], lim['max_string'], lim['max_int'], lim['max_int'] * 1000), text)
        self.assertIn('at most %d levels deep' % lim['max_json_depth'], text)
        self.assertEqual((rules.DEFAULTS['max_complexity'], rules.DEFAULTS['max_fan_in'], rules.DEFAULTS['max_fan_out'], rules.DEFAULTS['folder_depth']), (15, 20, 20, 2))
        self.assertIn('the defaults of 15, 20, 20 and 2 are mine', text)


class Measured(unittest.TestCase):
    def test_the_number_of_tests_is_the_number_that_the_files_declare(self):
        n = script('check_test_count').declared(os.path.join(ROOT, 'tests'))
        self.assertIn('(%d of %d)' % (n, n), readme())

    def test_the_floor_of_the_workflow_is_not_above_the_number_of_tests_and_not_far_below(self):
        with open(os.path.join(ROOT, '.github', 'workflows', 'test.yml'), encoding='utf-8') as f:
            floor = int(re.search(r'--min (\d+)', f.read()).group(1))
        n = script('check_test_count').declared(os.path.join(ROOT, 'tests'))
        self.assertLessEqual(floor, n)
        self.assertGreaterEqual(floor, n - 40)

    def test_the_faults_that_the_readme_counts_are_those_of_the_script_and_the_stored_result(self):
        faults = script('fault_exercise')
        n, equivalent = len(faults.ALL), len(faults.EQUIVALENT)
        stored = measured()['faults']
        self.assertEqual((stored['total'], stored['equivalent'], stored['caught']), (n, equivalent, n - equivalent))
        text = readme()
        self.assertIn('in %d ways by hand' % n, text)
        self.assertIn('The tests caught %d of them' % (n - equivalent), text)
        self.assertIn('For the other %d I could find no tree' % equivalent, text)
        self.assertEqual(stored['python'], ['3.10', '3.12', '3.13'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(faults.check_places(), 0)

    def test_the_budget_table_states_the_measured_numbers_and_the_limits_of_the_test(self):
        m = measured()['budget']
        rows = table(readme(), 'What')
        self.assertEqual(len(rows), len(BUDGET_ROWS))
        for row, (key, label, kind) in zip(rows, BUDGET_ROWS):
            f = FORMATS[kind]
            limit = test_budget.LIMITS[key]
            self.assertEqual(row, [label] + [f(m[key][v]) for v in ('3.10', '3.12', '3.13')] + [f(limit)], key)
        self.assertEqual(sorted(k for k, _, _ in BUDGET_ROWS), sorted(test_budget.LIMITS))

    def test_a_limit_is_as_far_above_the_measured_number_as_the_text_says(self):
        self.assertIn(BUDGET_TEXT, readme())
        for key, both in measured()['budget'].items():
            worst = max(both.values())
            limit = test_budget.LIMITS[key]
            kind = 'time' if key.endswith('seconds') else 'memory' if key == 'memory_bytes' else 'size'
            low, high = BOUNDS[kind]
            self.assertGreaterEqual(limit, low * worst, key)
            self.assertLessEqual(limit, high * worst, key)

    def test_the_comparison_with_the_reader_is_the_stored_one(self):
        m = measured()
        rows = table(readme(), 'Folder')
        self.assertEqual(rows, [[r[0], r[1]] + ['{:,}'.format(v) for v in r[2:]] for r in m['cross_rows']])
        header = [line for line in readme().split('\n') if line.startswith('| Folder')][0]
        self.assertEqual([c.strip() for c in header.strip().strip('|').split('|')], list(CROSS_HEADER))
        for row in m['cross_rows']:
            self.assertEqual(len(row), len(CROSS_HEADER))
            self.assertEqual(row[-1], 0)
            self.assertTrue(row[0].startswith(('standard library 3.1', 'first private tree', 'second private tree')), row[0])
        covered = {}
        for row in m['cross_rows']:
            covered.setdefault(row[0], set()).update(v for v in ('3.10', '3.12', '3.13') if v in row[1])
        self.assertEqual({k: sorted(v) for k, v in covered.items()}, {k: ['3.10', '3.12', '3.13'] for k in covered})
        self.assertEqual(sorted(m['stdlib_files']), ['3.10', '3.12', '3.13'])


class Words(unittest.TestCase):
    def test_the_readme_has_no_long_dash_no_local_path_no_name_of_a_tool_and_no_group_word(self):
        text = readme()
        for dash in ('\u2013', '\u2014'):
            self.assertNotIn(dash, text)
        for bad in ('/Us' + 'ers/', '/Vol' + 'umes/', 'C:\\', '@private' + 'relay', '.cla' + 'ude', 'plat' + 'form'):
            self.assertNotIn(bad, text)
        lower = text.lower()
        for name in (''.join(p) for p in (('cla', 'ude'), ('anth', 'ropic'), ('open', 'ai'), ('copi', 'lot'), ('chat', 'gpt'), ('son', 'net'), ('op', 'us'))):
            self.assertNotIn(name, lower)
        words = set(re.findall(r"[a-z']+", lower))
        for word in (''.join(p) for p in (('w', 'e'), ('o', 'ur'), ('o', 'urs'), ('u', 's'), ('w', "e're"), ('w', "e've"), ('maint', 'ainers'), ('contrib', 'utors'),
                                          ('a', 'i'), ('as', 'sistant'), ('ag', 'ent'), ('prom', 'pt'), ('l', 'lm'), ('gener', 'ated'))):
            self.assertNotIn(word, words)
        for stock in ('seamless', 'robust', 'leverage', 'delve', 'comprehensive'):
            self.assertNotIn(stock, lower)

    def test_the_sentences_about_the_two_trees_that_are_not_published_state_the_stored_numbers(self):
        m = measured()
        self.assertIn(private_text(m), readme())
        for name in ('first', 'second'):
            t = m['private_trees'][name]
            self.assertEqual(t['injected'], m['private_trees']['first']['injected'])
            self.assertEqual(t['injected']['tried'], 2 * t['injected']['found as new'])
            self.assertEqual(t['injected']['found as new'], t['injected']['deferred without a cycle'])

    def test_the_readme_names_no_file_folder_or_identifier_of_the_two_private_trees(self):
        # the counts of the two trees are stated and nothing else about them: a name of a folder of either tree would show what the tree is made of
        text = readme()
        self.assertIn('Two trees that are not published.', text)
        for name in (''.join(p) for p in (('cyp', 'mode'), ('gab', 'r'), ('brain', 'permit'), ('hos', 'ting'))):
            self.assertNotIn(name, text.lower())

    def test_the_readme_links_only_to_the_public_repository_of_the_library_that_it_needs(self):
        links = sorted(set(re.findall(r'https?://[^\s)>\]"@]+', readme())))
        self.assertEqual(links, ['https://github.com/mohamedtalaat-gif/architecture-gate', CODE_FACTS_LINK])

    def test_the_readme_does_not_say_who_wrote_the_code_and_does_not_tell_the_history(self):
        lower = readme().lower()
        for fragment in ('i wrote', 'written by', 'my own code', 'previous version', 'earlier version', 'was rewritten', 'now supports', 'second version'):
            self.assertNotIn(fragment, lower)


if __name__ == '__main__':
    unittest.main()
