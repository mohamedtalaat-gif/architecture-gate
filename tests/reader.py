"""
A reader of a folder of Python files that shares no code with the package, and no code with code-facts either. It uses the `ast` module of the
interpreter and works out again, from the written definitions, the files, the imports with their kind, the edges between the files, the
complexity of every def, and the groups of files that reach each other (by the closure of the edges and not by Tarjan). The tests and the cross
check compare the package with it. MIT licence.
"""
import ast
import os

EXCLUDED = ('.git', '.hg', '.svn', '__pycache__', '.mypy_cache', '.pytest_cache', '.ruff_cache', '.tox', '.nox', '.eggs', '.ipynb_checkpoints',
            'node_modules')
MODULE_SCOPE = ('module', 'conditional')
WITH_DEFERRED = ('module', 'conditional', 'deferred')
TRY = tuple(c for c in (ast.Try, getattr(ast, 'TryStar', None)) if c is not None)


def py_files(root, exclude_names=()):
    """The relative paths, written with /, of the regular files that end in .py, without following a link and without entering the folders that are named."""
    found = []
    for folder, dirs, names in os.walk(root, followlinks=False):
        keep = []
        for d in sorted(dirs):
            full = os.path.join(folder, d)
            if d in EXCLUDED or d in exclude_names or os.path.islink(full) or os.path.lexists(os.path.join(full, 'pyvenv.cfg')):
                continue
            keep.append(d)
        dirs[:] = keep
        for n in sorted(names):
            full = os.path.join(folder, n)
            if n.endswith('.py') and os.path.isfile(full) and not os.path.islink(full):
                found.append(os.path.relpath(full, root).replace(os.sep, '/'))
    return sorted(found)


class Tree:
    """The module names of the files, and the answer to which file a dotted name is."""

    def __init__(self, files, source_roots=('.',)):
        self.files = list(files)
        self.module = {}
        for f in self.files:
            for r in source_roots:
                prefix = '' if r == '.' else r.rstrip('/') + '/'
                if f.startswith(prefix):
                    parts = f[len(prefix):-3].split('/')
                    if parts[-1] == '__init__':
                        parts = parts[:-1]
                    self.module[f] = '.'.join(parts)
                    break
        self.file_of = {}
        for f in self.files:
            if f in self.module and self.module[f] != '':
                self.file_of.setdefault(self.module[f], f)

    def is_package(self, f):
        return f.endswith('/__init__.py') or f == '__init__.py'

    def package_of(self, f):
        """The dotted name of the package that holds the file (the file itself when it is an __init__.py)."""
        m = self.module.get(f)
        if m is None:
            return None
        return m if self.is_package(f) else m.rpartition('.')[0]

    def parents(self, name):
        """The __init__.py files of the packages that stand above the module with this dotted name."""
        parts = name.split('.')
        out = []
        for i in range(1, len(parts)):
            f = self.file_of.get('.'.join(parts[:i]))
            if f is not None and self.is_package(f):
                out.append(f)
        return out

    def encloses(self, package_file, f):
        """The package file is an __init__.py of a package that holds the file f at any depth, or f itself."""
        if not self.is_package(package_file):
            return False
        pkg = self.module[package_file]
        mine = self.module.get(f)
        return mine is not None and (mine == pkg or mine.startswith(pkg + '.')) if pkg else True


def _is_type_checking(test):
    return (isinstance(test, ast.Name) and test.id == 'TYPE_CHECKING') or (isinstance(test, ast.Attribute) and test.attr == 'TYPE_CHECKING')


