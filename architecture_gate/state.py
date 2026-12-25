"""
What the gate measures of a tree that was read: the cyclic edges of files and of folders at module scope, the number of groups that deferred
imports add, the defs whose complexity is over the budget and the files that are hubs. Nothing here reads a file. MIT licence.
"""
from . import graph, rules


def folder_of(path, depth):
    """The folder of a file: the first `depth` parts of the folder that holds it, or None for a file that stands in fewer folders than that."""
    parts = path.split('/')[:-1]
    return '/'.join(parts[:depth]) if len(parts) >= depth else None


def folder_edges(edges, depth):
    """The edges between the folders of the files that the edges join, without an edge from a folder to itself and without a file that has no folder."""
    out = set()
    for a, b in edges:
        fa, fb = folder_of(a, depth), folder_of(b, depth)
        if fa is not None and fb is not None and fa != fb:
            out.add((fa, fb))
    return sorted(out)


def measure(facts, parameters):
    """The state of the tree, as a plain dictionary of the numbers that a baseline holds and a report compares."""
    files = facts['files']
    module_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.MODULE_SCOPE_KINDS)})
    deferred_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.DEFERRED_KINDS)})
    cyclic, comps = graph.cyclic_edges(files, module_edges)
    _, wide = graph.cyclic_edges(files, deferred_edges)
    depth = parameters['folder_depth']
    folders = sorted({folder_of(f, depth) for f in files} - {None})
    folder_cyclic, folder_comps = graph.cyclic_edges(folders, folder_edges(module_edges, depth))
    _, folder_wide = graph.cyclic_edges(folders, folder_edges(deferred_edges, depth))
    fan_in, fan_out = graph.fans([(a, b) for a, b, relation, _ in facts['edges'] if relation == 'explicit'])
    offenders = {}
    seen = {}
    for file, qualname, _, complexity in facts['functions']:
        place = seen[(file, qualname)] = seen.get((file, qualname), 0) + 1
        if complexity > parameters['max_complexity']:
            offenders[(file, qualname, place)] = complexity
    return {
        'cycles': cyclic,
        'groups': comps,
        'folder_cycles': folder_cyclic,
        'folder_groups': folder_comps,
        'deferred_groups': len(wide),
        'deferred_files': sum(len(g) for g in wide),
        'folder_deferred_groups': len(folder_wide),
        'folder_deferred_folders': sum(len(g) for g in folder_wide),
        'offenders': offenders,
        'fan_in': {f: n for f, n in fan_in.items() if n > parameters['max_fan_in']},
        'fan_out': {f: n for f, n in fan_out.items() if n > parameters['max_fan_out']},
        'files': len(files),
        'functions': len(facts['functions']),
        'module_scope_edges': len(module_edges),
    }


def summary(state, parameters):
    """The numbers of a state that a baseline writes down about itself."""
    return {
        'files': state['files'], 'functions': state['functions'], 'module_scope_edges': state['module_scope_edges'],
        'cycle_groups': len(state['groups']), 'cycle_files': sum(len(g) for g in state['groups']), 'cycle_edges': len(state['cycles']),
        'deferred_groups': state['deferred_groups'], 'deferred_files': state['deferred_files'],
        'folder_cycle_groups': len(state['folder_groups']), 'folder_cycle_folders': sum(len(g) for g in state['folder_groups']),
        'folder_cycle_edges': len(state['folder_cycles']), 'folder_deferred_groups': state['folder_deferred_groups'],
        'folder_deferred_folders': state['folder_deferred_folders'],
        'offenders': len(state['offenders']), 'excess': sum(c - parameters['max_complexity'] for c in state['offenders'].values()),
        'fan_in_hubs': len(state['fan_in']), 'fan_out_hubs': len(state['fan_out']),
    }
