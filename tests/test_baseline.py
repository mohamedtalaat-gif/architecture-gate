"""
The baseline file: how it is written, that the reader accepts nothing it does not know, and that every refusal of the reader carries a code of the
closed list. Every damaged file here is made from a good one by one change. MIT licence.
"""
import copy
import json
import os
import unittest

from architecture_gate import baseline, gate, options, rules
from architecture_gate.errors import Refusal
from architecture_gate.report import canonical, rules_sha256, sha256_hex

from tests.support import GOLDEN, Work, edit, edit_and_rehash, file_bytes, good_baseline, project, rehash

GOOD, PARSED = good_baseline('budget')
CYCLES, CYCLES_PARSED = good_baseline('cycle3')
HUBS, HUBS_PARSED = good_baseline('hubs', max_fan_in=21, max_fan_out=21)
FOLDERS, FOLDERS_PARSED = good_baseline('folders')


def refusal_of(data):
    try:
        baseline.loads(data)
    except Refusal as e:
        return e
    return None


class Writing(unittest.TestCase):
    def test_the_bytes_are_ascii_with_a_row_to_a_line(self):
        GOOD.decode('ascii')
        lines = GOOD.decode('ascii').split('\n')
        self.assertEqual(lines[0], '{')
        self.assertEqual(lines[-2], '}')
        self.assertEqual(lines[-1], '')
        rows = [l for l in lines if l.startswith(' {"complexity"')]
        self.assertEqual(len(rows), 6)

    def test_the_keys_are_in_order_and_the_file_ends_with_one_line_break(self):
        keys = [l.split(':')[0].strip('"') for l in GOOD.decode('ascii').split('\n') if l.startswith('"')]
        self.assertEqual(keys, sorted(keys))
        self.assertTrue(GOOD.endswith(b'}\n') and not GOOD.endswith(b'\n\n'))

    def test_the_same_tree_gives_the_same_bytes(self):
        again, _ = good_baseline('budget')
        self.assertEqual(again, GOOD)

    def test_the_hash_is_the_hash_of_the_content_without_it(self):
        body = json.loads(GOOD)
        without = {k: v for k, v in body.items() if k != 'content_sha256'}
        self.assertEqual(body['content_sha256'], sha256_hex(canonical(without)))

    def test_what_is_written_is_read_back_to_the_same_body(self):
        self.assertEqual(json.loads(GOOD), PARSED)
        self.assertEqual(baseline.dumps(PARSED), GOOD)

    def test_the_golden_files_are_what_the_tool_writes(self):
        for name in ('clean', 'cycle3', 'deferred', 'implicit', 'budget', 'folders'):
            data, _ = good_baseline(name)
            self.assertEqual(data, file_bytes(os.path.join(GOLDEN, name + '.baseline.json')), name)

    def test_the_provenance_has_no_date_no_machine_and_no_path(self):
        text = GOOD.decode('ascii')
        for word in ('date', 'time', 'host', 'user', 'platform', '/Users', '/private', '/tmp', 'darwin', 'linux'):
            self.assertNotIn(word, text.lower().replace('complexity', ''), word)

    def test_the_provenance_names_the_tool_the_rules_and_the_input(self):
        p = PARSED['provenance']
        self.assertEqual((p['tool_version'], p['code_facts_version']), ('1.0.0', '1.0.1'))
        self.assertEqual(p['rules_sha256'], rules_sha256())
        self.assertEqual(p['code_facts_rules_sha256'], rules.CODE_FACTS['rules_sha256'])
        self.assertEqual(len(p['input_sha256']), 64)
        self.assertEqual(p['parameters'], options.normalize())

    def test_the_summary_says_what_the_rows_hold(self):
        s = PARSED['summary']
        self.assertEqual((s['offenders'], s['excess'], s['cycle_groups'], s['fan_in_hubs']), (6, 25, 0, 0))
        s = CYCLES_PARSED['summary']
        self.assertEqual((s['cycle_edges'], s['cycle_files'], s['cycle_groups']), (3, 3, 1))
        s = HUBS_PARSED['summary']
        self.assertEqual((s['fan_in_hubs'], s['fan_out_hubs']), (1, 1))
        s = FOLDERS_PARSED['summary']
        self.assertEqual((s['folder_cycle_edges'], s['folder_cycle_folders'], s['folder_cycle_groups'], s['folder_deferred_groups'], s['folder_deferred_folders']),
                         (2, 2, 1, 2, 4))
        self.assertEqual((s['cycle_edges'], s['cycle_groups']), (0, 0))

    def test_the_rows_of_the_cyclic_edges_of_folders_are_written_like_those_of_files(self):
        self.assertEqual(FOLDERS_PARSED['folder_cycles'], [['fold/alpha', 'fold/beta'], ['fold/beta', 'fold/alpha']])
        self.assertEqual(FOLDERS_PARSED['cycles'], [])
        lines = FOLDERS.decode('ascii').split('\n')
        self.assertIn(' ["fold/alpha","fold/beta"],', lines)
        self.assertIn(' ["fold/beta","fold/alpha"]', lines)

    def test_a_file_name_that_is_not_text_is_written_as_an_escape_and_read_back(self):
        body = copy.deepcopy(CYCLES_PARSED)
        odd = 'cycle3/\udcffa.py'
        body['cycles'] = [['cycle3/b.py', odd], [odd, 'cycle3/b.py']]
        body['summary'].update(cycle_edges=2, cycle_files=2, cycle_groups=1)
        rehash(body)
        data = baseline.dumps(body)
        data.decode('ascii')
        self.assertIn(b'\\udcff', data)
        self.assertEqual(baseline.loads(data)['cycles'][1][0], odd)

    def test_a_baseline_with_more_rows_than_the_limit_is_not_written(self):
        old = rules.LIMITS['max_rows']
        rules.LIMITS['max_rows'] = 2
        try:
            with self.assertRaises(Refusal) as c:
                good_baseline('budget')
            self.assertEqual(c.exception.code, 'baseline-too-large')
        finally:
            rules.LIMITS['max_rows'] = old

    def test_a_baseline_with_more_rows_of_folders_than_the_limit_is_not_written(self):
        old = rules.LIMITS['max_rows']
        rules.LIMITS['max_rows'] = 1
        try:
            with self.assertRaises(Refusal) as c:
                good_baseline('folders')
            self.assertEqual((c.exception.code, c.exception.detail['list']), ('baseline-too-large', 'folder_cycles'))
        finally:
            rules.LIMITS['max_rows'] = old

    def test_a_baseline_larger_than_the_limit_is_not_written_and_not_read(self):
        old = rules.LIMITS['max_baseline_bytes']
        rules.LIMITS['max_baseline_bytes'] = 500
        try:
            with self.assertRaises(Refusal) as c:
                good_baseline('budget')
            self.assertEqual(c.exception.code, 'baseline-too-large')
            self.assertEqual(refusal_of(GOOD).code, 'baseline-too-large')
        finally:
            rules.LIMITS['max_baseline_bytes'] = old


