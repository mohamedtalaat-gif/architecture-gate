"""The budgets of time, size and memory. The numbers were measured with scripts/measure_budget.py on the machine that I work on (a Mac with Python 3.10,
3.12 and 3.13) and are stored in tests/reference/measured.json. A limit here is at least 7 and at most 16 times the measured time, at least 2 and at most 5
times the measured peak memory, and at least 1.2 and at most 1.7 times a measured size, so that a slow runner does not fail a correct tool and a change that makes
it many times slower or its files half again as large does. There is no network in the tool, so no link is measured. MIT licence."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import measure_budget as mb  # noqa: E402

LIMITS = {
    'stdlib_baseline_seconds': 20.0, 'stdlib_check_seconds': 20.0, 'stdlib_bytes': 40000,
    'offenders_baseline_seconds': 20.0, 'offenders_check_seconds': 20.0, 'offenders_bytes': 380000, 'offenders_bytes_per_row': 95.0,
    'ring_baseline_seconds': 2.5, 'ring_check_seconds': 2.5, 'ring_bytes': 115000, 'ring_bytes_per_row': 39.0,
    'hub_baseline_seconds': 2.5, 'hub_check_seconds': 2.5, 'hub_bytes': 1400,
    'report_seconds': 15.0, 'report_bytes': 610000, 'report_bytes_per_row': 153.0, 'memory_bytes': 420e6,
}


def measured():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference', 'measured.json')) as f:
        return json.load(f)


class Budget(unittest.TestCase):
    def test_a_part_of_the_standard_library_is_read_within_the_time_and_the_size(self):
        r = mb.stdlib_part()
        self.assertEqual(r['verdict'], 'passed')
        self.assertGreater(r['files'], 300)
        self.assertEqual(r['read'], r['files'])
        self.assertLess(r['baseline_seconds'], LIMITS['stdlib_baseline_seconds'])
        self.assertLess(r['check_seconds'], LIMITS['stdlib_check_seconds'])
        self.assertLess(r['bytes'], LIMITS['stdlib_bytes'])

    def test_a_file_of_four_thousand_defs_that_are_all_over_the_limit(self):
        r = mb.many_offenders()
        self.assertEqual((r['rows'], r['verdict'], r['read']), (4000, 'passed', 1))
        self.assertLess(r['baseline_seconds'], LIMITS['offenders_baseline_seconds'])
        self.assertLess(r['check_seconds'], LIMITS['offenders_check_seconds'])
        self.assertLess(r['bytes'], LIMITS['offenders_bytes'])
        self.assertLess(r['bytes_per_row'], LIMITS['offenders_bytes_per_row'])

    def test_a_ring_of_three_thousand_files(self):
        r = mb.big_ring()
        self.assertEqual((r['rows'], r['summary']['cycle_groups'], r['summary']['cycle_files'], r['verdict']), (3000, 1, 3000, 'passed'))
        self.assertLess(r['baseline_seconds'], LIMITS['ring_baseline_seconds'])
        self.assertLess(r['check_seconds'], LIMITS['ring_check_seconds'])
        self.assertLess(r['bytes'], LIMITS['ring_bytes'])
        self.assertLess(r['bytes_per_row'], LIMITS['ring_bytes_per_row'])

    def test_three_thousand_files_that_import_one_file(self):
        r = mb.big_hub()
        self.assertEqual((r['summary']['fan_in_hubs'], r['summary']['fan_out_hubs'], r['read'], r['verdict']), (1, 0, 3001, 'passed'))
        self.assertLess(r['baseline_seconds'], LIMITS['hub_baseline_seconds'])
        self.assertLess(r['check_seconds'], LIMITS['hub_check_seconds'])
        self.assertLess(r['bytes'], LIMITS['hub_bytes'])

    def test_the_largest_report_that_a_file_of_four_thousand_defs_can_give(self):
        r = mb.worst_report()
        self.assertEqual((r['rows'], r['verdict']), (4000, 'failed'))
        self.assertLess(r['seconds'], LIMITS['report_seconds'])
        self.assertLess(r['bytes'], LIMITS['report_bytes'])
        self.assertLess(r['bytes_per_row'], LIMITS['report_bytes_per_row'])

    def test_the_command_that_checks_the_standard_library_stays_within_the_memory(self):
        self.assertLess(mb.peak_memory_bytes(), LIMITS['memory_bytes'])


class Stored(unittest.TestCase):
    def test_every_limit_has_stored_numbers_and_every_number_has_a_limit(self):
        self.assertEqual(sorted(measured()['budget']), sorted(LIMITS))

    def test_the_stored_numbers_are_inside_the_limits_that_are_tested(self):
        b = measured()['budget']
        for key, limit in LIMITS.items():
            for version, value in b[key].items():
                self.assertLess(value, limit, (key, version))

    def test_the_limits_are_not_far_above_the_numbers_so_that_they_would_catch_a_change(self):
        b = measured()['budget']
        for key in LIMITS:
            worst = max(b[key].values())
            if key.endswith('_seconds'):
                self.assertTrue(7.0 <= LIMITS[key] / worst < 16.0, key)
            elif key == 'memory_bytes':
                self.assertTrue(2.0 <= LIMITS[key] / worst < 5.0, key)
            else:
                self.assertTrue(1.2 <= LIMITS[key] / worst < 1.7, key)

    def test_the_numbers_were_measured_for_three_versions_of_python(self):
        for key, by_version in measured()['budget'].items():
            self.assertEqual(sorted(by_version), ['3.10', '3.12', '3.13'], key)
        self.assertEqual(sorted(measured()['stdlib_files']), ['3.10', '3.12', '3.13'])

    def test_a_row_of_a_baseline_is_the_same_size_on_every_version(self):
        b = measured()['budget']
        for key in ('offenders_bytes', 'ring_bytes', 'hub_bytes', 'report_bytes'):
            self.assertEqual(len(set(b[key].values())), 1, key)


if __name__ == '__main__':
    unittest.main()
