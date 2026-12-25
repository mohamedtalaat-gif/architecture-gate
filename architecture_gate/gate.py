"""
The two runs: check reads a folder and its baseline and says whether anything is worse, baseline reads a folder and writes the baseline. Neither
runs the code that it reads. check writes nothing but the report that it is asked for, and baseline writes nothing that exists unless it is told
to replace it. MIT licence.
"""
import json
import os
import stat
import tempfile

from . import baseline as baseline_module
from . import compare, facts as facts_module, options, rules, state as state_module
from .errors import Refusal
from .report import canonical, rules_sha256


def _name(path):
    return os.path.basename(str(path))[:80]


def _path(path, code):
    """The path as text. A path that cannot be a name on any system, because it holds a null byte or is not text at all, is refused with the code given."""
    try:
        text = os.fspath(path)
    except TypeError:
        raise Refusal(code, file=_name(path), problem='not a path')
    if (b'\x00' if isinstance(text, bytes) else '\x00') in text:
        raise Refusal(code, problem='the path holds a null byte')
    return text


def options_or_refusal(**kw):
    try:
        return options.normalize(**kw)
    except options.OptionError as e:
        raise Refusal('bad-option', option=e.option, problem=e.problem)


def read_baseline(path):
    """The baseline of the file, validated, and the bytes that it was read from."""
    path = _path(path, 'baseline-missing')
    try:
        st = os.stat(path)
    except OSError:
        raise Refusal('baseline-missing', file=_name(path))
    if not stat.S_ISREG(st.st_mode):
        raise Refusal('baseline-missing', file=_name(path))
    if st.st_size > rules.LIMITS['max_baseline_bytes']:
        raise Refusal('baseline-too-large', bytes=st.st_size, limit=rules.LIMITS['max_baseline_bytes'])
    try:
        with open(path, 'rb') as f:
            data = f.read(rules.LIMITS['max_baseline_bytes'] + 1)
    except OSError:
        raise Refusal('baseline-unreadable', file=_name(path))
    return baseline_module.loads(data), data


def _same_file(a, b):
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except (OSError, ValueError):
        return False


def _coverage(facts):
    c = facts['coverage']
    return {'grammar': c['grammar'], 'read': c['read'], 'parsed': c['parsed'], 'excluded': c['excluded'], 'skipped': c['skipped'],
            'parse_errors': c['parse_errors'], 'unresolved_imports': c['unresolved_imports'], 'imports': c['imports']}


def _groups(groups, edges, rows, check):
    """The groups of files (or of folders) that reach each other now, with the number of cyclic edges of each and how many of them are new."""
    new = {(r['from'], r['to']) for r in rows if r['check'] == check and r['change'] == 'new'}
    home = {f: i for i, comp in enumerate(groups) for f in comp}
    counts = [0] * len(groups)
    fresh = [0] * len(groups)
    for e in edges:
        i = home[e[0]]
        counts[i] += 1
        fresh[i] += 1 if e in new else 0
    return [{'files': comp, 'cyclic_edges': counts[i], 'new_edges': fresh[i]} for i, comp in enumerate(groups)]


def check(root, baseline_path, out_path=None):
    """The report of a folder against the baseline in the file. Raises Refusal. The report is written to out_path when that is given."""
    root = _path(root, 'root-missing')
    baseline_path = _path(baseline_path, 'baseline-missing')
    if out_path is not None:
        out_path = _path(out_path, 'output-unwritable')
    if out_path is not None and _same_file(out_path, baseline_path):
        raise Refusal('output-unwritable', file=_name(out_path), problem='the same file as the baseline')
    base, data = read_baseline(baseline_path)
    params = base['provenance']['parameters']
    facts = facts_module.read(root, params['source_roots'], params['exclude'], params['max_bytes'])
    now = state_module.measure(facts, params)
    rows = compare.compare(baseline_module.state_of(base), now)
    complete = facts_module.is_complete(facts)
    failing = compare.failures(rows)
    report = {
        'tool': rules.TOOL, 'version': rules.VERSION, 'format': rules.REPORT_FORMAT, 'command': 'check',
        'verdict': compare.verdict(rows, complete),
        'provenance': {'tool_version': rules.VERSION, 'rules_sha256': rules_sha256(), 'code_facts_version': facts['code_facts']['version'],
                       'code_facts_rules_sha256': facts['code_facts']['rules_sha256'], 'input_sha256': facts['input_sha256'],
                       'baseline_sha256': base['content_sha256'], 'parameters': params},
        'coverage': _coverage(facts),
        'summary': dict(state_module.summary(now, params), failing=len(failing), changes=len(rows)),
        'baseline': base['summary'],
        'groups': _groups(now['groups'], now['cycles'], rows, 'cycles'),
        'folder_groups': [{'folders': g['files'], 'cyclic_edges': g['cyclic_edges'], 'new_edges': g['new_edges']}
                          for g in _groups(now['folder_groups'], now['folder_cycles'], rows, 'folder-cycles')],
        'changes': rows,
        'not_checked': rules.NOT_CHECKED,
    }
    if out_path is not None:
        write_file(out_path, canonical(report) + b'\n')
    return report


