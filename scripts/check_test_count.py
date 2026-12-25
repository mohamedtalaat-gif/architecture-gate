"""
Runs the tests and checks that every test written was run and passed.

`unittest` is content with a test method that never registers, for instance one in a class that does not derive from
TestCase, or one defined after a `return` in a helper. So this counts the functions whose name starts with `test` in the test
files (by reading the source, not by importing it) and compares that with the number the runner reports as run and as passed.
Any difference, any skipped test, any expected failure, any failure or error fails the check.

    python scripts/check_test_count.py [folder] [--min N]      folder defaults to tests

--min N is a floor: fewer than N tests is a failure, so a test cannot disappear unnoticed. I raise it when I add tests, and I
do not lower it without saying why in the commit message. MIT licence.
"""
import ast
import os
import sys
import unittest


def declared(folder):
    """The number of functions named test* in the files test_*.py of the folder, counted from the source."""
    n = 0
    for name in sorted(os.listdir(folder)):
        if name.startswith('test_') and name.endswith('.py'):
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                tree = ast.parse(f.read(), name)
            n += sum(1 for node in ast.walk(tree)
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test'))
    return n


def run(folder):
    """Discover and run the tests of the folder. Returns the result of the run."""
    top = os.path.dirname(os.path.abspath(folder))
    suite = unittest.TestLoader().discover(os.path.abspath(folder), pattern='test_*.py', top_level_dir=top)
    runner = unittest.TextTestRunner(stream=sys.stderr, verbosity=0)
    return runner.run(suite)


def main(argv):
    folder = 'tests'
    floor = 0
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == '--min':
            floor = int(args.pop(0))
        else:
            folder = a
    top = os.path.dirname(os.path.abspath(folder))
    if top not in sys.path:
        sys.path.insert(0, top)
    n_declared = declared(folder)
    result = run(folder)
    n_run = result.testsRun
    bad = len(result.failures) + len(result.errors)
    skipped = len(result.skipped) + len(result.expectedFailures) + len(result.unexpectedSuccesses)
    n_passed = n_run - bad - skipped
    problems = []
    if n_declared != n_run:
        problems.append('%d tests declared but %d run' % (n_declared, n_run))
    if bad:
        problems.append('%d failed or errored' % bad)
    if skipped:
        problems.append('%d skipped or expected to fail' % skipped)
    if n_run < floor:
        problems.append('%d tests run, fewer than the floor of %d' % (n_run, floor))
    if problems:
        print('FAIL: ' + '; '.join(problems) + ' (%d declared, %d run, %d passed)' % (n_declared, n_run, n_passed))
        return 1
    print('ok: %d tests declared, %d run, %d passed' % (n_declared, n_run, n_passed))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
