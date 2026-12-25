# architecture-gate

A Python package and a command line for continuous integration. It reads the Python files of a folder and compares them with a baseline that I write on purpose, and it fails when the architecture is worse than the baseline: a cycle of imports at module scope that the baseline does not hold, between files or between folders, a def whose complexity is over the budget and was not before or is higher, or a file that is a hub, with more importers or more imports than the limit, and was not before or is more of one. The code is read and never run, and nothing is repaired. Whatever could not be read is counted and listed (a file that does not parse, a file that is too large, an import that cannot be turned into an edge), and then the verdict is `incomplete` and the exit status is not 0. The same tree and the same baseline give the same bytes of the baseline on every machine and of the report on every machine that runs the same version of Python. It needs Python 3.10 or later and [code-facts](https://github.com/mohamedtalaat-gif/code-facts) 1.0.1, which needs only the standard library.

```bash
python -m pip install .     # in a clone of this repository; pip fetches code-facts 1.0.1 from its repository
```

The baseline is written once, from a tree that is as it should be, and the file is kept in the repository. This is the baseline of `tests/fixtures/projects/clean`, four files and two imports:

```bash
python -m architecture_gate baseline tests/fixtures/projects/clean --out baseline.json
```

```
tests/fixtures/projects/clean: baseline written to baseline.json
  4 files read, 4 parsed (grammar of Python 3.13); 2 imports in the tree, 0 outside it
  cycles at module scope: 0 groups of 0 files, 0 cyclic edges; with deferred imports 0 groups of 0 files
  folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges; with deferred imports 0 groups of 0 folders
  complexity over 15: 0 defs, excess 0
  fan-in over 20: 0 files; fan-out over 20: 0 files
  input 584b042bb8a366eff0fde5e7e354430d73169b7103f63019672063d6257e666b
  baseline 02b4bd2b69fa8e9477f5115700c9988cae969303a19f771033c1fae96201e246, 1035 bytes
```

Every run of the workflow then checks the tree against that file, and a tree that is no worse passes:

```bash
python -m architecture_gate check tests/fixtures/projects/clean --baseline baseline.json
```

```
tests/fixtures/projects/clean: passed
  4 files read, 4 parsed (grammar of Python 3.13); 2 imports in the tree, 0 outside it
  cycles at module scope: 0 groups of 0 files, 0 cyclic edges (baseline: 0 groups of 0 files, 0 cyclic edges)
  folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges (baseline: 0 groups of 0 folders, 0 cyclic edges)
  with deferred imports: 0 groups of 0 files (baseline: 0 groups of 0 files); folders: 0 groups of 0 folders (baseline: 0 groups of 0 folders); not a failure
  complexity over 15: 0 defs, excess 0 (baseline: 0 defs, excess 0)
  fan-in over 20: 0 files (baseline: 0 files); fan-out over 20: 0 files (baseline: 0 files)
  worse: 0, better or gone: 0
  input 584b042bb8a366eff0fde5e7e354430d73169b7103f63019672063d6257e666b
  baseline 02b4bd2b69fa8e9477f5115700c9988cae969303a19f771033c1fae96201e246
```

A new import that closes a cycle at module scope fails the gate and exits with status 3. `tests/fixtures/projects/clean_cycle` is the same four files with one import more:

```bash
python -m architecture_gate check tests/fixtures/projects/clean_cycle --baseline baseline.json
```

```
tests/fixtures/projects/clean_cycle: failed
  4 files read, 4 parsed (grammar of Python 3.13); 3 imports in the tree, 0 outside it
  cycles at module scope: 1 group of 3 files, 3 cyclic edges (baseline: 0 groups of 0 files, 0 cyclic edges)
  folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges (baseline: 0 groups of 0 folders, 0 cyclic edges)
  with deferred imports: 1 group of 3 files (baseline: 0 groups of 0 files); folders: 0 groups of 0 folders (baseline: 0 groups of 0 folders); not a failure
  complexity over 15: 0 defs, excess 0 (baseline: 0 defs, excess 0)
  fan-in over 20: 0 files (baseline: 0 files); fan-out over 20: 0 files (baseline: 0 files)
  worse: 3, better or gone: 0
    worse: new cyclic edge: clean/a.py -> clean/b.py
    worse: new cyclic edge: clean/b.py -> clean/c.py
    worse: new cyclic edge: clean/c.py -> clean/a.py
  input 8c811bc2791b6079b38b17f178589f17316fdd1f8d176180f27c052a40176ed2
  baseline 02b4bd2b69fa8e9477f5115700c9988cae969303a19f771033c1fae96201e246
```

Whatever could not be read makes the verdict `incomplete` and the exit status 1, also when nothing is worse. `tests/fixtures/projects/broken` holds a file with a syntax error and a file with a null byte:

```bash
python -m architecture_gate check tests/fixtures/projects/broken --baseline baseline.json
```

```
tests/fixtures/projects/broken: incomplete
  4 files read, 2 parsed (grammar of Python 3.13); 0 imports in the tree, 0 outside it
  not parsed: broken/nulls.py: null-bytes
  not parsed: broken/syntax.py: syntax-error, line 1
  cycles at module scope: 0 groups of 0 files, 0 cyclic edges (baseline: 0 groups of 0 files, 0 cyclic edges)
  folder cycles at module scope: 0 groups of 0 folders, 0 cyclic edges (baseline: 0 groups of 0 folders, 0 cyclic edges)
  with deferred imports: 0 groups of 0 files (baseline: 0 groups of 0 files); folders: 0 groups of 0 folders (baseline: 0 groups of 0 folders); not a failure
  complexity over 15: 0 defs, excess 0 (baseline: 0 defs, excess 0)
  fan-in over 20: 0 files (baseline: 0 files); fan-out over 20: 0 files (baseline: 0 files)
  worse: 0, better or gone: 0
  input f9146ff56579ee492fdb6dbfd3e255a67adf514b1f073d609f7cf51f6579c9ab
  baseline 02b4bd2b69fa8e9477f5115700c9988cae969303a19f771033c1fae96201e246
```

A cycle can be one of folders. In `tests/fixtures/projects/folders` two folders import each other at module scope through different pairs of files, so that no file is in a cycle and the two folders are, and two more folders reach each other only through an import inside a def, which is counted and is not a failure:

```bash
python -m architecture_gate baseline tests/fixtures/projects/folders --out folders.baseline.json
```

```
tests/fixtures/projects/folders: baseline written to folders.baseline.json
  14 files read, 14 parsed (grammar of Python 3.13); 6 imports in the tree, 0 outside it
  cycles at module scope: 0 groups of 0 files, 0 cyclic edges; with deferred imports 0 groups of 0 files
  folder cycles at module scope: 1 group of 2 folders, 2 cyclic edges; with deferred imports 2 groups of 4 folders
  complexity over 15: 0 defs, excess 0
  fan-in over 20: 0 files; fan-out over 20: 0 files
  input d84fb59f34cb88cce432a1b1b29435da6ef57a962bcae1bfa1d9f79093bb09a8
  baseline bb307b1c8972ee87af9a685779b762038e8d0a61a6bb52b9e583801477dfe5eb, 1094 bytes
```

A run that cannot be carried out is refused with one code of a closed list, and the exit status is 2:

```bash
python -m architecture_gate check tests/fixtures/projects/clean --baseline missing.json
```

```
tests/fixtures/projects/clean: refused, baseline-missing: the baseline file does not exist or is not a file
  file: missing.json
```

```bash
python -m architecture_gate baseline tests/fixtures/projects/broken --out broken.baseline.json
```

```
tests/fixtures/projects/broken: refused, incomplete-input: something in the tree was skipped, and a baseline is made only from a tree that was read completely
  first: broken/nulls.py: null-bytes
  first: broken/syntax.py: syntax-error
  not_parsed: 2
  skipped: 0
  unresolved_imports: 0
```

Every run ends with the lines that say what the tool does not check, eleven of them, in this order:

```
  not checked: imports through a variable, getattr, eval, exec or a plugin table: not followed, because code-facts reads only the literal argument of __import__ and importlib.import_module; a cycle that is made so is not seen
  not checked: whether a cycle at module scope breaks when the code runs: not checked; an order of imports can make a cycle harmless, and the gate counts it all the same
  not checked: whether the condition of a conditional import ever holds: not checked; an import in an if or a try at module scope is at module scope
  not checked: cycles that only type-only imports close: not counted; an import under TYPE_CHECKING does not run, and that kind is decided by the name
  not checked: layers and leaks across layers: not checked; no layer is declared, so nothing is called a leak
  not checked: whether complexity or fan-in measure how hard the code is to read: not checked; they count branches and importers
  not checked: a def, a file or a package that was moved or renamed since the baseline: not followed; it is read as a new one, and the baseline is refreshed on purpose
  not checked: that the baseline belongs to the folder that is read: not checked; a baseline of another project reports its own differences, and nothing more
  not checked: whether a module outside the tree is of the standard library or installed: not decided; it is counted as outside the tree
  not checked: files that are not .py, such as notebooks, stubs and code that a build step writes: not read
  not checked: imports between a folder and the files that stand above folder_depth: not counted; such a file belongs to no folder, and the cycles of files still count it
```

| Command | Meaning |
| --- | --- |
| `baseline ROOT --out FILE` | read the folder and write the baseline; refused when anything was skipped |
| `baseline ... --replace` | replace a baseline of this tool that exists, and say what the replacement accepts |
| `baseline ... --source-root DIR`, `--exclude PATTERN`, `--max-bytes N` | the options of code-facts for the folder, as it takes them |
| `baseline ... --max-complexity N`, `--max-fan-in N`, `--max-fan-out N` | the budget of complexity of a def, and the number of importers or of imports above which a file is a hub |
| `baseline ... --folder-depth N` | a file belongs to the first N parts of its folder |
| `check ROOT --baseline FILE` | read the folder and compare it with the baseline, with the parameters that the baseline holds |
| `check ... --out FILE` | write the report here as JSON, with a line feed at the end |
| `baseline ... --json`, `check ... --json` | print the result as JSON |
| `--version` | print the version |

The exit status of `check` is 0 when nothing is worse and nothing was skipped, 1 when nothing is worse and something was skipped, 3 when something is worse, and 2 when the run is refused or the command is wrong. `baseline` exits with 0 or 2. A run that skipped something never exits with 0.

## The baseline file

The baseline is one JSON file that only `baseline` writes: ASCII, the keys in order, each row of a list on a line of its own, and a line feed at the end, so that a change to it reads as a change of lines in a review. It holds the parameters that it was made with, so `check` needs none, and the hash of its own content. This is the file that `baseline` writes for `tests/fixtures/projects/folders`:

```json
{
"content_sha256": "bb307b1c8972ee87af9a685779b762038e8d0a61a6bb52b9e583801477dfe5eb",
"cycles": [],
"fan_in": [],
"fan_out": [],
"folder_cycles": [
 ["fold/alpha","fold/beta"],
 ["fold/beta","fold/alpha"]
],
"format": "architecture-baseline/1",
"offenders": [],
"provenance": {"code_facts_rules_sha256":"1df6e8fe72f86574ad46449acc461f75d2b5f1fd46ac8f1fb12d02aa147292d2","code_facts_version":"1.0.1","input_sha256":"d84fb59f34cb88cce432a1b1b29435da6ef57a962bcae1bfa1d9f79093bb09a8","parameters":{"exclude":[],"folder_depth":2,"max_bytes":5000000,"max_complexity":15,"max_fan_in":20,"max_fan_out":20,"source_roots":["."]},"rules_sha256":"794ebdf28db34c2ce9482e386f14ad38b8ec3607a4583327730dbafec4c1dffc","tool_version":"1.0.0"},
"summary": {"cycle_edges":0,"cycle_files":0,"cycle_groups":0,"deferred_files":0,"deferred_groups":0,"excess":0,"fan_in_hubs":0,"fan_out_hubs":0,"files":14,"folder_cycle_edges":2,"folder_cycle_folders":2,"folder_cycle_groups":1,"folder_deferred_folders":4,"folder_deferred_groups":2,"functions":9,"module_scope_edges":9,"offenders":0},
"tool": "architecture-gate"
}
```

| Key | Holds |
| --- | --- |
| `content_sha256` | the SHA-256 of the canonical form of everything else in the file |
| `cycles` | the cyclic edges of files, as two paths |
| `folder_cycles` | the cyclic edges of folders, as two paths |
| `fan_in`, `fan_out` | the hubs: the file and its count |
| `format` | `architecture-baseline/1` |
| `offenders` | the defs over the budget: the file, the qualified name, nth and the complexity |
| `provenance` | the version of the tool, the SHA-256 of its rules, the version and the rules hash of code-facts, the SHA-256 of the input and the parameters |
| `summary` | the counts that the rows add up to, and the counts that no row holds (files, defs, edges, the groups that deferred imports add) |
| `tool` | `architecture-gate` |

The reader accepts nothing it does not know. A key that is not in the table, a key that is missing, a value of the wrong type or out of range, a list that is not in order or holds a row twice, a path that is not a path of a tree, a hash that is not the hash of the content, a summary that is not what the rows hold, a cyclic edge that lies on no cycle, rules of another version, and JSON that is not of the strict form (UTF-8, integers only, no key twice, at most 8 levels deep) are each refused with a code of their own. A baseline is read up to 20000000 bytes, a list has at most 200000 rows, a text at most 4096 characters, a whole number at most 1000000000 (a number of the summary 1000000000000).

A baseline is made only from a tree that was read completely. `baseline` refuses a tree in which anything was skipped, and it refuses to write over a file that exists unless `--replace` is given; the file that is replaced has to be a baseline of this tool. When it is replaced, the output says whether the old and the new baseline could be compared and what the new one accepts that the old did not.

## The report

`check --json` prints the report with the keys in order and an indent of 2, and `check --out FILE` writes it in the canonical form: the keys in order, no spaces, ASCII, and a line feed at the end. It holds no date, no machine and no path. The grammar of the Python that read the files is named in `coverage`, because an older Python cannot parse a file that is written in newer syntax and says so as `not parsed`; it is the one value of a report that differs between interpreters for the same tree.

| Key | Holds |
| --- | --- |
| `baseline` | the summary of the baseline |
| `changes` | one row for each difference from the baseline |
| `command` | `check` |
| `coverage` | the files read and parsed, the grammar of the Python that read them, the imports in the tree and outside it, and what was skipped, not parsed or not turned into an edge |
| `folder_groups` | the groups of folders that reach each other now, with their cyclic edges and the new ones |
| `format` | `architecture-gate-report/1` |
| `groups` | the groups of files that reach each other now, with their cyclic edges and the new ones |
| `not_checked` | the eleven items that the tool does not check |
| `provenance` | the version of the tool, the SHA-256 of its rules, the version and rules hash of code-facts, the SHA-256 of the input and of the baseline, and the parameters |
| `summary` | the numbers of the tree, and `failing` and `changes` |
| `tool`, `version` | `architecture-gate` and the version |
| `verdict` | `passed`, `incomplete` or `failed` |

Each row of `changes` has `check` (one of `cycles`, `folder-cycles`, `complexity`, `fan-in`, `fan-out`) and `change` (`new`, `worse`, `better` or `gone`). A row of `cycles` or of `folder-cycles` has `from` and `to`, and is `new` or `gone`. A row of `complexity` has `file`, `qualname`, `nth`, `was` and `now`. A row of `fan-in` or `fan-out` has `file`, `was` and `now`. Rows that are `new` or `worse` fail the gate and the others are reported only.

## What the numbers are

**Module scope.** An import statement runs when its file is imported if it stands at the top level of the file, in a class body, or in an if, try, for, while, match or with at those levels. code-facts calls these kinds module and conditional. An import inside a def (kind deferred) runs when the function is called, and one in the true branch of if TYPE_CHECKING (kind type-only) does not run. Only the kinds module and conditional are at module scope here.

**Module-scope edge.** An edge of code-facts, explicit or implicit, that is made by at least one import statement of the kind module or conditional. An edge made only by deferred or type-only imports is not one.

**Cycle.** A group of two or more files in which every file reaches every other file through module-scope edges: a strongly connected component, found with an iterative form of the algorithm of Tarjan, so that a chain of any length is read without recursion. A group is named by its files. A file is never joined to itself by code-facts, and a loop of one file is not a cycle here.

**Cyclic edge.** A module-scope edge whose two files lie in the same group. The baseline holds the cyclic edges. A cycle that did not exist when the baseline was made has at least one cyclic edge that the baseline does not hold, and a cyclic edge that the baseline does not hold lies on such a cycle, so that comparing the edges and comparing the cycles is the same test.

**With deferred.** The cycles again, with the edges that deferred imports make added to the module-scope edges. Their number of groups and of files is reported next to the baseline and is never a failure, because a cycle that is closed only inside functions does not run at import.

**Folder.** Of a file: the first folder_depth parts of the folder that holds it, so that with the default of 2 the folder of pkg/sub/deep/x.py is pkg/sub. A file that stands in fewer folders than folder_depth, such as pkg/__init__.py with the default, belongs to no folder here: a file at the top that every folder imports, or that imports every folder, would otherwise close a cycle with each of them through the names that a package re-exports.

**Folder edge.** An edge from one folder to another folder, for every module-scope edge that leads from a file of the first to a file of the second. A folder is never joined to itself. Folder edges are also made of the edges that deferred imports add, and those are used only for the number that is reported next to the baseline.

**Folder cycle.** A group of two or more folders in which every folder reaches every other through folder edges at module scope, found as the cycles of files are, and the folder edges that lie in a group: the cyclic folder edges, which the baseline holds. Two folders can be a cycle although no file of one is in a cycle of files, when one file of the first imports a file of the second and another file of the second imports another file of the first at module scope.

**Complexity.** The complexity that code-facts 1.0.1 gives to a def, by the rule in its README: 1, plus one for each branch, loop, except clause, comprehension clause and operand of and and or beyond the first, plus one for each case of a match with a guard or a refutable pattern, the bodies of nested defs and classes counting in their own def. The rule is not written out here so that it cannot differ from the one that counts.

**Offender.** A def whose complexity is greater than max_complexity. It is named by the file, the qualified name and nth, which is its place among the defs of that file with that qualified name, taken in the order of their lines, the first being 1. A def that is moved to another file or renamed is another def.

**Fan-in.** Of a file: the number of other files that have an explicit edge to it, whatever the kind of the import.

**Fan-out.** Of a file: the number of other files that it has an explicit edge to, whatever the kind of the import.

**Hub.** A file whose fan-in is greater than max_fan_in, or whose fan-out is greater than max_fan_out.

**Baseline.** One JSON file that holds the parameters, the cyclic edges, the offenders with their complexity, the hubs with their fan-in or fan-out and the hash of the file itself, for a tree that was read completely. Only the baseline command writes it. It never writes over a file unless --replace is given, and the check command never writes it.

**Worse.** A cyclic edge or a cyclic folder edge that the baseline does not hold; an offender that the baseline does not hold or holds with a smaller complexity; a hub that the baseline does not hold or holds with a smaller count. Anything else is not a failure: a better value and a def or a file that is gone are reported as changes.

**Skipped.** A file or folder that code-facts could not read, a file that it could not parse, and an import written in the tree that could not be turned into an edge (relative-beyond-top or dynamic-argument). Each is listed, and any of them makes the verdict incomplete. An import of a module outside the tree is counted and is not skipped.

**Verdict.** failed when anything is worse. Otherwise incomplete when anything was skipped. Otherwise passed. A failure is reported even when something was skipped, because a file that is not read can only take edges and defs away, and so can never make something look worse.

**Provenance.** The baseline and the report hold the version of the tool, the SHA-256 of its rules (the definitions above, the defaults, the limits, the closed lists and the lines that are not checked), the version and rules hash of code-facts, the SHA-256 of the input, and the parameters. They hold no date and no machine, so the same input gives the same hash on every machine.

## The problems

A whole run that cannot be carried out is refused with one code of this closed list, 25 codes. A tree that was read with something skipped is not one of these for `check`: it is an `incomplete` verdict. The detail of a refusal is printed under the line of the code.

| Code | Meaning |
| --- | --- |
| `root-missing` | the root does not exist |
| `root-not-folder` | the root is not a folder |
| `root-unreadable` | the root cannot be listed |
| `no-python-files` | no file ending in .py was found |
| `too-many-files` | the tree has more files than the limit |
| `tree-too-large` | the files of the tree are together larger than the limit |
| `bad-option` | an option has a value that is not allowed |
| `source-root-outside` | a source root is not a folder inside the root |
| `too-many-options` | more source roots or patterns than the limit |
| `preflight-failed` | the separate process that reads the large files could not be started or ended without a result |
| `code-facts-missing` | code-facts cannot be imported |
| `code-facts-differs` | the installed code-facts is not the version, with the rules, that this tool was written and tested against |
| `baseline-missing` | the baseline file does not exist or is not a file |
| `baseline-unreadable` | the baseline file cannot be read |
| `baseline-too-large` | the baseline file is larger than the limit |
| `baseline-not-json` | the baseline file is not JSON of the kind this tool reads (not UTF-8, a syntax error, a number that is not an integer, nesting that is too deep) |
| `baseline-format` | the baseline file is not of the format architecture-baseline/1 |
| `baseline-malformed` | the baseline file does not have the structure of the format: a key is missing or unknown, a value has the wrong type or is out of range, a list is not in order |
| `baseline-altered` | the hash in the baseline file is not the hash of its content |
| `baseline-rules-differ` | the baseline was made with other rules, or with another version of code-facts, than the ones that read it now |
| `baseline-inconsistent` | what the baseline says about itself does not follow from its own rows |
| `baseline-exists` | the file to be written exists; give --replace to replace a baseline on purpose |
| `not-a-baseline` | the file to be replaced is not a baseline of this tool, and it is left as it is |
| `incomplete-input` | something in the tree was skipped, and a baseline is made only from a tree that was read completely |
| `output-unwritable` | an output file cannot be written, or is the same file as one that is read |

## In a workflow

```bash
architecture-gate baseline . --out architecture-baseline.json --exclude tests
```

The options of the read (`--source-root`, `--exclude`, `--max-bytes`, the three limits and `--folder-depth`) belong to that command: they are kept in the baseline and `check` uses them, so that a check cannot read the tree in another way than the baseline was read. The file is committed. The step of the workflow installs the package and checks the tree against the file, and keeps the report:

```yaml
- name: architecture gate
  run: |
    python -m pip install "architecture-gate @ git+https://github.com/mohamedtalaat-gif/architecture-gate@1.0.0"
    architecture-gate check . --baseline architecture-baseline.json --out architecture-report.json
```

A def, a file or a folder that is moved reads as a new one, so after a move on purpose the baseline is made again with `--replace` and the change of the file is reviewed like any other.

## From Python

```python
from architecture_gate import gate

gate.create("tests/fixtures/projects/clean", "baseline.json")
report = gate.check("tests/fixtures/projects/clean", "baseline.json")
report["verdict"]                      # "passed"
report["summary"]["files"]             # 4
```

`gate.create(root, out, replace=False, **options)` writes the baseline and returns a dictionary of what was written, and `gate.check(root, baseline_path, out_path=None)` returns the report as a dictionary. Both raise `architecture_gate.errors.Refusal` when the run cannot be carried out; the exception has the `code` and the values found in `detail`. `architecture_gate.state.measure`, `architecture_gate.compare.compare` and `architecture_gate.baseline.loads` are the three parts that the two functions are made of.

## Tests

`python scripts/check_test_count.py tests` runs every test file and counts the test functions in them. The count has to equal the number that the runner reports as run and as passed (541 of 541), and a test that is skipped is a failure. The suite passes on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

- `test_graph.py`: the groups and the cyclic edges of a graph, against a reference that works from the closure of the edges, for every graph of up to four nodes with loops allowed and for thousands of random graphs, and a chain of 200000 nodes that no recursion could read.
- `test_state.py`, `test_baseline.py`, `test_check.py`, `test_cli.py`: the measurement from facts that are made up in the test, what the baseline reader accepts and refuses (every damaged file is a good one with one change), the two runs from end to end on made-up projects, the exit status of every way out and the text that is printed.
- `test_reference.py`, `test_cross_check.py`: the state of every made-up project against `tests/reader.py`, a reader of the syntax tree that shares no code with the package and none with code-facts, and the cross check of `scripts/cross_check.py` on small trees.
- `test_invariance.py`: what must not change the answer: where the tree is, what the root is called, the order in which the files were made, the order of the options, the hash seed of the interpreter, the number of threads and programs that run at once, the time zone and the language, comments, blank lines, tabs, line breaks and a byte order mark. The tool reads no coordinates, so rotation and translation have no meaning for it; the place of the tree and the order of the files are what they stand for here.
- `test_hostile.py`, `test_fuzz.py`: files that are not text, nesting that breaks the parser, a file far over the limit, names that are not names, links that loop and files that are not files; and random projects, damaged baselines and byte changes from fixed seeds. The result is a verdict or a refusal with a code of the closed list, and an exception that is not a refusal is a failure.
- `test_outputs.py`, `test_text.py`: what the two runs look at before they read the tree (a path that is not a path, a baseline over the limit or one that grew while it was read, a file to be replaced that is not a baseline, a folder, a link, the reason that is given for a baseline that is replaced), and the text that is printed, line by line, for a tree that is worse than its baseline in every way, so that no number can stand in the place of another; also the twenty rows to a list and the line that counts the rest, the order of what is read, and why a baseline is refused.
- `test_limits.py`, `test_report.py`, `test_pins.py`: every limit tried at its number and at one more, with the numbers written out and not read back from the rules, the canonical form of a report, and the names, formats, codes and lines that the README states.
- `test_faults.py`: the list of the changes of `scripts/fault_exercise.py`: every place is in the source once, no description is used twice, and every change that is said to make no difference names a test that exists.
- `test_budget.py`: the budgets of the section on limits.
- `test_readme.py`: the tables, commands, numbers and counts of this file are the real ones.

Every output of the tool has a provenance block (the input hash, the parameters, the hash of the rules and the version of the tool) and none has a date or a machine in it. The folder `tests/fixtures/projects` holds the made-up projects and `tests/fixtures/golden` the baselines and the report that the tool writes for them; the tests check that what is on disk is what `scripts/make_fixtures.py` writes.

To see whether the tests would notice a mistake, I changed the package in 448 ways by hand, each one in one place (a limit, a comparison made inclusive or exclusive, a condition turned round, a name taken from the other end, a step left out), and ran the tests on a copy for each change (`scripts/fault_exercise.py`). The tests caught 439 of them, on each of Python 3.10, 3.12 and 3.13. For the other 9 I could find no tree, no baseline and no option that the change alters, and the script lists each of them with the reason and the name of the test that holds the reason (`EQUIVALENT` in `scripts/fault_exercise.py`; `tests/test_faults.py` checks that every name is a test that exists).

`scripts/cross_check.py` compares the gate with a reader on any folder: it works out the imports between the files again from the syntax tree, with a resolver of its own that shares no code with the package or with code-facts, works out the groups, the cyclic edges, the offenders and the hubs again for four settings of the limits and three folder depths, and compares them with what the gate measured. It then adds one import to a file for a sample of the module-scope edges that lie on no cycle, once at module scope and once inside a def, and checks that the first closes a cycle that the gate fails and that the second does not. It is not part of the test run, and nothing of the package needs it.

## Limits and what the tool does not do

These numbers were measured once, on one Mac, and are kept in `tests/reference/measured.json`. The tests check that this file states them; they do not measure them again, except the budgets.

- **A baseline compares with a tree, not with a history.** The gate does not follow a def, a file or a folder that is moved or renamed: it is read as a new one, and a cycle or a hub that moves with it is new. The baseline is made again on purpose after such a change.
- **Module scope stands for "runs at import".** An import at the top of a file, in a class body or in an if, try, with, for, while or match at those levels counts, whether the condition ever holds or not, and whether the order of the imports makes the cycle harmless or not. An import inside a def and an import under `if TYPE_CHECKING` do not count. A cycle that is closed only through them is reported next to the baseline and is never a failure.
- **Only the literal import is followed.** `__import__("x")`, `importlib.import_module("x")` and `import_module("x")` with a literal are read as imports. An import through a variable, `getattr`, `eval`, `exec` or a plugin table is not seen at all (it is the first of the lines that are not checked). A call whose literal argument is relative, such as `import_module(".c")` without a package, cannot be turned into an edge, and neither can a relative import that goes above the top of the tree; each of them makes the verdict `incomplete`.
- **A folder is a path.** The folder of a file is the first `folder_depth` parts of the folder that holds it (2 by default). A file that stands in fewer folders than that, such as the `__init__.py` of the package, belongs to no folder, so an import between it and a folder is not counted for folders; the cycles of files still count it. `folder_depth` is a choice, and the defaults of 15, 20, 20 and 2 are mine, not a standard.
- **Complexity and fan-in are counts.** They count branches and importers, and they do not measure how hard the code is to read. The complexity is the one that code-facts 1.0.1 gives, and the budget and the limits of hubs are parameters of the baseline.
- **A tree that cannot be read completely has no baseline.** A file that does not parse, a file over the size limit, a file that cannot be read and an import that cannot be turned into an edge make `baseline` refuse and `check` say `incomplete`. A file that is not Python (notebooks, stubs, code that a build step writes) is not read.
- **The module outside the tree is not classified.** An import of a module that is not in the tree is counted as outside the tree, and the gate does not decide whether it is of the standard library or installed.
- **Two trees that are not published.** The counts below are copied from the output of `scripts/cross_check.py`: no test of this repository can read the two trees, so the tests check that this text states the numbers that are stored in `tests/reference/measured.json` and nothing else (not checked: that the stored numbers are those of the trees). The first holds 58 files: 0 groups of files and 0 groups of folders are cycles at module scope, and with the imports inside defs added there are 1 group of 3 files in all and 1 group of 4 folders in all. The second holds 190 files: 0 groups of files and 1 group of folders are cycles at module scope, and with the imports inside defs added there are 3 groups of 22 files in all and 2 groups of 4 folders in all. I added to each tree, one at a time, an import at module scope that closes a cycle, in 12 places of each tree: the gate found it as new in 12 of 12, and the same import written inside a def added no cycle in 12 of 12.
- **The numbers are exact counts.** They are counts of what a syntax tree holds, so they carry no sampling error and no numerical error, and two runs on the same tree give the same bytes. What can make them differ from the code that runs is not an error bar: it is listed in every report as skipped or as not checked.
- **Nothing is read from the network and no coordinates are read.** There is no link to measure, so the budgets below are those of one machine, and the invariances of rotation and translation of a structure have no meaning here.
- **The limits of the run.** At most 8 source roots and 64 patterns of at most 200 characters; a file of at most 5000000 bytes by default and 50000000 with `--max-bytes` (at least 1000); a budget of complexity from 1 to 1000; a limit of importers or imports from 1 to 10000; a depth of folders from 1 to 8; and a baseline of at most 20000000 bytes and 200000 rows to a list. Beyond a limit the run is refused with `bad-option` or `baseline-too-large`.
- **Only one machine, and no network.** I ran the tests on a Mac. The workflow runs them on Linux with Python 3.10, 3.12 and 3.13. I did not run them on Windows, and I did not measure a run over a network folder or on a slow disk.

### Budgets

Measured with `scripts/measure_budget.py` and held by `tests/test_budget.py` at the limit of the last column. A limit of time is between 7 and 16 times the measured time, a limit of memory between 2 and 5 times the measured peak, and a limit of a size between 1.2 and 1.7 times the measured size (the tests check both ends), so that a slower machine does not fail a correct tool and a change that makes it many times slower does.

| What | Python 3.10 | Python 3.12 | Python 3.13 | Limit of the test |
| --- | --- | --- | --- | --- |
| baseline of the part of the standard library | 1.04 s | 1.33 s | 1.51 s | 20.00 s |
| check of the part of the standard library | 1.18 s | 1.36 s | 1.54 s | 20.00 s |
| baseline file of the part of the standard library | 23,396 bytes | 24,869 bytes | 26,169 bytes | 40,000 bytes |
| baseline of a file of 4000 defs over the budget | 1.23 s | 1.22 s | 1.26 s | 20.00 s |
| check of the same file | 1.15 s | 1.66 s | 1.25 s | 20.00 s |
| baseline file of the same file | 251,934 bytes | 251,934 bytes | 251,934 bytes | 380,000 bytes |
| bytes for each def over the budget in the baseline | 63.0 | 63.0 | 63.0 | 95.0 |
| baseline of a ring of 3000 files | 0.18 s | 0.16 s | 0.18 s | 2.50 s |
| check of the ring | 0.19 s | 0.17 s | 0.21 s | 2.50 s |
| baseline file of the ring | 76,830 bytes | 76,830 bytes | 76,830 bytes | 115,000 bytes |
| bytes for each cyclic edge in the baseline | 25.6 | 25.6 | 25.6 | 39.0 |
| baseline of 3000 files that import one file | 0.17 s | 0.15 s | 0.18 s | 2.50 s |
| check of the same files | 0.18 s | 0.15 s | 0.17 s | 2.50 s |
| baseline file of the same files | 1,075 bytes | 1,075 bytes | 1,075 bytes | 1,400 bytes |
| check that gives the largest report | 1.41 s | 1.23 s | 1.23 s | 15.00 s |
| largest report, as JSON | 406,394 bytes | 406,394 bytes | 406,394 bytes | 610,000 bytes |
| bytes for each row of a report | 101.6 | 101.6 | 101.6 | 153.0 |
| peak memory of the check of the standard library part | 101 MB | 103 MB | 105 MB | 420 MB |

Each time is the least of two runs in one process. The part of the standard library is the part of the library that every program uses, without the tests, the tools and the bundled data. The file of defs holds 4000 defs that are all over the budget, the ring is 3000 files that import one another in a ring, and the hub is 3000 files that import one file. The test reads the peak memory of a new process from the process itself: from `/proc/self/status` (`VmHWM`) on Linux, and from `getrusage` on a Mac.

### Comparison with a reader

`scripts/cross_check.py` on copies of the standard library of Python 3.11 and 3.14 (the parts that I list under the budgets) and on the two trees that are not published (counts only), with 12 places tried for each folder, the import added once at module scope and once inside a def. Every state agreed with the reader of the tests. The table gives the numbers that the script printed, one row for the interpreters that gave the same numbers:

| Folder | Python | Files | Defs | Edges | At module scope | Cyclic edges | Cyclic folder edges | Over 15 | Hubs at 20 | Injected | Differ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| standard library 3.11 | 3.10, 3.12, 3.13 | 374 | 12,122 | 1,834 | 1,546 | 16 | 0 | 269 | 15 | 24 | 0 |
| standard library 3.14 | 3.10 | 416 | 11,948 | 1,989 | 1,607 | 24 | 0 | 262 | 20 | 24 | 0 |
| standard library 3.14 | 3.12, 3.13 | 416 | 12,721 | 2,077 | 1,681 | 58 | 0 | 285 | 23 | 24 | 0 |
| first private tree | 3.10, 3.12, 3.13 | 58 | 439 | 163 | 95 | 0 | 0 | 15 | 1 | 24 | 0 |
| second private tree | 3.10, 3.12, 3.13 | 190 | 1,457 | 678 | 366 | 0 | 2 | 67 | 7 | 24 | 0 |

An interpreter reads only the grammar that it knows: a file of the library of Python 3.14 that it cannot parse is counted as not parsed and the verdict is `incomplete`, so the rows of that library differ between the interpreters that ran them, and the number of files in them is the number read.

## Data and credits

The projects and the files in the tests are made up. The standard library files that the budgets and the cross check read are those of the Python that runs them. The tool reads code only through [code-facts](https://github.com/mohamedtalaat-gif/code-facts) (MIT licence).

## Licence

MIT, see `LICENSE`.
