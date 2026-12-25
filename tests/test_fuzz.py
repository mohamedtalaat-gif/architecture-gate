"""
Seeded random runs. Random projects are read by the package and by the reader of tests/reader.py, and the two must agree on every number. Random
pairs of projects are checked one against the other, and the verdict and the counts must be those that an oracle of a few lines works out from the
reader alone. Random damage to a baseline must end in a read or a refusal with a code of the closed list, and random damage to the sources in a
report that counts every file. The seeds are fixed, so a run is the same on every machine and every failure can be rebuilt from its seed. MIT licence.
"""
import json
import os
import random
import unittest

from architecture_gate import baseline, compare, facts, gate, options, rules, state
from architecture_gate.errors import Refusal

from tests import reader
from tests.support import Work, good_baseline, make_random, project, rehash, write_files

SEEDS = 120
MUTATIONS = 3000


def tree(files):
    w = Work()
    root = w.path('p')
    os.makedirs(root)
    write_files(root, files)
    return w, root


def gate_state(root, params):
    f = facts.read(root, params['source_roots'], params['exclude'], params['max_bytes'])
    return state.measure(f, params), f


def oracle_rows(a, b):
    """(new_or_worse, better_or_gone) counted from two states of the reader alone."""
    bad = good = 0
    for x, y in ((set(a['cycles']), set(b['cycles'])), (set(a['folder_cycles']), set(b['folder_cycles']))):
        bad += len(y - x)
        good += len(x - y)
    for name in ('offenders', 'fan_in', 'fan_out'):
        x, y = a[name], b[name]
        for k in y:
            if k not in x or y[k] > x[k]:
                bad += 1
            elif y[k] < x[k]:
                good += 1
        good += len([k for k in x if k not in y])
    return bad, good


