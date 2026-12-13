#!/usr/bin/env python3
from __future__ import annotations

import ast
import itertools
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "mylinux"

HOLE = "\x00"
ITEM, ITER = "item", "iter"
MAX_TEXTS = 64
CLASS_TOKEN = re.compile(r"\.(-?[A-Za-z_][\w-]*)(" + HOLE + ")?")
CSS_BLOCK = re.compile(r"\{[^{}]*:[^{}]*\}")
NAME_TOKEN = re.compile(r"^-?[A-Za-z_][\w-]*$")
CLASS_METHODS = {"add_css_class": 0, "remove_css_class": 0, "has_css_class": 0, "set_css_classes": 0}
CLASS_KEYWORDS = {"css_classes"}
SAME_CONTAINER = {"list", "tuple", "set", "sorted", "reversed"}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
SCOPES = FUNCTIONS + (ast.Lambda,)

ADWAITA_CLASSES = {
    "accent", "background", "body", "boxed-list", "boxed-list-separate", "caption", "caption-heading", "card",
    "circular", "destructive-action", "dim-label", "dimmed", "error", "flat", "frame", "heading", "linked",
    "monospace", "navigation-sidebar", "numeric", "opaque", "osd", "pill", "property", "raised", "success",
    "suggested-action", "title-1", "title-2", "title-3", "title-4", "toolbar", "view", "warning",
}

Steps = tuple[str | int, ...]


@dataclass
class Names:
    exact: set[str] = field(default_factory=set)
    prefixes: set[str] = field(default_factory=set)

    def add(self, other: Names) -> None:
        self.exact |= other.exact
        self.prefixes |= other.prefixes

    def covers(self, name: str) -> bool:
        return name in self.exact or any(name.startswith(p) for p in self.prefixes)

    def covers_prefix(self, prefix: str) -> bool:
        return (any(prefix.startswith(p) or p.startswith(prefix) for p in self.prefixes)
                or any(n.startswith(prefix) for n in self.exact))


def _template(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else HOLE for v in node.values)
    return None


def _selectors(css: str) -> str:
    depth, out = 0, []
    for char in css:
        if char in "{}":
            depth = depth + 1 if char == "{" else max(0, depth - 1)
            out.append(" ")
        elif depth == 0:
            out.append(char)
    return "".join(out)


def _looks_like_css(text: str) -> bool:
    return CSS_BLOCK.search(text) is not None


def _defined_in(text: str) -> Names:
    names = Names()
    for match in CLASS_TOKEN.finditer(_selectors(text)):
        (names.prefixes if match.group(2) else names.exact).add(match.group(1))
    return names


def _split(text: str) -> Names:
    names = Names()
    for token in text.split():
        head = token.split(HOLE, 1)[0]
        if HOLE in token and head:
            names.prefixes.add(head)
        elif HOLE not in token and NAME_TOKEN.match(token):
            names.exact.add(token)
    return names


def _module_name(path: Path) -> str:
    parts = path.resolve().with_suffix("").parts
    start = len(parts) - 1 - parts[::-1].index("mylinux") if "mylinux" in parts else len(parts) - 1
    return ".".join(parts[start:]).removesuffix(".__init__")


def _split_all(texts: set[str]) -> Names:
    names = Names()
    for text in texts:
        names.add(_split(text))
    return names


def _is_list(node: ast.AST) -> bool:
    if isinstance(node, (ast.List, ast.Tuple, ast.ListComp)):
        return True
    if isinstance(node, ast.IfExp):
        return _is_list(node.body) or _is_list(node.orelse)
    return isinstance(node, ast.BoolOp) and any(_is_list(v) for v in node.values)


