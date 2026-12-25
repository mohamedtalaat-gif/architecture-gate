"""
The fixed values of architecture-gate: the version, the definition of every number, the defaults and limits, the closed list of codes with
which a run is refused and the lines that every report says it does not check. Everything here that decides what a report or a baseline
holds is part of the hash of the rules that both of them carry. MIT licence.
"""

VERSION = '1.0.0'

TOOL = 'architecture-gate'

# The version of code-facts that reads the code, and the hash of its rules. A baseline or a report made with other rules is not comparable with
# one made with these, so a run that finds another version of code-facts is refused and the numbers are never mixed.
CODE_FACTS = {'version': '1.0.1', 'rules_sha256': '1df6e8fe72f86574ad46449acc461f75d2b5f1fd46ac8f1fb12d02aa147292d2'}

BASELINE_FORMAT = 'architecture-baseline/1'
REPORT_FORMAT = 'architecture-gate-report/1'

# What the numbers of this tool are. It is written into the rules hash and into the README, from this one place.
QUANTITY = {
    'module scope': (
        'An import statement runs when its file is imported if it stands at the top level of the file, in a class body, or in an if, try, '
        'for, while, match or with at those levels. code-facts calls these kinds module and conditional. An import inside a def (kind '
        'deferred) runs when the function is called, and one in the true branch of if TYPE_CHECKING (kind type-only) does not run. Only '
        'the kinds module and conditional are at module scope here.'),
    'module-scope edge': (
        'An edge of code-facts, explicit or implicit, that is made by at least one import statement of the kind module or conditional. An '
        'edge made only by deferred or type-only imports is not one.'),
    'cycle': (
        'A group of two or more files in which every file reaches every other file through module-scope edges: a strongly connected '
        'component, found with an iterative form of the algorithm of Tarjan, so that a chain of any length is read without recursion. A '
        'group is named by its files. A file is never joined to itself by code-facts, and a loop of one file is not a cycle here.'),
    'cyclic edge': (
        'A module-scope edge whose two files lie in the same group. The baseline holds the cyclic edges. A cycle that did not exist when '
        'the baseline was made has at least one cyclic edge that the baseline does not hold, and a cyclic edge that the baseline does not hold '
        'lies on such a cycle, so that comparing the edges and comparing the cycles is the same test.'),
    'with deferred': (
        'The cycles again, with the edges that deferred imports make added to the module-scope edges. Their number of groups and of files '
        'is reported next to the baseline and is never a failure, because a cycle that is closed only inside functions does not run at import.'),
    'folder': (
        'Of a file: the first folder_depth parts of the folder that holds it, so that with the default of 2 the folder of pkg/sub/deep/x.py is pkg/sub. '
        'A file that stands in fewer folders than folder_depth, such as pkg/__init__.py with the default, belongs to no folder here: a file at the top '
        'that every folder imports, or that imports every folder, would otherwise close a cycle with each of them through the names that a package '
        're-exports.'),
    'folder edge': (
        'An edge from one folder to another folder, for every module-scope edge that leads from a file of the first to a file of the second. A folder '
        'is never joined to itself. Folder edges are also made of the edges that deferred imports add, and those are used only for the number that is '
        'reported next to the baseline.'),
    'folder cycle': (
        'A group of two or more folders in which every folder reaches every other through folder edges at module scope, found as the cycles of files '
        'are, and the folder edges that lie in a group: the cyclic folder edges, which the baseline holds. Two folders can be a cycle although no file '
        'of one is in a cycle of files, when one file of the first imports a file of the second and another file of the second imports another file of '
        'the first at module scope.'),
    'complexity': (
        'The complexity that code-facts 1.0.1 gives to a def, by the rule in its README: 1, plus one for each branch, loop, except clause, '
        'comprehension clause and operand of and and or beyond the first, plus one for each case of a match with a guard or a refutable pattern, '
        'the bodies of nested defs and classes counting in their own def. The rule is not written out here so that it cannot differ from the one '
        'that counts.'),
    'offender': (
        'A def whose complexity is greater than max_complexity. It is named by the file, the qualified name and nth, which is its place among '
        'the defs of that file with that qualified name, taken in the order of their lines, the first being 1. A def that is moved to another '
        'file or renamed is another def.'),
    'fan-in': 'Of a file: the number of other files that have an explicit edge to it, whatever the kind of the import.',
    'fan-out': 'Of a file: the number of other files that it has an explicit edge to, whatever the kind of the import.',
    'hub': 'A file whose fan-in is greater than max_fan_in, or whose fan-out is greater than max_fan_out.',
    'baseline': (
        'One JSON file that holds the parameters, the cyclic edges, the offenders with their complexity, the hubs with their fan-in or fan-out '
        'and the hash of the file itself, for a tree that was read completely. Only the baseline command writes it. It never writes over a '
        'file unless --replace is given, and the check command never writes it.'),
    'worse': (
        'A cyclic edge or a cyclic folder edge that the baseline does not hold; an offender that the baseline does not hold or holds with a smaller complexity; a hub '
        'that the baseline does not hold or holds with a smaller count. Anything else is not a failure: a better value and a def or a file that '
        'is gone are reported as changes.'),
    'skipped': (
        'A file or folder that code-facts could not read, a file that it could not parse, and an import written in the tree that could not be '
        'turned into an edge (relative-beyond-top or dynamic-argument). Each is listed, and any of them makes the verdict incomplete. An import '
        'of a module outside the tree is counted and is not skipped.'),
    'verdict': (
        'failed when anything is worse. Otherwise incomplete when anything was skipped. Otherwise passed. A failure is reported even when '
        'something was skipped, because a file that is not read can only take edges and defs away, and so can never make something look worse.'),
}

