"""Follow request data through a service's code.

Starting from a controller method, the tracer walks the code (into service beans, same-class
helpers and entity methods) and records, for every value, where it came from:

    ('in',   location, name)            an input of the traced endpoint (body field, path var, query, header)
    ('col',  db, table, column)         a database column read through a JPA entity
    ('cfg',  key)                       an application.yml value injected with @Value
    ('down', service, endpoint)         the response of a downstream Feign call

It also records events: repository lookups, comparisons, values used in branch conditions,
values stored in columns, columns written, and downstream calls.

It is a static, best-effort analysis of common Spring Boot patterns. It does not run the code.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from tree_sitter import Node

from .java_model import ClassInfo, MethodInfo, TypeRef, line_of, parse_type, text
from .spring_model import Endpoint, Entity, FeignMethod, Repo

COLLECTIONS = {"List", "Set", "Collection", "ArrayList", "LinkedList", "HashSet", "Stream", "Iterable",
               "Array", "IntStream", "LongStream"}
COMPARISON_OPS = {"==", "!=", "<", ">", "<=", ">="}
LOOKUP_PREFIXES = ("findBy", "findAllBy", "findFirstBy", "existsBy", "countBy", "getBy", "readBy", "queryBy")
ID_LOOKUPS = {"findById", "getById", "getReferenceById", "existsById", "findAllById"}
MAX_DEPTH = 8


@dataclass
class Value:
    type: TypeRef | None = None
    srcs: frozenset = frozenset()
    req: str | None = None            # path inside the request body object ('' = the body itself)
    req_loc: str = "body"
    entity: str | None = None         # JPA entity object
    via: tuple | None = None          # (table, join column) when reached through a relation getter
    key_srcs: frozenset = frozenset() # sources of the key used to load this entity
    kind: str | None = None           # repo, client, bean, optional, coll, lambda, mref
    ref: str | None = None            # class name for repo/client/bean
    elem: "Value | None" = None
    fields: dict | None = None        # fields of an object built with `new X(...)`
    node: Node | None = None          # lambda / method reference node
    computed: bool = False


EMPTY = Value()


def union(*values: Value | None) -> frozenset:
    out = set()
    for v in values:
        if v is not None:
            out |= v.srcs
            if v.fields:
                for fv in v.fields.values():
                    out |= union(fv)
            if v.kind == "coll" and v.elem is not None:
                out |= union(v.elem)
    return frozenset(out)


def ins(srcs) -> frozenset:
    return frozenset(s for s in srcs if s[0] == "in")


@dataclass
class Trace:
    cond: set = field(default_factory=set)              # sources that decide a branch
    lookups: list = field(default_factory=list)         # (table, column, key srcs, line)
    compares: list = field(default_factory=list)        # (input src, other src, line)
    stores: list = field(default_factory=list)          # (src, table, column, how)
    writes: set = field(default_factory=set)            # (table, column)
    inserts: set = field(default_factory=set)           # tables
    reads: set = field(default_factory=set)             # ('col', ...) sources
    accessed: set = field(default_factory=set)          # input sources read by the code
    downstream: list = field(default_factory=list)      # (FeignMethod, {field: Value}, line)
    feign_calls: list = field(default_factory=list)     # (FeignMethod, [arg Values])
    visited: list = field(default_factory=list)         # method signatures walked


class Tracer:
    def __init__(self, repo: Repo):
        self.repo = repo
        self.trace = Trace()
        self.stack: list[tuple[MethodInfo, dict]] = []
        self._config_fields: dict[str, dict[str, str]] = {}
        self._entity_methods: dict[tuple, dict] = {}

    # ------------------------------------------------------------------ entry
    def trace_endpoint(self, ep: Endpoint) -> Trace:
        env = {}
        by_param: dict[str, list] = {}
        for i in ep.inputs:
            by_param.setdefault(i.param, []).append(i)
        for p in ep.handler.params:
            if ep.body_param is not None and p.name == ep.body_param.name:
                env[p.name] = Value(type=p.type, req="", req_loc="body")
            elif p.name in by_param:
                i = by_param[p.name][0]
                env[p.name] = Value(type=p.type, srcs=frozenset({("in", i.location, i.name)}))
            else:
                env[p.name] = Value(type=p.type)
        self.run_method(ep.handler, env)
        return self.trace

    # ---------------------------------------------------------------- methods
    def run_method(self, method: MethodInfo, env: dict) -> Value:
        if method.body is None or len(self.stack) >= MAX_DEPTH or any(m is method for m, _ in self.stack):
            return Value(srcs=union(*env.values()), computed=True)
        self.trace.visited.append(method.signature)
        returns: list[Value] = []
        self.stack.append((method, {"env": env, "returns": returns}))
        try:
            self.exec(method.body)
        finally:
            self.stack.pop()
        if not returns:
            return EMPTY
        if len(returns) == 1:
            return returns[0]
        return Value(type=returns[0].type, srcs=union(*returns), computed=True,
                     entity=returns[0].entity, kind=returns[0].kind, elem=returns[0].elem)

    @property
    def env(self) -> dict:
        return self.stack[-1][1]["env"]

    @property
    def cls(self) -> ClassInfo:
        return self.stack[-1][0].owner

    def call_in_class(self, cls: ClassInfo, name: str, args: list[Value]) -> Value | None:
        candidates = cls.find_methods(name, len(args))
        if not candidates:
            return None
        m = candidates[0]
        env = {p.name: (replace(a, type=a.type or p.type)) for p, a in zip(m.params, args)}
        return self.run_method(m, env)

    # ------------------------------------------------------------- class state
    def config_fields(self, cls: ClassInfo) -> dict[str, str]:
        """Fields of `cls` that hold @Value config, mapped to their config key."""
        if cls.name in self._config_fields:
            return self._config_fields[cls.name]
        out = {}
        for f in cls.fields.values():
            if "Value" in f.annotations:
                out[f.name] = self.repo.config_value(str(f.annotations["Value"].get("value", default="")))[0]
        for ctor in cls.constructors:
            keys = {p.name: self.repo.config_value(str(p.annotations["Value"].get("value", default="")))[0]
                    for p in ctor.params if "Value" in p.annotations}
            if keys and ctor.body is not None:
                for a in _walk(ctor.body, "assignment_expression"):
                    left, right = a.child_by_field_name("left"), a.child_by_field_name("right")
                    target = text(left.child_by_field_name("field")) if left.type == "field_access" else text(left)
                    if right.type == "identifier" and text(right) in keys:
                        out[target] = keys[text(right)]
        self._config_fields[cls.name] = out
        return out

    def class_field(self, cls: ClassInfo, name: str) -> Value | None:
        f = cls.fields.get(name)
        if f is None:
            return None
        t = f.type.name
        cfg = self.config_fields(cls).get(name)
        if cfg:
            return Value(type=f.type, srcs=frozenset({("cfg", cfg)}))
        if t in self.repo.repositories:
            return Value(type=f.type, kind="repo", ref=t)
        target = self.repo.by_name.get(t)
        if target is not None and "FeignClient" in target.annotations:
            return Value(type=f.type, kind="client", ref=t)
        if target is not None and target.kind in ("class", "interface") and t not in self.repo.entities:
            return Value(type=f.type, kind="bean", ref=t)
        return Value(type=f.type)

    # -------------------------------------------------------------- statements
    def exec(self, node: Node | None) -> None:
        if node is None:
            return
        t = node.type
        if t in ("block", "constructor_body", "switch_block", "switch_block_statement_group", "switch_rule"):
            for c in node.named_children:
                self.exec(c)
        elif t == "local_variable_declaration":
            decl_type = parse_type(node.child_by_field_name("type"))
            for d in node.children_by_field_name("declarator"):
                value_node = d.child_by_field_name("value")
                v = self.eval(value_node) if value_node is not None else Value()
                if decl_type.name != "var":
                    if decl_type.name in COLLECTIONS and v.kind != "coll":
                        v = Value(type=decl_type, kind="coll", srcs=v.srcs, elem=v.elem)
                    elif v.type is None or v.type.name == "?":
                        v = replace(v, type=decl_type)
                self.env[text(d.child_by_field_name("name"))] = v
        elif t == "expression_statement":
            for c in node.named_children:
                self.eval(c)
        elif t == "if_statement":
            self.cond(self.eval(node.child_by_field_name("condition")))
            self.exec(node.child_by_field_name("consequence"))
            self.exec(node.child_by_field_name("alternative"))
        elif t == "enhanced_for_statement":
            it = self.eval(node.child_by_field_name("value"))
            elem = self.element(it)
            decl = parse_type(node.child_by_field_name("type"))
            self.env[text(node.child_by_field_name("name"))] = replace(elem, type=elem.type or decl)
            self.exec(node.child_by_field_name("body"))
        elif t == "for_statement":
            for init in node.children_by_field_name("init"):
                self.exec(init) if init.type == "local_variable_declaration" else self.eval(init)
            if node.child_by_field_name("condition") is not None:
                self.cond(self.eval(node.child_by_field_name("condition")))
            self.exec(node.child_by_field_name("body"))
        elif t in ("while_statement", "do_statement"):
            self.cond(self.eval(node.child_by_field_name("condition")))
            self.exec(node.child_by_field_name("body"))
        elif t == "return_statement":
            if node.named_children:
                self.stack[-1][1]["returns"].append(self.eval(node.named_children[0]))
        elif t == "try_statement" or t == "try_with_resources_statement":
            for c in node.named_children:
                if c.type == "block":
                    self.exec(c)
                elif c.type in ("catch_clause", "finally_clause"):
                    self.exec(child_block(c))
        elif t in ("switch_expression", "switch_statement"):
            self.cond(self.eval(node.child_by_field_name("condition")))
            self.exec(node.child_by_field_name("body"))
        elif t in ("labeled_statement", "synchronized_statement"):
            self.exec(child_block(node))
        elif t == "explicit_constructor_invocation":
            self.eval(node.child_by_field_name("arguments"))
        # throw_statement is skipped on purpose: exception messages are not data flow

    # ------------------------------------------------------------- expressions
    def eval(self, node: Node | None) -> Value:
        if node is None:
            return EMPTY
        t = node.type
        if t == "parenthesized_expression":
            return self.eval(node.named_children[0])
        if t == "identifier":
            name = text(node)
            if name in self.env:
                return self.env[name]
            fv = self.class_field(self.cls, name)
            return fv if fv is not None else Value(type=TypeRef(name))
        if t == "this":
            return Value(kind="self")
        if t == "field_access":
            obj = node.child_by_field_name("object")
            fname = text(node.child_by_field_name("field"))
            if obj.type == "this":
                return self.class_field(self.cls, fname) or EMPTY
            recv = self.eval(obj)
            if recv.entity:
                return self.entity_member(recv, fname, [], node, as_field=True)
            return Value(srcs=recv.srcs)
        if t == "method_invocation":
            return self.eval_call(node)
        if t == "object_creation_expression":
            return self.eval_new(node)
        if t == "binary_expression":
            left = self.eval(node.child_by_field_name("left"))
            right = self.eval(node.child_by_field_name("right"))
            op = text(node.child_by_field_name("operator"))
            if op in COMPARISON_OPS:
                self.compare(left, right, node)
            return Value(srcs=union(left, right), computed=True)
        if t == "unary_expression":
            return self.eval(node.child_by_field_name("operand"))
        if t == "ternary_expression":
            c = self.eval(node.child_by_field_name("condition"))
            self.cond(c)
            a = self.eval(node.child_by_field_name("consequence"))
            b = self.eval(node.child_by_field_name("alternative"))
            return Value(srcs=union(c, a, b), computed=True)
        if t == "assignment_expression":
            right = self.eval(node.child_by_field_name("right"))
            left = node.child_by_field_name("left")
            op = text(node.child_by_field_name("operator"))
            if left.type == "identifier" and text(left) in self.env:
                old = self.env[text(left)]
                self.env[text(left)] = right if op == "=" else Value(type=old.type, srcs=union(old, right),
                                                                      computed=True)
            return right
        if t in ("cast_expression",):
            return self.eval(node.child_by_field_name("value"))
        if t == "instanceof_expression":
            return Value(srcs=self.eval(node.child_by_field_name("left")).srcs, computed=True)
        if t == "array_access":
            return self.element(self.eval(node.child_by_field_name("array")))
        if t == "lambda_expression":
            return Value(kind="lambda", node=node)
        if t == "method_reference":
            return Value(kind="mref", node=node)
        if t == "switch_expression":
            self.cond(self.eval(node.child_by_field_name("condition")))
            return Value(computed=True)
        if t == "argument_list":
            for c in node.named_children:
                self.eval(c)
        return EMPTY

    # ------------------------------------------------------------ method calls
    def eval_call(self, node: Node) -> Value:
        name = text(node.child_by_field_name("name"))
        obj = node.child_by_field_name("object")
        arg_nodes = _args(node.child_by_field_name("arguments"))
        args = [self.eval(a) for a in arg_nodes]
        if obj is None or obj.type == "this":
            result = self.call_in_class(self.cls, name, args)
            return result if result is not None else Value(srcs=union(*args), computed=True)
        recv = self.eval(obj)
        return self.call(recv, name, args, node)

    def call(self, recv: Value, name: str, args: list[Value], node: Node) -> Value:
        if recv.kind == "repo":
            return self.repo_call(recv, name, args, node)
        if recv.kind == "client":
            return self.client_call(recv, name, args, node)
        if recv.kind == "bean":
            cls = self.repo.by_name.get(recv.ref)
            if cls is not None and cls.kind == "interface":
                # Follow an interface-typed bean into its (first) implementation, e.g. OrderServiceImpl
                cls = next((c for c in self.repo.classes
                            if c.kind == "class" and any(st.name == recv.ref for st in c.supertypes)), cls)
            result = self.call_in_class(cls, name, args) if cls is not None else None
            return result if result is not None else Value(srcs=union(*args), computed=True)
        if recv.kind == "optional":
            return self.optional_call(recv, name, args)
        if recv.kind == "coll":
            return self.collection_call(recv, name, args)
        if recv.req is not None:
            accessed = self.request_member(recv, name)
            if accessed is not None:
                return accessed
        if recv.entity:
            return self.entity_member(recv, name, args, node)
        if recv.fields and name in recv.fields:
            return recv.fields[name]
        if recv.fields and name.startswith(("get", "is")) and _prop(name) in recv.fields:
            return recv.fields[_prop(name)]
        if name in ("equals", "compareTo", "equalsIgnoreCase", "contains") and args:
            self.compare(recv, args[0], node)
        if name in ("getClass", "hashCode"):
            return EMPTY
        return Value(srcs=union(recv, *args), computed=True)

    def apply(self, fn: Value, arg: Value) -> Value:
        """Apply a lambda or method reference to one argument."""
        if fn.kind == "lambda":
            params = fn.node.child_by_field_name("parameters")
            names = [text(params)] if params.type == "identifier" else [
                text(p.child_by_field_name("name")) if p.child_by_field_name("name") else text(p)
                for p in params.named_children]
            saved = {n: self.env.get(n) for n in names}
            if names:
                self.env[names[0]] = arg
            body = fn.node.child_by_field_name("body")
            if body.type == "block":
                returns_before = len(self.stack[-1][1]["returns"])
                self.exec(body)
                rets = self.stack[-1][1]["returns"][returns_before:]
                del self.stack[-1][1]["returns"][returns_before:]
                result = Value(srcs=union(*rets), computed=True) if rets else EMPTY
            else:
                result = self.eval(body)
            for n, v in saved.items():
                if v is None:
                    self.env.pop(n, None)
                else:
                    self.env[n] = v
            return result
        if fn.kind == "mref":
            parts = [c for c in fn.node.named_children]
            method = text(parts[-1])
            owner = parse_type(parts[0]).name if parts else ""
            if owner in self.repo.entities and not arg.entity:
                arg = Value(entity=owner, type=TypeRef(owner))
            return self.call(arg, method, [], fn.node)
        return Value(srcs=union(fn, arg), computed=True)

    def element(self, v: Value) -> Value:
        if v.elem is not None:
            return v.elem
        if v.type is not None and v.type.element is not None and v.req is not None:
            return Value(type=v.type.element, req=v.req + "[]", req_loc=v.req_loc)
        return Value(srcs=v.srcs, type=v.type.element if v.type else None)

    # ------------------------------------------------------------- requests
    def request_member(self, recv: Value, name: str) -> Value | None:
        cls = self.repo.by_name.get(recv.type.name) if recv.type else None
        if cls is None:
            return None
        f = cls.fields.get(name) or cls.fields.get(_prop(name))
        if f is None:
            return None
        path = f"{recv.req}.{f.name}" if recv.req else f.name
        t = f.type
        if t.name in COLLECTIONS:
            elem_t = t.element
            src = ("in", recv.req_loc, path)
            self.trace.accessed.add(src)
            if elem_t is not None and elem_t.name in self.repo.by_name and self.repo.by_name[elem_t.name].kind != "enum":
                elem = Value(type=elem_t, req=path + "[]", req_loc=recv.req_loc)
            else:
                elem = Value(type=elem_t, srcs=frozenset({("in", recv.req_loc, path + "[]")}))
            return Value(type=t, kind="coll", elem=elem, req=path, req_loc=recv.req_loc)
        nested = self.repo.by_name.get(t.name)
        if nested is not None and nested.kind not in ("enum",) and t.name not in self.repo.entities:
            return Value(type=t, req=path, req_loc=recv.req_loc)
        src = ("in", recv.req_loc, path)
        self.trace.accessed.add(src)
        return Value(type=t, srcs=frozenset({src}))

    # ----------------------------------------------------------- repositories
    def repo_call(self, recv: Value, name: str, args: list[Value], node: Node) -> Value:
        ent_name = self.repo.repositories.get(recv.ref)
        ent = self.repo.entities.get(ent_name)
        if ent is None:
            return Value(srcs=union(*args), computed=True)
        key_srcs = union(*args)
        ent_value = Value(entity=ent.cls.name, type=TypeRef(ent.cls.name), key_srcs=key_srcs)
        if name in ID_LOOKUPS:
            col = ent.columns.get(ent.id_field or "", ent.id_field or "id")
            self.lookup(ent, col, args[0] if args else EMPTY, node)
        elif name.startswith(LOOKUP_PREFIXES):
            props = name.split("By", 1)[1]
            for prop, arg in zip(_split_props(props), args):
                self.lookup(ent, ent.columns.get(prop, prop.upper()), arg, node)
        if name.startswith(("save", "insert")):
            self.trace.inserts.add(ent.table)
            return args[0] if args else ent_value
        if name.startswith(("delete",)):
            return EMPTY
        if name.startswith("exists") or name.startswith("count"):
            col = ent.columns.get(ent.id_field or "", "id")
            return Value(srcs=frozenset({("col", self.repo.db_name, ent.table, col)}) | key_srcs, computed=True)
        if name.startswith("findAll") or name == "findAll":
            return Value(kind="coll", type=TypeRef("List", [TypeRef(ent.cls.name)]), elem=ent_value)
        return Value(kind="optional", type=TypeRef("Optional", [TypeRef(ent.cls.name)]), elem=ent_value)

    def lookup(self, ent: Entity, column: str, arg: Value, node: Node) -> None:
        self.trace.lookups.append((ent.table, column, union(arg), line_of(node)))

    # ------------------------------------------------------------- downstream
    def client_call(self, recv: Value, name: str, args: list[Value], node: Node) -> Value:
        fm = next((f for f in self.repo.feign_clients if f.client.name == recv.ref and f.method.name == name), None)
        if fm is None:
            return Value(srcs=union(*args), computed=True)
        self.trace.feign_calls.append((fm, args))
        named = {}
        for p, a in zip(fm.method.params, args):
            named[p.name] = a
        self.trace.downstream.append((fm, named, line_of(node)))
        return Value(type=fm.method.return_type, srcs=frozenset({("down", fm.service, f"{fm.http} {fm.path}")}))

    # -------------------------------------------------------------- optionals
    def optional_call(self, recv: Value, name: str, args: list[Value]) -> Value:
        elem = recv.elem or EMPTY
        if name in ("orElseThrow", "get", "orElseGet", "orElse"):
            return elem
        if name == "filter" and args:
            self.cond(self.apply(args[0], elem))
            return recv
        if name in ("map", "flatMap") and args:
            return Value(kind="optional", elem=self.apply(args[0], elem))
        if name in ("ifPresent", "ifPresentOrElse") and args:
            self.apply(args[0], elem)
            return EMPTY
        if name in ("isPresent", "isEmpty"):
            return Value(srcs=union(elem) | elem.key_srcs, computed=True)
        return Value(srcs=union(recv, *args), computed=True)

    # ------------------------------------------------------------ collections
    def collection_call(self, recv: Value, name: str, args: list[Value]) -> Value:
        elem = self.element(recv)
        if name in ("get", "getFirst", "getLast", "next", "iterator"):
            return elem
        if name in ("stream", "toList", "collect", "sorted", "distinct", "limit", "skip", "boxed", "parallelStream",
                    "unmodifiableList", "copyOf"):
            return recv
        if name in ("findFirst", "findAny", "max", "min") and not args:
            return Value(kind="optional", elem=elem)
        if name in ("map", "mapToInt", "mapToLong", "mapToDouble", "mapToObj", "flatMap") and args:
            mapped = self.apply(args[0], elem)
            return Value(kind="coll", type=TypeRef("Stream"), elem=mapped, req=None)
        if name == "filter" and args:
            self.cond(self.apply(args[0], elem))
            return recv
        if name in ("anyMatch", "allMatch", "noneMatch") and args:
            v = self.apply(args[0], elem)
            return Value(srcs=v.srcs, computed=True)
        if name == "forEach" and args:
            self.apply(args[0], elem)
            return EMPTY
        if name in ("add", "addAll", "push", "offer", "put") and args:
            new = args[-1] if name != "addAll" else self.element(args[-1])
            recv.elem = new if recv.elem is None else _merge(recv.elem, new)
            return EMPTY
        if name in ("size", "isEmpty"):
            return Value(srcs=recv.srcs, computed=True)
        return Value(srcs=union(elem, *args), computed=True)

    # --------------------------------------------------------------- entities
    def entity_member(self, recv: Value, name: str, args: list[Value], node: Node, as_field=False) -> Value:
        ent = self.repo.entities[recv.entity]
        db = self.repo.db_name
        # order.getCustomer().getId()  ->  ORDERS.CUSTOMER_ID
        if recv.via and name in ("getId", "id"):
            src = ("col", db, recv.via[0], recv.via[1])
            self.trace.reads.add(src)
            return Value(srcs=frozenset({src}) | recv.key_srcs)
        methods = [] if as_field else ent.cls.find_methods(name, len(args))
        if methods:
            info = self.entity_method_info(ent, methods[0])
            if info["returns_field"] is not None:
                return self.entity_field(recv, ent, info["returns_field"])
            srcs = set()
            for col in info["reads"]:
                s = ("col", db, ent.table, col)
                self.trace.reads.add(s)
                srcs.add(s)
            for table, col in info["related_reads"]:
                s = ("col", db, table, col)
                self.trace.reads.add(s)
                srcs.add(s)
            for col in info["writes"]:
                self.trace.writes.add((ent.table, col))
            for p, a in zip(methods[0].params, args):
                for col in info["param_writes"].get(p.name, ()):
                    if a.computed:
                        continue  # derived values (totals etc.) are not "the field stored as-is"
                    for s in union(a) | a.key_srcs:
                        self.trace.stores.append((s, ent.table, col, f"{ent.cls.name}.{name}()"))
                if not a.computed:
                    for s in ins(union(a)) | ins(a.key_srcs):
                        for other in srcs:
                            self.trace.compares.append((s, other, line_of(node)))
            return Value(srcs=frozenset(srcs) | union(*args), computed=True)
        prop = name if as_field else _prop(name)
        if prop in ent.columns or prop in ent.relations:
            return self.entity_field(recv, ent, prop)
        return Value(srcs=union(*args), computed=True)

    def entity_field(self, recv: Value, ent: Entity, prop: str) -> Value:
        db = self.repo.db_name
        rel = ent.relations.get(prop)
        if rel is not None:
            target = Value(entity=rel.target, type=TypeRef(rel.target),
                           via=(ent.table, rel.join_column) if rel.join_column else None,
                           key_srcs=recv.key_srcs if rel.join_column else frozenset())
            if rel.kind in ("OneToMany", "ManyToMany"):
                return Value(kind="coll", type=TypeRef("List", [TypeRef(rel.target)]), elem=replace(target, via=None))
            return target
        col = ent.columns.get(prop)
        src = ("col", db, ent.table, col)
        self.trace.reads.add(src)
        extra = recv.key_srcs if prop == ent.id_field else frozenset()
        return Value(srcs=frozenset({src}) | extra, type=ent.cls.fields[prop].type if prop in ent.cls.fields else None)

    def entity_method_info(self, ent: Entity, m: MethodInfo) -> dict:
        key = (ent.cls.name, m.name, len(m.params))
        if key in self._entity_methods:
            return self._entity_methods[key]
        params = {p.name for p in m.params}
        reads, writes, related = set(), set(), set()
        param_writes: dict[str, set] = {}
        returns_field = None
        body = m.body
        stmts = [c for c in body.named_children if c.type != "comment"] if body is not None else []
        if len(stmts) == 1 and stmts[0].type == "return_statement" and stmts[0].named_children:
            r = stmts[0].named_children[0]
            fname = text(r.child_by_field_name("field")) if r.type == "field_access" else text(r)
            if r.type in ("identifier", "field_access") and fname in ent.cls.fields and fname not in params:
                returns_field = fname

        def field_name(n: Node) -> str | None:
            if n.type == "identifier" and text(n) in ent.cls.fields and text(n) not in params:
                return text(n)
            if n.type == "field_access" and n.child_by_field_name("object").type == "this":
                return text(n.child_by_field_name("field"))
            return None

        assigned_nodes = set()
        for a in _walk(body, "assignment_expression", "update_expression"):
            left = a.child_by_field_name("left") if a.type == "assignment_expression" else a.named_children[0]
            fname = field_name(left)
            if fname and fname in ent.columns:
                writes.add(ent.columns[fname])
                assigned_nodes.add(left.id)
                if a.type == "assignment_expression":
                    for ident in _walk(a.child_by_field_name("right"), "identifier"):
                        if text(ident) in params:
                            param_writes.setdefault(text(ident), set()).add(ent.columns[fname])
        for n in _walk(body, "identifier", "field_access", "method_reference", "method_invocation"):
            if n.id in assigned_nodes:
                continue
            if n.type == "method_reference":
                parts = n.named_children
                owner = parse_type(parts[0]).name if parts else ""
                other = self.repo.entities.get(owner)
                if other is not None:
                    prop = _prop(text(parts[-1]))
                    if prop in other.columns:
                        related.add((other.table, other.columns[prop]))
                continue
            if n.type == "method_invocation":
                obj = n.child_by_field_name("object")
                if obj is not None and obj.type == "identifier" and text(obj) in ent.relations \
                        and text(n.child_by_field_name("name")) in ("getId", "id"):
                    rel = ent.relations[text(obj)]
                    if rel.join_column:
                        reads.add(rel.join_column)
                continue
            if n.type == "identifier" and n.parent is not None and n.parent.type == "field_access":
                continue
            fname = field_name(n)
            if fname and fname in ent.columns and fname not in ent.relations:
                reads.add(ent.columns[fname])
        info = {"reads": reads, "writes": writes, "related_reads": related,
                "param_writes": param_writes, "returns_field": returns_field}
        self._entity_methods[key] = info
        return info

    # ----------------------------------------------------------- construction
    def eval_new(self, node: Node) -> Value:
        t = parse_type(node.child_by_field_name("type"))
        if t.name.endswith(("Exception", "Error")):
            return EMPTY
        arg_list = node.child_by_field_name("arguments")
        args = [self.eval(a) for a in _args(arg_list)]
        if t.name in COLLECTIONS or t.name in ("ArrayList", "HashMap", "HashSet", "LinkedHashMap"):
            return Value(type=t, kind="coll")
        cls = self.repo.by_name.get(t.name)
        if cls is None:
            return Value(type=t, srcs=union(*args), computed=bool(args))
        ent = self.repo.entities.get(t.name)
        if ent is not None:
            self.construct_entity(ent, cls, args, node)
            return Value(entity=t.name, type=t)
        names = []
        if cls.record_components:
            names = [c.name for c in cls.record_components]
        else:
            ctor = next((c for c in cls.constructors if len(c.params) == len(args)), None)
            names = [p.name for p in ctor.params] if ctor else []
        fields = {n: a for n, a in zip(names, args)}
        return Value(type=t, fields=fields)

    def construct_entity(self, ent: Entity, cls: ClassInfo, args: list[Value], node: Node) -> None:
        ctor = next((c for c in cls.constructors if len(c.params) == len(args)), None)
        if ctor is None or ctor.body is None:
            return
        param_to_field = {}
        for a in _walk(ctor.body, "assignment_expression"):
            left, right = a.child_by_field_name("left"), a.child_by_field_name("right")
            fname = text(left.child_by_field_name("field")) if left.type == "field_access" else text(left)
            if right.type == "identifier":
                param_to_field[text(right)] = fname
        for p, a in zip(ctor.params, args):
            fname = param_to_field.get(p.name)
            if fname is None or fname not in ent.columns:
                continue
            for s in union(a) | a.key_srcs:
                self.trace.stores.append((s, ent.table, ent.columns[fname], f"new {cls.name}(...)"))

    # ---------------------------------------------------------------- events
    def cond(self, v: Value) -> None:
        self.trace.cond |= union(v)
        if v.key_srcs:
            self.trace.cond |= v.key_srcs

    def compare(self, a: Value, b: Value, node: Node) -> None:
        for x, y in ((a, b), (b, a)):
            if x.computed:
                continue
            for s in ins(union(x)):
                for other in union(y):
                    if other[0] in ("col", "cfg", "down"):
                        self.trace.compares.append((s, other, line_of(node)))


# ---------------------------------------------------------------------------
def _prop(method_name: str) -> str:
    for prefix in ("get", "is"):
        if method_name.startswith(prefix) and len(method_name) > len(prefix) and method_name[len(prefix)].isupper():
            rest = method_name[len(prefix):]
            return rest[0].lower() + rest[1:]
    return method_name


def _split_props(s: str) -> list[str]:
    import re
    parts = re.split(r"And|Or", re.sub(r"(OrderBy.*|IgnoreCase|In$|Not$|Like$|Containing$)", "", s))
    return [p[0].lower() + p[1:] for p in parts if p]


def _merge(a: Value, b: Value) -> Value:
    if a.entity and a.entity == b.entity:
        return replace(a, key_srcs=a.key_srcs | b.key_srcs)
    return Value(type=a.type or b.type, srcs=union(a, b), entity=a.entity or b.entity,
                 key_srcs=a.key_srcs | b.key_srcs, computed=True)


def _walk(node: Node | None, *types: str):
    if node is None:
        return
    stack = [node]
    while stack:
        n = stack.pop()
        if n.type in types:
            yield n
        stack.extend(reversed(n.named_children))


def _args(arg_list: Node | None) -> list[Node]:
    """Argument expressions of a call, without comments."""
    if arg_list is None:
        return []
    return [a for a in arg_list.named_children if a.type not in ("comment", "line_comment", "block_comment")]


def child_block(node: Node) -> Node | None:
    for c in node.named_children:
        if c.type == "block":
            return c
    return None
