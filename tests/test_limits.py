"""Every limit, tried at its own number and at the one beyond it, with the number written out here and not read back from rules.py. The numbers are those
that the README states. A limit that is only checked against the value in rules.py would follow a change of that value, so none of them is."""
import json
import unittest

from architecture_gate import baseline, gate, options, rules
from architecture_gate.errors import Refusal

from tests.support import Work, edit_and_rehash, good_baseline

GOOD, PARSED = good_baseline('budget')
HUBS, HUBS_PARSED = good_baseline('hubs', max_fan_in=21, max_fan_out=21)
FOLDERS, FOLDERS_PARSED = good_baseline('folders')


def refusal_of(data):
    try:
        baseline.loads(data)
    except Refusal as e:
        return e
    return None


class Numbers(unittest.TestCase):
    def test_the_limits_are_these_numbers(self):
        self.assertEqual(rules.LIMITS, {
            'max_source_roots': 8, 'max_excludes': 64, 'max_pattern_length': 200, 'min_file_bytes': 1000, 'max_file_bytes': 50000000,
            'min_complexity': 1, 'max_complexity_value': 1000, 'min_fan': 1, 'max_fan_value': 10000, 'min_folder_depth': 1, 'max_folder_depth': 8, 'max_baseline_bytes': 20000000,
            'max_rows': 200000, 'max_string': 4096, 'max_json_depth': 8, 'max_int': 1000000000})

    def test_the_defaults_are_these_numbers(self):
        self.assertEqual(rules.DEFAULTS, {'source_roots': ['.'], 'exclude': [], 'max_bytes': 5000000, 'max_complexity': 15, 'max_fan_in': 20, 'max_fan_out': 20,
                                          'folder_depth': 2})

    def test_the_names_the_formats_and_the_version(self):
        self.assertEqual((rules.TOOL, rules.VERSION), ('architecture-gate', '1.0.0'))
        self.assertEqual((rules.BASELINE_FORMAT, rules.REPORT_FORMAT), ('architecture-baseline/1', 'architecture-gate-report/1'))
        self.assertEqual(rules.CODE_FACTS['version'], '1.0.1')


