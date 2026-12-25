"""
The baseline: one file that says what a tree looked like when it was read completely, in the form that a person can review in a diff (one row
to a line). It is written by make and dumps, and read by loads with a reader that accepts nothing it does not know: a key that is missing or
unknown, a value of the wrong type or out of range, a list that is not in order, a number that is not an integer, a hash that is not the hash of
the content, rules that are not the rules of this tool. It is never written by a check. MIT licence.
"""
import json
import re

from . import graph, options, rules, state as state_module
from .errors import Refusal
from .report import canonical, key, rules_sha256, sha256_hex

_HEX = re.compile(r'\A[0-9a-f]{64}\Z')
# a string of JSON, or a bracket outside of any string: what the depth of the nesting is counted from
_TOKENS = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|[\[\]{}]', re.DOTALL)
_VERSION = re.compile(r'\A[0-9A-Za-z.+-]{1,32}\Z')

TOP_KEYS = ('content_sha256', 'cycles', 'fan_in', 'fan_out', 'folder_cycles', 'format', 'offenders', 'provenance', 'summary', 'tool')
PROVENANCE_KEYS = ('code_facts_rules_sha256', 'code_facts_version', 'input_sha256', 'parameters', 'rules_sha256', 'tool_version')
SUMMARY_KEYS = ('cycle_edges', 'cycle_files', 'cycle_groups', 'deferred_files', 'deferred_groups', 'excess', 'fan_in_hubs', 'fan_out_hubs', 'files',
                'folder_cycle_edges', 'folder_cycle_folders', 'folder_cycle_groups', 'folder_deferred_folders', 'folder_deferred_groups', 'functions',
                'module_scope_edges', 'offenders')


def make(facts, state, parameters):
    """The baseline of a tree that was read completely, as a dictionary with its hash."""
    cf = facts['code_facts']
    body = {
        'format': rules.BASELINE_FORMAT,
        'tool': rules.TOOL,
        'provenance': {'tool_version': rules.VERSION, 'rules_sha256': rules_sha256(), 'code_facts_version': cf['version'],
                       'code_facts_rules_sha256': cf['rules_sha256'], 'input_sha256': facts['input_sha256'], 'parameters': parameters},
        'summary': state_module.summary(state, parameters),
        'cycles': [[a, b] for a, b in state['cycles']],
        'folder_cycles': [[a, b] for a, b in state['folder_cycles']],
        'offenders': [{'complexity': c, 'file': f, 'nth': n, 'qualname': q}
                      for (f, q, n), c in sorted(state['offenders'].items(), key=lambda kv: (key(kv[0][0]), key(kv[0][1]), kv[0][2]))],
        'fan_in': [{'count': n, 'file': f} for f, n in sorted(state['fan_in'].items(), key=lambda kv: key(kv[0]))],
        'fan_out': [{'count': n, 'file': f} for f, n in sorted(state['fan_out'].items(), key=lambda kv: key(kv[0]))],
    }
    for name in ('cycles', 'folder_cycles', 'offenders', 'fan_in', 'fan_out'):
        if len(body[name]) > rules.LIMITS['max_rows']:
            raise Refusal('baseline-too-large', list=name, rows=len(body[name]), limit=rules.LIMITS['max_rows'])
    body['content_sha256'] = sha256_hex(canonical(body))
    data = dumps(body)
    if len(data) > rules.LIMITS['max_baseline_bytes']:
        raise Refusal('baseline-too-large', bytes=len(data), limit=rules.LIMITS['max_baseline_bytes'])
    return body


def dumps(body):
    """The bytes of the file: ASCII, the keys in order, and each row of a list on a line of its own."""
    def compact(o):
        return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    lines = ['{']
    names = sorted(body)
    for i, name in enumerate(names):
        value = body[name]
        comma = ',' if i < len(names) - 1 else ''
        if isinstance(value, list) and value:
            lines.append('%s: [' % compact(name))
            for j, row in enumerate(value):
                lines.append(' %s%s' % (compact(row), ',' if j < len(value) - 1 else ''))
            lines.append(']%s' % comma)
        else:
            lines.append('%s: %s%s' % (compact(name), compact(value), comma))
    lines.append('}')
    return ('\n'.join(lines) + '\n').encode('ascii')


class _Repeated(Exception):
    pass


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise _Repeated(k)
        out[k] = v
    return out


def _refuse_constant(name):
    raise ValueError('constant %s' % name)


def _refuse_float(text):
    raise ValueError('a number that is not an integer')


def _bad(where, problem):
    return Refusal('baseline-malformed', where=where, problem=problem)


