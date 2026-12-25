"""The groups of files that reach each other and the counts of the edges, against a closure of the edges that shares no code with them. MIT licence."""
import random
import time
import unittest

from architecture_gate import graph

from tests import reader


def names(n):
    return ['f%03d.py' % i for i in range(n)]


class Groups(unittest.TestCase):
    def test_a_graph_without_edges_has_no_group(self):
        self.assertEqual(graph.groups(['a', 'b'], []), [])
        self.assertEqual(graph.groups([], []), [])

    def test_a_chain_has_no_group(self):
        self.assertEqual(graph.groups(['a', 'b', 'c'], [('a', 'b'), ('b', 'c')]), [])

    def test_two_files_that_import_each_other_are_one_group(self):
        self.assertEqual(graph.groups(['a', 'b'], [('a', 'b'), ('b', 'a')]), [['a', 'b']])

    def test_a_ring_of_three_is_one_group(self):
        self.assertEqual(graph.groups(['a', 'b', 'c'], [('a', 'b'), ('b', 'c'), ('c', 'a')]), [['a', 'b', 'c']])

    def test_a_file_that_leads_into_a_ring_but_is_not_reached_is_not_in_it(self):
        self.assertEqual(graph.groups(list('abcd'), [('a', 'b'), ('b', 'c'), ('c', 'a'), ('d', 'a')]), [['a', 'b', 'c']])

    def test_a_file_that_the_ring_leads_to_but_that_does_not_lead_back_is_not_in_it(self):
        self.assertEqual(graph.groups(list('abcd'), [('a', 'b'), ('b', 'c'), ('c', 'a'), ('a', 'd')]), [['a', 'b', 'c']])

    def test_two_rings_that_share_a_file_are_one_group(self):
        edges = [('a', 'b'), ('b', 'a'), ('a', 'c'), ('c', 'a')]
        self.assertEqual(graph.groups(list('abc'), edges), [['a', 'b', 'c']])

    def test_two_rings_joined_by_an_edge_in_one_direction_are_two_groups(self):
        edges = [('a', 'b'), ('b', 'a'), ('c', 'd'), ('d', 'c'), ('b', 'c')]
        self.assertEqual(graph.groups(list('abcd'), edges), [['a', 'b'], ['c', 'd']])

    def test_a_loop_of_one_file_is_not_a_group(self):
        self.assertEqual(graph.groups(['a'], [('a', 'a')]), [])
        self.assertEqual(graph.groups(['a', 'b'], [('a', 'a'), ('a', 'b')]), [])

    def test_an_edge_to_a_file_that_is_not_in_the_list_is_left_out(self):
        self.assertEqual(graph.groups(['a'], [('a', 'z'), ('z', 'a')]), [])

    def test_an_edge_that_is_given_twice_counts_once(self):
        self.assertEqual(graph.groups(['a', 'b'], [('a', 'b')] * 3 + [('b', 'a')] * 2), [['a', 'b']])

    def test_a_node_that_is_listed_twice_counts_once(self):
        self.assertEqual(graph.groups(['a', 'b', 'a'], [('a', 'b'), ('b', 'a')]), [['a', 'b']])

    def test_a_complete_graph_of_30_files_is_one_group(self):
        n = names(30)
        edges = [(a, b) for a in n for b in n if a != b]
        self.assertEqual(graph.groups(n, edges), [n])

    def test_the_groups_and_their_files_are_sorted_by_the_bytes_of_the_names(self):
        edges = [('b.py', 'a.py'), ('a.py', 'b.py'), ('z.py', 'y.py'), ('y.py', 'z.py'), ('\u00e9.py', 'z.py'), ('z.py', '\u00e9.py')]
        out = graph.groups(['b.py', 'a.py', 'z.py', 'y.py', '\u00e9.py'], edges)
        self.assertEqual(out, [['a.py', 'b.py'], ['y.py', 'z.py', '\u00e9.py']])

    def test_names_that_are_not_text_are_ordered_and_kept(self):
        odd = 'x\udcff.py'
        out = graph.groups([odd, 'a.py'], [(odd, 'a.py'), ('a.py', odd)])
        self.assertEqual(out, [['a.py', odd]])

    def test_a_chain_of_two_hundred_thousand_files_is_read_without_recursion(self):
        n = 200000
        nodes = list(range(n))
        names_ = ['f%06d' % i for i in nodes]
        edges = [(names_[i], names_[i + 1]) for i in range(n - 1)]
        start = time.perf_counter()
        self.assertEqual(graph.groups(names_, edges), [])
        edges.append((names_[-1], names_[0]))
        out = graph.groups(names_, edges)
        self.assertEqual((len(out), len(out[0])), (1, n))
        self.assertLess(time.perf_counter() - start, 30)

    def test_a_ring_of_one_hundred_thousand_files_is_one_group(self):
        n = 100000
        names_ = ['f%06d' % i for i in range(n)]
        edges = [(names_[i], names_[(i + 1) % n]) for i in range(n)]
        out = graph.groups(names_, edges)
        self.assertEqual((len(out), len(out[0])), (1, n))


