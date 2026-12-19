"""Parse Java source files into a simple index of classes, fields, methods and annotations.

Uses tree-sitter, so it reads code without compiling it (no Maven, no dependencies needed).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import tree_sitter_java
from tree_sitter import Language, Node, Parser

_PARSER = Parser(Language(tree_sitter_java.language()))


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class TypeRef:
    name: str                     # simple name, e.g. "List", "Long", "OrderItemRequest"
    args: list["TypeRef"] = field(default_factory=list)

    def __str__(self) -> str:
        return self.name + (f"<{', '.join(map(str, self.args))}>" if self.args else "")

    @property
    def element(self) -> "TypeRef | None":
        """Element type for List<X>, Set<X>, Optional<X>, X[] (stored as args)."""
        return self.args[0] if self.args else None


@dataclass
class Annotation:
    name: str
    args: dict[str, object]       # positional value is stored under "value"
    line: int

    def get(self, *keys: str, default=None):
        for k in keys:
            if k in self.args:
                return self.args[k]
        return default


@dataclass
class Variable:
    """A field, record component, method parameter or constructor parameter."""
    name: str
    type: TypeRef
    annotations: dict[str, Annotation]
    line: int


@dataclass
class MethodInfo:
    name: str
    params: list[Variable]
    return_type: TypeRef | None
    annotations: dict[str, Annotation]
    body: Node | None
    line: int
    owner: "ClassInfo"
    is_constructor: bool = False

    @property
    def signature(self) -> str:
        return f"{self.owner.name}.{self.name}({', '.join(str(p.type) for p in self.params)})"


@dataclass
class ClassInfo:
    name: str
    kind: str                     # class, interface, record, enum
    package: str
    file: Path
    line: int
    annotations: dict[str, Annotation] = field(default_factory=dict)
    fields: dict[str, Variable] = field(default_factory=dict)          # includes record components
    record_components: list[Variable] = field(default_factory=list)
    methods: list[MethodInfo] = field(default_factory=list)
    constructors: list[MethodInfo] = field(default_factory=list)
    supertypes: list[TypeRef] = field(default_factory=list)
    enum_constants: list[str] = field(default_factory=list)

    def find_methods(self, name: str, argc: int | None = None) -> list[MethodInfo]:
        return [m for m in self.methods if m.name == name and (argc is None or len(m.params) == argc)]

    def has_annotation(self, *names: str) -> bool:
        return any(n in self.annotations for n in names)

    @property
    def payload_fields(self) -> list[Variable]:
        """Fields that make up a JSON payload: record components, else non-static instance fields."""
        return self.record_components or list(self.fields.values())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def text(node: Node | None) -> str:
    return node.text.decode("utf-8") if node is not None else ""


def line_of(node: Node) -> int:
    return node.start_point[0] + 1


def child_of_type(node: Node, *types: str) -> Node | None:
    for c in node.children:
        if c.type in types:
            return c
    return None


def parse_type(node: Node | None) -> TypeRef:
    if node is None:
        return TypeRef("?")
    t = node.type
    if t == "generic_type":
        base = node.named_children[0]
        args_node = child_of_type(node, "type_arguments")
        args = [parse_type(a) for a in args_node.named_children] if args_node else []
        return TypeRef(parse_type(base).name, args)
    if t == "scoped_type_identifier":
        return TypeRef(text(node).split(".")[-1])
    if t == "array_type":
        return TypeRef("Array", [parse_type(node.child_by_field_name("element"))])
    if t in ("type_identifier", "integral_type", "floating_point_type", "boolean_type", "void_type"):
        return TypeRef(text(node))
    return TypeRef(text(node).split("<")[0].split(".")[-1] or "?")


def _annotation_value(node: Node):
    if node.type == "string_literal":
        return "".join(text(c) for c in node.named_children if c.type == "string_fragment")
    if node.type == "element_value_array_initializer":
        return [_annotation_value(c) for c in node.named_children]
    return text(node)


def parse_annotations(decl: Node) -> dict[str, Annotation]:
    mods = child_of_type(decl, "modifiers")
    result: dict[str, Annotation] = {}
    if mods is None:
        return result
    for a in mods.named_children:
        if a.type not in ("annotation", "marker_annotation"):
            continue
        name = text(a.child_by_field_name("name")).split(".")[-1]
        args: dict[str, object] = {}
        arg_list = a.child_by_field_name("arguments")
        if arg_list is not None:
            for c in arg_list.named_children:
                if c.type == "element_value_pair":
                    args[text(c.child_by_field_name("key"))] = _annotation_value(c.child_by_field_name("value"))
                elif c.type != "comment":
                    args["value"] = _annotation_value(c)
        result[name] = Annotation(name, args, line_of(a))
    return result


def _parse_params(params_node: Node | None) -> list[Variable]:
    out = []
    if params_node is None:
        return out
    for p in params_node.named_children:
        if p.type in ("formal_parameter", "spread_parameter"):
            out.append(Variable(text(p.child_by_field_name("name")), parse_type(p.child_by_field_name("type")),
                                parse_annotations(p), line_of(p)))
    return out


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

_TYPE_DECLS = ("class_declaration", "interface_declaration", "record_declaration", "enum_declaration")


def parse_file(path: Path) -> list[ClassInfo]:
    source = path.read_bytes()
    tree = _PARSER.parse(source)
    root = tree.root_node
    pkg_node = child_of_type(root, "package_declaration")
    package = text(pkg_node).replace("package", "").replace(";", "").strip() if pkg_node else ""
    classes: list[ClassInfo] = []
    for node in root.named_children:
        if node.type in _TYPE_DECLS:
            _parse_type_decl(node, package, path, classes)
    return classes


def _parse_type_decl(node: Node, package: str, path: Path, out: list[ClassInfo]) -> None:
    kind = node.type.replace("_declaration", "")
    info = ClassInfo(text(node.child_by_field_name("name")), kind, package, path, line_of(node),
                     annotations=parse_annotations(node))

    for c in node.children:
        if c.type in ("superclass", "super_interfaces", "extends_interfaces"):
            for t in c.named_children:
                types = t.named_children if t.type == "type_list" else [t]
                info.supertypes.extend(parse_type(x) for x in types)

    if kind == "record":
        for comp in _parse_params(node.child_by_field_name("parameters")):
            info.record_components.append(comp)
            info.fields[comp.name] = comp

    body = node.child_by_field_name("body")
    out.append(info)
    if body is None:
        return

    for member in body.named_children:
        if member.type == "enum_body_declarations":
            members = member.named_children
        else:
            members = [member]
        for m in members:
            _parse_member(m, info, package, path, out)
        if member.type == "enum_constant":
            info.enum_constants.append(text(member.child_by_field_name("name")))


def _parse_member(m: Node, info: ClassInfo, package: str, path: Path, out: list[ClassInfo]) -> None:
    if m.type == "field_declaration":
        mods = text(child_of_type(m, "modifiers"))
        if "static" in mods.split():
            return
        ftype = parse_type(m.child_by_field_name("type"))
        anns = parse_annotations(m)
        for d in m.children_by_field_name("declarator"):
            info.fields[text(d.child_by_field_name("name"))] = Variable(
                text(d.child_by_field_name("name")), ftype, anns, line_of(d))
    elif m.type == "method_declaration":
        info.methods.append(MethodInfo(
            text(m.child_by_field_name("name")), _parse_params(m.child_by_field_name("parameters")),
            parse_type(m.child_by_field_name("type")), parse_annotations(m),
            m.child_by_field_name("body"), line_of(m), info))
    elif m.type == "constructor_declaration":
        info.constructors.append(MethodInfo(
            info.name, _parse_params(m.child_by_field_name("parameters")), None, parse_annotations(m),
            m.child_by_field_name("body"), line_of(m), info, is_constructor=True))
    elif m.type in _TYPE_DECLS:
        _parse_type_decl(m, package, path, out)


def parse_repo(root: Path) -> list[ClassInfo]:
    classes: list[ClassInfo] = []
    for path in sorted(root.rglob("*.java")):
        if "/src/test/" in path.as_posix() or "/target/" in path.as_posix():
            continue
        classes.extend(parse_file(path))
    return classes