class ReadingTheGoodFiles(unittest.TestCase):
    def test_every_golden_baseline_is_read(self):
        for name in sorted(os.listdir(GOLDEN)):
            if name.endswith('.baseline.json'):
                baseline.loads(file_bytes(os.path.join(GOLDEN, name)))

    def test_a_baseline_may_be_laid_out_in_other_ways(self):
        body = json.loads(GOOD)
        for text in (json.dumps(body), json.dumps(body, indent=4, sort_keys=True), json.dumps(body, indent=None, separators=(',', ':')),
                     '\n\n' + json.dumps(body) + '\n\n'):
            self.assertEqual(baseline.loads(text.encode('utf-8')), PARSED)

    def test_text_that_is_not_ascii_is_read_when_it_is_valid(self):
        body = copy.deepcopy(CYCLES_PARSED)
        body['cycles'] = [['cycle3/b.py', 'cycle3/\u00e9.py'], ['cycle3/\u00e9.py', 'cycle3/b.py']]
        body['summary'].update(cycle_edges=2, cycle_files=2, cycle_groups=1)
        rehash(body)
        text = json.dumps(body, ensure_ascii=False)
        self.assertEqual(baseline.loads(text.encode('utf-8'))['cycles'][1][0], 'cycle3/\u00e9.py')

    def test_the_state_of_a_baseline_holds_what_the_rows_hold(self):
        s = baseline.state_of(PARSED)
        self.assertEqual(s['offenders'][('budget/fns.py', 'twice', 2)], 17)
        self.assertEqual(len(s['offenders']), 6)
        s = baseline.state_of(CYCLES_PARSED)
        self.assertEqual(s['cycles'][0], ('cycle3/a.py', 'cycle3/b.py'))
        s = baseline.state_of(FOLDERS_PARSED)
        self.assertEqual(s['folder_cycles'], [('fold/alpha', 'fold/beta'), ('fold/beta', 'fold/alpha')])
        self.assertEqual(s['cycles'], [])
        s = baseline.state_of(HUBS_PARSED)
        self.assertEqual((s['fan_in'], s['fan_out']), ({'hubs/core.py': 22}, {'hubs/wide.py': 22}))


