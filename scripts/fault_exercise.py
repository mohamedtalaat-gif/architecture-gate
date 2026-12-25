"""
Puts one fault at a time into a copy of the package and runs the tests on the copy. A fault that the tests do not catch (the run of the tests ends
with status 0) is reported as SURVIVED, and each of them is either caught by a test that I add or written down below, with the reason and the test that
holds the reason, as a change that no run of the tool can show. The faults are changes that I made by hand in one place each, of the kind that a slip in
the source would be: a limit one more, a comparison turned round, a name taken from the other end, a step left out. Each copy writes its own hash of
the rules and its own golden files from the changed code before the tests run, so that a stored value that no longer matches is not counted as a catch.

    python scripts/fault_exercise.py --check             looks that every place is found exactly once
    python scripts/fault_exercise.py RESULT.json [N ...] runs all faults, or the numbered ones, and writes the verdicts to RESULT.json

At most three copies run at once. The tests of the budgets and of the README are left out of the copy: the first depend on the speed of the machine while
copies run at once, and the second compares the README with the text that it was made from. MIT licence.
"""
import collections
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEFT_OUT = ('test_budget.py', 'test_readme.py', 'test_faults.py')
WORKERS = 3
# The test files that are quick run first, so that a fault that they see ends the run of its copy early. The others follow in the order of their names.
FIRST = ('test_state', 'test_graph', 'test_baseline', 'test_check', 'test_cli', 'test_reference', 'test_pins', 'test_invariance', 'test_cross_check', 'test_fuzz',
         'test_hostile', 'test_outputs', 'test_text')