class Projects(unittest.TestCase):
    def test_random_projects_have_the_numbers_of_the_reader(self):
        rng = random.Random(20261225)
        for seed in range(SEEDS):
            files = make_random(seed)
            limits = dict(max_complexity=rng.choice([1, 3, 8, 10, 15, 20]), max_fan_in=rng.choice([1, 2, 3, 20]), max_fan_out=rng.choice([1, 2, 3, 20]),
                          folder_depth=rng.choice([1, 1, 2, 2, 3]))
            params = options.normalize(**limits)
            w, root = tree(files)
            try:
                got, f = gate_state(root, params)
                want = reader.expected_state(root, params['source_roots'], limits['max_complexity'], limits['max_fan_in'], limits['max_fan_out'], limits['folder_depth'])
                self.assertTrue(want['complete'], seed)
                for key in ('cycles', 'groups', 'deferred_groups', 'deferred_files', 'folder_cycles', 'folder_groups', 'folder_deferred_groups', 'folder_deferred_folders', 'offenders', 'fan_in', 'fan_out', 'files'):
                    self.assertEqual(got[key], want[key], (seed, key, limits))
            finally:
                w.cleanup()

    def test_random_projects_pass_against_their_own_baseline(self):
        for seed in range(SEEDS):
            w, root = tree(make_random(seed))
            try:
                path = w.path('b.json')
                gate.create(root, path)
                r = gate.check(root, path)
                self.assertEqual((r['verdict'], r['changes']), ('passed', []), seed)
            finally:
                w.cleanup()

    def test_random_projects_have_cycles_of_every_kind_among_them(self):
        seen = {'module cycles': 0, 'deferred only': 0, 'offenders': 0, 'hubs': 0, 'none': 0}
        for seed in range(SEEDS):
            w, root = tree(make_random(seed))
            try:
                s, _ = gate_state(root, options.normalize(max_fan_in=2, max_fan_out=2))
                seen['module cycles'] += bool(s['cycles'])
                seen['deferred only'] += bool(not s['cycles'] and s['deferred_groups'])
                seen['offenders'] += bool(s['offenders'])
                seen['hubs'] += bool(s['fan_in'] or s['fan_out'])
                seen['none'] += bool(not s['cycles'] and not s['deferred_groups'])
            finally:
                w.cleanup()
        for kind, n in seen.items():
            self.assertGreater(n, 5, (kind, seen))

    def test_the_verdict_and_the_counts_of_a_pair_are_those_of_the_oracle(self):
        counts = {'failed': 0, 'passed': 0}
        for seed in range(SEEDS):
            a, b = make_random(seed), make_random(seed + 5000)
            params = options.normalize(max_complexity=10, max_fan_in=2, max_fan_out=2)
            wa, ra = tree(a)
            wb, rb = tree(b)
            try:
                path = wa.path('b.json')
                gate.create(ra, path, max_complexity=10, max_fan_in=2, max_fan_out=2)
                r = gate.check(rb, path)
                sa = reader.expected_state(ra, ('.',), 10, 2, 2)
                sb = reader.expected_state(rb, ('.',), 10, 2, 2)
                bad, good = oracle_rows(sa, sb)
                self.assertEqual(r['summary']['failing'], bad, seed)
                self.assertEqual(r['summary']['changes'], bad + good, seed)
                self.assertEqual(r['verdict'], 'failed' if bad else 'passed', seed)
                counts[r['verdict']] += 1
            finally:
                wa.cleanup()
                wb.cleanup()
        self.assertGreater(counts['failed'], 20, counts)
        self.assertGreater(counts['passed'], 1, counts)

    def test_a_file_taken_from_one_project_and_put_in_another_is_counted(self):
        for seed in range(60):
            a = make_random(seed)
            b = dict(a)
            donor = make_random(seed + 777)
            rng = random.Random(seed)
            for name in rng.sample(sorted(donor), min(3, len(donor))):
                if name in b and name.endswith('.py') and not name.endswith('__init__.py'):
                    b[name] = donor[name]
            wa, ra = tree(a)
            wb, rb = tree(b)
            try:
                path = wa.path('b.json')
                gate.create(ra, path)
                r = gate.check(rb, path)
                bad, good = oracle_rows(reader.expected_state(ra), reader.expected_state(rb))
                self.assertEqual((r['summary']['failing'], r['summary']['changes']), (bad, bad + good), seed)
            finally:
                wa.cleanup()
                wb.cleanup()

    def test_swapping_the_two_trees_swaps_new_and_gone(self):
        for seed in range(40):
            wa, ra = tree(make_random(seed))
            wb, rb = tree(make_random(seed + 31))
            try:
                pa, pb = wa.path('b.json'), wb.path('b.json')
                gate.create(ra, pa)
                gate.create(rb, pb)
                forward, back = gate.check(rb, pa), gate.check(ra, pb)
                swap = {'new': 'gone', 'gone': 'new', 'worse': 'better', 'better': 'worse'}
                f = sorted((c['check'], c['change']) for c in forward['changes'])
                b = sorted((c['check'], swap[c['change']]) for c in back['changes'])
                self.assertEqual(f, b, seed)
            finally:
                wa.cleanup()
                wb.cleanup()