def _bindings(tree):
    """{name: number of places in the file that bind it}: an import, a def or class, an assignment, a parameter, a loop or with target, a handler name."""
    count = {}

    def bind(name):
        count[name] = count.get(name, 0) + 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                bind(a.asname or a.name.partition('.')[0])
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                bind(a.asname or a.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bind(node.name)
        elif isinstance(node, ast.arg):
            bind(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bind(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bind(node.name)
    return count


def _literal_import(node, count, forms):
    """The dotted name that a call of __import__ or importlib.import_module imports, when its first argument is a string and the name that is called is the
    real one (a name that nothing else in the file binds); None for any other call and for a name that starts with a point or is given a level."""
    if not isinstance(node, ast.Call) or not node.args or not (isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
        return None
    f = node.func
    real = False
    if isinstance(f, ast.Name) and f.id == '__import__':
        real = count.get('__import__', 0) == 0
    elif isinstance(f, ast.Name) and f.id == 'import_module':
        real = count.get('import_module', 0) == 1 and 'from importlib import import_module' in forms
    elif isinstance(f, ast.Attribute) and f.attr == 'import_module' and isinstance(f.value, ast.Name) and f.value.id == 'importlib':
        real = count.get('importlib', 0) == 1 and 'import importlib' in forms
    if not real or any(k.arg == 'level' for k in node.keywords) or node.args[0].value.startswith('.') or not node.args[0].value:
        return None
    return node.args[0].value


def statements(tree):
    """
    Every import of a parsed file, as (line, col, node, kind): the import statements, and the calls of __import__ and importlib.import_module whose first
    argument is a string (as an Import node of that name). The kind is decided by where the statement or the call stands.
    """
    out = []
    count = _bindings(tree)
    forms = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import) and any(a.name == 'importlib' and a.asname is None for a in n.names):
            forms.add('import importlib')
        if isinstance(n, ast.ImportFrom) and n.level == 0 and n.module == 'importlib' and any(a.name == 'import_module' and a.asname is None for a in n.names):
            forms.add('from importlib import import_module')

    def visit(node, in_def, type_only, branching):
        kind = 'type-only' if type_only else 'deferred' if in_def else 'conditional' if branching else 'module'
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            out.append((node.lineno, node.col_offset, node, kind))
            return
        name = _literal_import(node, count, forms)
        if name is not None:
            out.append((node.lineno, node.col_offset, ast.Import(names=[ast.alias(name=name, asname=None)]), kind))
        for field, value in ast.iter_fields(node):
            children = value if isinstance(value, list) else [value]
            for child in children:
                if not isinstance(child, ast.AST):
                    continue
                d, t, b = in_def, type_only, branching
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and field == 'body':
                    d = True
                elif isinstance(node, ast.If):
                    if field == 'body' and _is_type_checking(node.test):
                        t = True
                    elif field in ('body', 'orelse'):
                        b = True
                elif isinstance(node, (ast.For, ast.AsyncFor, ast.While) + TRY) and field in ('body', 'orelse', 'handlers', 'finalbody'):
                    b = True
                elif isinstance(node, ast.match_case) and field == 'body':
                    b = True
                elif isinstance(node, ast.Match) and field == 'cases':
                    b = True
                visit(child, d, t, b)
    visit(tree, False, False, False)
    out.sort(key=lambda s: (s[0], s[1]))
    return out


def base_of(tree, f, level, module):
    """The dotted name that a from-import starts from, or None when a relative import goes above the top."""
    if level == 0:
        return module or ''
    pkg = tree.package_of(f)
    if pkg is None:
        return None
    parts = pkg.split('.') if pkg else []
    up = level - 1
    if up > len(parts):
        return None
    parts = parts[:len(parts) - up]
    if module:
        parts = parts + module.split('.')
    return '.'.join(parts)


def targets(tree, f, node):
    """The edges that an import statement makes from the file f: {(to, relation)}."""
    explicit, implicit = [], []
    if isinstance(node, ast.Import):
        for a in node.names:
            t = tree.file_of.get(a.name)
            if t is not None:
                explicit.append(t)
            implicit.extend(tree.parents(a.name))
    else:
        base = base_of(tree, f, node.level, node.module)
        if base is None:
            return set()
        t = tree.file_of.get(base) if base else None
        subs = []
        for a in node.names:
            subs.append(None if a.name == '*' else tree.file_of.get(base + '.' + a.name if base else a.name))
        if t is not None:
            names_of_own = any(a.name == '*' or s is None for a, s in zip(node.names, subs))
            if names_of_own or not tree.is_package(t):
                explicit.append(t)
            else:
                implicit.append(t)
        for s, a in zip(subs, node.names):
            if s is not None:
                explicit.append(s)
                implicit.extend(tree.parents(base + '.' + a.name if base else a.name))
        if base:
            implicit.extend(tree.parents(base))
    out = set()
    for e in explicit:
        if e != f:
            out.add((e, 'explicit'))
    for i in implicit:
        if i != f and not tree.encloses(i, f) and (i, 'explicit') not in out:
            out.add((i, 'implicit'))
    return out


def edges(tree, parsed):
    """{(from, to): {'relation': 'explicit' or 'implicit', 'kinds': set}} for the parsed files."""
    out = {}
    for f, t in parsed.items():
        for _, _, node, kind in statements(t):
            for to, relation in targets(tree, f, node):
                row = out.setdefault((f, to), {'relation': 'implicit', 'kinds': set()})
                row['kinds'].add(kind)
                if relation == 'explicit':
                    row['relation'] = 'explicit'
    return out


def reach(nodes, pairs):
    """{node: set of nodes reachable by one or more edges}, by a search from each node (no recursion)."""
    out = {n: set() for n in nodes}
    adj = {n: [] for n in nodes}
    for a, b in pairs:
        if a != b and a in adj and b in adj:
            adj[a].append(b)
    for n in nodes:
        seen = set()
        todo = list(adj[n])
        while todo:
            m = todo.pop()
            if m not in seen:
                seen.add(m)
                todo.extend(adj[m])
        out[n] = seen
    return out


def cycles(nodes, pairs):
    """(groups, cyclic edges): the sets of files that reach each other, and the edges with both ends in one group, by the closure of the edges."""
    r = reach(nodes, pairs)
    groups = []
    seen = set()
    for n in sorted(nodes, key=lambda s: s.encode('utf-8', 'surrogateescape')):
        if n in seen or n not in r[n]:
            continue
        g = sorted({m for m in r[n] if n in r[m]} | {n}, key=lambda s: s.encode('utf-8', 'surrogateescape'))
        seen.update(g)
        groups.append(g)
    home = {m: i for i, g in enumerate(groups) for m in g}
    cyc = sorted({(a, b) for a, b in pairs if a != b and a in home and b in home and home[a] == home[b]},
                 key=lambda e: (e[0].encode('utf-8', 'surrogateescape'), e[1].encode('utf-8', 'surrogateescape')))
    return groups, cyc


def _irrefutable(p):
    if isinstance(p, ast.MatchAs):
        return p.pattern is None or _irrefutable(p.pattern)
    if isinstance(p, ast.MatchOr):
        return any(_irrefutable(q) for q in p.patterns)
    return False


def complexity_of(fn):
    """The complexity of one def by the written rule, counting each syntax node once."""
    total = 1
    # the body and the decorators and defaults of what is nested are counted here, the bodies of nested defs and classes are not
    todo = [s for s in fn.body]
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            todo.extend(n.decorator_list)
            todo.extend(n.args.defaults)
            todo.extend(d for d in n.args.kw_defaults if d is not None)
            continue
        if isinstance(n, ast.ClassDef):
            todo.extend(n.decorator_list)
            todo.extend(n.bases)
            todo.extend(k.value for k in n.keywords)
            continue
        if isinstance(n, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)):
            total += 1
        elif isinstance(n, ast.comprehension):
            total += 1 + len(n.ifs)
        elif isinstance(n, ast.BoolOp):
            total += len(n.values) - 1
        elif isinstance(n, ast.match_case):
            if n.guard is not None or not _irrefutable(n.pattern):
                total += 1
        if isinstance(n, ast.AnnAssign):
            todo.append(n.target)
            if n.value is not None:
                todo.append(n.value)
            continue
        todo.extend(ast.iter_child_nodes(n))
    return total


def defs(tree):
    """[(qualname, line, complexity)] of every def of a parsed file, in the order of the lines."""
    out = []

    def visit(node, prefix, in_def):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = prefix + child.name
                out.append((q, child.lineno, complexity_of(child)))
                visit(child, q + '.<locals>.', True)
            elif isinstance(child, ast.ClassDef):
                visit(child, prefix + child.name + '.', in_def)
            else:
                visit(child, prefix, in_def)
    visit(tree, '', False)
    out.sort(key=lambda r: (r[1], r[0]))
    return out


def read(root, source_roots=('.',), exclude_names=()):
    """Everything that the tests compare, for a folder: {'files', 'parsed', 'edges', 'defs'}. A file that does not parse is left out of parsed."""
    files = py_files(root, exclude_names)
    parsed = {}
    for f in files:
        try:
            with open(os.path.join(root, *f.split('/')), 'rb') as fh:
                parsed[f] = ast.parse(fh.read())
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
    tree = Tree(files, source_roots)
    return {'files': files, 'parsed': sorted(parsed), 'edges': edges(tree, parsed), 'defs': {f: defs(t) for f, t in parsed.items()}, 'tree': tree}


def folder_of(path, depth):
    """The folder of a file made of the first `depth` parts of its directory, or None when the directory has fewer parts than that."""
    directory = path.rsplit('/', 1)[0] if '/' in path else ''
    parts = directory.split('/') if directory else []
    return '/'.join(parts[:depth]) if len(parts) >= depth else None


def expected_state(root, source_roots=('.',), max_complexity=15, max_fan_in=20, max_fan_out=20, folder_depth=2):
    """
    The state that the gate should hold for a folder, worked out from the reader alone: the cyclic edges at module scope, the groups, the number of
    groups and files that deferred imports add, the offenders with their place among defs of one name, and the hubs.
    """
    r = read(root, source_roots)
    files = r['files']
    module = [e for e, v in r['edges'].items() if v['kinds'] & set(MODULE_SCOPE)]
    wide = [e for e, v in r['edges'].items() if v['kinds'] & set(WITH_DEFERRED)]
    groups, cyc = cycles(files, module)
    wide_groups, _ = cycles(files, wide)
    folders = sorted({folder_of(f, folder_depth) for f in files if folder_of(f, folder_depth) is not None})

    def between_folders(pairs):
        return {(folder_of(a, folder_depth), folder_of(b, folder_depth)) for a, b in pairs
                if folder_of(a, folder_depth) is not None and folder_of(b, folder_depth) is not None and folder_of(a, folder_depth) != folder_of(b, folder_depth)}
    folder_groups, folder_cyc = cycles(folders, between_folders(module))
    folder_wide_groups, _ = cycles(folders, between_folders(wide))
    into, outof = {}, {}
    for (a, b), v in r['edges'].items():
        if v['relation'] == 'explicit' and a != b:
            into.setdefault(b, set()).add(a)
            outof.setdefault(a, set()).add(b)
    offenders = {}
    for f, ds in r['defs'].items():
        seen = {}
        for q, line, c in ds:
            seen[q] = seen.get(q, 0) + 1
            if c > max_complexity:
                offenders[(f, q, seen[q])] = c
    return {
        'cycles': cyc, 'groups': groups, 'deferred_groups': len(wide_groups), 'deferred_files': sum(len(g) for g in wide_groups),
        'folder_cycles': folder_cyc, 'folder_groups': folder_groups, 'folder_deferred_groups': len(folder_wide_groups),
        'folder_deferred_folders': sum(len(g) for g in folder_wide_groups),
        'offenders': offenders, 'fan_in': {f: len(s) for f, s in into.items() if len(s) > max_fan_in},
        'fan_out': {f: len(s) for f, s in outof.items() if len(s) > max_fan_out}, 'files': len(files),
        'complete': len(r['parsed']) == len(files),
    }