DEFAULTS = {
    'source_roots': ['.'],
    'exclude': [],
    'max_bytes': 5000000,
    'max_complexity': 15,
    'max_fan_in': 20,
    'max_fan_out': 20,
    'folder_depth': 2,
}

# The kinds of import of code-facts that are at module scope, and those that are with deferred imports.
MODULE_SCOPE_KINDS = ('module', 'conditional')
DEFERRED_KINDS = ('module', 'conditional', 'deferred')

# Limits of what one run accepts. The first group is the group of the limits of code-facts, kept here so that a baseline is read against the
# same bounds that the options of a run are; a test compares them with code-facts.
LIMITS = {
    'max_source_roots': 8,
    'max_excludes': 64,
    'max_pattern_length': 200,
    'min_file_bytes': 1000,
    'max_file_bytes': 50000000,
    'min_complexity': 1,
    'max_complexity_value': 1000,
    'min_fan': 1,
    'max_fan_value': 10000,
    'min_folder_depth': 1,
    'max_folder_depth': 8,
    'max_baseline_bytes': 20000000,
    'max_rows': 200000,
    'max_string': 4096,
    'max_json_depth': 8,
    'max_int': 1000000000,
}

VERDICTS = ('passed', 'incomplete', 'failed')

# The checks of a report and the changes that each can show.
CHECKS = ('cycles', 'folder-cycles', 'complexity', 'fan-in', 'fan-out')
CHANGES = ('new', 'worse', 'better', 'gone')

# Why an import written in the tree could not be turned into an edge. Both make the verdict incomplete.
UNRESOLVED_IMPORTS = ('relative-beyond-top', 'dynamic-argument')

# What the tool does not do. Each item is written into every report.
NOT_CHECKED = [
    {'id': 'n1', 'item': 'imports through a variable, getattr, eval, exec or a plugin table',
     'status': 'not followed, because code-facts reads only the literal argument of __import__ and importlib.import_module; a cycle that is made so is not seen'},
    {'id': 'n2', 'item': 'whether a cycle at module scope breaks when the code runs',
     'status': 'not checked; an order of imports can make a cycle harmless, and the gate counts it all the same'},
    {'id': 'n3', 'item': 'whether the condition of a conditional import ever holds',
     'status': 'not checked; an import in an if or a try at module scope is at module scope'},
    {'id': 'n4', 'item': 'cycles that only type-only imports close',
     'status': 'not counted; an import under TYPE_CHECKING does not run, and that kind is decided by the name'},
    {'id': 'n5', 'item': 'layers and leaks across layers',
     'status': 'not checked; no layer is declared, so nothing is called a leak'},
    {'id': 'n6', 'item': 'whether complexity or fan-in measure how hard the code is to read',
     'status': 'not checked; they count branches and importers'},
    {'id': 'n7', 'item': 'a def, a file or a package that was moved or renamed since the baseline',
     'status': 'not followed; it is read as a new one, and the baseline is refreshed on purpose'},
    {'id': 'n8', 'item': 'that the baseline belongs to the folder that is read',
     'status': 'not checked; a baseline of another project reports its own differences, and nothing more'},
    {'id': 'n9', 'item': 'whether a module outside the tree is of the standard library or installed',
     'status': 'not decided; it is counted as outside the tree'},
    {'id': 'n10', 'item': 'files that are not .py, such as notebooks, stubs and code that a build step writes',
     'status': 'not read'},
    {'id': 'n11', 'item': 'imports between a folder and the files that stand above folder_depth',
     'status': 'not counted; such a file belongs to no folder, and the cycles of files still count it'},
]

# The closed list of codes with which a whole run is refused. The first ten are those of code-facts.
CODES = {
    'root-missing': 'the root does not exist',
    'root-not-folder': 'the root is not a folder',
    'root-unreadable': 'the root cannot be listed',
    'no-python-files': 'no file ending in .py was found',
    'too-many-files': 'the tree has more files than the limit',
    'tree-too-large': 'the files of the tree are together larger than the limit',
    'bad-option': 'an option has a value that is not allowed',
    'source-root-outside': 'a source root is not a folder inside the root',
    'too-many-options': 'more source roots or patterns than the limit',
    'preflight-failed': 'the separate process that reads the large files could not be started or ended without a result',
    'code-facts-missing': 'code-facts cannot be imported',
    'code-facts-differs': 'the installed code-facts is not the version, with the rules, that this tool was written and tested against',
    'baseline-missing': 'the baseline file does not exist or is not a file',
    'baseline-unreadable': 'the baseline file cannot be read',
    'baseline-too-large': 'the baseline file is larger than the limit',
    'baseline-not-json': 'the baseline file is not JSON of the kind this tool reads (not UTF-8, a syntax error, a number that is not an integer, nesting that is too deep)',
    'baseline-format': 'the baseline file is not of the format architecture-baseline/1',
    'baseline-malformed': 'the baseline file does not have the structure of the format: a key is missing or unknown, a value has the wrong type or is out of range, a list is not in order',
    'baseline-altered': 'the hash in the baseline file is not the hash of its content',
    'baseline-rules-differ': 'the baseline was made with other rules, or with another version of code-facts, than the ones that read it now',
    'baseline-inconsistent': 'what the baseline says about itself does not follow from its own rows',
    'baseline-exists': 'the file to be written exists; give --replace to replace a baseline on purpose',
    'not-a-baseline': 'the file to be replaced is not a baseline of this tool, and it is left as it is',
    'incomplete-input': 'something in the tree was skipped, and a baseline is made only from a tree that was read completely',
    'output-unwritable': 'an output file cannot be written, or is the same file as one that is read',
}
