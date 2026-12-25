"""
The groups of files that reach each other, and the counts of the edges. The groups are the strongly connected components of two or more files
(Tarjan, with an explicit stack and not by recursion, so that a chain of a hundred thousand files is read like a short one). The order of the
answer does not depend on the order of the input. MIT licence.
"""
from .report import key


def groups(nodes, edges):
    """
    The strongly connected components of two or more nodes of the graph, as a list of lists of nodes. Each list is sorted and the lists are
    sorted by their first node, in the order of `key`. An edge whose end is not in `nodes` is left out, and an edge from a node to itself joins nothing.
    """
    order = sorted(set(nodes), key=key)
    known = set(order)
    out = {n: [] for n in order}
    for a, b in edges:
        if a in known and b in known:
            out[a].append(b)
    for n in order:
        out[n] = sorted(set(out[n]), key=key)
    index, low, on_stack = {}, {}, set()
    stack, found = [], []
    counter = 0
    for start in order:
        if start in index:
            continue
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        work = [(start, iter(out[start]))]
        while work:
            node, it = work[-1]
            advanced = False
            for nxt in it:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(out[nxt])))
                    advanced = True
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    m = stack.pop()
                    on_stack.discard(m)
                    comp.append(m)
                    if m == node:
                        break
                if len(comp) > 1:
                    found.append(sorted(comp, key=key))
    found.sort(key=lambda c: key(c[0]))
    return found


def cyclic_edges(nodes, edges):
    """The edges of the graph whose two ends lie in the same group, sorted by (from, to). Also returns the groups."""
    comps = groups(nodes, edges)
    home = {}
    for i, comp in enumerate(comps):
        for n in comp:
            home[n] = i
    keep = sorted({(a, b) for a, b in edges if a != b and a in home and b in home and home[a] == home[b]},
                  key=lambda e: (key(e[0]), key(e[1])))
    return keep, comps


def fans(edges):
    """(fan_in, fan_out) of the edges: for each file that has any, the number of other files with an edge to it, and from it."""
    into, outof = {}, {}
    for a, b in edges:
        if a == b:
            continue
        into.setdefault(b, set()).add(a)
        outof.setdefault(a, set()).add(b)
    return {n: len(s) for n, s in into.items()}, {n: len(s) for n, s in outof.items()}
