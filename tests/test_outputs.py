"""What the two runs look at before they read the tree, and what they say about the files that they are given: a path that is not a path, a baseline that
is too large or that grew while it was read, a file to be written over that is not a baseline of this tool, a folder or a link, and the reason that is
given for a baseline that is replaced. The order matters: the files that are given are looked at first, so that a mistake in them is said before the
tree is read, whatever the tree is. MIT licence."""
import json
import os
import stat
import tempfile
import types
import unittest
from unittest import mock

from architecture_gate import baseline, gate, rules
from architecture_gate.errors import Refusal

from tests.support import Work, edit_and_rehash, file_bytes, good_baseline, project


def refusal(f, *a, **kw):
    try:
        f(*a, **kw)
    except Refusal as e:
        return e
    raise AssertionError('not refused')


class Paths(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_a_value_that_is_not_a_path_is_refused_with_the_code_of_its_place_and_nothing_else_is_raised(self):
        for bad in (None, 42, 1.5, ['a'], object()):
            e = refusal(gate.check, bad, self.base)
            self.assertEqual((e.code, e.detail.get('problem')), ('root-missing', 'not a path'), bad)
            e = refusal(gate.check, self.w.root, bad)
            self.assertEqual((e.code, e.detail.get('problem')), ('baseline-missing', 'not a path'), bad)
            e = refusal(gate.create, self.w.root, bad)
            self.assertEqual((e.code, e.detail.get('problem')), ('output-unwritable', 'not a path'), bad)
            e = refusal(gate.create, bad, self.w.path('x.json'))
            self.assertEqual((e.code, e.detail.get('problem')), ('root-missing', 'not a path'), bad)
        self.assertFalse(os.path.exists(self.w.path('x.json')))


class TheOutputIsLookedAtFirst(unittest.TestCase):
    """A baseline is never made of a tree that was skipped, so when both the tree and the output are wrong, the output is the one that is said: it is looked at
    before the tree is read."""

    def setUp(self):
        self.w = Work(project('broken'))
        self.addCleanup(self.w.cleanup)

    def test_a_folder_that_is_not_there_is_said_before_the_tree_is_read(self):
        e = refusal(gate.create, self.w.root, self.w.path('nowhere', 'b.json'))
        self.assertEqual((e.code, e.detail.get('problem')), ('output-unwritable', 'the folder does not exist'))

    def test_a_dangling_link_is_said_before_the_tree_is_read(self):
        link = self.w.path('dangling.json')
        os.symlink(self.w.path('target-that-is-not-there.json'), link)
        e = refusal(gate.create, self.w.root, link)
        self.assertEqual(e.code, 'baseline-exists')
        self.assertFalse(os.path.exists(self.w.path('target-that-is-not-there.json')))

    def test_a_folder_is_said_to_be_not_a_regular_file_before_the_tree_is_read(self):
        e = refusal(gate.create, self.w.root, self.w.dir, replace=True)
        self.assertEqual((e.code, e.detail.get('problem')), ('output-unwritable', 'not a regular file'))

    def test_a_file_of_this_tool_of_another_format_is_not_replaced_and_is_said_before_the_tree_is_read(self):
        path = self.w.path('other.json')
        for text in (b'{"tool": "architecture-gate", "format": "other/1"}', b'{"tool": "architecture-gate"}', b'{"tool": "architecture-gate", "format": 1}'):
            with open(path, 'wb') as f:
                f.write(text)
            self.assertEqual(refusal(gate.create, self.w.root, path, replace=True).code, 'not-a-baseline', text)
            self.assertEqual(file_bytes(path), text)

    def test_a_file_that_is_too_deep_to_be_read_is_not_a_baseline_and_is_not_replaced(self):
        path = self.w.path('deep.json')
        for text in (b'[' * 100000, b'{"a":' * 100000, b'{"tool": "architecture-gate", "format": "architecture-baseline/1", "x": ' + b'[' * 100000):
            with open(path, 'wb') as f:
                f.write(text)
            self.assertEqual(refusal(gate.create, self.w.root, path, replace=True).code, 'not-a-baseline')
            self.assertEqual(file_bytes(path), text)


class TheBaselineThatIsRead(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)

    def test_a_file_over_the_limit_is_said_to_be_too_large_without_being_opened(self):
        path = self.w.path('big.json')
        with open(path, 'wb') as f:
            f.truncate(rules.LIMITS['max_baseline_bytes'] + 1)
        os.chmod(path, 0)
        try:
            e = refusal(gate.check, self.w.root, path)
        finally:
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        self.assertEqual((e.code, e.detail['bytes'], e.detail['limit']), ('baseline-too-large', rules.LIMITS['max_baseline_bytes'] + 1, rules.LIMITS['max_baseline_bytes']))

    def test_a_file_that_grew_after_it_was_measured_is_cut_one_byte_over_the_limit_and_is_too_large(self):
        path = self.w.path('grew.json')
        limit = rules.LIMITS['max_baseline_bytes']
        with open(path, 'wb') as f:
            f.write(b'{' * (limit + 10))
        real = os.stat

        def small(p, *a, **kw):
            st = real(p, *a, **kw)
            return types.SimpleNamespace(st_mode=st.st_mode, st_size=10) if p == path else st
        with mock.patch('architecture_gate.gate.os.stat', small):
            e = refusal(gate.check, self.w.root, path)
        self.assertEqual((e.code, e.detail['bytes'], e.detail['limit']), ('baseline-too-large', limit + 1, limit))

    def test_the_report_carries_the_hash_of_the_rules_that_read_the_tree(self):
        from architecture_gate.report import rules_sha256
        base = self.w.baseline()
        r = gate.check(self.w.root, base)
        self.assertEqual(r['provenance']['rules_sha256'], rules_sha256())


class TheReasonThatIsGiven(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_a_baseline_of_other_rules_is_replaced_and_the_reason_is_that_the_rules_differ(self):
        def other_rules(body):
            body['provenance']['rules_sha256'] = '0' * 64
        data = edit_and_rehash(file_bytes(self.base), other_rules)
        with open(self.base, 'wb') as f:
            f.write(data)
        r = gate.create(self.w.root, self.base, replace=True)
        self.assertEqual((r['replaced']['compared'], r['replaced']['why'], r['replaced']['sha256']), (False, 'baseline-rules-differ', None))

    def test_a_baseline_with_a_summary_that_is_not_what_its_rows_hold_is_replaced_and_the_reason_is_that_it_is_inconsistent(self):
        def wrong(body):
            body['summary']['cycle_edges'] += 1
        data = edit_and_rehash(file_bytes(self.base), wrong)
        with open(self.base, 'wb') as f:
            f.write(data)
        r = gate.create(self.w.root, self.base, replace=True)
        self.assertEqual(r['replaced']['why'], 'baseline-inconsistent')

    def test_a_baseline_whose_hash_is_not_the_hash_of_its_content_is_replaced_and_the_reason_is_that_it_is_altered(self):
        data = file_bytes(self.base).replace(b'"max_complexity":15', b'"max_complexity":16')
        with open(self.base, 'wb') as f:
            f.write(data)
        r = gate.create(self.w.root, self.base, replace=True)
        self.assertEqual(r['replaced']['why'], 'baseline-altered')

    def test_a_baseline_of_another_format_version_is_replaced_and_the_reason_is_its_format(self):
        data = file_bytes(self.base).replace(b'"format": "architecture-baseline/1"', b'"format": "architecture-baseline/2"')
        self.assertNotEqual(data, file_bytes(self.base))
        with open(self.base, 'wb') as f:
            f.write(data)
        r = gate.create(self.w.root, self.base, replace=True)
        self.assertEqual(r['replaced']['why'], 'baseline-format')


class WhatIsCounted(unittest.TestCase):
    def test_the_imports_that_could_not_be_turned_into_edges_are_counted_in_the_coverage(self):
        w = Work(project('dynamic'))
        self.addCleanup(w.cleanup)
        clean = Work(project('clean'))
        self.addCleanup(clean.cleanup)
        r = gate.check(w.root, clean.baseline())
        c = r['coverage']
        self.assertEqual(r['verdict'], 'incomplete')
        self.assertGreater(len(c['unresolved_imports']), 0)
        self.assertEqual(c['imports']['unresolved'], len(c['unresolved_imports']))


class TheFileThatIsWritten(unittest.TestCase):
    def setUp(self):
        self.w = Work(project('clean'))
        self.addCleanup(self.w.cleanup)
        self.base = self.w.baseline()

    def test_a_file_that_appears_while_the_tree_is_read_is_not_written_over_and_is_said_to_exist(self):
        before = file_bytes(self.base)
        with mock.patch.object(gate, '_target', return_value=None):
            e = refusal(gate.create, self.w.root, self.base)
        self.assertEqual(e.code, 'baseline-exists')
        self.assertEqual(file_bytes(self.base), before)

    def test_a_baseline_that_is_replaced_is_written_beside_the_old_one_and_no_file_is_left(self):
        with mock.patch('architecture_gate.gate.tempfile.tempdir', os.path.join(self.w.dir, 'no-such-folder')):
            r = gate.create(self.w.root, self.base, replace=True)
        self.assertTrue(r['replaced']['compared'])
        gate.create(self.w.root, self.base, replace=True)
        self.assertEqual(sorted(os.listdir(self.w.dir)), ['baseline.json', 'project'])

    def test_the_writer_gives_a_baseline_of_exactly_the_limit_in_bytes_and_refuses_one_byte_more(self):
        size = len(file_bytes(self.base))
        out = self.w.path('limit.json')
        with mock.patch.dict(rules.LIMITS, {'max_baseline_bytes': size}):
            r = gate.create(self.w.root, out)
            self.assertEqual(r['written']['bytes'], size)
            self.assertEqual(gate.check(self.w.root, out)['verdict'], 'passed')
        with mock.patch.dict(rules.LIMITS, {'max_baseline_bytes': size - 1}):
            e = refusal(gate.create, self.w.root, self.w.path('over.json'))
        self.assertEqual((e.code, e.detail['bytes'], e.detail['limit']), ('baseline-too-large', size, size - 1))
        self.assertFalse(os.path.exists(self.w.path('over.json')))


class TheWriterAtTheLimitOfRows(unittest.TestCase):
    def test_a_list_of_exactly_the_limit_of_rows_is_written_and_one_row_more_is_refused(self):
        for name, given in (('cycle3', {}), ('budget', {}), ('folders', {}), ('hubs', {'max_fan_in': 21, 'max_fan_out': 21})):
            w = Work(project(name))
            try:
                body = json.loads(w.baseline(**given) and file_bytes(w.path('baseline.json')))
                lists = {k: len(body[k]) for k in ('cycles', 'folder_cycles', 'offenders', 'fan_in', 'fan_out')}
                n = max(lists.values())
                self.assertGreater(n, 0, name)
                with mock.patch.dict(rules.LIMITS, {'max_rows': n}):
                    gate.create(w.root, w.path('at.json'), **given)
                with mock.patch.dict(rules.LIMITS, {'max_rows': n - 1}):
                    e = refusal(gate.create, w.root, w.path('over.json'), **given)
                self.assertEqual((e.code, e.detail['rows'], e.detail['limit'], lists[e.detail['list']]), ('baseline-too-large', n, n - 1, n), name)
                self.assertFalse(os.path.exists(w.path('over.json')))
            finally:
                w.cleanup()


class TheBytesOfAFile(unittest.TestCase):
    def test_the_keys_of_every_row_and_of_every_object_are_written_in_order(self):
        data = baseline.dumps({'z': {'b': 1, 'a': 2}, 'a': [{'y': 1, 'x': 2}, {'d': 3, 'c': 4}], 'm': []})
        self.assertEqual(data, b'{\n"a": [\n {"x":2,"y":1},\n {"c":4,"d":3}\n],\n"m": [],\n"z": {"a":2,"b":1}\n}\n')

    def test_a_hash_with_a_line_break_at_its_end_is_not_a_hash(self):
        data, body = good_baseline('clean')
        for where in ('input_sha256', 'rules_sha256', 'code_facts_rules_sha256'):
            def change(b, where=where):
                b['provenance'][where] = b['provenance'][where] + '\n'
            e = refusal(baseline.loads, edit_and_rehash(data, change))
            self.assertEqual(e.code, 'baseline-malformed', where)
            self.assertIn(where, e.detail['where'])
        loose = json.loads(data)
        loose['content_sha256'] += '\n'
        e = refusal(baseline.loads, json.dumps(loose, sort_keys=True).encode('ascii'))
        self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', 'content_sha256'))

    def test_a_list_of_the_names_of_the_keys_is_not_an_object_with_those_keys(self):
        data, body = good_baseline('budget')
        places = (('provenance', lambda b: b['provenance'], lambda b, v: b.__setitem__('provenance', v)),
                  ('summary', lambda b: b['summary'], lambda b, v: b.__setitem__('summary', v)),
                  ('provenance.parameters', lambda b: b['provenance']['parameters'], lambda b, v: b['provenance'].__setitem__('parameters', v)),
                  ('offenders[0]', lambda b: b['offenders'][0], lambda b, v: b['offenders'].__setitem__(0, v)))
        for where, get, put in places:
            def change(b, get=get, put=put):
                put(b, sorted(get(b)))
            e = refusal(baseline.loads, edit_and_rehash(data, change))
            self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', where))
            self.assertIn('object', e.detail['problem'])
        for name in ('fan_in', 'fan_out'):
            data, body = good_baseline('hubs', max_fan_in=21, max_fan_out=21)
            if body[name]:
                def change(b, name=name):
                    b[name][0] = ['count', 'file']
                e = refusal(baseline.loads, edit_and_rehash(data, change))
                self.assertEqual((e.code, e.detail['where']), ('baseline-malformed', name + '[0]'))

    def test_an_empty_list_is_written_on_one_line_and_a_list_with_rows_on_a_line_for_each_row(self):
        data, _ = good_baseline('clean')
        self.assertIn(b'\n"cycles": [],\n', data)
        self.assertIn(b'\n"offenders": [],\n', data)
        data, _ = good_baseline('cycle3')
        self.assertIn(b'\n"cycles": [\n [', data)


if __name__ == '__main__':
    unittest.main()