def _call_name(call: ast.Call) -> str:
    func = call.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _is_self(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id == "self"


def _parameter(function: ast.AST, name: str) -> tuple[bool, ast.AST | None]:
    args = function.args
    positional = args.posonlyargs + args.args
    defaults = dict(zip([a.arg for a in positional[len(positional) - len(args.defaults):]], args.defaults))
    defaults |= {a.arg: d for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None}
    names = {a.arg for a in positional + args.kwonlyargs} | ({args.vararg.arg} if args.vararg else set())
    return name in names, defaults.get(name)


class Module:
    def __init__(self, path: Path, name: str) -> None:
        self.path = path
        self.name = name
        self.tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        self.scope: dict[ast.AST, ast.AST] = {}
        self.bindings: dict[tuple[ast.AST, str], list[tuple[ast.AST, Steps]]] = {}
        self.attributes: dict[str, list[tuple[ast.AST, Steps]]] = {}
        self.imports: dict[str, tuple[str, str]] = {}
        self.css_nodes: set[ast.AST] = set()
        self._visit(self.tree, self.tree, in_fstring=False)

    def _visit(self, node: ast.AST, scope: ast.AST, in_fstring: bool) -> None:
        self.scope[node] = scope
        text = _template(node)
        if text is not None and not in_fstring and _looks_like_css(text):
            self.css_nodes.add(node)
        if isinstance(node, ast.Import):
            self.imports |= {a.asname or a.name: (a.name, "") for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            source = self._absolute(node.module or "", node.level)
            self.imports |= {a.asname or a.name: (source, a.name) for a in node.names}
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                self._bind(target, node.value, (), scope)
        elif isinstance(node, (ast.For, ast.comprehension)):
            self._bind(node.target, node.iter, (ITER,), scope)
        inner = node if isinstance(node, SCOPES) else scope
        for child in ast.iter_child_nodes(node):
            self._visit(child, inner, in_fstring or isinstance(node, ast.JoinedStr))

    def _absolute(self, module: str, level: int) -> str:
        if not level:
            return module
        package = self.name.split(".")[:-level]
        return ".".join(package + ([module] if module else []))

    def _bind(self, target: ast.AST, value: ast.AST, path: Steps, scope: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self.bindings.setdefault((scope, target.id), []).append((value, path))
        elif isinstance(target, ast.Attribute) and _is_self(target.value):
            self.attributes.setdefault(target.attr, []).append((value, path))
        elif isinstance(target, (ast.Tuple, ast.List)):
            for index, element in enumerate(target.elts):
                self._bind(element, value, path + (index,), scope)

    def literals(self) -> set[str]:
        found = set()
        for node in ast.walk(self.tree):
            if node not in self.css_nodes and isinstance(node, ast.Constant) and isinstance(node.value, str):
                found |= set(node.value.split())
        return found


class Checker:
    def __init__(self, paths: list[Path]) -> None:
        self.modules = [Module(p, _module_name(p)) for p in paths]
        self.functions: dict[tuple[str, str], list[tuple[Module, ast.AST, int]]] = {}
        self.globals: dict[tuple[str, str], list[tuple[Module, ast.AST, Steps]]] = {}
        for module in self.modules:
            self._index(module)
        self.class_parameters: set[tuple[int, str, Steps]] = set()
        self._cache: dict[tuple[int, Steps], Names] = {}

    def _index(self, module: Module) -> None:
        for (scope, name), values in module.bindings.items():
            if scope is module.tree:
                self.globals.setdefault((module.name, name), []).extend((module, v, p) for v, p in values)
        methods = set()
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, FUNCTIONS):
                        methods.add(item)
                        key = node.name if item.name == "__init__" else item.name
                        self.functions.setdefault((module.name, key), []).append((module, item, 1))
        for node in ast.walk(module.tree):
            if isinstance(node, FUNCTIONS) and node not in methods:
                self.functions.setdefault((module.name, node.name), []).append((module, node, 0))

    def defined(self, module: Module) -> Names:
        names = Names()
        for node in module.css_nodes:
            for text in self.texts(module, node):
                names.add(_defined_in(text))
        return names

    def texts(self, module: Module, node: ast.AST) -> set[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return {node.value}
        if isinstance(node, ast.JoinedStr):
            return self._joined_texts(module, node)
        if isinstance(node, (ast.Name, ast.Attribute, ast.IfExp, ast.Call)):
            options = set()
            for owner, child, path in self._sources(module, node, (), mark=False):
                options |= self.texts(owner, child) if not path else {HOLE}
            return options or {HOLE}
        return {HOLE}

    def _joined_texts(self, module: Module, node: ast.JoinedStr) -> set[str]:
        holes = {ast.dump(p.value): p.value for p in node.values if isinstance(p, ast.FormattedValue)}
        keys = list(holes)
        choices = [sorted(self.texts(module, holes[k])) for k in keys]
        if math.prod(len(c) for c in choices) > MAX_TEXTS:
            choices = [[" ".join(c)] for c in choices]
        results = set()
        for combination in itertools.product(*choices):
            chosen = dict(zip(keys, combination))
            results.add("".join(chosen[ast.dump(p.value)] if isinstance(p, ast.FormattedValue) else p.value
                                for p in node.values))
        return results

    def resolve(self, module: Module, node: ast.AST, path: Steps = ()) -> Names:
        key = (id(node), path)
        if key not in self._cache:
            self._cache[key] = Names()
            self._cache[key] = self._resolve(module, node, path)
        return self._cache[key]

    def _resolve(self, module: Module, node: ast.AST, path: Steps) -> Names:
        if isinstance(node, ast.JoinedStr):
            return _split_all(self.texts(module, node)) if not path else Names()
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return _split(node.value) if not path else Names()
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and not path:
            if not (_is_list(node.left) or _is_list(node.right)):
                joined = {a + b for a in self.texts(module, node.left) for b in self.texts(module, node.right)}
                if any(text.strip(HOLE) for text in joined):
                    return _split_all(joined)
        names = Names()
        for owner, child, child_path in self._sources(module, node, path):
            names.add(self.resolve(owner, child, child_path))
        return names

    def _sources(self, module: Module, node: ast.AST, path: Steps,
                 mark: bool = True) -> list[tuple[Module, ast.AST, Steps]]:
        if isinstance(node, ast.Call):
            return self._call_sources(module, node, path)
        if isinstance(node, ast.Name):
            return self._name_sources(module, node, path, mark)
        if isinstance(node, ast.Attribute):
            if _is_self(node.value):
                return [(module, v, p + path) for v, p in module.attributes.get(node.attr, [])]
            owner = self._imported_module(module, node.value)
            return [(m, v, p + path) for m, v, p in self.globals.get((owner, node.attr), [])]
        return [(module, child, child_path) for child, child_path in self._children(node, path)]

    def _children(self, node: ast.AST, path: Steps) -> list[tuple[ast.AST, Steps]]:
        head, rest = (path[0], path[1:]) if path else (None, ())
        if isinstance(node, ast.BinOp):
            return [(node.left, path), (node.right, path)]
        if isinstance(node, ast.IfExp):
            return [(node.body, path), (node.orelse, path)]
        if isinstance(node, ast.BoolOp):
            return [(value, path) for value in node.values]
        if isinstance(node, ast.Starred):
            return [(node.value, path)]
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            if isinstance(head, int):
                return [(node.elts[head], rest)] if head < len(node.elts) else []
            return [(element, rest) for element in node.elts]
        if isinstance(node, ast.Dict):
            if head == ITER:
                return [(key, rest) for key in node.keys if key is not None]
            return [(value, rest if head == ITEM else path) for value in node.values]
        if isinstance(node, ast.Subscript):
            return [(node.value, path if isinstance(node.slice, ast.Slice) else (ITEM,) + path)]
        if isinstance(node, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            return [(node.elt, rest if head in (ITEM, ITER) else path)]
        return []

    def _call_sources(self, module: Module, call: ast.Call, path: Steps) -> list[tuple[Module, ast.AST, Steps]]:
        name = _call_name(call)
        target = call.func.value if isinstance(call.func, ast.Attribute) else None
        head = path[0] if path else None
        if name in SAME_CONTAINER and call.args:
            return [(module, call.args[0], path)]
        if name == "get" and target is not None:
            return [(module, target, (ITEM,) + path)] + [(module, a, path) for a in call.args[1:2]]
        if name == "keys" and target is not None and head in (ITEM, ITER):
            return [(module, target, (ITER,) + path[1:])]
        if name == "values" and target is not None and head in (ITEM, ITER):
            return [(module, target, (ITEM,) + path[1:])]
        if name == "items" and target is not None and head in (ITEM, ITER) and len(path) > 1:
            return [(module, target, ((ITER,) if path[1] == 0 else (ITEM,)) + path[2:])]
        sources = []
        for owner, function, _offset in self.callees(module, call):
            sources += [(owner, n.value, path) for n in ast.walk(function) if isinstance(n, ast.Return) and n.value]
        return sources

    def callees(self, module: Module, call: ast.Call) -> list[tuple[Module, ast.AST, int]]:
        func = call.func
        if isinstance(func, ast.Name):
            return self.functions.get(self._qualified(module, func.id), [])
        if isinstance(func, ast.Attribute) and _is_self(func.value):
            return [c for c in self.functions.get((module.name, func.attr), []) if c[2] == 1]
        if isinstance(func, ast.Attribute):
            return self.functions.get((self._imported_module(module, func.value), func.attr), [])
        return []

    def _qualified(self, module: Module, name: str) -> tuple[str, str]:
        imported = module.imports.get(name)
        return imported if imported and imported[1] else (module.name, name)

    def _imported_module(self, module: Module, node: ast.AST) -> str:
        imported = module.imports.get(node.id) if isinstance(node, ast.Name) else None
        if imported is None:
            return ""
        source, attribute = imported
        return f"{source}.{attribute}" if attribute else source

    def _name_sources(self, module: Module, node: ast.Name, path: Steps,
                      mark: bool) -> list[tuple[Module, ast.AST, Steps]]:
        scope = module.scope.get(node, module.tree)
        while True:
            values = module.bindings.get((scope, node.id))
            if values:
                return [(module, v, p + path) for v, p in values]
            if isinstance(scope, SCOPES):
                is_parameter, default = _parameter(scope, node.id)
                if is_parameter and mark:
                    self.class_parameters.add((id(scope), node.id, path))
                if is_parameter:
                    return [(module, default, path)] if default is not None else []
            if scope is module.tree:
                owner = module.imports.get(node.id)
                return [(m, v, p + path) for m, v, p in self.globals.get(owner, [])] if owner else []
            scope = module.scope.get(scope, module.tree)

    def _class_arguments(self, module: Module, call: ast.Call) -> list[tuple[ast.AST, Steps]]:
        name = _call_name(call)
        found = [(k.value, ()) for k in call.keywords if k.arg in CLASS_KEYWORDS]
        if name in CLASS_METHODS and len(call.args) > CLASS_METHODS[name]:
            found.append((call.args[CLASS_METHODS[name]], ()))
        for _module, function, offset in self.callees(module, call):
            found += self._parameter_arguments(call, function, offset)
        return found

    def _parameter_arguments(self, call: ast.Call, function: ast.AST, offset: int) -> list[tuple[ast.AST, Steps]]:
        args = function.args
        positional = (args.posonlyargs + args.args)[offset:]
        extra = call.args[len(positional):]
        found = []
        for function_id, parameter, path in self.class_parameters:
            if function_id != id(function):
                continue
            if args.vararg and parameter == args.vararg.arg:
                head = path[0] if path else None
                if isinstance(head, int):
                    found += [(a, path[1:]) for a in extra[head:head + 1]]
                else:
                    found += [(a, path[1:] if path else ()) for a in extra]
                continue
            names = [a.arg for a in positional]
            if parameter in names and names.index(parameter) < len(call.args):
                found.append((call.args[names.index(parameter)], path))
            found += [(k.value, path) for k in call.keywords if k.arg == parameter]
        return found

    def used(self) -> Names:
        while True:
            known = len(self.class_parameters)
            self._cache.clear()
            used = Names()
            for module in self.modules:
                for node in ast.walk(module.tree):
                    if isinstance(node, ast.Call):
                        for argument, path in self._class_arguments(module, node):
                            used.add(self.resolve(module, argument, path))
            if len(self.class_parameters) == known:
                return used

    def report(self) -> tuple[list[str], list[str]]:
        used = self.used()
        defined, literals = Names(), set()
        for module in self.modules:
            defined.add(self.defined(module))
            literals |= module.literals()
        stock = Names(ADWAITA_CLASSES)
        undefined = ({n for n in used.exact if not defined.covers(n) and n not in ADWAITA_CLASSES}
                     | {p + "*" for p in used.prefixes if not (defined.covers_prefix(p) or stock.covers_prefix(p))})
        unused = ({n for n in defined.exact if not used.covers(n) and n not in literals}
                  | {p + "*" for p in defined.prefixes
                     if not used.covers_prefix(p) and not any(word.startswith(p) for word in literals)})
        return sorted(undefined), sorted(unused)


def main(argv: list[str]) -> int:
    roots = [Path(a) for a in argv] or [PACKAGE]
    paths = sorted(p for root in roots for p in ([root] if root.is_file() else root.rglob("*.py")))
    undefined, unused = Checker(paths).report()
    for name in undefined:
        print(f"used but not defined: {name}")
    for name in unused:
        print(f"defined but not used: {name}")
    return 1 if undefined or unused else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