def _target(out, replace):
    """Looks at the file that the baseline is to be written to. Returns the bytes of the baseline that it holds, or None when there is none."""
    if os.path.lexists(out):
        if not replace:
            raise Refusal('baseline-exists', file=_name(out))
        if os.path.islink(out) or not os.path.isfile(out):
            raise Refusal('output-unwritable', file=_name(out), problem='not a regular file')
        try:
            with open(out, 'rb') as f:
                old = f.read(rules.LIMITS['max_baseline_bytes'] + 1)
        except OSError:
            raise Refusal('output-unwritable', file=_name(out), problem='cannot be read')
        try:
            doc = json.loads(old.decode('utf-8'))
        except (ValueError, RecursionError):
            doc = None
        if not (isinstance(doc, dict) and doc.get('tool') == rules.TOOL and str(doc.get('format', '')).startswith('architecture-baseline/')):
            raise Refusal('not-a-baseline', file=_name(out))
        return old
    folder = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(folder):
        raise Refusal('output-unwritable', file=_name(out), problem='the folder does not exist')
    return None


def _skipped_detail(facts):
    c = facts['coverage']
    first = ['%s: %s' % (s['path'], s['reason']) for s in c['skipped']]
    first += ['%s: %s' % (e['path'], e['code']) for e in c['parse_errors']]
    first += ['%s line %d: %s' % (u['file'], u['line'], u['reason']) for u in c['unresolved_imports']]
    return {'skipped': len(c['skipped']), 'not_parsed': len(c['parse_errors']), 'unresolved_imports': len(c['unresolved_imports']),
            'first': first[:5]}


def create(root, out, replace=False, **given):
    """Reads the folder and writes the baseline to `out`. Returns the report of what was written. Raises Refusal."""
    root = _path(root, 'root-missing')
    out = _path(out, 'output-unwritable')
    params = options_or_refusal(**given)
    old = _target(out, replace)
    facts = facts_module.read(root, params['source_roots'], params['exclude'], params['max_bytes'])
    if not facts_module.is_complete(facts):
        raise Refusal('incomplete-input', **_skipped_detail(facts))
    now = state_module.measure(facts, params)
    body = baseline_module.make(facts, now, params)
    data = baseline_module.dumps(body)
    replaced = None
    if old is not None:
        replaced = {'sha256': None, 'compared': False, 'why': None, 'rows': []}
        try:
            before = baseline_module.loads(old)
        except Refusal as e:
            replaced['why'] = e.code
        else:
            replaced['sha256'] = before['content_sha256']
            if before['provenance']['parameters'] != params:
                replaced['why'] = 'the parameters differ'
            else:
                replaced['compared'] = True
                replaced['rows'] = compare.compare(baseline_module.state_of(before), now)
    if replace and old is not None:
        replace_file(out, data)
    else:
        write_new(out, data)
    return {
        'tool': rules.TOOL, 'version': rules.VERSION, 'format': rules.REPORT_FORMAT, 'command': 'baseline',
        'provenance': body['provenance'], 'coverage': _coverage(facts), 'summary': body['summary'],
        'written': {'sha256': body['content_sha256'], 'bytes': len(data)}, 'replaced': replaced, 'not_checked': rules.NOT_CHECKED,
    }


def write_file(path, data):
    """Writes the bytes to the file, which is made new or written over. A folder that does not exist, or a file that cannot be written, is a refusal."""
    try:
        with open(path, 'wb') as f:
            f.write(data)
    except OSError:
        raise Refusal('output-unwritable', file=_name(path))


def write_new(path, data):
    try:
        with open(path, 'xb') as f:
            f.write(data)
    except FileExistsError:
        raise Refusal('baseline-exists', file=_name(path))
    except OSError:
        raise Refusal('output-unwritable', file=_name(path))


def replace_file(path, data):
    """Replaces the file whole or not at all: the bytes are written beside it and moved over it."""
    folder = os.path.dirname(os.path.abspath(path))
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix='.architecture-gate-', dir=folder)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
        tmp = None
    except OSError:
        raise Refusal('output-unwritable', file=_name(path))
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
