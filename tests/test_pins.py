"""
What is pinned: the closed list of codes, the hash of the rules that moves with every number and every sentence that decides what a report or a baseline
holds, the version of code-facts and the hash of its rules, the limits that are the same as those of code-facts, and the things that the package does
not do: it does not read the clock, the machine or the network, and it does not run the code that it reads. MIT licence.
"""
import copy
import os
import re
import unittest

import code_facts
from code_facts import report as cf_report
from code_facts import rules as cf_rules

from architecture_gate import report, rules
from architecture_gate.errors import Refusal

from tests import support as S

PACKAGE = os.path.join(os.path.dirname(S.HERE), 'architecture_gate')
PYPROJECT = os.path.join(os.path.dirname(S.HERE), 'pyproject.toml')


def package_text(skip=('rules.py',)):
    out = {}
    for n in sorted(os.listdir(PACKAGE)):
        if n.endswith('.py') and n not in skip:
            out[n] = S.file_bytes(os.path.join(PACKAGE, n)).decode('utf-8')
    return out


def source_of_the_tests():
    out = {}
    for n in sorted(os.listdir(S.HERE)):
        if n.startswith('test_') and n.endswith('.py') and n != 'test_pins.py':
            out[n] = S.file_bytes(os.path.join(S.HERE, n)).decode('utf-8')
    return out


def stored_rules_hash():
    return S.file_bytes(os.path.join(S.HERE, 'rules_sha256.txt')).decode('ascii').strip()


class Codes(unittest.TestCase):
    def test_a_code_that_is_not_in_the_list_cannot_be_raised(self):
        for bad in ('nothing', '', 'Baseline-missing', 'baseline-missing '):
            with self.assertRaises(ValueError):
                Refusal(bad)

    def test_a_refusal_holds_its_code_and_the_values_found(self):
        e = Refusal('bad-option', option='x', problem='y')
        self.assertEqual((e.code, e.detail), ('bad-option', {'option': 'x', 'problem': 'y'}))
        self.assertEqual(str(e), 'bad-option')
        self.assertIsInstance(e, Exception)

    def test_every_code_has_a_sentence_and_the_sentences_differ(self):
        self.assertEqual(len(rules.CODES), 25)
        for code, words in rules.CODES.items():
            self.assertIsInstance(words, str)
            self.assertGreaterEqual(len(words), 20, code)
            self.assertNotIn('\n', words)
            self.assertFalse(words.endswith('.'), code)
        self.assertEqual(len(set(rules.CODES.values())), len(rules.CODES))

    def test_every_code_is_written_in_lower_case_with_hyphens(self):
        for code in rules.CODES:
            self.assertIsNotNone(re.fullmatch(r'[a-z]+(-[a-z]+)*', code), code)

    def test_the_first_ten_codes_are_those_of_code_facts_with_the_same_sentences(self):
        self.assertEqual(list(rules.CODES)[:10], list(cf_rules.CODES))
        for code, words in cf_rules.CODES.items():
            self.assertEqual(rules.CODES[code], words, code)

    def test_every_code_of_this_tool_is_raised_somewhere_in_the_package(self):
        src = '\n'.join(package_text().values())
        for code in list(rules.CODES)[10:]:
            self.assertTrue("'%s'" % code in src, code)

    def test_every_code_that_the_package_raises_is_in_the_list(self):
        src = '\n'.join(package_text().values())
        used = set(re.findall(r"Refusal\(\s*'([a-z-]+)'", src)) | set(re.findall(r"_path\([^()]*'([a-z-]+)'\)", src))
        self.assertTrue(used <= set(rules.CODES), used - set(rules.CODES))
        self.assertGreater(len(used), 12)
        self.assertEqual(set(rules.CODES) - used - set(cf_rules.CODES), set(), 'a code of this tool that nothing raises')

    def test_every_code_is_tried_by_a_test_that_names_it(self):
        text = '\n'.join(source_of_the_tests().values())
        for code in rules.CODES:
            self.assertTrue("'%s'" % code in text, code)

    def test_the_text_that_the_command_line_prints_for_a_code_is_the_sentence_of_the_list(self):
        w = S.Work()
        try:
            code, out, err = S.run(['check', w.dir, '--baseline', w.path('none.json')])
            self.assertEqual(code, 2)
            self.assertIn('refused, baseline-missing: ' + rules.CODES['baseline-missing'], err)
        finally:
            w.cleanup()

    def test_the_verdicts_the_checks_and_the_changes_are_the_closed_lists_of_the_report(self):
        self.assertEqual(rules.VERDICTS, ('passed', 'incomplete', 'failed'))
        self.assertEqual(rules.CHECKS, ('cycles', 'folder-cycles', 'complexity', 'fan-in', 'fan-out'))
        self.assertEqual(rules.CHANGES, ('new', 'worse', 'better', 'gone'))
        self.assertEqual(rules.UNRESOLVED_IMPORTS, ('relative-beyond-top', 'dynamic-argument'))


