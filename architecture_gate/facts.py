"""
Reads a folder through code-facts and keeps what the gate needs of its report: the files, the edges with the kinds of the imports that make
them, the complexity of every def, and what was skipped. The code is read and never run. The version of code-facts and the hash of its rules
are checked against the ones in rules.py before anything is used. MIT licence.
"""
from . import rules
from .errors import Refusal
from .report import key


def _library():
    try:
        import code_facts
        from code_facts import report as cf_report
    except ImportError:
        raise Refusal('code-facts-missing')
    return code_facts, cf_report


def check_library():
    """Refuses a code-facts that is not the one this tool was written against. Returns the module."""
    code_facts, cf_report = _library()
    found = {'version': getattr(code_facts, '__version__', None), 'rules_sha256': cf_report.rules_sha256()}
    if found != rules.CODE_FACTS:
        raise Refusal('code-facts-differs', expected_version=rules.CODE_FACTS['version'], found_version=str(found['version']),
                      rules_match=found['rules_sha256'] == rules.CODE_FACTS['rules_sha256'])
    return code_facts


def read(root, source_roots, exclude, max_bytes):
    """
    The facts of the folder, or a Refusal when the run cannot be carried out. The result is a plain dictionary:
      files        the paths of the files that were read, sorted
      edges        [(from, to, relation, kinds)] with kinds a sorted tuple, sorted by the two files and the relation
      functions    [(file, qualname, line, complexity)] sorted by file, line and qualified name
      coverage     what was read, parsed, left out and skipped, and the imports that could not be turned into edges
      input_sha256 the hash code-facts gives to the files and the reasons of the files that were not read
    """
    code_facts = check_library()
    try:
        report = code_facts.analyze(root, source_roots=list(source_roots), exclude=list(exclude), max_bytes=max_bytes, calls='none')
    except code_facts.Refusal as e:
        raise Refusal(e.code, **e.detail)
    unresolved = []
    outside = 0
    inside = 0
    for row in report['imports']:
        reason = row['unresolved']
        if reason is None:
            inside += 1
        elif reason == 'not-in-tree':
            outside += 1
        else:
            unresolved.append({'file': row['file'], 'line': row['line'], 'reason': reason})
    unresolved.sort(key=lambda u: (key(u['file']), u['line'], u['reason']))
    coverage = report['coverage']
    return {
        'files': sorted((r['path'] for r in report['files']), key=key),
        'edges': sorted(((e['from'], e['to'], e['relation'], tuple(sorted(e['kinds']))) for e in report['edges']),
                        key=lambda e: (key(e[0]), key(e[1]), e[2])),
        'functions': sorted(((f['file'], f['qualname'], f['line'], f['complexity']) for f in report['functions']),
                            key=lambda f: (key(f[0]), f[2], key(f[1]))),
        'coverage': {
            'grammar': coverage['grammar'], 'read': coverage['read'], 'parsed': coverage['parsed'],
            'excluded': dict(coverage['excluded']),
            'skipped': sorted(coverage['skipped'], key=lambda e: key(e['path'])),
            'parse_errors': sorted(coverage['parse_errors'], key=lambda e: key(e['path'])), 'unresolved_imports': unresolved,
            'imports': {'in_tree': inside, 'outside_tree': outside, 'unresolved': len(unresolved)},
        },
        'input_sha256': report['provenance']['input_sha256'],
        'code_facts': {'version': report['provenance']['tool_version'], 'rules_sha256': report['provenance']['rules_sha256']},
    }


def is_complete(facts):
    """Nothing was skipped, nothing failed to parse, and every import written in the tree became an edge."""
    c = facts['coverage']
    return not c['skipped'] and not c['parse_errors'] and not c['unresolved_imports']