class Options(unittest.TestCase):
    def accepted(self, **given):
        return options.normalize(**given)

    def refused(self, **given):
        with self.assertRaises(options.OptionError, msg=given):
            options.normalize(**given)

    def test_the_budget_of_complexity_runs_from_1_to_1000(self):
        self.assertEqual(self.accepted(max_complexity=1)['max_complexity'], 1)
        self.assertEqual(self.accepted(max_complexity=1000)['max_complexity'], 1000)
        self.refused(max_complexity=0)
        self.refused(max_complexity=1001)
        self.refused(max_complexity=-1)

    def test_the_limits_of_fan_in_and_fan_out_run_from_1_to_10000(self):
        for name in ('max_fan_in', 'max_fan_out'):
            self.assertEqual(self.accepted(**{name: 1})[name], 1)
            self.assertEqual(self.accepted(**{name: 10000})[name], 10000)
            self.refused(**{name: 0})
            self.refused(**{name: 10001})

    def test_the_size_of_a_file_runs_from_1000_to_50000000_bytes(self):
        self.assertEqual(self.accepted(max_bytes=1000)['max_bytes'], 1000)
        self.assertEqual(self.accepted(max_bytes=50000000)['max_bytes'], 50000000)
        self.refused(max_bytes=999)
        self.refused(max_bytes=0)
        self.refused(max_bytes=50000001)

    def test_the_depth_of_the_folders_runs_from_1_to_8(self):
        self.assertEqual(self.accepted(folder_depth=1)['folder_depth'], 1)
        self.assertEqual(self.accepted(folder_depth=8)['folder_depth'], 8)
        self.assertEqual(self.accepted()['folder_depth'], 2)
        self.refused(folder_depth=0)
        self.refused(folder_depth=9)
        self.refused(folder_depth=-1)
        self.refused(folder_depth=True)
        self.refused(folder_depth='2')

    def test_a_zero_is_refused_and_is_not_taken_for_the_default(self):
        for name in ('max_bytes', 'max_complexity', 'max_fan_in', 'max_fan_out', 'folder_depth'):
            self.refused(**{name: 0})

    def test_eight_source_roots_are_accepted_and_nine_are_not(self):
        self.assertEqual(len(self.accepted(source_roots=['r%d' % i for i in range(8)])['source_roots']), 8)
        self.refused(source_roots=['r%d' % i for i in range(9)])

    def test_sixty_four_patterns_are_accepted_and_sixty_five_are_not(self):
        self.assertEqual(len(self.accepted(exclude=['p%d' % i for i in range(64)])['exclude']), 64)
        self.refused(exclude=['p%d' % i for i in range(65)])

    def test_a_pattern_of_200_characters_is_accepted_and_one_of_201_is_not(self):
        self.assertEqual(self.accepted(exclude=['p' * 200])['exclude'], ['p' * 200])
        self.refused(exclude=['p' * 201])

    def test_a_source_root_of_4096_characters_is_accepted_and_one_of_4097_is_not(self):
        self.assertEqual(self.accepted(source_roots=['r' * 4096])['source_roots'], ['r' * 4096])
        self.refused(source_roots=['r' * 4097])

    def test_a_zero_byte_in_a_source_root_or_a_pattern_is_refused(self):
        self.refused(source_roots=['a\x00b'])
        self.refused(exclude=['a\x00b'])
        self.refused(exclude=['\x00'])

    def test_a_source_root_that_does_not_stay_inside_the_root_is_refused_on_every_platform(self):
        for bad in ('/x', '\\x', '/', '\\', 'C:/x', 'c:\\x', 'C:x', 'z:', '..', 'a/../..', '../a', 'a\\..\\..', ''):
            self.refused(source_roots=[bad])

    def test_a_source_root_that_stays_inside_is_written_in_one_form(self):
        self.assertEqual(self.accepted(source_roots=['./a//b/./'])['source_roots'], ['a/b'])
        self.assertEqual(self.accepted(source_roots=['a\\b'])['source_roots'], ['a/b'])
        self.assertEqual(self.accepted(source_roots=['.', './.'])['source_roots'], ['.'])
        self.assertEqual(self.accepted(source_roots=['ab:c'])['source_roots'], ['ab:c'])
        self.assertEqual(self.accepted(source_roots=['1:/x'])['source_roots'], ['1:/x'])

    def test_a_pattern_may_not_be_empty(self):
        self.refused(exclude=[''])
        self.refused(exclude=['ok', ''])