def _exact(value, names, where):
    if not isinstance(value, dict):
        raise _bad(where, 'an object is needed')
    missing = [n for n in names if n not in value]
    extra = sorted(str(n) for n in value if n not in names)
    if missing:
        raise _bad(where, 'the key %s is missing' % missing[0])
    if extra:
        raise _bad(where, 'the key %s is not known' % extra[0][:80])
    return value


def _int(value, where, low=0, high=None):
    high = rules.LIMITS['max_int'] if high is None else high
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise _bad(where, 'an integer from %d to %d is needed' % (low, high))
    return value


def _text(value, where):
    if not isinstance(value, str) or not 1 <= len(value) <= rules.LIMITS['max_string'] or '\x00' in value:
        raise _bad(where, 'a text of 1 to %d characters without a zero byte is needed' % rules.LIMITS['max_string'])
    try:
        key(value)
    except UnicodeEncodeError:
        raise _bad(where, 'a text that is not a file name')
    return value


def _path(value, where):
    _text(value, where)
    parts = value.split('/')
    if value.startswith('/') or any(p in ('', '.', '..') for p in parts):
        raise _bad(where, 'a path written from the root with /, without . or .. or an empty part')
    return value


def _hex(value, where):
    if not isinstance(value, str) or not _HEX.match(value):
        raise _bad(where, 'a sha256 in 64 lower-case hexadecimal characters is needed')
    return value


def _rows(value, where):
    if not isinstance(value, list):
        raise _bad(where, 'a list is needed')
    if len(value) > rules.LIMITS['max_rows']:
        raise _bad(where, 'more than %d rows' % rules.LIMITS['max_rows'])
    return value


def _in_order(keys, where):
    for i in range(1, len(keys)):
        if not keys[i - 1] < keys[i]:
            raise _bad('%s[%d]' % (where, i), 'the rows are not in order, or a row is repeated')


def _too_deep(text):
    """Whether the brackets of the text are nested deeper than the limit. A file of this format is a few levels deep, and a deeper one is not read."""
    depth = 0
    limit = rules.LIMITS['max_json_depth']
    for m in _TOKENS.finditer(text):
        c = m.group()
        if c in '[{':
            depth += 1
            if depth > limit:
                return True
        elif c in ']}':
            depth -= 1
    return False


def _edges(rows, name):
    """The pairs of paths that a list of rows holds: two different paths in a row, the rows in order and none twice."""
    out = []
    for i, row in enumerate(_rows(rows, name)):
        where = '%s[%d]' % (name, i)
        if not isinstance(row, list) or len(row) != 2:
            raise _bad(where, 'a list of two paths is needed')
        a, b = _path(row[0], where + '[0]'), _path(row[1], where + '[1]')
        if a == b:
            raise _bad(where, 'a path is joined to itself')
        out.append((a, b))
    _in_order([(key(a), key(b)) for a, b in out], name)
    return out