class AgainstTheClosure(unittest.TestCase):
    """The groups of Tarjan against the groups that the closure of the edges gives, on random graphs of every density."""

    def check(self, seed):
        rng = random.Random(seed)
        n = rng.randint(1, 25)
        nodes = names(n)
        p = rng.choice([0.02, 0.05, 0.1, 0.2, 0.4])
        edges = [(a, b) for a in nodes for b in nodes if rng.random() < p]
        want_groups, want_edges = reader.cycles(nodes, edges)
        got_edges, got_groups = graph.cyclic_edges(nodes, edges)
        self.assertEqual(got_groups, want_groups, seed)
        self.assertEqual(got_edges, want_edges, seed)

    def test_four_hundred_random_graphs_give_the_groups_of_the_closure(self):
        for seed in range(400):
            self.check(seed)

    def test_every_graph_of_up_to_four_files_with_loops_gives_the_groups_of_the_closure(self):
        for n in range(1, 5):
            nodes = names(n)
            pairs = [(a, b) for a in nodes for b in nodes]
            for mask in range(1 << len(pairs)):
                edges = [pairs[i] for i in range(len(pairs)) if mask >> i & 1]
                want_groups, want_edges = reader.cycles(nodes, edges)
                got_edges, got_groups = graph.cyclic_edges(nodes, edges)
                self.assertEqual((got_groups, got_edges), (want_groups, want_edges), (n, mask))

    def test_three_thousand_graphs_of_five_to_nine_files_give_the_groups_of_the_closure(self):
        for seed in range(3000):
            rng = random.Random(70000 + seed)
            nodes = names(rng.randint(5, 9))
            p = rng.choice([0.1, 0.15, 0.2, 0.3, 0.45])
            edges = [(a, b) for a in nodes for b in nodes if rng.random() < p]
            want_groups, want_edges = reader.cycles(nodes, edges)
            got_edges, got_groups = graph.cyclic_edges(nodes, edges)
            self.assertEqual((got_groups, got_edges), (want_groups, want_edges), seed)

    def test_the_answer_does_not_depend_on_the_order_of_the_nodes_or_of_the_edges(self):
        for seed in range(60):
            rng = random.Random(1000 + seed)
            nodes = names(rng.randint(2, 20))
            edges = [(a, b) for a in nodes for b in nodes if rng.random() < 0.15]
            first = graph.cyclic_edges(nodes, edges)
            for k in range(4):
                shuffled_nodes, shuffled_edges = list(nodes), list(edges)
                rng.shuffle(shuffled_nodes)
                rng.shuffle(shuffled_edges)
                self.assertEqual(graph.cyclic_edges(shuffled_nodes, shuffled_edges), first)


class CyclicEdges(unittest.TestCase):
    def test_an_edge_between_two_groups_is_not_a_cyclic_edge(self):
        edges = [('a', 'b'), ('b', 'a'), ('c', 'd'), ('d', 'c'), ('b', 'c')]
        keep, comps = graph.cyclic_edges(list('abcd'), edges)
        self.assertEqual(keep, [('a', 'b'), ('b', 'a'), ('c', 'd'), ('d', 'c')])
        self.assertEqual(comps, [['a', 'b'], ['c', 'd']])

    def test_a_chord_inside_a_group_is_a_cyclic_edge(self):
        edges = [('a', 'b'), ('b', 'c'), ('c', 'a'), ('a', 'c')]
        keep, _ = graph.cyclic_edges(list('abc'), edges)
        self.assertEqual(keep, sorted(edges))

    def test_the_edges_are_sorted_by_both_ends(self):
        edges = [('b', 'a'), ('a', 'b')]
        self.assertEqual(graph.cyclic_edges(['a', 'b'], edges)[0], [('a', 'b'), ('b', 'a')])

    def test_a_cycle_that_the_old_graph_did_not_have_is_a_cyclic_edge_that_it_did_not_have(self):
        # the claim of the definition of a cyclic edge, tried on random pairs of graphs of at most seven files: a simple cycle of the new graph
        # that is not a cycle of the old graph (it has an edge that the old graph lacks) exists exactly when the new graph has a cyclic edge that
        # was not a cyclic edge of the old graph. Every simple cycle is listed by a search, which shares nothing with the groups.
        def simple_cycles(nodes, edges):
            adj = {}
            for a, b in set(edges):
                if a != b:
                    adj.setdefault(a, []).append(b)
            found = []

            def walk(path):
                for nxt in adj.get(path[-1], []):
                    if nxt == path[0]:
                        found.append(frozenset(zip(path, path[1:] + [path[0]])))
                    elif nxt not in path and nxt > path[0]:
                        walk(path + [nxt])
            for start in nodes:
                walk([start])
            return found
        both = 0
        for seed in range(500):
            rng = random.Random(5000 + seed)
            nodes = names(rng.randint(2, 7))
            old = [(a, b) for a in nodes for b in nodes if a != b and rng.random() < 0.2]
            new = [(a, b) for a in nodes for b in nodes if a != b and (((a, b) in old and rng.random() < 0.8) or rng.random() < 0.08)]
            old_cyc = set(graph.cyclic_edges(nodes, old)[0])
            new_cyc = set(graph.cyclic_edges(nodes, new)[0])
            old_edges = set(old)
            brand_new_cycle = any(not c <= old_edges for c in simple_cycles(nodes, new))
            self.assertEqual(brand_new_cycle, bool(new_cyc - old_cyc), seed)
            both += brand_new_cycle
        self.assertGreater(both, 40)


class Fans(unittest.TestCase):
    def test_fan_in_and_fan_out_count_the_other_files(self):
        edges = [('a', 'c'), ('b', 'c'), ('c', 'd'), ('a', 'd')]
        fin, fout = graph.fans(edges)
        self.assertEqual(fin, {'c': 2, 'd': 2})
        self.assertEqual(fout, {'a': 2, 'b': 1, 'c': 1})

    def test_an_edge_that_is_given_twice_counts_once(self):
        fin, fout = graph.fans([('a', 'b'), ('a', 'b')])
        self.assertEqual((fin, fout), ({'b': 1}, {'a': 1}))

    def test_a_loop_counts_for_nothing(self):
        self.assertEqual(graph.fans([('a', 'a')]), ({}, {}))

    def test_no_edges_no_counts(self):
        self.assertEqual(graph.fans([]), ({}, {}))


if __name__ == '__main__':
    unittest.main()