class NotChecked(unittest.TestCase):
    def test_the_list_has_eleven_items_with_the_ids_n1_to_n11(self):
        self.assertEqual([n['id'] for n in rules.NOT_CHECKED], ['n%d' % i for i in range(1, 12)])
        for n in rules.NOT_CHECKED:
            self.assertTrue(n['status'].startswith(('not ',)), n)
            self.assertEqual(sorted(n), ['id', 'item', 'status'])

    def test_every_report_and_every_text_carries_the_list(self):
        w = S.Work(S.project('clean'))
        try:
            path = w.baseline()
            from architecture_gate import gate
            self.assertEqual(gate.check(w.root, path)['not_checked'], rules.NOT_CHECKED)
            self.assertEqual(gate.create(w.root, w.path('c.json'))['not_checked'], rules.NOT_CHECKED)
        finally:
            w.cleanup()


class Hash(unittest.TestCase):
    def test_the_hash_is_the_hash_of_the_canonical_description_and_is_stored(self):
        self.assertEqual(report.rules_sha256(), stored_rules_hash())
        self.assertEqual(report.rules_sha256(), report.sha256_hex(report.canonical(report.rules_description())))

    def test_the_description_holds_every_value_of_rules_that_decides_a_report(self):
        d = report.rules_description()
        self.assertEqual(sorted(d), sorted(['baseline_format', 'changes', 'checks', 'code_facts', 'codes', 'deferred_kinds', 'defaults', 'limits', 'module_scope_kinds',
                                            'not_checked', 'quantity', 'report_format', 'unresolved_imports', 'verdicts']))

    def moved(self, name, change):
        original = getattr(rules, name)
        base = report.rules_sha256()
        try:
            setattr(rules, name, change(copy.deepcopy(original)))
            return report.rules_sha256() != base
        finally:
            setattr(rules, name, original)
            self.assertEqual(report.rules_sha256(), base)

    def test_every_limit_moves_the_hash(self):
        for key in rules.LIMITS:
            def change(d, key=key):
                d[key] += 1
                return d
            self.assertTrue(self.moved('LIMITS', change), key)

    def test_every_default_moves_the_hash(self):
        for key, value in rules.DEFAULTS.items():
            def change(d, key=key, value=value):
                d[key] = value + 1 if isinstance(value, int) else value + ['x']
                return d
            self.assertTrue(self.moved('DEFAULTS', change), key)

    def test_every_definition_moves_the_hash(self):
        for key in rules.QUANTITY:
            def change(d, key=key):
                d[key] += ' '
                return d
            self.assertTrue(self.moved('QUANTITY', change), key)

    def test_every_sentence_of_a_code_moves_the_hash(self):
        for key in rules.CODES:
            def change(d, key=key):
                d[key] += ' '
                return d
            self.assertTrue(self.moved('CODES', change), key)

    def test_every_line_of_the_not_checked_list_moves_the_hash(self):
        for i in range(len(rules.NOT_CHECKED)):
            for field in ('item', 'status'):
                def change(d, i=i, field=field):
                    d[i][field] += ' '
                    return d
                self.assertTrue(self.moved('NOT_CHECKED', change), (i, field))

    def test_the_other_values_move_the_hash(self):
        for name, new in (('BASELINE_FORMAT', 'architecture-baseline/2'), ('REPORT_FORMAT', 'architecture-gate-report/2'), ('MODULE_SCOPE_KINDS', ('module',)),
                          ('DEFERRED_KINDS', ('module',)), ('VERDICTS', ('passed', 'failed', 'incomplete')), ('CHECKS', ('cycles',)),
                          ('CHANGES', ('new',)), ('UNRESOLVED_IMPORTS', ('dynamic-argument',)), ('CODE_FACTS', {'version': '1.0.2', 'rules_sha256': '0' * 64})):
            self.assertTrue(self.moved(name, lambda old, new=new: new), name)

    def test_the_version_of_the_tool_is_not_in_the_hash_so_that_a_baseline_outlives_a_fix(self):
        original = rules.VERSION
        base = report.rules_sha256()
        try:
            rules.VERSION = '9.9.9'
            self.assertEqual(report.rules_sha256(), base)
        finally:
            rules.VERSION = original

    def test_the_hash_does_not_depend_on_the_order_of_the_keys(self):
        d = report.rules_description()
        shuffled = dict(reversed(list(d.items())))
        self.assertEqual(report.canonical(d), report.canonical(shuffled))