class Refusals(unittest.TestCase):
    def code(self, data, expected, **detail):
        e = refusal_of(data)
        self.assertIsNotNone(e, 'the file was read')
        self.assertEqual(e.code, expected, (e.code, e.detail))
        for k, v in detail.items():
            self.assertEqual(e.detail.get(k), v)
        self.assertIn(e.code, rules.CODES)

    def test_a_file_that_is_not_json(self):
        for data in (b'', b'   ', b'not json', b'{', b'{"a":1,}', b'\xff\xfe{}', b'{"a": 1} extra', b'[1,2', b"{'a': 1}", b'\x00'):
            self.code(data, 'baseline-not-json')

    def test_a_file_that_is_not_utf8(self):
        self.code(GOOD.decode('ascii').encode('utf-16'), 'baseline-not-json')
        self.code(b'{"a":"\xc3\x28"}', 'baseline-not-json')

    def test_a_byte_order_mark(self):
        self.code(b'\xef\xbb\xbf' + GOOD, 'baseline-not-json')

    def test_a_number_that_is_not_an_integer(self):
        for text in ('1.5', '1e3', '1E3', '2.0', '-0.0', '1.0e0'):
            data = GOOD.replace(b'"nth":1,', ('"nth":%s,' % text).encode('ascii'), 1)
            self.code(data, 'baseline-not-json')

    def test_not_a_number_and_infinity(self):
        for text in ('NaN', 'Infinity', '-Infinity'):
            data = GOOD.replace(b'"nth":1,', ('"nth":%s,' % text).encode('ascii'), 1)
            self.code(data, 'baseline-not-json')

    def test_an_integer_that_is_far_too_long(self):
        data = GOOD.replace(b'"nth":1,', b'"nth":' + b'9' * 5000 + b',', 1)
        self.code(data, 'baseline-not-json')

    def test_nesting_that_is_too_deep(self):
        limit = rules.LIMITS['max_json_depth']
        self.code(b'[' * limit + b'1' + b']' * limit, 'baseline-format')
        for depth in (limit + 1, 1000, 100000, 3000000):
            self.code(b'[' * depth + b']' * depth, 'baseline-not-json')
            self.code(b'{"format":' + b'[' * depth + b']' * depth + b'}', 'baseline-not-json')
            self.code(b'{"a":' * depth + b'1' + b'}' * depth, 'baseline-not-json')
        self.code(b'[' * 200000, 'baseline-not-json')

    def test_brackets_inside_strings_are_not_nesting(self):
        body = json.loads(GOOD)
        body['offenders'][0]['qualname'] = '[[[[[[[[[[[[[[[[[[[[' + '"quoted\\"[[[[[[[[[[[[[[[[[[[['
        self.code(baseline.dumps(body), 'baseline-altered')

    def test_a_key_that_is_given_twice(self):
        data = GOOD.replace(b'"tool": "architecture-gate"', b'"tool": "architecture-gate",\n"tool": "architecture-gate"')
        self.code(data, 'baseline-malformed')
        data = GOOD.replace(b'"format": "architecture-baseline/1",', b'"format": "architecture-baseline/1",\n"format": "architecture-baseline/1",')
        self.code(data, 'baseline-malformed')

    def test_something_that_is_not_an_object(self):
        for data in (b'[]', b'1', b'"text"', b'null', b'true', b'[' + GOOD + b']'):
            self.code(data, 'baseline-format')

    def test_another_format(self):
        for fmt in ('architecture-baseline/2', 'architecture-baseline/0', 'engine-diagram/1', '', 'ARCHITECTURE-BASELINE/1'):
            self.code(edit(GOOD, lambda b: b.update(format=fmt)), 'baseline-format')
        self.code(edit(GOOD, lambda b: b.update(format=1)), 'baseline-format')
        self.code(edit(GOOD, lambda b: b.pop('format')), 'baseline-format')

    def test_a_key_that_is_missing_or_not_known(self):
        for key in baseline.TOP_KEYS:
            if key != 'format':
                self.code(edit(GOOD, lambda b: b.pop(key)), 'baseline-malformed')
        self.code(edit(GOOD, lambda b: b.update(extra=1)), 'baseline-malformed')
        for key in baseline.PROVENANCE_KEYS:
            self.code(edit(GOOD, lambda b: b['provenance'].pop(key)), 'baseline-malformed')
        self.code(edit(GOOD, lambda b: b['provenance'].update(extra=1)), 'baseline-malformed')
        for key in baseline.SUMMARY_KEYS:
            self.code(edit(GOOD, lambda b: b['summary'].pop(key)), 'baseline-malformed')
        self.code(edit(GOOD, lambda b: b['summary'].update(extra=1)), 'baseline-malformed')
        for key in options.NAMES:
            self.code(edit(GOOD, lambda b: b['provenance']['parameters'].pop(key)), 'baseline-malformed')
        self.code(edit(GOOD, lambda b: b['provenance']['parameters'].update(extra=1)), 'baseline-malformed')
        self.code(edit(GOOD, lambda b: b['offenders'][0].pop('nth')), 'baseline-malformed')
        self.code(edit(GOOD, lambda b: b['offenders'][0].update(extra=1)), 'baseline-malformed')
        self.code(edit(HUBS, lambda b: b['fan_in'][0].pop('count')), 'baseline-malformed')
        self.code(edit(HUBS, lambda b: b['fan_out'][0].update(extra=1)), 'baseline-malformed')

    def test_the_name_of_another_tool(self):
        self.code(edit(GOOD, lambda b: b.update(tool='code-facts')), 'baseline-malformed')

    def test_values_of_the_wrong_type(self):
        for f in (lambda b: b.update(provenance=[]), lambda b: b.update(summary='x'), lambda b: b.update(cycles={}), lambda b: b.update(offenders=None),
                  lambda b: b.update(fan_in=5), lambda b: b['provenance'].update(tool_version=1), lambda b: b['provenance'].update(input_sha256=5),
                  lambda b: b['provenance'].update(parameters=[]), lambda b: b['offenders'].__setitem__(0, []),
                  lambda b: b['offenders'][0].update(nth='1'), lambda b: b['offenders'][0].update(nth=True),
                  lambda b: b['offenders'][0].update(complexity=None), lambda b: b['offenders'][0].update(file=7),
                  lambda b: b['offenders'][0].update(qualname=['x']), lambda b: b['summary'].update(files='3'), lambda b: b['summary'].update(files=True),
                  lambda b: b.update(content_sha256=5)):
            self.code(edit(GOOD, f), 'baseline-malformed')

    def test_values_out_of_range(self):
        for f in (lambda b: b['offenders'][0].update(nth=0), lambda b: b['offenders'][0].update(nth=-1),
                  lambda b: b['offenders'][0].update(complexity=15), lambda b: b['offenders'][0].update(complexity=10 ** 10),
                  lambda b: b['summary'].update(files=-1), lambda b: b['summary'].update(files=10 ** 13)):
            self.code(edit(GOOD, f), 'baseline-malformed')
        self.code(edit(HUBS, lambda b: b['fan_in'][0].update(count=21)), 'baseline-malformed')
        self.code(edit(HUBS, lambda b: b['fan_out'][0].update(count=0)), 'baseline-malformed')

    def test_a_hash_that_is_not_a_hash(self):
        for bad in ('', 'abc', 'A' * 64, 'g' * 64, 'a' * 63, 'a' * 65, ' ' + 'a' * 63):
            self.code(edit(GOOD, lambda b: b.update(content_sha256=bad)), 'baseline-malformed')
            self.code(edit(GOOD, lambda b: b['provenance'].update(input_sha256=bad)), 'baseline-malformed')
            self.code(edit(GOOD, lambda b: b['provenance'].update(rules_sha256=bad)), 'baseline-malformed')

    def test_a_version_that_is_not_a_version(self):
        for bad in ('', 'x' * 33, '1 0', '1.0/x', '1.0\n'):
            self.code(edit(GOOD, lambda b: b['provenance'].update(tool_version=bad)), 'baseline-malformed')

    def test_parameters_that_this_tool_could_not_have_written(self):
        for name, bad in (('source_roots', ['b', 'a/', './a']), ('source_roots', []), ('source_roots', ['..']), ('source_roots', ['/abs']),
                          ('exclude', ['b', 'a']), ('exclude', ['a', 'a']), ('exclude', ['']), ('max_complexity', 0), ('max_complexity', 1001),
                          ('max_fan_in', 0), ('max_fan_out', 10001), ('max_bytes', 999), ('max_bytes', 50000001),
                          ('source_roots', 'src'), ('exclude', 'x')):
            self.code(edit(GOOD, lambda b: b['provenance']['parameters'].update({name: bad})), 'baseline-malformed')

    def test_a_path_that_is_not_a_path_of_a_tree(self):
        for bad in ('', '/abs.py', '../x.py', 'a/../b.py', 'a//b.py', './a.py', 'a/./b.py', 'a/', 'a\x00b.py', 'x' * 5000, '\ud800.py'):
            body = json.loads(CYCLES)
            body['cycles'][0][0] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')
            body = json.loads(GOOD)
            body['offenders'][0]['file'] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')
            body = json.loads(HUBS)
            body['fan_in'][0]['file'] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')

    def test_a_qualified_name_that_is_not_a_name(self):
        for bad in ('', 'a\x00b', 'x' * 5000, 7):
            body = json.loads(GOOD)
            body['offenders'][0]['qualname'] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')

    def test_a_cyclic_edge_that_is_not_a_pair(self):
        for bad in ([], ['a'], ['a', 'b', 'c'], 'ab', {'a': 1}, [1, 2], None):
            body = json.loads(CYCLES)
            body['cycles'][0] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')

    def test_a_cyclic_edge_of_folders_that_is_not_a_pair(self):
        for bad in ([], ['a'], ['a', 'b', 'c'], 'ab', {'a': 1}, [1, 2], None):
            body = json.loads(FOLDERS)
            body['folder_cycles'][0] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')

    def test_a_folder_that_is_not_a_path(self):
        for bad in ('', '/abs', '../x', 'a/../b', 'a//b', './a', 'a/', 'a\x00b', 'x' * 5000, '\ud800'):
            body = json.loads(FOLDERS)
            body['folder_cycles'][0][0] = bad
            self.code(baseline.dumps(body), 'baseline-malformed')

    def test_a_folder_that_is_joined_to_itself(self):
        body = json.loads(FOLDERS)
        body['folder_cycles'][0] = ['fold/alpha', 'fold/alpha']
        self.code(baseline.dumps(body), 'baseline-malformed')

    def test_the_rows_of_folders_that_are_not_in_order_or_are_repeated(self):
        body = json.loads(FOLDERS)
        body['folder_cycles'].reverse()
        self.code(baseline.dumps(body), 'baseline-malformed')
        body = json.loads(FOLDERS)
        body['folder_cycles'].append(copy.deepcopy(body['folder_cycles'][-1]))
        self.code(baseline.dumps(body), 'baseline-malformed')

    def test_a_baseline_without_the_rows_of_folders_or_with_one_more_key_is_refused(self):
        self.code(edit(FOLDERS, lambda b: b.pop('folder_cycles')), 'baseline-malformed')
        self.code(edit(FOLDERS, lambda b: b.update(folder_groups=[])), 'baseline-malformed')
        self.code(edit(FOLDERS, lambda b: b['summary'].pop('folder_cycle_edges')), 'baseline-malformed')
        self.code(edit(FOLDERS, lambda b: b['summary'].update(folder_cycle_extra=1)), 'baseline-malformed')

    def test_a_cyclic_edge_of_folders_that_is_on_no_cycle(self):
        data = edit_and_rehash(FOLDERS, lambda b: b['folder_cycles'].append(['fold/beta', 'fold/zeta']) or b['summary'].update(folder_cycle_edges=3))
        self.code(data, 'baseline-inconsistent')

    def test_a_single_edge_of_folders_is_not_a_cycle(self):
        data = edit_and_rehash(FOLDERS, lambda b: b.update(folder_cycles=[['fold/alpha', 'fold/beta']])
                               or b['summary'].update(folder_cycle_edges=1, folder_cycle_folders=2, folder_cycle_groups=0))
        self.code(data, 'baseline-inconsistent')

    def test_a_summary_of_folders_that_is_not_what_the_rows_hold(self):
        for key, value in (('folder_cycle_edges', 4), ('folder_cycle_folders', 4), ('folder_cycle_groups', 2)):
            self.code(edit_and_rehash(FOLDERS, lambda b: b['summary'].update({key: value})), 'baseline-inconsistent')

    def test_a_file_of_folders_that_was_changed_without_making_the_hash_again(self):
        self.code(edit(FOLDERS, lambda b: b['folder_cycles'].pop(0)), 'baseline-altered')
        self.code(edit(FOLDERS, lambda b: b['summary'].update(folder_deferred_groups=3)), 'baseline-altered')

    def test_a_file_that_is_joined_to_itself(self):
        body = json.loads(CYCLES)
        body['cycles'][0] = ['cycle3/a.py', 'cycle3/a.py']
        self.code(baseline.dumps(body), 'baseline-malformed')

    def test_rows_that_are_not_in_order_or_are_repeated(self):
        for name, data in (('cycles', CYCLES), ('offenders', GOOD)):
            body = json.loads(data)
            body[name].reverse()
            self.code(baseline.dumps(body), 'baseline-malformed')
            body = json.loads(data)
            body[name].append(copy.deepcopy(body[name][-1]))
            self.code(baseline.dumps(body), 'baseline-malformed')
            body = json.loads(data)
            body[name][0], body[name][1] = body[name][1], body[name][0]
            self.code(baseline.dumps(body), 'baseline-malformed')
        for name in ('fan_in', 'fan_out'):
            body = json.loads(HUBS)
            body[name].append(copy.deepcopy(body[name][0]))
            self.code(baseline.dumps(body), 'baseline-malformed')

    def test_two_offenders_with_the_same_place_in_the_wrong_order(self):
        body = json.loads(GOOD)
        i = [r['qualname'] for r in body['offenders']].index('twice')
        body['offenders'][i], body['offenders'][i + 1] = body['offenders'][i + 1], body['offenders'][i]
        self.code(baseline.dumps(body), 'baseline-malformed')

    def test_more_rows_than_the_limit(self):
        old = rules.LIMITS['max_rows']
        rules.LIMITS['max_rows'] = 3
        try:
            self.code(GOOD, 'baseline-malformed')
        finally:
            rules.LIMITS['max_rows'] = old

    def test_a_file_that_was_changed_by_hand_without_making_the_hash_again(self):
        for f in (lambda b: b['offenders'][0].update(complexity=999), lambda b: b['provenance'].update(input_sha256='0' * 64),
                  lambda b: b['summary'].update(files=3), lambda b: b['provenance']['parameters'].update(max_complexity=14),
                  lambda b: b['offenders'].pop()):
            self.code(edit(GOOD, f), 'baseline-altered')
        self.code(edit(CYCLES, lambda b: b['cycles'].pop(0)), 'baseline-altered')

    def test_a_file_whose_hash_is_made_again_by_hand_is_read_when_it_is_in_order(self):
        data = edit_and_rehash(GOOD, lambda b: b['offenders'].pop() and b['summary'].update(offenders=5, excess=15))
        self.assertEqual(len(baseline.loads(data)['offenders']), 5)

    def test_rules_of_another_version_of_this_tool(self):
        self.code(edit_and_rehash(GOOD, lambda b: b['provenance'].update(rules_sha256='0' * 64)), 'baseline-rules-differ')

    def test_another_version_of_code_facts(self):
        self.code(edit_and_rehash(GOOD, lambda b: b['provenance'].update(code_facts_version='1.0.2')), 'baseline-rules-differ')
        self.code(edit_and_rehash(GOOD, lambda b: b['provenance'].update(code_facts_rules_sha256='1' * 64)), 'baseline-rules-differ')

    def test_the_version_of_this_tool_alone_is_not_a_reason(self):
        data = edit_and_rehash(GOOD, lambda b: b['provenance'].update(tool_version='1.0.7'))
        self.assertEqual(baseline.loads(data)['provenance']['tool_version'], '1.0.7')

    def test_a_cyclic_edge_that_is_on_no_cycle(self):
        data = edit_and_rehash(CYCLES, lambda b: b['cycles'].append(['cycle3/d.py', 'cycle3/a.py']) or b['summary'].update(cycle_edges=4))
        self.code(data, 'baseline-inconsistent')

    def test_a_single_edge_is_not_a_cycle(self):
        data = edit_and_rehash(CYCLES, lambda b: b.update(cycles=[['cycle3/a.py', 'cycle3/b.py']]) or b['summary'].update(cycle_edges=1, cycle_files=2, cycle_groups=0))
        self.code(data, 'baseline-inconsistent')

    def test_a_summary_that_is_not_what_the_rows_hold(self):
        for key, value in (('cycle_edges', 4), ('cycle_files', 4), ('cycle_groups', 2), ('offenders', 0), ('excess', 24), ('fan_in_hubs', 1), ('fan_out_hubs', 1)):
            self.code(edit_and_rehash(GOOD, lambda b: b['summary'].update({key: value})), 'baseline-inconsistent')

    def test_the_summary_of_the_hubs_must_match_too(self):
        self.code(edit_and_rehash(HUBS, lambda b: b['summary'].update(fan_in_hubs=2)), 'baseline-inconsistent')

    def test_the_order_of_the_checks_decides_which_code_is_given(self):
        # damaged in the structure and in the hash: the structure is reported
        body = json.loads(GOOD)
        body['offenders'][0]['nth'] = 0
        self.code(baseline.dumps(body), 'baseline-malformed')
        # damaged in the hash and the rules: the hash is reported
        body = json.loads(GOOD)
        body['provenance']['rules_sha256'] = '0' * 64
        self.code(baseline.dumps(body), 'baseline-altered')
        # the rules and the summary: the rules are reported
        body = json.loads(GOOD)
        body['provenance']['rules_sha256'] = '0' * 64
        body['summary']['offenders'] = 0
        rehash(body)
        self.code(baseline.dumps(body), 'baseline-rules-differ')