def loads(data):
    """
    The baseline that the bytes hold, as a dictionary, or a Refusal that names why it is not read. The checks come in this order: size, text and
    JSON, the format, the structure, the hash, the rules, and last what the file says about itself.
    """
    if len(data) > rules.LIMITS['max_baseline_bytes']:
        raise Refusal('baseline-too-large', bytes=len(data), limit=rules.LIMITS['max_baseline_bytes'])
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise Refusal('baseline-not-json', problem='the bytes are not UTF-8')
    if text.startswith('\ufeff'):
        raise Refusal('baseline-not-json', problem='the file starts with a byte order mark')
    if _too_deep(text):
        raise Refusal('baseline-not-json', problem='nested deeper than %d levels' % rules.LIMITS['max_json_depth'])
    try:
        body = json.loads(text, object_pairs_hook=_pairs, parse_constant=_refuse_constant, parse_float=_refuse_float)
    except _Repeated as e:
        raise _bad('file', 'the key %s is repeated' % str(e.args[0])[:80])
    except RecursionError:
        raise Refusal('baseline-not-json', problem='nested too deep')
    except ValueError as e:
        raise Refusal('baseline-not-json', problem=str(e)[:120])
    if not isinstance(body, dict) or body.get('format') != rules.BASELINE_FORMAT:
        raise Refusal('baseline-format', expected=rules.BASELINE_FORMAT,
                      found=str(body.get('format'))[:80] if isinstance(body, dict) else 'not an object')
    _exact(body, TOP_KEYS, 'file')
    if body['tool'] != rules.TOOL:
        raise _bad('tool', 'the name of this tool is needed')
    prov = _exact(body['provenance'], PROVENANCE_KEYS, 'provenance')
    for name in ('tool_version', 'code_facts_version'):
        if not isinstance(prov[name], str) or not _VERSION.match(prov[name]):
            raise _bad('provenance.' + name, 'a version of at most 32 characters is needed')
    for name in ('rules_sha256', 'code_facts_rules_sha256', 'input_sha256'):
        _hex(prov[name], 'provenance.' + name)
    params = prov['parameters']
    _exact(params, options.NAMES, 'provenance.parameters')
    try:
        again = options.normalize(**params)
    except options.OptionError as e:
        raise _bad('provenance.parameters.' + e.option, e.problem)
    if again != params:
        raise _bad('provenance.parameters', 'the parameters are not in the form that this tool writes')
    summ = _exact(body['summary'], SUMMARY_KEYS, 'summary')
    for name in SUMMARY_KEYS:
        _int(summ[name], 'summary.' + name, high=rules.LIMITS['max_int'] * 1000)
    edges = _edges(body['cycles'], 'cycles')
    folder_edges = _edges(body['folder_cycles'], 'folder_cycles')
    offenders = []
    for i, row in enumerate(_rows(body['offenders'], 'offenders')):
        where = 'offenders[%d]' % i
        _exact(row, ('complexity', 'file', 'nth', 'qualname'), where)
        offenders.append((_path(row['file'], where + '.file'), _text(row['qualname'], where + '.qualname'), _int(row['nth'], where + '.nth', 1),
                          _int(row['complexity'], where + '.complexity', params['max_complexity'] + 1)))
    _in_order([(key(f), key(q), n) for f, q, n, _ in offenders], 'offenders')
    hubs = {}
    for name in ('fan_in', 'fan_out'):
        rows = []
        for i, row in enumerate(_rows(body[name], name)):
            where = '%s[%d]' % (name, i)
            _exact(row, ('count', 'file'), where)
            rows.append((_path(row['file'], where + '.file'), _int(row['count'], where + '.count', params['max_' + name] + 1)))
        _in_order([key(f) for f, _ in rows], name)
        hubs[name] = rows
    _hex(body['content_sha256'], 'content_sha256')
    without = {k: v for k, v in body.items() if k != 'content_sha256'}
    if sha256_hex(canonical(without)) != body['content_sha256']:
        raise Refusal('baseline-altered')
    expected = {'tool_version': prov['tool_version'], 'rules_sha256': rules_sha256(), 'code_facts': rules.CODE_FACTS}
    if prov['rules_sha256'] != expected['rules_sha256'] or {'version': prov['code_facts_version'], 'rules_sha256': prov['code_facts_rules_sha256']} != rules.CODE_FACTS:
        raise Refusal('baseline-rules-differ', baseline_tool_version=prov['tool_version'], baseline_code_facts_version=prov['code_facts_version'],
                      rules_match=prov['rules_sha256'] == expected['rules_sha256'])
    nodes = sorted({n for e in edges for n in e}, key=key)
    keep, comps = graph.cyclic_edges(nodes, edges)
    if keep != edges:
        raise Refusal('baseline-inconsistent', problem='a cyclic edge does not lie on a cycle of the edges that are written')
    folder_nodes = sorted({n for e in folder_edges for n in e}, key=key)
    folder_keep, folder_comps = graph.cyclic_edges(folder_nodes, folder_edges)
    if folder_keep != folder_edges:
        raise Refusal('baseline-inconsistent', problem='a cyclic folder edge does not lie on a cycle of the folder edges that are written')
    own = {'cycle_edges': len(edges), 'cycle_groups': len(comps), 'cycle_files': sum(len(c) for c in comps),
           'folder_cycle_edges': len(folder_edges), 'folder_cycle_groups': len(folder_comps), 'folder_cycle_folders': sum(len(c) for c in folder_comps),
           'offenders': len(offenders),
           'excess': sum(c - params['max_complexity'] for _, _, _, c in offenders), 'fan_in_hubs': len(hubs['fan_in']), 'fan_out_hubs': len(hubs['fan_out'])}
    for name, value in own.items():
        if summ[name] != value:
            raise Refusal('baseline-inconsistent', problem='the summary says %s %d and the rows hold %d' % (name, summ[name], value))
    return body


def state_of(body):
    """The part of the state that a baseline holds and that a comparison reads, in the form that state.measure gives."""
    return {
        'cycles': [tuple(row) for row in body['cycles']],
        'folder_cycles': [tuple(row) for row in body['folder_cycles']],
        'offenders': {(r['file'], r['qualname'], r['nth']): r['complexity'] for r in body['offenders']},
        'fan_in': {r['file']: r['count'] for r in body['fan_in']},
        'fan_out': {r['file']: r['count'] for r in body['fan_out']},
    }