class CodeFacts(unittest.TestCase):
    def test_the_installed_code_facts_is_the_version_and_the_rules_that_this_tool_was_written_against(self):
        self.assertEqual(code_facts.__version__, rules.CODE_FACTS['version'])
        self.assertEqual(cf_report.rules_sha256(), rules.CODE_FACTS['rules_sha256'])

    def test_the_dependency_in_pyproject_names_the_same_version(self):
        text = S.file_bytes(PYPROJECT).decode('utf-8')
        found = re.findall(r'"code-facts @ git\+https://github\.com/mohamedtalaat-gif/code-facts@([0-9.]+)"', text)
        self.assertEqual(found, [rules.CODE_FACTS['version']])

    def test_the_version_of_the_tool_is_the_same_in_the_package_the_rules_and_pyproject(self):
        import architecture_gate
        text = S.file_bytes(PYPROJECT).decode('utf-8')
        self.assertEqual(re.findall(r'^version = "([0-9.]+)"', text, re.M), [rules.VERSION])
        self.assertEqual(architecture_gate.__version__, rules.VERSION)
        self.assertEqual(rules.VERSION, '1.0.0')

    def test_the_limits_that_both_tools_have_are_the_same(self):
        shared = [k for k in rules.LIMITS if k in cf_rules.LIMITS]
        self.assertEqual(sorted(shared), ['max_excludes', 'max_file_bytes', 'max_pattern_length', 'max_source_roots', 'min_file_bytes'])
        for k in shared:
            self.assertEqual(rules.LIMITS[k], cf_rules.LIMITS[k], k)

    def test_the_defaults_of_the_options_that_both_tools_have_are_the_same(self):
        for k in ('source_roots', 'exclude', 'max_bytes'):
            self.assertEqual(rules.DEFAULTS[k], cf_rules.DEFAULTS[k], k)

    def test_a_library_that_is_not_the_one_is_refused_and_so_is_a_missing_one(self):
        from architecture_gate import facts
        original = rules.CODE_FACTS
        try:
            rules.CODE_FACTS = {'version': '1.0.2', 'rules_sha256': original['rules_sha256']}
            with self.assertRaises(Refusal) as c:
                facts.check_library()
            self.assertEqual((c.exception.code, c.exception.detail['rules_match']), ('code-facts-differs', True))
            rules.CODE_FACTS = {'version': original['version'], 'rules_sha256': '0' * 64}
            with self.assertRaises(Refusal) as c:
                facts.check_library()
            self.assertEqual((c.exception.code, c.exception.detail['rules_match']), ('code-facts-differs', False))
        finally:
            rules.CODE_FACTS = original
        facts.check_library()

    def test_a_missing_library_is_a_refusal(self):
        import sys
        from architecture_gate import facts
        saved = {k: v for k, v in sys.modules.items() if k == 'code_facts' or k.startswith('code_facts.')}
        for k in saved:
            del sys.modules[k]
        real = __import__
        import builtins

        def refuse(name, *a, **kw):
            if name == 'code_facts' or name.startswith('code_facts.'):
                raise ImportError(name)
            return real(name, *a, **kw)
        builtins.__import__ = refuse
        try:
            with self.assertRaises(Refusal) as c:
                facts.check_library()
            self.assertEqual(c.exception.code, 'code-facts-missing')
        finally:
            builtins.__import__ = real
            sys.modules.update(saved)