class TheFile(unittest.TestCase):
    def test_a_file_that_does_not_exist_or_is_not_a_file(self):
        w = Work()
        try:
            for path in (w.path('none.json'), w.dir):
                with self.assertRaises(Refusal) as c:
                    gate.read_baseline(path)
                self.assertEqual(c.exception.code, 'baseline-missing')
        finally:
            w.cleanup()

    def test_a_file_that_cannot_be_read(self):
        w = Work()
        try:
            path = w.path('b.json')
            with open(path, 'wb') as f:
                f.write(GOOD)
            os.chmod(path, 0)
            try:
                if not os.access(path, os.R_OK):  # a user that may read every file, as root may, cannot make the case
                    with self.assertRaises(Refusal) as c:
                        gate.read_baseline(path)
                    self.assertEqual(c.exception.code, 'baseline-unreadable')
            finally:
                os.chmod(path, 0o600)
        finally:
            w.cleanup()

    def test_a_file_that_is_larger_than_the_limit_is_refused_before_it_is_read(self):
        w = Work()
        try:
            path = w.path('b.json')
            with open(path, 'wb') as f:
                f.write(b' ' * (rules.LIMITS['max_baseline_bytes'] + 1))
            with self.assertRaises(Refusal) as c:
                gate.read_baseline(path)
            self.assertEqual(c.exception.code, 'baseline-too-large')
        finally:
            w.cleanup()

    def test_a_good_file_is_read(self):
        w = Work()
        try:
            path = w.baseline = w.path('b.json')
            with open(path, 'wb') as f:
                f.write(GOOD)
            body, data = gate.read_baseline(path)
            self.assertEqual((body, data), (PARSED, GOOD))
        finally:
            w.cleanup()


if __name__ == '__main__':
    unittest.main()
