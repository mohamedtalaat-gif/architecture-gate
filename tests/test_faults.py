"""The list of the changes of the source that scripts/fault_exercise.py makes one at a time to see whether the tests notice: every place that it names is
in the source exactly once, every description is its own, and every change that is said to make no difference names a test that holds the reason."""
import contextlib
import importlib
import io
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import fault_exercise as fe  # noqa: E402


class List(unittest.TestCase):
    def test_every_change_has_its_place_in_the_source_once_and_differs_from_what_it_replaces(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            bad = fe.check_places()
        self.assertEqual(bad, 0, out.getvalue())

    def test_the_list_holds_more_than_three_hundred_and_fifty_changes_and_no_description_twice(self):
        self.assertGreater(len(fe.ALL), 350)
        whats = [f[3] for f in fe.ALL]
        self.assertEqual(len(whats), len(set(whats)))

    def test_every_module_of_the_package_has_changes(self):
        modules = sorted(n for n in os.listdir(os.path.join(fe.ROOT, 'architecture_gate')) if n.endswith('.py') and n not in ('__init__.py', '__main__.py'))
        have = {f[0] for f in fe.ALL}
        self.assertEqual(sorted(set(modules) - have), [])

    def test_every_change_that_makes_no_difference_says_why_and_the_tests_that_it_names_are_there(self):
        for what, reason in fe.EQUIVALENT.items():
            with self.subTest(what):
                self.assertTrue(reason.strip())
                refs = re.findall(r'tests\.[A-Za-z_0-9]+\.[A-Za-z_0-9]+\.[A-Za-z_0-9]+', reason)
                self.assertTrue(refs, 'a reason names the test that holds it')
                for ref in refs:
                    module, cls, name = ref.split('.')[1:]
                    found = getattr(getattr(importlib.import_module('tests.' + module), cls, None), name, None)
                    self.assertIsNotNone(found, ref)

    def test_the_changes_that_make_no_difference_are_few(self):
        self.assertLessEqual(len(fe.EQUIVALENT), 15)

    def test_the_tests_that_are_left_out_of_a_run_are_the_three_that_depend_on_the_machine_or_on_this_list(self):
        self.assertEqual(sorted(fe.LEFT_OUT), ['test_budget.py', 'test_faults.py', 'test_readme.py'])
        for name in fe.LEFT_OUT:
            self.assertTrue(os.path.isfile(os.path.join(fe.ROOT, 'tests', name)) or name == 'test_readme.py', name)

    def test_at_most_three_copies_run_at_once(self):
        self.assertLessEqual(fe.WORKERS, 3)


if __name__ == '__main__':
    unittest.main()
