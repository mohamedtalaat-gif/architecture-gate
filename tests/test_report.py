"""The small functions that the hash of every file rests on: the bytes that are hashed, the order of names, the words with a number, and the hash of the rules.
Their results are written out here as literal bytes and text, so that a change of one of them cannot move the stored hashes and the tests along with them."""
import hashlib
import unittest

from architecture_gate import report, rules


class Canonical(unittest.TestCase):
    def test_the_keys_are_sorted_there_are_no_spaces_and_the_text_is_ascii(self):
        self.assertEqual(report.canonical({'b': 1, 'a': [1, 2, {'z': None, 'y': True}]}), b'{"a":[1,2,{"y":true,"z":null}],"b":1}')

    def test_a_character_that_is_not_ascii_is_written_as_an_escape(self):
        self.assertEqual(report.canonical({'k': 'caf\u00e9 \u4e2d'}), b'{"k":"caf\\u00e9 \\u4e2d"}')
        self.assertEqual(report.canonical('\ud800'), b'"\\ud800"')

    def test_a_string_with_a_quote_a_backslash_and_a_line_break(self):
        self.assertEqual(report.canonical('a"b\\c\nd'), b'"a\\"b\\\\c\\nd"')

    def test_an_empty_list_and_an_empty_object(self):
        self.assertEqual(report.canonical({'a': [], 'b': {}}), b'{"a":[],"b":{}}')

    def test_the_same_content_in_another_order_gives_the_same_bytes(self):
        a = {'x': 1, 'y': {'p': 1, 'q': 2}}
        b = {'y': {'q': 2, 'p': 1}, 'x': 1}
        self.assertEqual(report.canonical(a), report.canonical(b))


class Hashes(unittest.TestCase):
    def test_sha256_hex_is_the_hash_of_the_bytes_in_lower_case(self):
        self.assertEqual(report.sha256_hex(b''), 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855')
        self.assertEqual(report.sha256_hex(b'abc'), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')

    def test_the_hash_of_the_rules_is_the_hash_of_the_bytes_of_their_description(self):
        self.assertEqual(report.rules_sha256(), hashlib.sha256(report.canonical(report.rules_description())).hexdigest())
        self.assertRegex(report.rules_sha256(), r'\A[0-9a-f]{64}\Z')

    def test_the_description_names_everything_that_decides_what_a_file_holds(self):
        d = report.rules_description()
        self.assertEqual(sorted(d), ['baseline_format', 'changes', 'checks', 'code_facts', 'codes', 'defaults', 'deferred_kinds', 'limits', 'module_scope_kinds',
                                     'not_checked', 'quantity', 'report_format', 'unresolved_imports', 'verdicts'])
        self.assertEqual(d['quantity'], rules.QUANTITY)
        self.assertEqual(d['codes'], rules.CODES)
        self.assertEqual(d['not_checked'], rules.NOT_CHECKED)
        self.assertEqual(d['limits'], rules.LIMITS)
        self.assertEqual(d['defaults'], rules.DEFAULTS)
        self.assertEqual(d['code_facts'], rules.CODE_FACTS)
        self.assertEqual((d['baseline_format'], d['report_format']), (rules.BASELINE_FORMAT, rules.REPORT_FORMAT))
        self.assertEqual(d['module_scope_kinds'], ['module', 'conditional'])
        self.assertEqual(d['deferred_kinds'], ['module', 'conditional', 'deferred'])
        self.assertEqual(d['verdicts'], ['passed', 'incomplete', 'failed'])
        self.assertEqual(d['checks'], ['cycles', 'folder-cycles', 'complexity', 'fan-in', 'fan-out'])
        self.assertEqual(d['changes'], ['new', 'worse', 'better', 'gone'])
        self.assertEqual(d['unresolved_imports'], ['relative-beyond-top', 'dynamic-argument'])


class Words(unittest.TestCase):
    def test_one_is_singular_and_every_other_number_is_plural(self):
        self.assertEqual([report.count(n, 'file') for n in (0, 1, 2, 11)], ['0 files', '1 file', '2 files', '11 files'])

    def test_a_plural_that_is_not_the_word_and_s(self):
        self.assertEqual([report.count(n, 'import', 'imports!') for n in (0, 1, 2)], ['0 imports!', '1 import', '2 imports!'])
        self.assertEqual(report.count(3, 'cyclic edge'), '3 cyclic edges')


class Order(unittest.TestCase):
    def test_names_are_ordered_by_their_utf8_bytes(self):
        names = ['b', 'a', 'B', '\u00e9', 'e', 'a/b', 'a.b', 'a_b', '\U0001f600', '\uffff']
        self.assertEqual(sorted(names, key=report.key), ['B', 'a', 'a.b', 'a/b', 'a_b', 'b', 'e', '\u00e9', '\uffff', '\U0001f600'])

    def test_a_name_that_is_not_text_is_ordered_by_the_byte_that_it_stands_for(self):
        self.assertEqual(report.key('a\udcff'), b'a\xff')
        self.assertEqual(report.key('\udc80'), b'\x80')
        self.assertEqual(sorted(['\udc80', 'z', '\u00e9'], key=report.key), ['z', '\udc80', '\u00e9'])

    def test_a_character_is_not_replaced_by_a_question_mark_or_cut_to_two_bytes(self):
        self.assertEqual(report.key('\u00e9'), b'\xc3\xa9')
        self.assertEqual(report.key('\U0001f600'), b'\xf0\x9f\x98\x80')


if __name__ == '__main__':
    unittest.main()