class Limits(unittest.TestCase):
    def test_every_limit_is_used_by_the_package(self):
        src = '\n'.join(package_text().values())
        for key in rules.LIMITS:
            self.assertIn("'%s'" % key, src, key)

    def test_every_default_is_used_by_the_package(self):
        src = '\n'.join(package_text().values())
        for key in rules.DEFAULTS:
            self.assertIn("'%s'" % key, src, key)

    def test_the_defaults_are_inside_the_limits(self):
        d, lim = rules.DEFAULTS, rules.LIMITS
        self.assertTrue(lim['min_file_bytes'] <= d['max_bytes'] <= lim['max_file_bytes'])
        self.assertTrue(lim['min_complexity'] <= d['max_complexity'] <= lim['max_complexity_value'])
        for k in ('max_fan_in', 'max_fan_out'):
            self.assertTrue(lim['min_fan'] <= d[k] <= lim['max_fan_value'], k)
        self.assertLessEqual(len(d['source_roots']), lim['max_source_roots'])

    def test_the_limits_of_the_options_are_the_edges_that_are_accepted_and_one_beyond_is_not(self):
        from architecture_gate import options
        lim = rules.LIMITS
        for name, low, high in (('max_bytes', lim['min_file_bytes'], lim['max_file_bytes']), ('max_complexity', lim['min_complexity'], lim['max_complexity_value']),
                                ('max_fan_in', lim['min_fan'], lim['max_fan_value']), ('max_fan_out', lim['min_fan'], lim['max_fan_value'])):
            self.assertEqual(options.normalize(**{name: low})[name], low)
            self.assertEqual(options.normalize(**{name: high})[name], high)
            for bad in (low - 1, high + 1):
                with self.assertRaises(options.OptionError, msg=(name, bad)):
                    options.normalize(**{name: bad})
        self.assertEqual(len(options.normalize(source_roots=[str(i) for i in range(lim['max_source_roots'])])['source_roots']), lim['max_source_roots'])
        with self.assertRaises(options.OptionError):
            options.normalize(source_roots=[str(i) for i in range(lim['max_source_roots'] + 1)])
        self.assertEqual(len(options.normalize(exclude=['p%d' % i for i in range(lim['max_excludes'])])['exclude']), lim['max_excludes'])
        with self.assertRaises(options.OptionError):
            options.normalize(exclude=['p%d' % i for i in range(lim['max_excludes'] + 1)])
        options.normalize(exclude=['x' * lim['max_pattern_length']])
        with self.assertRaises(options.OptionError):
            options.normalize(exclude=['x' * (lim['max_pattern_length'] + 1)])


class WhatThePackageDoesNot(unittest.TestCase):
    def test_it_does_not_run_the_code_that_it_reads(self):
        src = '\n'.join(package_text().values())
        for banned in ('exec(', 'eval(', '__import__', 'runpy', 'importlib', 'pickle', 'marshal', 'os.system', 'subprocess', 'Popen', 'ctypes'):
            self.assertTrue(banned not in src, banned)
        self.assertIsNone(re.search(r'(?<![.\w])(compile|exec|eval)\(', src))

    def test_it_does_not_use_the_network(self):
        src = '\n'.join(package_text().values())
        for banned in ('socket', 'urllib', 'http', 'requests', 'ftplib', 'smtplib', 'ssl'):
            self.assertIsNone(re.search(r'\b(import|from)\s+' + banned, src), banned)

    def test_it_does_not_read_the_clock_the_machine_or_the_user(self):
        src = '\n'.join(package_text().values())
        for banned in ('datetime', 'time.time', 'time.strftime', 'localtime', 'platform', 'getpass', 'getlogin', 'uname', 'uuid', 'random', 'gethostname', 'os.environ',
                       'getuid', 'sys.version', 'sys.platform', 'locale'):
            self.assertNotIn(banned, src, banned)

    def test_it_holds_no_path_of_a_machine(self):
        for name, text in package_text(skip=()).items():
            for bad in ('/Us' + 'ers/', '/Vol' + 'umes/', '/ho' + 'me/', 'C:\\', '/priv' + 'ate/', '/t' + 'mp/'):
                self.assertNotIn(bad, text, (name, bad))

    def test_it_changes_no_file_except_the_two_that_it_is_given(self):
        src = package_text()['gate.py']
        # the only calls that write: the report that is asked for, the baseline that is written new or put over another by a rename
        self.assertEqual(sorted(set(re.findall(r"open\([^)]*, '([a-z]+)'\)", src))), ['rb', 'wb', 'xb'])
        every = '\n'.join(package_text().values())
        for banned in ('os.remove', 'shutil', 'rmtree', 'os.rename', 'os.chmod', 'os.makedirs', 'os.mkdir', 'os.symlink', 'os.link', 'os.truncate'):
            self.assertNotIn(banned, every, banned)
        # the one file that is ever deleted is the temporary file that replace_file made itself, when the write to it failed
        self.assertEqual(re.findall(r'os\.unlink\((\w+)\)', every), ['tmp'])
        self.assertEqual(re.findall(r'os\.replace\(([^)]*)\)', every), ['tmp, path'])

    def test_the_package_reads_the_code_only_through_code_facts(self):
        text = package_text()
        for name, src in text.items():
            self.assertIsNone(re.search(r'^\s*(import ast|from ast|import tokenize|import symtable|import dis)\b', src, re.M), name)
            if name != 'facts.py':
                self.assertIsNone(re.search(r'^\s*(import code_facts|from code_facts)', src, re.M), name)
        self.assertIn('code_facts.analyze(', text['facts.py'])
        self.assertIn("calls='none'", text['facts.py'])


if __name__ == '__main__':
    unittest.main()