# (file of the package, the text to change, the text to put in its place, what the fault is)
F = [
    # rules.py: the limits and the defaults
    ('rules.py', "    'max_source_roots': 8,", "    'max_source_roots': 9,", 'one source root more than the limit'),
    ('rules.py', "    'max_excludes': 64,", "    'max_excludes': 65,", 'one pattern more than the limit'),
    ('rules.py', "    'max_pattern_length': 200,", "    'max_pattern_length': 201,", 'a pattern one character longer than the limit'),
    ('rules.py', "    'min_file_bytes': 1000,", "    'min_file_bytes': 999,", 'a limit on the size of a file of 999 bytes'),
    ('rules.py', "    'max_file_bytes': 50000000,", "    'max_file_bytes': 50000001,", 'a limit on the size of a file one byte over the largest'),
    ('rules.py', "    'min_complexity': 1,", "    'min_complexity': 0,", 'a complexity budget of 0'),
    ('rules.py', "    'max_complexity_value': 1000,", "    'max_complexity_value': 1001,", 'a complexity budget of 1001'),
    ('rules.py', "    'min_fan': 1,", "    'min_fan': 0,", 'a hub limit of 0'),
    ('rules.py', "    'max_fan_value': 10000,", "    'max_fan_value': 10001,", 'a hub limit of 10001'),
    ('rules.py', "    'max_baseline_bytes': 20000000,", "    'max_baseline_bytes': 20000001,", 'a baseline one byte larger than the limit'),
    ('rules.py', "    'max_rows': 200000,", "    'max_rows': 200001,", 'one row more than the limit'),
    ('rules.py', "    'max_string': 4096,", "    'max_string': 4097,", 'a text one character longer than the limit'),
    ('rules.py', "    'max_json_depth': 8,", "    'max_json_depth': 9,", 'a baseline nested one level deeper'),
    ('rules.py', "    'max_int': 1000000000,", "    'max_int': 1000000001,", 'a whole number one more than the limit'),
    ('rules.py', "    'max_bytes': 5000000,", "    'max_bytes': 5000001,", 'a default size limit of a file one byte more'),
    ('rules.py', "    'max_complexity': 15,", "    'max_complexity': 16,", 'a default complexity budget of 16'),
    ('rules.py', "    'max_fan_in': 20,", "    'max_fan_in': 21,", 'a default fan-in limit of 21'),
    ('rules.py', "    'max_fan_out': 20,", "    'max_fan_out': 21,", 'a default fan-out limit of 21'),
    ('rules.py', "    'source_roots': ['.'],", "    'source_roots': ['src'],", 'a default source root of src'),
    ('rules.py', "MODULE_SCOPE_KINDS = ('module', 'conditional')", "MODULE_SCOPE_KINDS = ('module',)", 'a conditional import is not at module scope'),
    ('rules.py', "MODULE_SCOPE_KINDS = ('module', 'conditional')", "MODULE_SCOPE_KINDS = ('module', 'conditional', 'deferred')", 'a deferred import is at module scope'),
    ('rules.py', "DEFERRED_KINDS = ('module', 'conditional', 'deferred')", "DEFERRED_KINDS = ('module', 'conditional')", 'deferred imports are not counted with the deferred'),
    ('rules.py', "DEFERRED_KINDS = ('module', 'conditional', 'deferred')", "DEFERRED_KINDS = ('module', 'conditional', 'deferred', 'type-only')",
     'imports under TYPE_CHECKING are counted with the deferred'),
    ('rules.py', "VERSION = '1.0.0'", "VERSION = '1.0.1'", 'the version of the tool is 1.0.1'),
    ('rules.py', "TOOL = 'architecture-gate'", "TOOL = 'architecture_gate'", 'the name of the tool is written with an underscore'),
    ('rules.py', "CODE_FACTS = {'version': '1.0.1',", "CODE_FACTS = {'version': '1.0.0',", 'code-facts 1.0.0 is the one that is needed'),
    ('rules.py', "BASELINE_FORMAT = 'architecture-baseline/1'", "BASELINE_FORMAT = 'architecture-baseline/2'", 'the baseline format is 2'),
    ('rules.py', "REPORT_FORMAT = 'architecture-gate-report/1'", "REPORT_FORMAT = 'architecture-gate-report/2'", 'the report format is 2'),
    ('rules.py', "VERDICTS = ('passed', 'incomplete', 'failed')", "VERDICTS = ('passed', 'failed', 'incomplete')", 'the verdicts in another order'),
    ('rules.py', "CHECKS = ('cycles', 'folder-cycles', 'complexity', 'fan-in', 'fan-out')", "CHECKS = ('cycles', 'complexity', 'folder-cycles', 'fan-in', 'fan-out')", 'the checks in another order'),
    ('rules.py', "UNRESOLVED_IMPORTS = ('relative-beyond-top', 'dynamic-argument')", "UNRESOLVED_IMPORTS = ('relative-beyond-top',)", 'a dynamic import is not a skip'),
    ('rules.py', "UNRESOLVED_IMPORTS = ('relative-beyond-top', 'dynamic-argument')", "UNRESOLVED_IMPORTS = ('dynamic-argument',)", 'an import above the top is not a skip'),
    ('rules.py', "    {'id': 'n10', 'item': 'files that are not .py, such as notebooks, stubs and code that a build step writes',\n     'status': 'not read'},\n", "", 'the last line of the not-checked list is missing'),
    # errors.py and report.py
    ('errors.py', "        if code not in rules.CODES:", "        if code not in rules.CODES and False:", 'a code that is not in the closed list is accepted'),
    ('report.py', "json.dumps(obj, sort_keys=True,", "json.dumps(obj, sort_keys=False,", 'the keys of the hashed bytes are not sorted'),
    ('report.py', "separators=(',', ':'), ensure_ascii=True).encode('ascii')", "separators=(', ', ': '), ensure_ascii=True).encode('ascii')", 'spaces in the hashed bytes'),
    ('report.py', "separators=(',', ':'), ensure_ascii=True).encode('ascii')", "separators=(',', ':'), ensure_ascii=False).encode('utf-8')", 'the hashed bytes are not ASCII'),
    ('report.py', "'quantity': rules.QUANTITY, ", "", 'the definitions are not part of the hash of the rules'),
    ('report.py', "'code_facts': rules.CODE_FACTS, ", "", 'the version of code-facts is not part of the hash of the rules'),
    ('report.py', "'baseline_format': rules.BASELINE_FORMAT,\n", "\n", 'the baseline format is not part of the hash of the rules'),
    ('report.py', "'defaults': rules.DEFAULTS, ", "", 'the defaults are not part of the hash of the rules'),
    ('report.py', "'limits': rules.LIMITS, ", "", 'the limits are not part of the hash of the rules'),
    ('report.py', "'not_checked': rules.NOT_CHECKED, ", "", 'the not-checked list is not part of the hash of the rules'),
    ('report.py', "'codes': rules.CODES,", "'codes': list(rules.CODES),", 'the sentences of the codes are not part of the hash of the rules'),
    ('report.py', "'module_scope_kinds': list(rules.MODULE_SCOPE_KINDS),", "", 'the kinds at module scope are not part of the hash of the rules'),
    ('report.py', "    return '%d %s' % (n, word if n == 1 else many or word + 's')", "    return '%d %s' % (n, word if n <= 1 else many or word + 's')", 'zero is written in the singular'),
    ('report.py', "    return '%d %s' % (n, word if n == 1 else many or word + 's')", "    return '%d %s' % (n, word if n == 1 else word)", 'the plural is the singular'),
    ('report.py', "    return text.encode('utf-8', 'surrogateescape')", "    return text.encode('utf-8', 'replace')", 'a name that is not text is ordered as a question mark'),
    ('report.py', "    return text.encode('utf-8', 'surrogateescape')", "    return text.encode('utf-16', 'surrogatepass')", 'names are ordered by their UTF-16 bytes'),
    # graph.py
    ('graph.py', '        if a in known and b in known:', '        if a in known or b in known:', 'an edge to a file that is not in the list is kept'),
    ('graph.py', '        if a in known and b in known:', '        if b in known:', 'an edge from a file that is not in the list is kept'),
    ('graph.py', '                    low[node] = min(low[node], index[nxt])', '                    low[node] = min(low[node], low[nxt])', 'the low link is taken from the low link of the neighbour'),
    ('graph.py', '                if nxt in on_stack:\n', '                if nxt in index:\n', 'a finished component lowers the link'),
    ('graph.py', '                    low[node] = min(low[node], index[nxt])', '                    low[node] = min(low[node], index[nxt] + 1)', 'the low link of a node is one too high'),
    ('graph.py', '                    low[node] = min(low[node], index[nxt])', '                    low[node] = max(low[node], index[nxt])', 'the low link is raised and not lowered'),
    ('graph.py', "            if low[node] == index[node]:", "            if low[node] <= index[node] and False:", 'no component is ever closed'),
    ('graph.py', '                low[parent] = min(low[parent], low[node])', '                low[parent] = max(low[parent], low[node])', 'the low link of the parent is raised'),
    ('graph.py', "                if len(comp) > 1:", "                if len(comp) >= 1:", 'a file alone is a group'),
    ('graph.py', "                if len(comp) > 1:", "                if len(comp) > 2:", 'two files are not a group'),
    ('graph.py', "                    found.append(sorted(comp, key=key))", "                    found.append(comp)", 'the files of a group are not sorted'),
    ('graph.py', "    found.sort(key=lambda c: key(c[0]))", "    found.reverse()", 'the groups are not sorted by their first file'),
    ('graph.py', "        counter += 1\n        stack.append(start)", "        stack.append(start)", 'the counter does not move at a start'),
    ('graph.py', "                    counter += 1\n                    stack.append(nxt)", "                    stack.append(nxt)", 'the counter does not move at a neighbour'),
    ('graph.py', "    order = sorted(set(nodes), key=key)", "    order = sorted(nodes, key=key)", 'a file that is listed twice is visited twice'),
    ('graph.py', "        out[n] = sorted(set(out[n]), key=key)", "        out[n] = sorted(out[n], key=key)", 'an edge that is given twice is followed twice'),
    ('graph.py', "    for n in order:\n        out[n] = sorted", "    for n in order[1:]:\n        out[n] = sorted", 'the neighbours of the first file are not sorted'),
    ('graph.py', "    keep = sorted({(a, b) for a, b in edges if a != b and a in home and b in home and home[a] == home[b]},", "    keep = sorted({(a, b) for a, b in edges if a in home and b in home and home[a] == home[b]},", 'a file joined to itself is a cyclic edge'),
    ('graph.py', "    keep = sorted({(a, b) for a, b in edges if a != b and a in home and b in home and home[a] == home[b]},", "    keep = sorted({(a, b) for a, b in edges if a != b and a in home and b in home},", 'an edge between two groups is a cyclic edge'),
    ('graph.py', "    keep = sorted({(a, b) for a, b in edges if a != b and a in home and b in home and home[a] == home[b]},", "    keep = sorted({(a, b) for a, b in edges if a != b and (a in home or b in home) and home.get(a) == home.get(b)},", 'an edge with one end in a group and one in none is a cyclic edge'),
    ('graph.py', "                  key=lambda e: (key(e[0]), key(e[1])))", "                  key=lambda e: (key(e[1]), key(e[0])))", 'the cyclic edges are sorted by their second file'),
    ('graph.py', "    for i, comp in enumerate(comps):\n        for n in comp:\n            home[n] = i", "    for i, comp in enumerate(comps):\n        for n in comp:\n            home[n] = 0", 'every group has the same number'),
    ('graph.py', "        if a == b:\n            continue\n        into.setdefault(b, set()).add(a)", "        into.setdefault(b, set()).add(a)", 'a file that imports itself counts as an importer'),
    ('graph.py', "        outof.setdefault(a, set()).add(b)", "        outof.setdefault(a, set()).add(a)", 'the fan-out counts the file itself'),
    ('graph.py', "        into.setdefault(b, set()).add(a)", "        into.setdefault(b, []).append(a)", 'the fan-in counts an importer once for each edge'),
    ('graph.py', "    return {n: len(s) for n, s in into.items()}, {n: len(s) for n, s in outof.items()}", "    return {n: len(s) for n, s in outof.items()}, {n: len(s) for n, s in into.items()}", 'the fan-in and the fan-out are swapped'),
    ('graph.py', "    return {n: len(s) for n, s in into.items()}, {n: len(s) for n, s in outof.items()}", "    return {n: len(s) + 1 for n, s in into.items()}, {n: len(s) for n, s in outof.items()}", 'the fan-in is one too many'),
    ('graph.py', "    return {n: len(s) for n, s in into.items()}, {n: len(s) for n, s in outof.items()}", "    return {n: len(s) for n, s in into.items()}, {n: len(s) - 1 for n, s in outof.items()}", 'the fan-out is one too few'),
    # options.py
    ('options.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:", "    if not isinstance(value, int) or not low <= value <= high:", 'True is a whole number'),
    ('options.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:", "    if isinstance(value, bool) or not isinstance(value, int) or not low < value <= high:", 'the lowest value is refused'),
    ('options.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:", "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value < high:", 'the highest value is refused'),
    ('options.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:", "    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:", 'a number with a point is a whole number'),
    ('options.py', "        if value is not None and not isinstance(value, (list, tuple)):", "        if False:", 'a text is taken for a list of source roots'),
    ('options.py', "    if len(roots) > lim['max_source_roots'] or len(patterns) > lim['max_excludes']:", "    if len(roots) >= lim['max_source_roots'] or len(patterns) > lim['max_excludes']:", 'the greatest number of source roots is refused'),
    ('options.py', "    if len(roots) > lim['max_source_roots'] or len(patterns) > lim['max_excludes']:", "    if len(roots) > lim['max_source_roots'] or len(patterns) >= lim['max_excludes']:", 'the greatest number of patterns is refused'),
    ('options.py', "    if len(roots) > lim['max_source_roots'] or len(patterns) > lim['max_excludes']:", "    if len(roots) > lim['max_source_roots']:", 'any number of patterns is accepted'),
    ('options.py', "    if len(roots) > lim['max_source_roots'] or len(patterns) > lim['max_excludes']:", "    if len(patterns) > lim['max_excludes']:", 'any number of source roots is accepted'),
    ('options.py', "    if not roots:\n        raise", "    if False:\n        raise", 'no source root at all is accepted'),
    ('options.py', "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", "        if not isinstance(r, str) or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", 'an empty source root is accepted'),
    ('options.py', "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", "        if not isinstance(r, str) or r == '' or len(r) >= lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", 'the longest source root is refused'),
    ('options.py', "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", 'a source root with a zero byte is accepted'),
    ('options.py', "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or r.startswith(('/', '\\\\')):", 'a source root with a drive letter is accepted'),
    ('options.py', "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/', '\\\\')):", "        if not isinstance(r, str) or r == '' or len(r) > lim['max_string'] or '\\x00' in r or _DRIVE.match(r) or r.startswith(('/',)):", 'a source root that starts with a backslash is accepted'),
    ('options.py', "        parts = [p for p in r.replace('\\\\', '/').split('/') if p not in ('', '.')]", "        parts = [p for p in r.split('/') if p not in ('', '.')]", 'a backslash does not separate the parts of a source root'),
    ('options.py', "        parts = [p for p in r.replace('\\\\', '/').split('/') if p not in ('', '.')]", "        parts = [p for p in r.replace('\\\\', '/').split('/') if p != '']", 'a point is a part of a source root'),
    ('options.py', "        parts = [p for p in r.replace('\\\\', '/').split('/') if p not in ('', '.')]", "        parts = [p for p in r.replace('\\\\', '/').split('/') if p != '.']", 'an empty part is a part of a source root'),
    ('options.py', "        if '..' in parts:", "        if False:", 'a source root may leave the root'),
    ('options.py', "        norm = '/'.join(parts) or '.'", "        norm = '/'.join(parts) or ''", 'the root itself is written as nothing'),
    ('options.py', "        if norm not in clean:\n            clean.append(norm)", "        clean.append(norm)", 'a source root that is given twice is kept twice'),
    ('options.py', "        if not isinstance(p, str) or p == '' or len(p) > lim['max_pattern_length'] or '\\x00' in p:", "        if not isinstance(p, str) or len(p) > lim['max_pattern_length'] or '\\x00' in p:", 'an empty pattern is accepted'),
    ('options.py', "        if not isinstance(p, str) or p == '' or len(p) > lim['max_pattern_length'] or '\\x00' in p:", "        if not isinstance(p, str) or p == '' or len(p) >= lim['max_pattern_length'] or '\\x00' in p:", 'the longest pattern is refused'),
    ('options.py', "        if not isinstance(p, str) or p == '' or len(p) > lim['max_pattern_length'] or '\\x00' in p:", "        if not isinstance(p, str) or p == '' or len(p) > lim['max_pattern_length']:", 'a pattern with a zero byte is accepted'),
    ('options.py', "        'exclude': sorted(set(patterns)),", "        'exclude': sorted(patterns),", 'a pattern that is given twice is kept twice'),
    ('options.py', "        'exclude': sorted(set(patterns)),", "        'exclude': list(patterns),", 'the patterns are kept in the order given'),
    ('options.py', "        'max_bytes': _int(dflt['max_bytes'] if max_bytes is None else max_bytes, 'max_bytes', lim['min_file_bytes'], lim['max_file_bytes']),", "        'max_bytes': _int(dflt['max_bytes'] if max_bytes is None else max_bytes, 'max_bytes', lim['min_file_bytes'], lim['max_file_bytes'] // 2),", 'the largest file size is refused'),
    ('options.py', "        'max_bytes': _int(dflt['max_bytes'] if max_bytes is None else max_bytes, 'max_bytes', lim['min_file_bytes'], lim['max_file_bytes']),", "        'max_bytes': _int(dflt['max_bytes'] if max_bytes is None else max_bytes, 'max_bytes', 0, lim['max_file_bytes']),", 'a file size limit of 0 is accepted'),
    ('options.py', "                               lim['min_complexity'], lim['max_complexity_value']),", "                               lim['min_complexity'], lim['max_complexity_value'] - 1),", 'the highest complexity budget is refused'),
    ('options.py', "        'max_fan_in': _int(dflt['max_fan_in'] if max_fan_in is None else max_fan_in, 'max_fan_in', lim['min_fan'], lim['max_fan_value']),", "        'max_fan_in': _int(dflt['max_fan_in'] if max_fan_in is None else max_fan_in, 'max_fan_in', lim['min_fan'], lim['max_fan_value'] - 1),", 'the highest fan-in limit is refused'),
    ('options.py', "        'max_fan_out': _int(dflt['max_fan_out'] if max_fan_out is None else max_fan_out, 'max_fan_out', lim['min_fan'], lim['max_fan_value']),", "        'max_fan_out': _int(dflt['max_fan_out'] if max_fan_out is None else max_fan_out, 'max_fan_out', lim['min_fan'] + 1, lim['max_fan_value']),", 'the lowest fan-out limit is refused'),
    ('options.py', "        'max_complexity': _int(dflt['max_complexity'] if max_complexity is None else max_complexity, 'max_complexity',", "        'max_complexity': _int(dflt['max_complexity'] if not max_complexity else max_complexity, 'max_complexity',", 'a complexity budget of 0 is the default'),
    ('options.py', "        'max_bytes': _int(dflt['max_bytes'] if max_bytes is None else max_bytes,", "        'max_bytes': _int(dflt['max_bytes'] if not max_bytes else max_bytes,", 'a file size limit of 0 is the default'),
    # state.py
    ('state.py', "    module_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.MODULE_SCOPE_KINDS)})", "    module_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.DEFERRED_KINDS)})", 'the module-scope edges are those with deferred imports'),
    ('state.py', "    deferred_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.DEFERRED_KINDS)})", "    deferred_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.MODULE_SCOPE_KINDS)})", 'the deferred cycles are those at module scope'),
    ('state.py', "    deferred_edges = sorted({(a, b) for a, b, _, kinds in facts['edges'] if set(kinds) & set(rules.DEFERRED_KINDS)})", "    deferred_edges = module_edges", 'the deferred edges are the module-scope edges'),
    ('state.py', "set(kinds) & set(rules.MODULE_SCOPE_KINDS)})\n    deferred_edges", "set(kinds) == set(rules.MODULE_SCOPE_KINDS)})\n    deferred_edges", 'an edge made by both kinds at once is the only one at module scope'),
    ('state.py', "set(kinds) & set(rules.MODULE_SCOPE_KINDS)})\n    deferred_edges", "set(kinds) <= set(rules.MODULE_SCOPE_KINDS)})\n    deferred_edges", 'an edge made by a deferred import as well is not at module scope'),
    ('state.py', "if relation == 'explicit'])", "if relation != 'explicit'])", 'the fans count the implicit edges and not the explicit'),
    ('state.py', "    fan_in, fan_out = graph.fans([(a, b) for a, b, relation, _ in facts['edges'] if relation == 'explicit'])", "    fan_in, fan_out = graph.fans([(a, b) for a, b, relation, _ in facts['edges']])", 'the fans count the implicit edges too'),
    ('state.py', "    fan_in, fan_out = graph.fans([(a, b) for a, b, relation, _ in facts['edges'] if relation == 'explicit'])", "    fan_in, fan_out = graph.fans([(a, b) for a, b, relation, kinds in facts['edges'] if relation == 'explicit' and 'module' in kinds])", 'the fans count only the edges of plain imports'),
    ('state.py', "        place = seen[(file, qualname)] = seen.get((file, qualname), 0) + 1", "        place = seen[(file, qualname)] = seen.get((file, qualname), 1) + 1", 'the first def of a name is number two'),
    ('state.py', "        place = seen[(file, qualname)] = seen.get((file, qualname), 0) + 1", "        place = seen[(file, qualname)] = seen.get((file, qualname), 0) + 2", 'the defs of one name are counted by twos'),
    ('state.py', "        place = seen[(file, qualname)] = seen.get((file, qualname), 0) + 1", "        place = seen[qualname] = seen.get(qualname, 0) + 1", 'the place of a def is counted over all files'),
    ('state.py', "        if complexity > parameters['max_complexity']:", "        if complexity >= parameters['max_complexity']:", 'a def exactly at the budget is over it'),
    ('state.py', "        if complexity > parameters['max_complexity']:", "        if complexity > parameters['max_complexity'] + 1:", 'a def one over the budget is not over it'),
    ('state.py', "        'fan_in': {f: n for f, n in fan_in.items() if n > parameters['max_fan_in']},", "        'fan_in': {f: n for f, n in fan_in.items() if n >= parameters['max_fan_in']},", 'a file exactly at the fan-in limit is a hub'),
    ('state.py', "        'fan_in': {f: n for f, n in fan_in.items() if n > parameters['max_fan_in']},", "        'fan_in': {f: n for f, n in fan_in.items() if n > parameters['max_fan_out']},", 'the fan-in is held to the fan-out limit'),
    ('state.py', "        'fan_out': {f: n for f, n in fan_out.items() if n > parameters['max_fan_out']},", "        'fan_out': {f: n for f, n in fan_out.items() if n >= parameters['max_fan_out']},", 'a file exactly at the fan-out limit is a hub'),
    ('state.py', "        'fan_out': {f: n for f, n in fan_out.items() if n > parameters['max_fan_out']},", "        'fan_out': {f: n for f, n in fan_out.items() if n > parameters['max_fan_in']},", 'the fan-out is held to the fan-in limit'),
    ('state.py', "        'files': len(files),", "        'files': len(files) + 1,", 'one file too many is counted'),
    ('state.py', "        'functions': len(facts['functions']),", "        'functions': len(facts['functions']) - 1,", 'one def too few is counted'),
    ('state.py', "        'module_scope_edges': len(module_edges),", "        'module_scope_edges': len(deferred_edges),", 'the module-scope edges are counted with the deferred'),
    ('state.py', "        'deferred_files': sum(len(g) for g in wide),", "        'deferred_files': len(wide),", 'the files of the deferred groups are counted as groups'),
    ('state.py', "        'cycle_groups': len(state['groups']), 'cycle_files': sum(len(g) for g in state['groups']), 'cycle_edges': len(state['cycles']),", "        'cycle_groups': len(state['groups']), 'cycle_files': len(state['groups']), 'cycle_edges': len(state['cycles']),", 'the files of the groups are counted as groups'),
    ('state.py', "        'cycle_groups': len(state['groups']), 'cycle_files': sum(len(g) for g in state['groups']), 'cycle_edges': len(state['cycles']),", "        'cycle_groups': len(state['groups']), 'cycle_files': sum(len(g) for g in state['groups']), 'cycle_edges': len(state['groups']),", 'the cyclic edges are counted as groups'),
    ('state.py', "'excess': sum(c - parameters['max_complexity'] for c in state['offenders'].values()),", "'excess': sum(c for c in state['offenders'].values()),", 'the excess is the whole complexity'),
    ('state.py', "'excess': sum(c - parameters['max_complexity'] for c in state['offenders'].values()),", "'excess': sum(c - parameters['max_complexity'] + 1 for c in state['offenders'].values()),", 'the excess is one more for each def'),
    ('state.py', "        'fan_in_hubs': len(state['fan_in']), 'fan_out_hubs': len(state['fan_out']),", "        'fan_in_hubs': len(state['fan_out']), 'fan_out_hubs': len(state['fan_in']),", 'the hubs of the two kinds are swapped in the summary'),
    # compare.py
    ('compare.py', "        if edge in after and edge not in before:", "        if edge in after:", 'a cyclic edge that was there is new'),
    ('compare.py', "        elif edge in before and edge not in after:", "        elif edge in before:", 'a cyclic edge that is still there is gone'),
    ('compare.py', '    before, after = set(base), set(now)', '    before, after = set(now), set(base)', 'the baseline and the tree are swapped for the cyclic edges'),
    ('compare.py', "    for edge in sorted(before | after, key=lambda e: (key(e[0]), key(e[1]))):", "    for edge in sorted(before | after, key=lambda e: (key(e[1]), key(e[0]))):", 'the rows of the cycles are sorted by the second file'),
    ('compare.py', "        was, is_ = base.get(name), now.get(name)", "        was, is_ = now.get(name), base.get(name)", 'the baseline and the tree are swapped for the rest'),
    ('compare.py', "        elif is_ > was:", "        elif is_ >= was:", 'a value that is the same is worse'),
    ('compare.py', "        elif is_ < was:", "        elif is_ <= was:", 'a value that is the same is better'),
    ('compare.py', "        elif is_ > was:\n            change = 'worse'\n        elif is_ < was:\n            change = 'better'", "        elif is_ > was:\n            change = 'better'\n        elif is_ < was:\n            change = 'worse'", 'worse and better are swapped'),
    ('compare.py', "        elif is_ is None:\n            change = 'gone'", "        elif is_ is None:\n            continue", 'a def that is gone is not reported'),
    ('compare.py', "    for name in sorted(set(base) | set(now), key=", "    for name in sorted(set(now), key=", 'a def or a file that is gone is not looked at'),
    ('compare.py', "    for name in sorted(set(base) | set(now), key=", "    for name in sorted(set(base), key=", 'a def or a file that is new is not looked at'),
    ('compare.py', "FAILING = ('new', 'worse')", "FAILING = ('new',)", 'a worse value does not fail'),
    ('compare.py', "FAILING = ('new', 'worse')", "FAILING = ('worse',)", 'a new value does not fail'),
    ('compare.py', "FAILING = ('new', 'worse')", "FAILING = ('new', 'worse', 'gone')", 'a value that is gone fails'),
    ('compare.py', "FAILING = ('new', 'worse')", "FAILING = ('new', 'worse', 'better')", 'a value that is better fails'),
    ('compare.py', "    return 'passed' if complete else 'incomplete'", "    return 'passed'", 'a tree that was not read completely passes'),
    ('compare.py', "    return 'passed' if complete else 'incomplete'", "    return 'incomplete'", 'a tree that was read completely is incomplete'),
    ('compare.py', "    if failures(rows):\n        return 'failed'", "    if failures(rows) and complete:\n        return 'failed'", 'a failure is not reported when something was skipped'),
    ('compare.py', "    return [r for r in rows if r['change'] in FAILING]", "    return [r for r in rows if r['change'] in FAILING and r['check'] != 'fan-out']", 'a hub of fan-out does not fail'),
    ('compare.py', "    return [r for r in rows if r['change'] in FAILING]", "    return [r for r in rows if r['change'] in FAILING and r['check'] != 'fan-in']", 'a hub of fan-in does not fail'),
    ('compare.py', "    return [r for r in rows if r['change'] in FAILING]", "    return [r for r in rows if r['change'] in FAILING and r['check'] != 'complexity']", 'a def over the budget does not fail'),
    ('compare.py', "    return [r for r in rows if r['change'] in FAILING]", "    return [r for r in rows if r['change'] in FAILING and r['check'] != 'cycles']", 'a cycle does not fail'),
    ('compare.py', "    rows.extend(_rows_of('fan-in', base['fan_in'], now['fan_in'], hub_row))", "    rows.extend(_rows_of('fan-in', base['fan_in'], now['fan_out'], hub_row))", 'the fan-in is compared with the fan-out'),
    ('compare.py', "    rows.extend(_rows_of('fan-out', base['fan_out'], now['fan_out'], hub_row))", "    rows.extend(_rows_of('fan-out', base['fan_in'], now['fan_out'], hub_row))", 'the fan-out is compared with the baseline fan-in'),
    ('compare.py', "    rows.extend(_rows_of('complexity', base['offenders'], now['offenders'], complexity_row))", "    rows.extend(_rows_of('complexity', now['offenders'], now['offenders'], complexity_row))", 'the offenders are compared with themselves'),
    ('compare.py', "        return {'check': check, 'change': change, 'file': name[0], 'qualname': name[1], 'nth': name[2], 'was': was, 'now': is_}", "        return {'check': check, 'change': change, 'file': name[0], 'qualname': name[1], 'nth': name[2], 'was': is_, 'now': was}", 'the old and the new complexity are swapped in a row'),
    # facts.py
    ('facts.py', "        raise Refusal('code-facts-missing')", "        raise", 'a missing code-facts is not refused'),
    ('facts.py', "    if found != rules.CODE_FACTS:", "    if found['version'] != rules.CODE_FACTS['version']:", 'the rules of code-facts are not compared'),
    ('facts.py', "    if found != rules.CODE_FACTS:", "    if found['rules_sha256'] != rules.CODE_FACTS['rules_sha256']:", 'the version of code-facts is not compared'),
    ('facts.py', "rules_match=found['rules_sha256'] == rules.CODE_FACTS['rules_sha256'])", "rules_match=found['rules_sha256'] != rules.CODE_FACTS['rules_sha256'])", 'the refusal says the rules match when they do not'),
    ('facts.py', "exclude=list(exclude), max_bytes=max_bytes, calls='none')", "exclude=list(exclude), max_bytes=max_bytes, calls='all')", 'the calls are worked out as well'),
    ('facts.py', "        raise Refusal(e.code, **e.detail)", "        raise Refusal('bad-option')", 'every refusal of code-facts is a bad option'),
    ('facts.py', "        if reason is None:\n            inside += 1", "        if reason is None:\n            outside += 1", 'an import in the tree is counted as outside'),
    ('facts.py', "        elif reason == 'not-in-tree':\n            outside += 1", "        elif reason == 'not-in-tree':\n            inside += 1", 'an import outside the tree is counted as inside'),
    ('facts.py', "        elif reason == 'not-in-tree':\n            outside += 1", "        elif reason == 'not-in-tree':\n            unresolved.append({'file': row['file'], 'line': row['line'], 'reason': reason})", 'an import outside the tree is a skip'),
    ('facts.py', "    unresolved.sort(key=lambda u: (key(u['file']), u['line'], u['reason']))", "    unresolved.sort(key=lambda u: (u['line'], key(u['file']), u['reason']))", 'the imports that are not turned into edges are sorted by line first'),
    ('facts.py', "        'files': sorted((r['path'] for r in report['files']), key=key),", "        'files': [r['path'] for r in report['files']],", 'the files are not sorted'),
    ('facts.py', "tuple(sorted(e['kinds']))) for e in report['edges']),", "tuple(sorted(e['kinds'])[:1])) for e in report['edges']),", 'only the first kind of an edge is kept'),
    ('facts.py', "((e['from'], e['to'], e['relation'], tuple(", "((e['from'], e['to'], 'explicit', tuple(", 'every edge is explicit'),
    ('facts.py', "    return not c['skipped'] and not c['parse_errors'] and not c['unresolved_imports']", "    return not c['parse_errors'] and not c['unresolved_imports']", 'a skipped file does not make the tree incomplete'),
    ('facts.py', "    return not c['skipped'] and not c['parse_errors'] and not c['unresolved_imports']", "    return not c['skipped'] and not c['unresolved_imports']", 'a file that does not parse does not make the tree incomplete'),
    ('facts.py', "    return not c['skipped'] and not c['parse_errors'] and not c['unresolved_imports']", "    return not c['skipped'] and not c['parse_errors']", 'an import that is not an edge does not make the tree incomplete'),
    ('facts.py', "            'grammar': coverage['grammar'], 'read': coverage['read'], 'parsed': coverage['parsed'],", "            'grammar': coverage['grammar'], 'read': coverage['read'], 'parsed': coverage['read'],", 'every file that was read is said to have parsed'),
    ('facts.py', "            'imports': {'in_tree': inside, 'outside_tree': outside, 'unresolved': len(unresolved)},", "            'imports': {'in_tree': inside, 'outside_tree': outside, 'unresolved': 0},", 'the imports that are not edges are not counted'),
    ('facts.py', "        'input_sha256': report['provenance']['input_sha256'],", "        'input_sha256': report['provenance']['rules_sha256'],", 'the hash of the rules of code-facts is given as the hash of the input'),
    # gate.py
    ('gate.py', "    if (b'\\x00' if isinstance(text, bytes) else '\\x00') in text:", "    if False:", 'a path with a null byte is passed on'),
    ('gate.py', "    except TypeError:\n        raise Refusal(code, file=_name(path), problem='not a path')", "    except TypeError:\n        return path", 'a path that is not a path is passed on'),
    ('gate.py', "    if not stat.S_ISREG(st.st_mode):\n        raise Refusal('baseline-missing', file=_name(path))", "    if False:\n        raise Refusal('baseline-missing', file=_name(path))", 'a folder is read as a baseline'),
    ('gate.py', "    if st.st_size > rules.LIMITS['max_baseline_bytes']:", "    if st.st_size >= rules.LIMITS['max_baseline_bytes']:", 'a baseline of exactly the limit is too large'),
    ('gate.py', "    if st.st_size > rules.LIMITS['max_baseline_bytes']:", "    if False:", 'the size of a baseline file is not looked at'),
    ('gate.py', "            data = f.read(rules.LIMITS['max_baseline_bytes'] + 1)", "            data = f.read(rules.LIMITS['max_baseline_bytes'])", 'a baseline that grew after it was measured is cut to the limit'),
    ('gate.py', "    except OSError:\n        raise Refusal('baseline-unreadable', file=_name(path))", "    except OSError:\n        raise Refusal('baseline-missing', file=_name(path))", 'a baseline that cannot be read is called missing'),
    ('gate.py', "    if out_path is not None and _same_file(out_path, baseline_path):", "    if out_path is not None and _same_file(out_path, baseline_path) and False:", 'the report may be written over the baseline'),
    ('gate.py', "        return os.path.realpath(a) == os.path.realpath(b)", "        return os.path.abspath(a) == os.path.abspath(b)", 'a link to the baseline is not the baseline'),
    ('gate.py', "    params = base['provenance']['parameters']\n    facts = facts_module.read(root,", "    params = options.normalize()\n    facts = facts_module.read(root,", 'the check reads the tree with the defaults and not with the parameters of the baseline'),
    ('gate.py', "    rows = compare.compare(baseline_module.state_of(base), now)\n    complete", "    rows = compare.compare(now, baseline_module.state_of(base))\n    complete", 'the tree and the baseline are swapped in the check'),
    ('gate.py', "    complete = facts_module.is_complete(facts)\n    failing = compare.failures(rows)", "    complete = True\n    failing = compare.failures(rows)", 'the check always says that the tree was complete'),
    ('gate.py', "'input_sha256': facts['input_sha256'],\n                       'baseline_sha256': base['content_sha256'], 'parameters': params},", "'input_sha256': base['provenance']['input_sha256'],\n                       'baseline_sha256': base['content_sha256'], 'parameters': params},", 'the report carries the hash of the input of the baseline'),
    ('gate.py', "'baseline_sha256': base['content_sha256'], 'parameters': params},", "'baseline_sha256': __import__('hashlib').sha256(data).hexdigest(), 'parameters': params},", 'the report carries the hash of the bytes of the baseline'),
    ('gate.py', "'rules_sha256': rules_sha256(), 'code_facts_version': facts['code_facts']['version'],", "'rules_sha256': base['provenance']['rules_sha256'], 'code_facts_version': facts['code_facts']['version'],", 'the report carries the hash of the rules of the baseline'),
    ('gate.py', "        'summary': dict(state_module.summary(now, params), failing=len(failing), changes=len(rows)),", "        'summary': dict(state_module.summary(now, params), failing=len(rows), changes=len(rows)),", 'every change is counted as failing'),
    ('gate.py', "        'summary': dict(state_module.summary(now, params), failing=len(failing), changes=len(rows)),", "        'summary': dict(state_module.summary(now, params), failing=len(failing), changes=len(failing)),", 'only the failing changes are counted as changes'),
    ('gate.py', "        'baseline': base['summary'],", "        'baseline': state_module.summary(now, params),", 'the report shows the numbers of the tree as those of the baseline'),
    ('gate.py', '    fresh = [0] * len(groups)', '    fresh = [1] * len(groups)', 'every group has one new edge more'),
    ('gate.py', "        fresh[i] += 1 if e in new else 0", "        fresh[i] += 1", 'every cyclic edge is new'),
    ('gate.py', '        counts[i] += 1\n', '        counts[i] += 0\n', 'the cyclic edges of a group are not counted'),
    ('gate.py', "        i = home[e[0]]", "        i = home[e[1]] if False else 0", 'every cyclic edge belongs to the first group'),
    ('gate.py', "    if os.path.lexists(out):\n        if not replace:", "    if os.path.exists(out):\n        if not replace:", 'a dangling link is not a file that exists'),
    ('gate.py', "        if not replace:\n            raise Refusal('baseline-exists', file=_name(out))", "        if False:\n            raise Refusal('baseline-exists', file=_name(out))", 'a baseline is written over without the word'),
    ('gate.py', "        if os.path.islink(out) or not os.path.isfile(out):", "        if not os.path.isfile(out):", 'a link is replaced'),
    ('gate.py', "        if os.path.islink(out) or not os.path.isfile(out):", "        if os.path.islink(out):", 'a folder is replaced'),
    ('gate.py', "            old = f.read(rules.LIMITS['max_baseline_bytes'] + 1)", "            old = f.read(100)", 'the old baseline is read only in part'),
    ('gate.py', "        if not (isinstance(doc, dict) and doc.get('tool') == rules.TOOL and str(doc.get('format', '')).startswith('architecture-baseline/')):", "        if not (isinstance(doc, dict) and str(doc.get('format', '')).startswith('architecture-baseline/')):", 'a file of another tool with the same format name is replaced'),
    ('gate.py', "        if not (isinstance(doc, dict) and doc.get('tool') == rules.TOOL and str(doc.get('format', '')).startswith('architecture-baseline/')):", "        if not (isinstance(doc, dict) and doc.get('tool') == rules.TOOL):", 'a file of this tool of another format is replaced'),
    ('gate.py', "        if not (isinstance(doc, dict) and doc.get('tool') == rules.TOOL and str(doc.get('format', '')).startswith('architecture-baseline/')):", "        if False:", 'any file is replaced'),
    ('gate.py', "        except (ValueError, RecursionError):\n            doc = None", "        except ValueError:\n            doc = None", 'a file too deep to be read stops the run'),
    ('gate.py', "    if not os.path.isdir(folder):\n        raise Refusal('output-unwritable'", "    if False:\n        raise Refusal('output-unwritable'", 'a folder that is not there is not looked at'),
    ('gate.py', "    if not facts_module.is_complete(facts):\n        raise Refusal('incomplete-input'", "    if False:\n        raise Refusal('incomplete-input'", 'a baseline is made of a tree that was not read completely'),
    ('gate.py', "    return {'skipped': len(c['skipped']), 'not_parsed': len(c['parse_errors']), 'unresolved_imports': len(c['unresolved_imports']),\n            'first': first[:5]}", "    return {'skipped': len(c['skipped']), 'not_parsed': len(c['parse_errors']), 'unresolved_imports': len(c['unresolved_imports']),\n            'first': first[:1]}", 'the refusal names one file and not five'),
    ('gate.py', "            if before['provenance']['parameters'] != params:", "            if before['provenance']['parameters'] == params:", 'baselines with the same parameters are not compared'),
    ('gate.py', "                replaced['rows'] = compare.compare(baseline_module.state_of(before), now)", "                replaced['rows'] = compare.compare(now, baseline_module.state_of(before))", 'the old baseline and the tree are swapped when a baseline is replaced'),
    ('gate.py', "        replaced['why'] = e.code", "        replaced['why'] = 'baseline-altered'", 'every old baseline that cannot be read is called altered'),
    ('gate.py', "        with open(path, 'xb') as f:", "        with open(path, 'wb') as f:", 'a new baseline is written over a file that appeared meanwhile'),
    ('gate.py', "    except FileExistsError:\n        raise Refusal('baseline-exists', file=_name(path))", "    except FileExistsError:\n        raise Refusal('output-unwritable', file=_name(path))", 'a file that exists is called unwritable'),
    ('gate.py', "        os.replace(tmp, path)\n        tmp = None", "        os.replace(tmp, path)", 'the temporary file is deleted after it was moved'),
    ('gate.py', "        fd, tmp = tempfile.mkstemp(prefix='.architecture-gate-', dir=folder)", "        fd, tmp = tempfile.mkstemp(prefix='.architecture-gate-')", 'the temporary file is made in another folder'),
    ('gate.py', "        'written': {'sha256': body['content_sha256'], 'bytes': len(data)}, 'replaced': replaced,", "        'written': {'sha256': __import__('hashlib').sha256(data).hexdigest(), 'bytes': len(data)}, 'replaced': replaced,", 'the hash that is said to be written is the hash of the bytes'),
    ('gate.py', "'written': {'sha256': body['content_sha256'], 'bytes': len(data)},", "'written': {'sha256': body['content_sha256'], 'bytes': len(data) - 1},", 'the size that is said to be written is one byte short'),
    ('gate.py', "    if out_path is not None:\n        write_file(out_path, canonical(report) + b'\\n')", "    if out_path is not None:\n        write_file(out_path, canonical(report))", 'the report file has no line break at its end'),
    ('gate.py', "    root = _path(root, 'root-missing')\n    out = _path(out, 'output-unwritable')", "    out = _path(out, 'output-unwritable')", 'a root with a null byte is passed on by the baseline command'),
    # baseline.py
    ('baseline.py', "_HEX = re.compile(r'\\A[0-9a-f]{64}\\Z')", "_HEX = re.compile(r'\\A[0-9a-f]{63}\\Z')", 'a hash of 63 characters'),
    ('baseline.py', "_HEX = re.compile(r'\\A[0-9a-f]{64}\\Z')", "_HEX = re.compile(r'\\A[0-9a-fA-F]{64}\\Z')", 'a hash in capital letters'),
    ('baseline.py', "_HEX = re.compile(r'\\A[0-9a-f]{64}\\Z')", "_HEX = re.compile(r'^[0-9a-f]{64}$')", 'a hash with a line break at its end'),
    ('baseline.py', "_VERSION = re.compile(r'\\A[0-9A-Za-z.+-]{1,32}\\Z')", "_VERSION = re.compile(r'\\A[0-9A-Za-z.+-]{1,33}\\Z')", 'a version of 33 characters'),
    ('baseline.py', "_VERSION = re.compile(r'\\A[0-9A-Za-z.+-]{1,32}\\Z')", "_VERSION = re.compile(r'\\A[0-9A-Za-z.+-]{0,32}\\Z')", 'an empty version'),
    ('baseline.py', "_VERSION = re.compile(r'\\A[0-9A-Za-z.+-]{1,32}\\Z')", "_VERSION = re.compile(r'\\A[0-9A-Za-z.+ -]{1,32}\\Z')", 'a version with a space in it'),
    ('baseline.py', "TOP_KEYS = ('content_sha256', 'cycles', 'fan_in', 'fan_out', 'folder_cycles', 'format', 'offenders', 'provenance', 'summary', 'tool')", "TOP_KEYS = ('content_sha256', 'cycles', 'fan_in', 'fan_out', 'folder_cycles', 'format', 'offenders', 'provenance', 'summary')", 'the name of the tool is not a key of a baseline'),
    ('baseline.py', "PROVENANCE_KEYS = ('code_facts_rules_sha256', 'code_facts_version', 'input_sha256', 'parameters', 'rules_sha256', 'tool_version')", "PROVENANCE_KEYS = ('code_facts_rules_sha256', 'code_facts_version', 'input_sha256', 'parameters', 'rules_sha256')", 'the version of the tool is not a key of the provenance'),
    ('baseline.py', "        'tool': rules.TOOL,\n        'provenance'", "        'tool': 'code-facts',\n        'provenance'", 'a baseline carries the name of another tool'),
    ('baseline.py', "'code_facts_rules_sha256': cf['rules_sha256'], 'input_sha256': facts['input_sha256'], 'parameters': parameters},", "'code_facts_rules_sha256': cf['rules_sha256'], 'input_sha256': facts['input_sha256'], 'parameters': dict(parameters, max_bytes=1000)},", 'the parameters in a baseline are not those of the run'),
    ('baseline.py', "        'cycles': [[a, b] for a, b in state['cycles']],", "        'cycles': [[b, a] for a, b in state['cycles']],", 'the cyclic edges are written the other way round'),
    ('baseline.py', "                      for (f, q, n), c in sorted(state['offenders'].items(), key=lambda kv: (key(kv[0][0]), key(kv[0][1]), kv[0][2]))],", "                      for (f, q, n), c in sorted(state['offenders'].items(), key=lambda kv: (key(kv[0][0]), kv[0][2], key(kv[0][1])))],", 'the offenders are sorted by their place before their name'),
    ('baseline.py', "        'fan_in': [{'count': n, 'file': f} for f, n in sorted(state['fan_in'].items(), key=lambda kv: key(kv[0]))],", "        'fan_in': [{'count': n, 'file': f} for f, n in sorted(state['fan_in'].items(), key=lambda kv: kv[1])],", 'the hubs are sorted by their count'),
    ('baseline.py', "        if len(body[name]) > rules.LIMITS['max_rows']:", "        if len(body[name]) >= rules.LIMITS['max_rows']:", 'a list of exactly the limit of rows is too long'),
    ('baseline.py', "    if len(data) > rules.LIMITS['max_baseline_bytes']:\n        raise Refusal('baseline-too-large', bytes=len(data), limit=rules.LIMITS['max_baseline_bytes'])\n    return body", "    if len(data) >= rules.LIMITS['max_baseline_bytes']:\n        raise Refusal('baseline-too-large', bytes=len(data), limit=rules.LIMITS['max_baseline_bytes'])\n    return body", 'a baseline of exactly the limit in bytes is too large'),
    ('baseline.py', "    body['content_sha256'] = sha256_hex(canonical(body))\n    data = dumps(body)", "    body['content_sha256'] = sha256_hex(canonical(body)[:-1])\n    data = dumps(body)", 'the hash leaves out the last byte'),
    ('baseline.py', "        return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True)", "        return json.dumps(o, sort_keys=False, separators=(',', ':'), ensure_ascii=True)", 'the keys of a row are not sorted in the file'),
    ('baseline.py', "        return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True)", "        return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=False)", 'the file is not ASCII'),
    ('baseline.py', "        return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True)", "        return json.dumps(o, sort_keys=True, separators=(', ', ': '), ensure_ascii=True)", 'spaces in the rows of the file'),
    ('baseline.py', "    names = sorted(body)\n", "    names = list(body)\n", 'the keys of the file are in the order that they were made'),
    ('baseline.py', "        if isinstance(value, list) and value:\n", "        if isinstance(value, list):\n", 'an empty list is written over three lines'),
    ('baseline.py', "        comma = ',' if i < len(names) - 1 else ''", "        comma = ','", 'a comma after the last key'),
    ('baseline.py', "                lines.append(' %s%s' % (compact(row), ',' if j < len(value) - 1 else ''))", "                lines.append(' %s,' % compact(row))", 'a comma after the last row'),
    ('baseline.py', "    return ('\\n'.join(lines) + '\\n').encode('ascii')", "    return '\\n'.join(lines).encode('ascii')", 'the file has no line break at its end'),
    ('baseline.py', "        if k in out:\n            raise _Repeated(k)", "        if False:\n            raise _Repeated(k)", 'a key that is given twice is read'),
    ('baseline.py', "    raise ValueError('constant %s' % name)", "    return 0", 'NaN and Infinity are read as zero'),
    ('baseline.py', "    raise ValueError('a number that is not an integer')", "    return int(float(text))", 'a number with a point is read as a whole number'),
    ('baseline.py', "    if missing:\n        raise _bad(where, 'the key %s is missing' % missing[0])", "    if False:\n        raise _bad(where, 'the key %s is missing' % missing[0])", 'a key that is missing is accepted'),
    ('baseline.py', "    if extra:\n        raise _bad(where, 'the key %s is not known' % extra[0][:80])", "    if False:\n        raise _bad(where, 'the key %s is not known' % extra[0][:80])", 'a key that is not known is accepted'),
    ('baseline.py', "    if not isinstance(value, dict):\n        raise _bad(where, 'an object is needed')", "    if not isinstance(value, (dict, list)):\n        raise _bad(where, 'an object is needed')", 'a list is taken for an object'),
    ('baseline.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:\n        raise _bad(where, 'an integer", "    if not isinstance(value, int) or not low <= value <= high:\n        raise _bad(where, 'an integer", 'True is a whole number in a baseline'),
    ('baseline.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:\n        raise _bad(where, 'an integer", "    if isinstance(value, bool) or not isinstance(value, int) or not low < value <= high:\n        raise _bad(where, 'an integer", 'the lowest whole number is refused in a baseline'),
    ('baseline.py', "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:\n        raise _bad(where, 'an integer", "    if isinstance(value, bool) or not isinstance(value, int) or not low <= value < high:\n        raise _bad(where, 'an integer", 'the highest whole number is refused in a baseline'),
    ('baseline.py', "    if not isinstance(value, str) or not 1 <= len(value) <= rules.LIMITS['max_string'] or '\\x00' in value:", "    if not isinstance(value, str) or not 0 <= len(value) <= rules.LIMITS['max_string'] or '\\x00' in value:", 'an empty text is accepted in a baseline'),
    ('baseline.py', "    if not isinstance(value, str) or not 1 <= len(value) <= rules.LIMITS['max_string'] or '\\x00' in value:", "    if not isinstance(value, str) or not 1 <= len(value) < rules.LIMITS['max_string'] or '\\x00' in value:", 'the longest text is refused in a baseline'),
    ('baseline.py', "    if not isinstance(value, str) or not 1 <= len(value) <= rules.LIMITS['max_string'] or '\\x00' in value:", "    if not isinstance(value, str) or not 1 <= len(value) <= rules.LIMITS['max_string']:", 'a text with a zero byte is accepted in a baseline'),
    ('baseline.py', "    try:\n        key(value)\n    except UnicodeEncodeError:\n        raise _bad(where, 'a text that is not a file name')", "    try:\n        pass\n    except UnicodeEncodeError:\n        raise _bad(where, 'a text that is not a file name')", 'a text that cannot be ordered is accepted'),
    ('baseline.py', "    if value.startswith('/') or any(p in ('', '.', '..') for p in parts):", "    if any(p in ('', '.', '..') for p in parts[1:]):", 'a path that starts with a slash is accepted'),
    ('baseline.py', "    if value.startswith('/') or any(p in ('', '.', '..') for p in parts):", "    if value.startswith('/') or any(p in ('.', '..') for p in parts):", 'a path with an empty part is accepted'),
    ('baseline.py', "    if value.startswith('/') or any(p in ('', '.', '..') for p in parts):", "    if value.startswith('/') or any(p in ('', '..') for p in parts):", 'a path with a point as a part is accepted'),
    ('baseline.py', "    if value.startswith('/') or any(p in ('', '.', '..') for p in parts):", "    if value.startswith('/') or any(p in ('', '.') for p in parts):", 'a path with two points as a part is accepted'),
    ('baseline.py', "    if not isinstance(value, str) or not _HEX.match(value):", "    if not isinstance(value, str):", 'any text is a hash'),
    ('baseline.py', "    if not isinstance(value, list):\n        raise _bad(where, 'a list is needed')", "    if not isinstance(value, (list, dict)):\n        raise _bad(where, 'a list is needed')", 'an object is taken for a list'),
    ('baseline.py', "    if len(value) > rules.LIMITS['max_rows']:\n        raise _bad(where, 'more than %d rows'", "    if len(value) >= rules.LIMITS['max_rows']:\n        raise _bad(where, 'more than %d rows'", 'a list of exactly the limit of rows is refused when read'),
    ('baseline.py', "        if not keys[i - 1] < keys[i]:", "        if keys[i - 1] > keys[i]:", 'a row that is given twice is accepted'),
    ('baseline.py', "        if not keys[i - 1] < keys[i]:", "        if keys[i - 1] < keys[i]:", 'rows in order are refused'),
    ('baseline.py', "    for i in range(1, len(keys)):", "    for i in range(2, len(keys)):", 'the first two rows are not compared'),
    ('baseline.py', "            if depth > limit:\n                return True", "            if depth >= limit:\n                return True", 'nesting exactly as deep as the limit is refused'),
    ('baseline.py', "            if depth > limit:\n                return True", "            if depth > limit + 1:\n                return True", 'nesting one level deeper than the limit is accepted'),
    ('baseline.py', "        elif c in ']}':\n            depth -= 1", "        elif c in ']}':\n            pass", 'a bracket that closes does not lower the depth'),
    ('baseline.py', "_TOKENS = re.compile(r'\"[^\"\\\\]*(?:\\\\.[^\"\\\\]*)*\"|[\\[\\]{}]', re.DOTALL)", "_TOKENS = re.compile(r'[\\[\\]{}]', re.DOTALL)", 'brackets inside a string count as nesting'),
    ('baseline.py', "    if len(data) > rules.LIMITS['max_baseline_bytes']:\n        raise Refusal('baseline-too-large', bytes=len(data), limit=rules.LIMITS['max_baseline_bytes'])\n    try:", "    if len(data) > rules.LIMITS['max_baseline_bytes'] + 1:\n        raise Refusal('baseline-too-large', bytes=len(data), limit=rules.LIMITS['max_baseline_bytes'])\n    try:", 'a baseline one byte over the limit is read'),
    ('baseline.py', "        text = data.decode('utf-8')", "        text = data.decode('utf-8', 'replace')", 'bytes that are not UTF-8 are read as replacement characters'),
    ('baseline.py', "    if text.startswith('\\ufeff'):", "    if False:", 'a byte order mark is accepted'),
    ('baseline.py', "    except RecursionError:\n        raise Refusal('baseline-not-json', problem='nested too deep')", "    except RecursionError:\n        raise Refusal('baseline-format')", 'a file too deep for the reader is called another format'),
    ('baseline.py', "    if not isinstance(body, dict) or body.get('format') != rules.BASELINE_FORMAT:", "    if not isinstance(body, dict):", 'any format is read'),
    ('baseline.py', "    if body['tool'] != rules.TOOL:\n        raise _bad(", "    if False:\n        raise _bad(", 'a baseline of another tool is read'),
    ('baseline.py', "        if not isinstance(prov[name], str) or not _VERSION.match(prov[name]):", "        if not isinstance(prov[name], str):", 'any text is a version'),
    ('baseline.py', "    for name in ('tool_version', 'code_facts_version'):", "    for name in ('tool_version',):", 'the version of code-facts is not looked at'),
    ('baseline.py', "    for name in ('rules_sha256', 'code_facts_rules_sha256', 'input_sha256'):\n        _hex(", "    for name in ('rules_sha256', 'input_sha256'):\n        _hex(", 'the hash of the rules of code-facts is not looked at'),
    ('baseline.py', "    for name in ('rules_sha256', 'code_facts_rules_sha256', 'input_sha256'):\n        _hex(", "    for name in ('rules_sha256', 'code_facts_rules_sha256'):\n        _hex(", 'the hash of the input is not looked at'),
    ('baseline.py', "    if again != params:\n        raise _bad(", "    if False:\n        raise _bad(", 'parameters that are not in the form that is written are accepted'),
    ('baseline.py', "        _int(summ[name], 'summary.' + name, high=rules.LIMITS['max_int'] * 1000)", "        _int(summ[name], 'summary.' + name, high=rules.LIMITS['max_int'] * 1000 - 1)", 'the highest number of the summary is refused'),
    ('baseline.py', "        _int(summ[name], 'summary.' + name, high=rules.LIMITS['max_int'] * 1000)", "        _int(summ[name], 'summary.' + name, low=1, high=rules.LIMITS['max_int'] * 1000)", 'a summary number of 0 is refused'),
    ('baseline.py', "        if not isinstance(row, list) or len(row) != 2:", "        if not isinstance(row, list):", 'a cyclic edge may have any number of files'),
    ('baseline.py', "        if a == b:\n            raise _bad(where, 'a path is joined to itself')", "        if False:\n            raise _bad(where, 'a path is joined to itself')", 'a path joined to itself is read'),
    ('baseline.py', '    _in_order([(key(a), key(b)) for a, b in out], name)', '    _in_order([(key(a),) for a, b in out], name)', 'the cyclic edges are ordered by the first path only'),
    ('baseline.py', "    _in_order([(key(f), key(q), n) for f, q, n, _ in offenders], 'offenders')", "    _in_order([(key(f), key(q)) for f, q, n, _ in offenders], 'offenders')", 'the place of a def is not part of the order of the offenders'),
    ('baseline.py', "    _in_order([(key(f), key(q), n) for f, q, n, _ in offenders], 'offenders')", "    _in_order([(key(f), n, key(q)) for f, q, n, _ in offenders], 'offenders')", 'the offenders are ordered by place before name'),
    ('baseline.py', "_int(row['nth'], where + '.nth', 1),", "_int(row['nth'], where + '.nth', 0),", 'a place of 0 is accepted'),
    ('baseline.py', "_int(row['complexity'], where + '.complexity', params['max_complexity'] + 1)))", "_int(row['complexity'], where + '.complexity', params['max_complexity'])))", 'an offender that is not over the budget is accepted'),
    ('baseline.py', "_int(row['complexity'], where + '.complexity', params['max_complexity'] + 1)))", "_int(row['complexity'], where + '.complexity', params['max_complexity'] + 2)))", 'an offender one over the budget is refused'),
    ('baseline.py', "rows.append((_path(row['file'], where + '.file'), _int(row['count'], where + '.count', params['max_' + name] + 1)))", "rows.append((_path(row['file'], where + '.file'), _int(row['count'], where + '.count', params['max_' + name])))", 'a hub that is not over the limit is accepted'),
    ('baseline.py', "        _in_order([key(f) for f, _ in rows], name)", "        _in_order([key(f) for f, _ in rows[:1]], name)", 'the order of the hubs is not looked at'),
    ('baseline.py', "    _hex(body['content_sha256'], 'content_sha256')\n", "", 'the hash of the content is not looked at for its form'),
    ('baseline.py', "    if sha256_hex(canonical(without)) != body['content_sha256']:\n        raise Refusal('baseline-altered')", "    if False:\n        raise Refusal('baseline-altered')", 'a baseline that was altered is read'),
    ('baseline.py', "    without = {k: v for k, v in body.items() if k != 'content_sha256'}", "    without = {k: v for k, v in body.items() if k not in ('content_sha256', 'summary')}", 'the summary is not part of what the hash covers'),
    ('baseline.py', "    expected = {'tool_version': prov['tool_version'], 'rules_sha256': rules_sha256(), 'code_facts': rules.CODE_FACTS}\n    if prov['rules_sha256'] != expected['rules_sha256'] or {'version': prov['code_facts_version'], 'rules_sha256': prov['code_facts_rules_sha256']} != rules.CODE_FACTS:", "    expected = {'tool_version': prov['tool_version'], 'rules_sha256': rules_sha256(), 'code_facts': rules.CODE_FACTS}\n    if prov['rules_sha256'] != expected['rules_sha256']:", 'the version of code-facts of a baseline is not compared'),
    ('baseline.py', "    expected = {'tool_version': prov['tool_version'], 'rules_sha256': rules_sha256(), 'code_facts': rules.CODE_FACTS}\n    if prov['rules_sha256'] != expected['rules_sha256'] or {'version': prov['code_facts_version'], 'rules_sha256': prov['code_facts_rules_sha256']} != rules.CODE_FACTS:", "    expected = {'tool_version': prov['tool_version'], 'rules_sha256': rules_sha256(), 'code_facts': rules.CODE_FACTS}\n    if {'version': prov['code_facts_version'], 'rules_sha256': prov['code_facts_rules_sha256']} != rules.CODE_FACTS:", 'the rules of a baseline are not compared'),
    ('baseline.py', "rules_match=prov['rules_sha256'] == expected['rules_sha256'])", "rules_match=True)", 'the refusal always says that the rules match'),
    ('baseline.py', "    keep, comps = graph.cyclic_edges(nodes, edges)\n    if keep != edges:", "    keep, comps = graph.cyclic_edges(nodes, edges)\n    if False:", 'a cyclic edge that is on no cycle is accepted'),
    ('baseline.py', "'cycle_files': sum(len(c) for c in comps),\n", "'cycle_files': len(comps),\n", 'the files of the groups are not checked against the summary'),
    ('baseline.py', "'excess': sum(c - params['max_complexity'] for _, _, _, c in offenders),", "'excess': sum(c for _, _, _, c in offenders),", 'the excess is not checked against the summary'),
    ('baseline.py', "'fan_in_hubs': len(hubs['fan_in']), 'fan_out_hubs': len(hubs['fan_out'])}", "'fan_in_hubs': len(hubs['fan_in']), 'fan_out_hubs': len(hubs['fan_in'])}", 'the hubs of fan-out are not checked against the summary'),
    ('baseline.py', "    for name, value in own.items():\n        if summ[name] != value:", "    for name, value in list(own.items())[:1]:\n        if summ[name] != value:", 'only one number of the summary is checked'),
    ('baseline.py', "        'cycles': [tuple(row) for row in body['cycles']],", "        'cycles': [tuple(reversed(row)) for row in body['cycles']],", 'the cyclic edges of a baseline are read the other way round'),
    ('baseline.py', "        'offenders': {(r['file'], r['qualname'], r['nth']): r['complexity'] for r in body['offenders']},", "        'offenders': {(r['file'], r['qualname'], 1): r['complexity'] for r in body['offenders']},", 'the place of an offender is not read'),
    ('baseline.py', "        'fan_in': {r['file']: r['count'] for r in body['fan_in']},", "        'fan_in': {r['file']: r['count'] for r in body['fan_out']},", 'the hubs of fan-in are read from the fan-out'),
    # cli.py
    ('cli.py', "EXIT_OK, EXIT_INCOMPLETE, EXIT_USAGE, EXIT_FAILED = 0, 1, 2, 3", "EXIT_OK, EXIT_INCOMPLETE, EXIT_USAGE, EXIT_FAILED = 0, 1, 3, 2", 'the statuses 2 and 3 are swapped'),
    ('cli.py', "EXIT_OK, EXIT_INCOMPLETE, EXIT_USAGE, EXIT_FAILED = 0, 1, 2, 3", "EXIT_OK, EXIT_INCOMPLETE, EXIT_USAGE, EXIT_FAILED = 0, 3, 2, 1", 'the statuses 1 and 3 are swapped'),
    ('cli.py', "SHOWN = 20", "SHOWN = 21", 'twenty-one rows are listed'),
    ('cli.py', "        raise ValueError(message)", "        raise SystemExit(0)", 'a wrong command ends with status 0'),
    ('cli.py', "    return str(text).encode('ascii', 'backslashreplace').decode('ascii')", "    return str(text).encode('ascii', 'ignore').decode('ascii')", 'a character that is not ASCII is left out of the text'),
    ('cli.py', "    return str(text).encode('ascii', 'backslashreplace').decode('ascii')", "    return str(text)", 'a character that is not ASCII is printed as it is'),
    ('cli.py', "    err.write('%s: refused, %s: %s\\n' % (_safe(name), e.code, rules.CODES[e.code]))", "    err.write('%s: refused, %s\\n' % (_safe(name), e.code))", 'the sentence of the code is not printed'),
    ('cli.py', "    for k, v in sorted(e.detail.items()):", "    for k, v in list(e.detail.items())[:1]:", 'only one value of a refusal is printed'),
    ('cli.py', "        if isinstance(v, list):\n            for item in v:", "        if isinstance(v, list):\n            for item in v[:1]:", 'only one item of a list of a refusal is printed'),
    ('cli.py', "        if len(rows) > SHOWN:\n            out.write('  %s: %d more\\n' % (label, len(rows) - SHOWN))", "        if len(rows) >= SHOWN:\n            out.write('  %s: %d more\\n' % (label, len(rows) - SHOWN))", 'a line that says 0 more is printed'),
    ('cli.py', "            out.write('  %s: %d more\\n' % (label, len(rows) - SHOWN))", "            out.write('  %s: %d more\\n' % (label, len(rows)))", 'the number of rows that are not listed counts those that are'),
    ('cli.py', "    ex = {k: v for k, v in c['excluded'].items() if v}", "    ex = dict(c['excluded'])", 'rules that left out no file are listed'),
    ('cli.py', "        return '%s cyclic %s: %s -> %s' % (r['change'], 'edge' if r['check'] == 'cycles' else 'folder edge', _safe(r['from']), _safe(r['to']))", "        return '%s cyclic %s: %s -> %s' % (r['change'], 'edge' if r['check'] == 'cycles' else 'folder edge', _safe(r['to']), _safe(r['from']))", 'a cyclic edge is printed the other way round'),
    ('cli.py', "'' if r['nth'] == 1 else ' (number %d of that name)' % r['nth'])", "'' if r['nth'] != 1 else ' (number %d of that name)' % r['nth'])", 'the number of a def of one name is printed for the first'),
    ('cli.py', "            return 'gone from the offenders: %s (complexity %d in the baseline)' % (who, r['was'])", "            return 'gone from the offenders: %s (complexity %d in the baseline)' % (who, r['now'] or 0)", 'a def that is gone is printed with the wrong complexity'),
    ('cli.py', "    name = 'fan-in' if r['check'] == 'fan-in' else 'fan-out'", "    name = 'fan-out' if r['check'] == 'fan-in' else 'fan-in'", 'the kind of a hub is printed the other way round'),
    ('cli.py', "    worse = [x for x in r['changes'] if x['change'] in ('new', 'worse')]\n    other = [x for x in r['changes'] if x['change'] not in ('new', 'worse')]", "    worse = [x for x in r['changes'] if x['change'] in ('new', 'worse', 'gone')]\n    other = [x for x in r['changes'] if x['change'] not in ('new', 'worse', 'gone')]", 'a def that is gone is printed as worse'),
    ('cli.py', "    out.write('  worse: %d, better or gone: %d\\n' % (len(worse), len(other)))", "    out.write('  worse: %d, better or gone: %d\\n' % (len(other), len(worse)))", 'the two counts are swapped in the text'),
    ('cli.py', "    for label, rows in (('worse', worse), ('changed', other)):", "    for label, rows in (('changed', other),):", 'the rows that are worse are not listed'),
    ('cli.py', "        return {'passed': EXIT_OK, 'incomplete': EXIT_INCOMPLETE, 'failed': EXIT_FAILED}[r['verdict']]", "        return {'passed': EXIT_OK, 'incomplete': EXIT_FAILED, 'failed': EXIT_FAILED}[r['verdict']]", 'incomplete ends with the status of a failure'),
    ('cli.py', "        return {'passed': EXIT_OK, 'incomplete': EXIT_INCOMPLETE, 'failed': EXIT_FAILED}[r['verdict']]", "        return {'passed': EXIT_OK, 'incomplete': EXIT_OK, 'failed': EXIT_FAILED}[r['verdict']]", 'incomplete ends with status 0'),
    ('cli.py', "        return {'passed': EXIT_OK, 'incomplete': EXIT_INCOMPLETE, 'failed': EXIT_FAILED}[r['verdict']]", "        return {'passed': EXIT_OK, 'incomplete': EXIT_INCOMPLETE, 'failed': EXIT_INCOMPLETE}[r['verdict']]", 'a failure ends with the status of incomplete'),
    ('cli.py', "        except Refusal as e:\n            _refused(args.root, e, err)\n            return EXIT_USAGE\n        if args.json:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_check(", "        except Refusal as e:\n            _refused(args.root, e, err)\n            return EXIT_FAILED\n        if args.json:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_check(", 'a refusal of the check ends with status 3'),
    ('cli.py', "        except Refusal as e:\n            _refused(args.root, e, err)\n            return EXIT_USAGE\n        if args.json:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_baseline(", "        except Refusal as e:\n            _refused(args.root, e, err)\n            return EXIT_INCOMPLETE\n        if args.json:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_baseline(", 'a refusal of the baseline command ends with status 1'),
    ('cli.py', "            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_check(", "            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=False) + '\\n')\n        else:\n            _text_check(", 'the JSON of the check is not ASCII'),
    ('cli.py', "            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_baseline(", "            out.write(json.dumps(r, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_baseline(", 'the JSON of the baseline command is not sorted'),
    ('cli.py', "        return EXIT_OK\n    err.write('give a command: check or baseline\\n')", "        return EXIT_INCOMPLETE\n    err.write('give a command: check or baseline\\n')", 'a baseline that was written ends with status 1'),
    ('cli.py', "    err.write('give a command: check or baseline\\n')\n    return EXIT_USAGE", "    err.write('give a command: check or baseline\\n')\n    return EXIT_OK", 'no command ends with status 0'),
    ('cli.py', "        return 0 if e.code in (0, None) else EXIT_USAGE", "        return 0", 'a wrong option ends with status 0'),
    ('cli.py', "        out.write('%s %s\\n' % (rules.TOOL, rules.VERSION))\n        return EXIT_OK", "        out.write('%s %s\\n' % (rules.VERSION, rules.TOOL))\n        return EXIT_OK", 'the version is printed the other way round'),
    ('cli.py', "    c.add_argument('--baseline', required=True,", "    c.add_argument('--baseline', required=False,", 'the check may run without a baseline'),
    ('cli.py', "    b.add_argument('--out', required=True,", "    b.add_argument('--out', required=False,", 'the baseline command may run without a file'),
    ('cli.py', "    b.add_argument('--max-fan-in', type=int, default=None,", "    b.add_argument('--max-fan-in', type=float, default=None,", 'the fan-in limit may have a point'),
    ('cli.py', "    b.add_argument('--source-root', action='append', default=None,", "    b.add_argument('--source-root', action='store', default=None,", 'only one source root may be given'),
    ('cli.py', "    b.add_argument('--exclude', action='append', default=None,", "    b.add_argument('--exclude', action='store', default=None,", 'only one pattern may be given'),
    ('cli.py', "            r = gate.create(args.root, args.out, args.replace, source_roots=args.source_root,", "            r = gate.create(args.root, args.out, False, source_roots=args.source_root,", 'the word to replace is not passed on'),
    ('cli.py', 'max_fan_in=args.max_fan_in, max_fan_out=args.max_fan_out,\n                            folder_depth=args.folder_depth)', 'max_fan_in=args.max_fan_out, max_fan_out=args.max_fan_in,\n                            folder_depth=args.folder_depth)', 'the two hub limits are swapped'),
    ('cli.py', "            r = gate.check(args.root, args.baseline, args.out)", "            r = gate.check(args.root, args.baseline)", 'the report file is not written'),
    ('cli.py', "    for n in r['not_checked']:\n        out.write('  not checked: %s: %s\\n' % (n['item'], n['status']))\n\n\ndef _text_baseline", "    for n in r['not_checked'][:1]:\n        out.write('  not checked: %s: %s\\n' % (n['item'], n['status']))\n\n\ndef _text_baseline", 'only one line of the not-checked list is printed by the check'),
    ('cli.py', "    for n in r['not_checked']:\n        out.write('  not checked: %s: %s\\n' % (n['item'], n['status']))\n\n\ndef main", "    for n in r['not_checked'][:1]:\n        out.write('  not checked: %s: %s\\n' % (n['item'], n['status']))\n\n\ndef main", 'only one line of the not-checked list is printed by the baseline command'),
    ('cli.py', "    out.write('  input %s\\n  baseline %s\\n' % (r['provenance']['input_sha256'], r['provenance']['baseline_sha256']))", "    out.write('  input %s\\n  baseline %s\\n' % (r['provenance']['baseline_sha256'], r['provenance']['input_sha256']))", 'the two hashes are printed in the wrong places'),
    ('cli.py', "            worse = [x for x in rep['rows'] if x['change'] in ('new', 'worse')]", "            worse = [x for x in rep['rows'] if x['change'] in ('new',)]", 'a def that became worse is not listed as accepted'),
    ('cli.py', "                rep['why'], '' if rep['sha256'] is None else ', its hash was ' + rep['sha256']))", "                rep['why'], ''))", 'the hash of a baseline that was replaced is not printed'),
    # facts.py, state.py, compare.py, gate.py and cli.py: more places
    ('facts.py', "key=lambda u: (key(u['file']), u['line'], u['reason'])", "key=lambda u: (key(u['file']), u['reason'], u['line'])", 'the imports that are not turned into edges are sorted by reason before line'),
    ('facts.py', "key=lambda e: (key(e[0]), key(e[1]), e[2])),", "key=lambda e: (key(e[1]), key(e[0]), e[2])),", 'the edges are sorted by the file that they lead to'),
    ('facts.py', "                            key=lambda f: (key(f[0]), f[2], key(f[1]))),", "                            key=lambda f: (key(f[0]), key(f[1]), f[2])),", 'the defs of a file are sorted by name and not by line'),
    ('facts.py', "'skipped': sorted(coverage['skipped'], key=lambda e: key(e['path'])),", "'skipped': sorted(coverage['skipped'], key=lambda e: e['reason']),", 'the files that were skipped are sorted by their reason'),
    ('facts.py', "'parse_errors': sorted(coverage['parse_errors'], key=lambda e: key(e['path'])),", "'parse_errors': sorted(coverage['parse_errors'], key=lambda e: e['code']),", 'the files that did not parse are sorted by their code'),
    ('facts.py', "            unresolved.append({'file': row['file'], 'line': row['line'], 'reason': reason})", "            unresolved.append({'file': row['file'], 'line': row['line'] + 1, 'reason': reason})", 'the line of an import that is not an edge is one too many'),
    ('facts.py', "'excluded': dict(coverage['excluded']),", "'excluded': {},", 'what was left out by rule is not reported'),
    ('state.py', "        'groups': comps,", "        'groups': wide,", 'the groups at module scope are those with deferred imports'),
    ('state.py', "        'deferred_groups': len(wide),", "        'deferred_groups': len(comps),", 'the deferred groups are the groups at module scope'),
    ('state.py', "    files = facts['files']\n", "    files = sorted({f for e in facts['edges'] for f in e[:2]})\n", 'only the files that have an edge are files of the graph'),
    ('state.py', "        'offenders': len(state['offenders']), 'excess'", "        'offenders': len(state['fan_in']), 'excess'", 'the offenders are counted as the hubs of fan-in'),
    ('state.py', "'deferred_groups': state['deferred_groups'], 'deferred_files': state['deferred_files'],", "'deferred_groups': state['deferred_files'], 'deferred_files': state['deferred_groups'],", 'the deferred groups and files are swapped in the summary'),
    ('state.py', "        'fan_in': {f: n for f, n in fan_in.items() if n > parameters['max_fan_in']},", "        'fan_in': {f: n for f, n in fan_in.items() if n > parameters['max_fan_in'] + 1},", 'a hub of fan-in has to be two over the limit'),
    ('state.py', "        'fan_out': {f: n for f, n in fan_out.items() if n > parameters['max_fan_out']},", "        'fan_out': {f: n for f, n in fan_out.items() if n > parameters['max_fan_out'] + 1},", 'a hub of fan-out has to be two over the limit'),
    ('state.py', "            offenders[(file, qualname, place)] = complexity", "            offenders[(file, qualname, place)] = complexity - 1", 'the complexity of an offender is one too low'),
    ('compare.py', "        if edge in after and edge not in before:\n            change = 'new'", "        if edge in after and edge not in before:\n            change = 'gone'", 'a cyclic edge that is new is called gone'),
    ('compare.py', "        rows.append({'check': check, 'change': change, 'from': edge[0], 'to': edge[1]})", "        rows.append({'check': check, 'change': change, 'from': edge[1], 'to': edge[0]})", 'the ends of a cyclic edge are swapped in its row'),
    ('compare.py', "_rows_of('fan-in', base['fan_in'], now['fan_in'], hub_row)", "_rows_of('fan-out', base['fan_in'], now['fan_in'], hub_row)", 'the rows of fan-in are called fan-out'),
    ('compare.py', "'nth': name[2], 'was': was, 'now': is_}", "'nth': name[2] + 1, 'was': was, 'now': is_}", 'the place of a def is one more in its row'),
    ('compare.py', "        return {'check': check, 'change': change, 'file': name, 'was': was, 'now': is_}", "        return {'check': check, 'change': change, 'file': name, 'was': is_, 'now': was}", 'the numbers of a hub row are swapped'),
    ('compare.py', "'file': name[0], 'qualname': name[1], 'nth'", "'file': name[1], 'qualname': name[0], 'nth'", 'the file and the name of a def are swapped in its row'),
    ('gate.py', "    return os.path.basename(str(path))[:80]", "    return os.path.basename(str(path))[:79]", 'a file name of 80 characters is cut to 79'),
    ('gate.py', "    facts = facts_module.read(root, params['source_roots'], params['exclude'], params['max_bytes'])\n    now =", "    facts = facts_module.read(root, params['source_roots'], [], params['max_bytes'])\n    now =", 'the patterns of the baseline are not used by the check'),
    ('gate.py', "    facts = facts_module.read(root, params['source_roots'], params['exclude'], params['max_bytes'])\n    now =", "    facts = facts_module.read(root, params['source_roots'], params['exclude'], rules.DEFAULTS['max_bytes'])\n    now =", 'the size limit of the baseline is not used by the check'),
    ('gate.py', "    facts = facts_module.read(root, params['source_roots'], params['exclude'], params['max_bytes'])\n    now =", "    facts = facts_module.read(root, ['.'], params['exclude'], params['max_bytes'])\n    now =", 'the source roots of the baseline are not used by the check'),
    ('gate.py', "    new = {(r['from'], r['to']) for r in rows if r['check'] == check and r['change'] == 'new'}", "    new = {(r['from'], r['to']) for r in rows if r['check'] == check and r['change'] == 'gone'}", 'the new edges of a group are the edges that are gone'),
    ('gate.py', "    first += ['%s line %d: %s' % (u['file'], u['line'], u['reason']) for u in c['unresolved_imports']]", "    first += []", 'the imports that are not edges are not named in the refusal'),
    ('gate.py', "    first += ['%s: %s' % (e['path'], e['code']) for e in c['parse_errors']]", "    first += []", 'the files that did not parse are not named in the refusal'),
    ('gate.py', "    first = ['%s: %s' % (s['path'], s['reason']) for s in c['skipped']]", "    first = []", 'the files that were skipped are not named in the refusal'),
    ('gate.py', "    return {'skipped': len(c['skipped']), 'not_parsed': len(c['parse_errors']),", "    return {'skipped': len(c['parse_errors']), 'not_parsed': len(c['skipped']),", 'the numbers of skipped and not parsed files are swapped in the refusal'),
    ('cli.py', "        c['read'], c['parsed'], c['grammar'],", "        c['parsed'], c['read'], c['grammar'],", 'the numbers of files read and parsed are swapped'),
    ('cli.py', "        count(s['cycle_groups'], 'group'), count(s['cycle_files'], 'file'), count(s['cycle_edges'], 'cyclic edge'),\n        count(b['cycle_groups'], 'group'), count(b['cycle_files'], 'file'), count(b['cycle_edges'], 'cyclic edge')))", "        count(b['cycle_groups'], 'group'), count(b['cycle_files'], 'file'), count(b['cycle_edges'], 'cyclic edge'),\n        count(s['cycle_groups'], 'group'), count(s['cycle_files'], 'file'), count(s['cycle_edges'], 'cyclic edge')))", 'the tree and the baseline are swapped in the line of the cycles'),
    ('cli.py', "        count(s['deferred_groups'], 'group'), count(s['deferred_files'], 'file'), count(b['deferred_groups'], 'group'), count(b['deferred_files'], 'file'),", "        count(b['deferred_groups'], 'group'), count(b['deferred_files'], 'file'), count(s['deferred_groups'], 'group'), count(s['deferred_files'], 'file'),", 'the tree and the baseline are swapped in the line of the deferred cycles'),
    ('cli.py', "        p['max_complexity'], count(s['offenders'], 'def'), s['excess'], count(b['offenders'], 'def'), b['excess']))", "        p['max_complexity'], count(b['offenders'], 'def'), b['excess'], count(s['offenders'], 'def'), s['excess']))", 'the tree and the baseline are swapped in the line of complexity'),
    ('cli.py', "        p['max_fan_in'], count(s['fan_in_hubs'], 'file'), count(b['fan_in_hubs'], 'file'),\n        p['max_fan_out'], count(s['fan_out_hubs'], 'file'), count(b['fan_out_hubs'], 'file')))", "        p['max_fan_in'], count(b['fan_in_hubs'], 'file'), count(s['fan_in_hubs'], 'file'),\n        p['max_fan_out'], count(b['fan_out_hubs'], 'file'), count(s['fan_out_hubs'], 'file')))", 'the tree and the baseline are swapped in the line of the hubs'),
    ('cli.py', "        return '%s offender: %s, complexity %d%s' % (r['change'], who, r['now'], was)", "        return '%s offender: %s, complexity %d%s' % (r['change'], who, r['was'] or 0, was)", 'the old complexity is printed for an offender'),
    ('cli.py', "    return '%s %s hub: %s, %d%s' % (r['change'], name, _safe(r['file']), r['now'], was)", "    return '%s %s hub: %s, %d%s' % (r['change'], name, _safe(r['file']), r['was'] or 0, was)", 'the old count is printed for a hub'),
    ('cli.py', "        if len(rows) > SHOWN:\n            out.write('  %s: %d more\\n' % (label, len(rows) - SHOWN))", "        if len(rows) > SHOWN + 1:\n            out.write('  %s: %d more\\n' % (label, len(rows) - SHOWN))", 'twenty-one rows of skipped files are not announced'),
    ('cli.py', "        for x in rows[:SHOWN]:\n            out.write('    %s: %s\\n' % (label, _row_text(x)))", "        for x in rows[:SHOWN - 1]:\n            out.write('    %s: %s\\n' % (label, _row_text(x)))", 'one row of the changes is left out of the list'),
    ('cli.py', "            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_check(", "            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True))\n        else:\n            _text_check(", 'the JSON of the check has no line break at its end'),
    ('cli.py', "        if args.json:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_check(", "        if False:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_check(", 'the check never prints JSON'),
    ('cli.py', "        if args.json:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_baseline(", "        if False:\n            out.write(json.dumps(r, sort_keys=True, indent=2, ensure_ascii=True) + '\\n')\n        else:\n            _text_baseline(", 'the baseline command never prints JSON'),
    ('cli.py', "    out.write('%s: baseline written to %s\\n' % (_safe(name), _safe(out_path)))", "    out.write('%s: baseline written to %s\\n' % (_safe(out_path), _safe(name)))", 'the folder and the file are swapped in the line of the baseline command'),
    ('cli.py', "    out.write('  input %s\\n  baseline %s, %d bytes\\n' % (r['provenance']['input_sha256'], r['written']['sha256'], r['written']['bytes']))", "    out.write('  input %s\\n  baseline %s, %d bytes\\n' % (r['written']['sha256'], r['provenance']['input_sha256'], r['written']['bytes']))", 'the two hashes of the baseline command are swapped'),
    # the folders
    ('state.py', "    return '/'.join(parts[:depth]) if len(parts) >= depth else None", "    return '/'.join(parts[:depth]) if len(parts) > depth else None", 'a file that stands in exactly folder_depth folders has no folder'),
    ('state.py', "    return '/'.join(parts[:depth]) if len(parts) >= depth else None", "    return '/'.join(parts[:depth]) if len(parts) >= depth - 1 else None", 'a file that stands in one folder fewer than folder_depth has a folder'),
    ('state.py', "    return '/'.join(parts[:depth]) if len(parts) >= depth else None", "    return '/'.join(parts[:depth + 1]) if len(parts) >= depth else None", 'a folder is one part deeper than folder_depth'),
    ('state.py', "    return '/'.join(parts[:depth]) if len(parts) >= depth else None", "    return '/'.join(parts[-depth:]) if len(parts) >= depth else None", 'a folder is the last parts of the path and not the first'),
    ('state.py', "    parts = path.split('/')[:-1]", "    parts = path.split('/')", 'the name of the file is a part of its folder'),
    ('state.py', "    folders = sorted({folder_of(f, depth) for f in files} - {None})", "    folders = sorted({folder_of(f, depth) for f in files} - {None})[1:]", 'the first folder is left out of the nodes'),
    ('state.py', "    folders = sorted({folder_of(f, depth) for f in files} - {None})", "    folders = sorted({folder_of(f, depth) for f in files})", 'a file that has no folder is a node'),
    ('state.py', '    folder_cyclic, folder_comps = graph.cyclic_edges(folders, folder_edges(module_edges, depth))', '    folder_cyclic, folder_comps = graph.cyclic_edges(folders, folder_edges(deferred_edges, depth))', 'the folder cycles at module scope are read from the deferred edges'),
    ('state.py', '    _, folder_wide = graph.cyclic_edges(folders, folder_edges(deferred_edges, depth))', '    _, folder_wide = graph.cyclic_edges(folders, folder_edges(module_edges, depth))', 'the folder cycles that deferred imports add are read from the module edges'),
    ('state.py', "    depth = parameters['folder_depth']", "    depth = parameters['folder_depth'] + 1", 'the folders are read one level deeper than the parameter says'),
    ('state.py', "        'folder_deferred_folders': sum(len(g) for g in folder_wide),", "        'folder_deferred_folders': len(folder_wide),", 'the folders of the deferred groups are counted as groups'),
    ('state.py', "        'folder_cycle_groups': len(state['folder_groups']), 'folder_cycle_folders': sum(len(g) for g in state['folder_groups']),", "        'folder_cycle_groups': len(state['folder_groups']), 'folder_cycle_folders': len(state['folder_groups']),", 'the folders of the groups are counted as groups'),
    ('state.py', "        'folder_cycle_edges': len(state['folder_cycles']), 'folder_deferred_groups': state['folder_deferred_groups'],", "        'folder_cycle_edges': len(state['folder_groups']), 'folder_deferred_groups': state['folder_deferred_groups'],", 'the cyclic folder edges are counted as groups'),
    ('state.py', "        'folder_deferred_folders': state['folder_deferred_folders'],", "        'folder_deferred_folders': state['folder_deferred_groups'],", 'the folders of the deferred groups are given the number of the groups'),
    ('state.py', "        'folder_cycles': folder_cyclic,\n        'folder_groups': folder_comps,", "        'folder_cycles': folder_cyclic,\n        'folder_groups': [],", 'the groups of folders are left empty'),
    ('state.py', '        if fa is not None and fb is not None and fa != fb:\n            out.add((fa, fb))', '        if fa is not None and fb is not None and fa != fb:\n            out.add((fb, fa))', 'the edges between folders are turned round'),
    ('options.py', "'max_fan_out', 'folder_depth')", "'max_fan_out')", 'folder_depth is not a name of an option'),
    ('options.py', "'folder_depth': _int(dflt['folder_depth'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_folder_depth'], lim['max_folder_depth']),", "'folder_depth': _int(dflt['folder_depth'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_folder_depth'], lim['max_fan_value']),", 'the depth of folders may be as large as a hub limit'),
    ('options.py', "'folder_depth': _int(dflt['folder_depth'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_folder_depth'], lim['max_folder_depth']),", "'folder_depth': _int(dflt['folder_depth'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_fan'] - 1, lim['max_folder_depth']),", 'a depth of folders of 0 is accepted'),
    ('options.py', "'folder_depth': _int(dflt['folder_depth'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_folder_depth'], lim['max_folder_depth']),", "'folder_depth': _int(dflt['max_fan_in'] if folder_depth is None else folder_depth, 'folder_depth', lim['min_folder_depth'], lim['max_folder_depth']),", 'the default depth of folders is the default hub limit'),
    ('rules.py', "    'folder_depth': 2,", "    'folder_depth': 3,", 'the default depth of folders is 3'),
    ('rules.py', "    'min_folder_depth': 1,", "    'min_folder_depth': 0,", 'a depth of folders of 0'),
    ('rules.py', "    'max_folder_depth': 8,", "    'max_folder_depth': 9,", 'a depth of folders of 9'),
    ('rules.py', "CHECKS = ('cycles', 'folder-cycles', 'complexity', 'fan-in', 'fan-out')", "CHECKS = ('cycles', 'complexity', 'fan-in', 'fan-out', 'folder-cycles')", 'the check of the folders is the last'),
    ('baseline.py', "'cycles', 'fan_in', 'fan_out', 'folder_cycles', 'format',", "'cycles', 'fan_in', 'fan_out', 'format',", 'the rows of the folders are not a key of a baseline'),
    ('baseline.py', "                'folder_cycle_edges', 'folder_cycle_folders', 'folder_cycle_groups', 'folder_deferred_folders', 'folder_deferred_groups', 'functions',", "                'folder_cycle_edges', 'folder_cycle_folders', 'folder_cycle_groups', 'folder_deferred_folders', 'functions',", 'the groups that deferred imports add to the folders are not in the summary of a baseline'),
    ('baseline.py', "        'folder_cycles': [[a, b] for a, b in state['folder_cycles']],", "        'folder_cycles': [[a, b] for a, b in state['cycles']],", 'the rows of the folders are those of the files'),
    ('baseline.py', "    for name in ('cycles', 'folder_cycles', 'offenders', 'fan_in', 'fan_out'):", "    for name in ('cycles', 'offenders', 'fan_in', 'fan_out'):", 'the rows of the folders are not counted against the limit'),
    ('baseline.py', '    if folder_keep != folder_edges:', '    if False:', 'a cyclic folder edge that is on no cycle is accepted'),
    ('baseline.py', "'folder_cycle_folders': sum(len(c) for c in folder_comps),", "'folder_cycle_folders': len(folder_comps),", 'the folders of the groups are not checked against the summary'),
    ('baseline.py', "'folder_cycle_edges': len(folder_edges), 'folder_cycle_groups': len(folder_comps),", "'folder_cycle_edges': len(folder_edges), 'folder_cycle_groups': len(folder_edges),", 'the groups of folders are not checked against the summary'),
    ('baseline.py', "        'folder_cycles': [tuple(row) for row in body['folder_cycles']],", "        'folder_cycles': [tuple(row) for row in body['cycles']],", 'the state of a baseline holds the cyclic edges of files as those of folders'),
    ('baseline.py', "    folder_edges = _edges(body['folder_cycles'], 'folder_cycles')", "    folder_edges = _edges(body['folder_cycles'][:1], 'folder_cycles')", 'only the first row of the folders is read'),
    ('compare.py', "    rows.extend(_edge_rows('folder-cycles', base['folder_cycles'], now['folder_cycles']))", "    rows.extend(_edge_rows('folder-cycles', now['folder_cycles'], base['folder_cycles']))", 'the baseline and the tree are swapped for the cyclic folder edges'),
    ('compare.py', "    rows.extend(_edge_rows('folder-cycles', base['folder_cycles'], now['folder_cycles']))", "    rows.extend(_edge_rows('cycles', base['folder_cycles'], now['folder_cycles']))", 'the rows of the folders are named as those of the files'),
    ('compare.py', "    rows.extend(_edge_rows('folder-cycles', base['folder_cycles'], now['folder_cycles']))", "    rows.extend(_edge_rows('folder-cycles', base['cycles'], now['cycles']))", 'the cyclic folder edges are compared by the edges of files'),
    ('compare.py', "    rows = _edge_rows('cycles', base['cycles'], now['cycles'])", "    rows = _edge_rows('cycles', base['folder_cycles'], now['cycles'])", 'the cyclic edges of files are compared with the folders of the baseline'),
    ('compare.py', "        if edge in after and edge not in before:\n            change = 'new'", "        if edge in after:\n            change = 'new'", 'a cyclic edge that is still there is new'),
    ('gate.py', "        'folder_groups': [{'folders': g['files'], 'cyclic_edges': g['cyclic_edges'], 'new_edges': g['new_edges']}", "        'folder_groups': [{'folders': g['files'], 'cyclic_edges': g['new_edges'], 'new_edges': g['cyclic_edges']}", 'the edges of a group of folders are swapped with the new ones'),
    ('gate.py', "                          for g in _groups(now['folder_groups'], now['folder_cycles'], rows, 'folder-cycles')],", "                          for g in _groups(now['folder_groups'], now['folder_cycles'], rows, 'cycles')],", 'the new edges of a group of folders are looked for among the rows of files'),
    ('gate.py', "                          for g in _groups(now['folder_groups'], now['folder_cycles'], rows, 'folder-cycles')],", "                          for g in _groups(now['groups'], now['cycles'], rows, 'folder-cycles')],", 'the groups of folders are those of files'),
    ('cli.py', '                            folder_depth=args.folder_depth)', '                            folder_depth=None)', 'the depth of folders is not passed on'),
    ('cli.py', "'edge' if r['check'] == 'cycles' else 'folder edge'", "'folder edge' if r['check'] == 'cycles' else 'edge'", 'a cyclic edge of files is called one of folders'),
    ('cli.py', "        count(b['folder_cycle_groups'], 'group'), count(b['folder_cycle_folders'], 'folder'), count(b['folder_cycle_edges'], 'cyclic edge')))", "        count(s['folder_cycle_groups'], 'group'), count(s['folder_cycle_folders'], 'folder'), count(s['folder_cycle_edges'], 'cyclic edge')))", 'the numbers of the baseline are those of the tree in the line of the folders'),
    ('cli.py', "        count(s['folder_deferred_groups'], 'group'), count(s['folder_deferred_folders'], 'folder'),\n        count(b['folder_deferred_groups'], 'group'), count(b['folder_deferred_folders'], 'folder')))", "        count(b['folder_deferred_groups'], 'group'), count(b['folder_deferred_folders'], 'folder'),\n        count(s['folder_deferred_groups'], 'group'), count(s['folder_deferred_folders'], 'folder')))", 'the tree and the baseline are swapped in the line of the deferred cycles of folders'),
    ('cli.py', "    out.write('  folder cycles at module scope: %s of %s, %s; with deferred imports %s of %s\\n' % (\n        count(s['folder_cycle_groups'], 'group'), count(s['folder_cycle_folders'], 'folder'), count(s['folder_cycle_edges'], 'cyclic edge'),\n        count(s['folder_deferred_groups'], 'group'), count(s['folder_deferred_folders'], 'folder')))", "    out.write('  folder cycles at module scope: %s of %s, %s; with deferred imports %s of %s\\n' % (\n        count(s['folder_cycle_groups'], 'group'), count(s['folder_cycle_folders'], 'folder'), count(s['folder_cycle_edges'], 'cyclic edge'),\n        count(s['folder_deferred_groups'], 'group'), count(s['folder_deferred_groups'], 'folder')))", 'the groups of the deferred folders are printed as their folders'),
    ('cli.py', "    b.add_argument('--folder-depth', type=int, default=None,", "    b.add_argument('--folder-depth', type=int, default=3,", 'the default of the option for the depth is 3'),
]
ALL = F

# A change that no run of the tool can show, and the reason that it cannot. Each reason is held by a test that is named with it, so that it is not only my
# word. Nothing else in this list is left standing.
EQUIVALENT = {
    'the low link is taken from the low link of the neighbour': (
        'a neighbour that is still on the stack is in the same component or an earlier one in the same search, and for the components the low link and the index of it '
        'give the same answer; tests.test_graph.AgainstTheClosure.test_every_graph_of_up_to_four_files_with_loops_gives_the_groups_of_the_closure compares every small '
        'graph with the closure of its edges, and the same graphs are given the other way here'),
    'a file that is listed twice is visited twice': (
        'the second visit of a file finds it numbered already and does nothing, so the groups are the same; '
        'tests.test_graph.Groups.test_a_node_that_is_listed_twice_counts_once shows the answer for a file that is listed twice'),
    'an edge that is given twice is followed twice': (
        'the second step along an edge finds the file numbered already and only looks at the stack again, so the groups are the same; '
        'tests.test_graph.Groups.test_an_edge_that_is_given_twice_counts_once shows the answer for an edge that is given twice'),
    'the neighbours of the first file are not sorted': (
        'the order in which the neighbours of a file are visited decides the numbers that the files get and not the components, and the components are sorted at the end; '
        'tests.test_graph.AgainstTheClosure.test_the_answer_does_not_depend_on_the_order_of_the_nodes_or_of_the_edges shows the same groups for every order'),
    'an edge with one end in a group and one in none is a cyclic edge': (
        'a file that is in no group has no entry of its own, so the two ends are equal only when both are in the same group, and an edge with one end outside never is; '
        'tests.test_graph.CyclicEdges.test_an_edge_between_two_groups_is_not_a_cyclic_edge shows the edges that are left out'),
    'the report carries the hash of the rules of the baseline': (
        'a baseline of other rules is refused before the report is made, so the hash of the rules in a baseline that is read is the hash of the rules that read it; '
        'tests.test_baseline.Refusals.test_rules_of_another_version_of_this_tool shows the refusal'),
    'the temporary file is deleted after it was moved': (
        'after the move the name of the temporary file is not there any more, so deleting it fails and the failure is ignored; '
        'tests.test_outputs.TheFileThatIsWritten.test_a_baseline_that_is_replaced_is_written_beside_the_old_one_and_no_file_is_left shows that no file is left'),
    'a file too deep for the reader is called another format': (
        'the reader counts the nesting before the parser sees the text and refuses anything deeper than the limit, so the parser cannot run out of depth; '
        'tests.test_limits.Baseline.test_nesting_is_read_to_8_levels_and_not_beyond shows the limit'),
    'a wrong option ends with status 0': (
        'the parser of the options raises an error of its own instead of ending the program, so the only end that it has with a status is --help, which is 0; '
        'tests.test_text.Arguments.test_help_ends_with_status_0_and_a_wrong_option_with_status_2 shows both'),
}


def where_of(i):
    return os.path.join(ROOT, 'architecture_gate', ALL[i][0])


def check_places():
    """Looks that the place of every fault is in its file exactly once, and that the new text differs from the old."""
    bad = 0
    for i, (name, old, new, what) in enumerate(ALL):
        with open(where_of(i), encoding='utf-8') as f:
            text = f.read()
        n = text.count(old)
        if n != 1 or old == new:
            print(i, 'NOMATCH' if n == 0 else 'AMBIGUOUS' if n > 1 else 'SAME', '|', name, '|', what)
            bad += 1
    whats = [f[3] for f in ALL]
    for w in set(whats):
        if whats.count(w) > 1:
            print('description twice:', w)
            bad += 1
    for k in EQUIVALENT:
        if k not in whats:
            print('not a fault:', k)
            bad += 1
    print('%d faults, %d with a problem' % (len(ALL), bad))
    return bad


def run_one(i):
    name, old, new, what = ALL[i]
    work = tempfile.mkdtemp(prefix='fault')
    try:
        copy = os.path.join(work, 'copy')
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns('.git', '__pycache__', '*.egg-info', 'dist', 'build'))
        path = os.path.join(copy, 'architecture_gate', name)
        with open(path, encoding='utf-8') as f:
            text = f.read()
        if old not in text:
            return i, 'NOMATCH', what
        if text.count(old) != 1:
            return i, 'AMBIGUOUS', what
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text.replace(old, new, 1))
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([copy] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p and p != ROOT and p != '.'])
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        # The copy writes its own hash of the rules and its own golden files from the changed code, so that a stored value that no longer matches does
        # not count as a catch. When the changed code cannot do that, the stored files stay as they are.
        try:
            subprocess.run([sys.executable, 'scripts/make_fixtures.py'], cwd=copy, env=env, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            pass
        names = sorted(n[:-3] for n in os.listdir(os.path.join(copy, 'tests')) if n.startswith('test_') and n.endswith('.py') and n not in LEFT_OUT)
        tests = ['tests.' + n for n in FIRST if n in names] + ['tests.' + n for n in names if n not in FIRST]
        try:
            p = subprocess.run([sys.executable, '-m', 'unittest', '-f'] + tests, cwd=copy, env=env, capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired:
            return i, 'TIMEOUT', what
        if p.returncode == 0:
            return i, 'SURVIVED', what
        first = [line for line in p.stderr.splitlines() if line.startswith(('FAIL:', 'ERROR:'))][:1]
        return i, 'caught', what + ' | ' + (first[0] if first else p.stderr.strip().splitlines()[-1][:100])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv):
    if argv[1:] == ['--check']:
        return 1 if check_places() else 0
    out = argv[1]
    only = [int(a) for a in argv[2:]] or range(len(ALL))
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for i, verdict, what in pool.map(run_one, only):
            if verdict == 'SURVIVED' and ALL[i][3] in EQUIVALENT:
                verdict = 'EQUIVALENT'
            results[i] = (verdict, what)
            print(i, verdict, '|', what, flush=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({str(k): v for k, v in results.items()}, f, indent=1)
    print(dict(collections.Counter(v for v, _ in results.values())), 'of', len(results))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