class DamagedBaselines(unittest.TestCase):
    GOOD = [good_baseline('budget')[0], good_baseline('cycle3')[0], good_baseline('hubs', max_fan_in=21, max_fan_out=21)[0], good_baseline('implicit')[0]]

    def mutate(self, rng, data):
        data = bytearray(data)
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            kind = rng.choice(['flip', 'delete', 'insert', 'duplicate', 'truncate', 'swap', 'digit', 'quote'])
            n = len(data)
            if n == 0:
                break
            i = rng.randrange(n)
            if kind == 'flip':
                data[i] ^= 1 << rng.randrange(8)
            elif kind == 'delete':
                del data[i:i + rng.randint(1, 40)]
            elif kind == 'insert':
                data[i:i] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 8)))
            elif kind == 'duplicate':
                j = min(n, i + rng.randint(1, 80))
                data[i:i] = data[i:j]
            elif kind == 'truncate':
                del data[i:]
            elif kind == 'swap':
                j = rng.randrange(n)
                data[i], data[j] = data[j], data[i]
            elif kind == 'digit':
                digits = [k for k, c in enumerate(data) if 48 <= c <= 57]
                if digits:
                    data[rng.choice(digits)] = rng.choice(b'0123456789')
            else:
                data[i:i + 1] = b'"'
        return bytes(data)

    def test_damaged_bytes_are_read_or_refused_with_a_code_of_the_list(self):
        rng = random.Random(1225)
        loaded = refused = 0
        codes = set()
        for _ in range(MUTATIONS):
            original = rng.choice(self.GOOD)
            data = self.mutate(rng, original)
            try:
                body = baseline.loads(data)
            except Refusal as e:
                self.assertIn(e.code, rules.CODES)
                self.assertTrue(e.code.startswith('baseline-'), e.code)
                codes.add(e.code)
                refused += 1
            else:
                loaded += 1
                self.assertEqual(baseline.loads(baseline.dumps(body)), body)
        self.assertGreater(refused, MUTATIONS * 0.8)
        for code in ('baseline-not-json', 'baseline-malformed', 'baseline-altered'):
            self.assertIn(code, codes)

    def test_a_baseline_that_is_damaged_in_its_content_and_made_valid_again_is_read_or_refused_by_the_rules(self):
        rng = random.Random(4242)
        values = [None, True, False, 0, 1, -1, 2 ** 31, 10 ** 12, '', 'x', 'a/b.py', '../a.py', '/abs', [], {}, [[]], ['a'], 'x' * 5000, '\x00', 1.5]
        accepted = refused = 0
        for _ in range(MUTATIONS):
            body = json.loads(rng.choice(self.GOOD))
            spots = []

            def walk(node, path):
                if isinstance(node, dict):
                    for k in node:
                        spots.append((path, k))
                        walk(node[k], path + [k])
                elif isinstance(node, list):
                    for i, v in enumerate(node):
                        spots.append((path, i))
                        walk(v, path + [i])
            walk(body, [])
            path, key = rng.choice(spots)
            target = body
            for p in path:
                target = target[p]
            how = rng.choice(['set', 'set', 'drop', 'rename'])
            if how == 'set':
                target[key] = rng.choice(values)
            elif how == 'drop':
                del target[key]
            elif isinstance(target, dict):
                target[key + '_'] = target.pop(key)
            if key != 'content_sha256' and rng.random() < 0.9:
                rehash(body)
            try:
                data = json.dumps(body).encode('utf-8')
            except (ValueError, TypeError):
                continue
            try:
                got = baseline.loads(data)
            except Refusal as e:
                self.assertIn(e.code, rules.CODES)
                refused += 1
                continue
            accepted += 1
            # what was accepted is whole: it can be turned into a state, compared with another and written again
            s = baseline.state_of(got)
            self.assertTrue({'cycles', 'fan_in', 'fan_out', 'offenders'} <= set(s))
            self.assertEqual(baseline.loads(baseline.dumps(got)), got)
        self.assertGreater(refused, MUTATIONS * 0.5)

    def test_every_single_byte_of_a_good_baseline_is_guarded_by_the_hash(self):
        data = self.GOOD[1]
        survivors = 0
        for i in range(len(data)):
            for bit in (0, 3, 7):
                changed = bytearray(data)
                changed[i] ^= 1 << bit
                try:
                    got = baseline.loads(bytes(changed))
                except Refusal as e:
                    self.assertIn(e.code, rules.CODES)
                else:
                    # a change that leaves the meaning as it was, such as a different space between tokens, is read as the same content
                    self.assertEqual(got, baseline.loads(data), (i, bit))
                    survivors += 1
        self.assertLess(survivors, len(data) // 4)

    def test_every_prefix_of_a_good_baseline_is_refused(self):
        data = self.GOOD[0]
        for n in range(0, len(data) - 1):
            with self.assertRaises(Refusal):
                baseline.loads(data[:n])


class DamagedSources(unittest.TestCase):
    def test_random_damage_to_the_files_is_counted_and_never_a_crash(self):
        rng = random.Random(777)
        verdicts = {}
        for seed in range(150):
            files = make_random(seed)
            w, root = tree(files)
            try:
                path = w.path('b.json')
                gate.create(root, path)
                names = sorted(files)
                for name in rng.sample(names, min(len(names), rng.randint(1, 3))):
                    data = bytearray(files[name].encode('utf-8') if isinstance(files[name], str) else files[name])
                    kind = rng.choice(['flip', 'delete-line', 'junk', 'cut', 'nul', 'indent', 'empty'])
                    if kind == 'flip' and data:
                        data[rng.randrange(len(data))] ^= 1 << rng.randrange(8)
                    elif kind == 'delete-line':
                        lines = bytes(data).splitlines(True)
                        if lines:
                            del lines[rng.randrange(len(lines))]
                        data = bytearray(b''.join(lines))
                    elif kind == 'junk':
                        data[rng.randrange(len(data) + 1):0] = bytes(rng.randrange(256) for _ in range(5))
                    elif kind == 'cut':
                        del data[rng.randrange(len(data) + 1):]
                    elif kind == 'nul':
                        data[rng.randrange(len(data) + 1):0] = b'\x00'
                    elif kind == 'indent':
                        data[rng.randrange(len(data) + 1):0] = b'\n  \n\t'
                    else:
                        data = bytearray()
                    with open(os.path.join(root, *name.split('/')), 'wb') as f:
                        f.write(bytes(data))
                r = gate.check(root, path)
                c = r['coverage']
                self.assertEqual(c['parsed'] + len(c['parse_errors']), c['read'], seed)
                self.assertIn(r['verdict'], ('passed', 'failed', 'incomplete'), seed)
                if c['parse_errors'] or c['skipped'] or c['unresolved_imports']:
                    self.assertIn(r['verdict'], ('failed', 'incomplete'), seed)
                else:
                    self.assertIn(r['verdict'], ('passed', 'failed'), seed)
                verdicts[r['verdict']] = verdicts.get(r['verdict'], 0) + 1
                # a tree that was read completely has the numbers of the reader, whatever was done to it
                want = reader.expected_state(root)
                if want['complete'] and not c['parse_errors'] and not c['skipped']:
                    got, _ = gate_state(root, options.normalize())
                    for key in ('cycles', 'offenders', 'fan_in', 'fan_out'):
                        self.assertEqual(got[key], want[key], (seed, key))
            finally:
                w.cleanup()
        self.assertGreater(verdicts.get('incomplete', 0), 20, verdicts)

    def test_the_parser_of_the_gate_and_the_reader_agree_on_which_files_parse(self):
        rng = random.Random(99)
        for seed in range(80):
            files = make_random(seed)
            w, root = tree(files)
            try:
                name = rng.choice(sorted(files))
                data = bytearray(files[name].encode('utf-8'))
                if data:
                    data[rng.randrange(len(data))] = rng.randrange(256)
                with open(os.path.join(root, *name.split('/')), 'wb') as f:
                    f.write(bytes(data))
                f_ = facts.read(root, ['.'], [], 5000000)
                parsed = reader.read(root)['parsed']
                bad = {e['path'] for e in f_['coverage']['parse_errors']}
                self.assertEqual(sorted(set(f_['files']) - bad), parsed, seed)
                self.assertEqual(len(f_['files']) - len(bad), len(parsed), (seed, name))
            finally:
                w.cleanup()


if __name__ == '__main__':
    unittest.main()