class Baseline(unittest.TestCase):
    def test_a_baseline_is_read_up_to_20000000_bytes_and_not_beyond(self):
        self.assertEqual(refusal_of(b' ' * 20000000).code, 'baseline-not-json')
        self.assertEqual(refusal_of(b' ' * 20000001).code, 'baseline-too-large')

    def test_a_baseline_file_is_read_up_to_20000000_bytes_and_not_beyond(self):
        w = Work()
        try:
            path = w.path('b.json')
            for size, code in ((20000000, 'baseline-not-json'), (20000001, 'baseline-too-large')):
                with open(path, 'wb') as f:
                    f.write(b' ' * size)
                with self.assertRaises(Refusal) as c:
                    gate.read_baseline(path)
                self.assertEqual(c.exception.code, code, size)
        finally:
            w.cleanup()

    def test_nesting_is_read_to_8_levels_and_not_beyond(self):
        self.assertEqual(refusal_of(b'[' * 8 + b']' * 8).code, 'baseline-format')
        self.assertEqual(refusal_of(b'[' * 9 + b']' * 9).code, 'baseline-not-json')
        self.assertEqual(refusal_of(b'{"a":' * 8 + b'1' + b'}' * 8).code, 'baseline-format')
        self.assertEqual(refusal_of(b'{"a":' * 9 + b'1' + b'}' * 9).code, 'baseline-not-json')

    def rows(self, n):
        body = json.loads(GOOD)
        body['cycles'] = [['a/x.py', 'b/y.py']] * n
        return json.dumps(body, sort_keys=True).encode('ascii')

    def test_a_list_has_200000_rows_at_most(self):
        e = refusal_of(self.rows(200000))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'cycles[1]'))
        e = refusal_of(self.rows(200001))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'cycles'))
        self.assertIn('200000', e.detail['problem'])

    def folder_rows(self, n):
        body = json.loads(FOLDERS)
        body['folder_cycles'] = [['a/x', 'b/y']] * n
        return json.dumps(body, sort_keys=True).encode('ascii')

    def test_a_list_of_folder_rows_has_200000_rows_at_most(self):
        e = refusal_of(self.folder_rows(200000))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'folder_cycles[1]'))
        e = refusal_of(self.folder_rows(200001))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'folder_cycles'))

    def test_the_depth_of_the_folders_in_a_baseline_runs_from_1_to_8(self):
        for depth in (1, 8):
            self.assertEqual(baseline.loads(edit_and_rehash(FOLDERS, lambda b: b['provenance']['parameters'].update(folder_depth=depth)))
                             ['provenance']['parameters']['folder_depth'], depth)
        for depth in (0, 9, -1, True, '2', None):
            e = refusal_of(edit_and_rehash(FOLDERS, lambda b: b['provenance']['parameters'].update(folder_depth=depth)))
            self.assertEqual(e.code, 'baseline-malformed', depth)

    def test_a_text_is_4096_characters_at_most(self):
        def change(n):
            def f(body):
                body['offenders'][-1]['qualname'] = 'z' * n
            return f
        last = len(PARSED['offenders']) - 1
        self.assertEqual(baseline.loads(edit_and_rehash(GOOD, change(4096)))['offenders'][last]['qualname'], 'z' * 4096)
        e = refusal_of(edit_and_rehash(GOOD, change(4097)))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'offenders[%d].qualname' % last))
        e = refusal_of(edit_and_rehash(GOOD, change(0)))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'offenders[%d].qualname' % last))

    def test_a_whole_number_is_1000000000_at_most(self):
        def change(n):
            def f(body):
                body['offenders'][-1]['nth'] = n
            return f
        last = len(PARSED['offenders']) - 1
        self.assertEqual(baseline.loads(edit_and_rehash(GOOD, change(1000000000)))['offenders'][last]['nth'], 1000000000)
        e = refusal_of(edit_and_rehash(GOOD, change(1000000001)))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'offenders[%d].nth' % last))
        e = refusal_of(edit_and_rehash(GOOD, change(0)))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'offenders[%d].nth' % last))

    def test_a_number_of_the_summary_is_1000000000000_at_most(self):
        def change(n):
            def f(body):
                body['summary']['files'] = n
            return f
        self.assertEqual(baseline.loads(edit_and_rehash(GOOD, change(10 ** 12)))['summary']['files'], 10 ** 12)
        e = refusal_of(edit_and_rehash(GOOD, change(10 ** 12 + 1)))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'summary.files'))
        e = refusal_of(edit_and_rehash(GOOD, change(0)))
        self.assertIsNone(e)

    def test_a_path_of_4096_characters_is_accepted_in_a_row_and_one_of_4097_is_not(self):
        name = 'fan_in' if HUBS_PARSED['fan_in'] else 'fan_out'
        last = len(HUBS_PARSED[name]) - 1

        def change(n):
            def f(body):
                body[name][-1]['file'] = 'z' * n
            return f
        self.assertEqual(baseline.loads(edit_and_rehash(HUBS, change(4096)))[name][last]['file'], 'z' * 4096)
        e = refusal_of(edit_and_rehash(HUBS, change(4097)))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', '%s[%d].file' % (name, last)))


if __name__ == '__main__':
    unittest.main()
