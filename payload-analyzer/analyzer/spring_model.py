"""Spring Boot concepts built on top of the Java index: endpoints, Feign clients,
JPA entities, Spring Data repositories and application config."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .java_model import Annotation, ClassInfo, MethodInfo, TypeRef, Variable, parse_repo

MAPPINGS = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT",
            "DeleteMapping": "DELETE", "PatchMapping": "PATCH", "RequestMapping": None}
REPOSITORY_BASES = {"JpaRepository", "CrudRepository", "PagingAndSortingRepository",
                    "ListCrudRepository", "Repository"}
RELATIONS = {"ManyToOne", "OneToOne", "OneToMany", "ManyToMany"}
VALIDATION = {"NotNull", "NotBlank", "NotEmpty", "Size", "Min", "Max", "Pattern", "Email",
              "Positive", "PositiveOrZero", "Negative", "Past", "Future", "DecimalMin", "DecimalMax", "Valid"}


@dataclass
class Input:
    """One input of an endpoint: a body field, path variable, query parameter or header."""
    location: str                 # body, path, query, header
    name: str                     # body field path (e.g. items[].quantity) or param/header name
    type: TypeRef
    rules: list[str]
    param: str                    # Java parameter name in the handler method

    @property
    def key(self) -> str:
        return f"{self.location}:{self.name}"


@dataclass
class Endpoint:
    http: str
    path: str
    controller: ClassInfo
    handler: MethodInfo
    inputs: list[Input]
    body_param: Variable | None

    @property
    def id(self) -> str:
        return f"{self.http} {self.path}"


@dataclass
class FeignMethod:
    client: ClassInfo
    service: str
    http: str
    path: str
    method: MethodInfo


@dataclass
class Relation:
    kind: str
    target: str
    join_column: str | None


@dataclass
class Entity:
    cls: ClassInfo
    table: str
    columns: dict[str, str]       # field name -> column name
    id_field: str | None
    relations: dict[str, Relation]


def normalize_path(path: str) -> str:
    path = "/" + "/".join(p for p in path.split("/") if p)
    return re.sub(r"\{[^}]+}", "{}", path)


def _join(base: str, sub: str) -> str:
    return "/" + "/".join(p for p in (base + "/" + sub).split("/") if p)


def _first(value) -> str:
    if isinstance(value, list):
        return value[0] if value else ""
    return value or ""


def _rules(annotations: dict[str, Annotation]) -> list[str]:
    out = []
    for name, a in annotations.items():
        if name not in VALIDATION or name == "Valid":
            continue
        detail = ", ".join(f"{k}={v}" for k, v in a.args.items() if k != "message")
        out.append(f"@{name}" + (f"({detail})" if detail else ""))
    return out


def _flatten(prefix: str, value, out: dict[str, object]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            _flatten(f"{prefix}.{k}" if prefix else str(k), v, out)
    else:
        out[prefix] = value


class Repo:
    """One service repository."""

    def __init__(self, root: Path):
        self.root = root
        self.classes = parse_repo(root)
        self.by_name: dict[str, ClassInfo] = {}
        for c in self.classes:
            self.by_name.setdefault(c.name, c)
        self.config = self._load_config()
        self.app_name = str(self.config.get("spring.application.name") or root.name)
        url = str(self.config.get("spring.datasource.url") or "")
        m = re.search(r"//[^/]+/([A-Za-z0-9_\-]+)", url) or re.search(r":mem:([A-Za-z0-9_\-]+)", url)
        self.db_name = m.group(1) if m else None
        self.entities = self._entities()
        self.repositories = self._repositories()
        self.feign_clients = self._feign_clients()
        self.endpoints = self._endpoints()

    # -- config --------------------------------------------------------------
    def _load_config(self) -> dict[str, object]:
        out: dict[str, object] = {}
        for path in sorted(self.root.rglob("src/main/resources/application.y*ml")):
            for doc in yaml.safe_load_all(path.read_text()):
                if isinstance(doc, dict):
                    _flatten("", doc, out)
        for path in sorted(self.root.rglob("src/main/resources/application.properties")):
            for line in path.read_text().splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip()
        return out

    # -- JPA -----------------------------------------------------------------
    def _entities(self) -> dict[str, Entity]:
        out = {}
        for c in self.classes:
            if "Entity" not in c.annotations:
                continue
            table = _first(c.annotations["Table"].get("name", "value")) if "Table" in c.annotations else c.name
            columns, relations, id_field = {}, {}, None
            for f in c.fields.values():
                if "Transient" in f.annotations:
                    continue
                if "Id" in f.annotations:
                    id_field = f.name
                rel = next((r for r in RELATIONS if r in f.annotations), None)
                if rel:
                    target = (f.type.element or f.type).name if rel in ("OneToMany", "ManyToMany") else f.type.name
                    jc = f.annotations.get("JoinColumn")
                    join_column = _first(jc.get("name", "value")) if jc else None
                    relations[f.name] = Relation(rel, target, join_column)
                    if join_column:
                        columns[f.name] = join_column
                    continue
                col = f.annotations.get("Column")
                columns[f.name] = (_first(col.get("name", "value")) if col else "") or f.name
            out[c.name] = Entity(c, table, columns, id_field, relations)
        return out

    def _repositories(self) -> dict[str, str]:
        """Repository interface name -> entity class name."""
        out = {}
        for c in self.classes:
            if c.kind != "interface":
                continue
            for st in c.supertypes:
                if st.name in REPOSITORY_BASES and st.args:
                    out[c.name] = st.args[0].name
        return out

    # -- web -----------------------------------------------------------------
    @staticmethod
    def _mapping(annotations: dict[str, Annotation]) -> tuple[str, str] | None:
        for name, http in MAPPINGS.items():
            if name in annotations:
                a = annotations[name]
                path = _first(a.get("value", "path", default=""))
                if http is None:
                    http = _first(a.get("method", default="GET")).split(".")[-1] or "GET"
                return http, path
        return None

    def _feign_clients(self) -> list[FeignMethod]:
        out = []
        for c in self.classes:
            fc = c.annotations.get("FeignClient")
            if fc is None:
                continue
            service = _first(fc.get("name", "value", default=c.name))
            base = _first(fc.get("path", default=""))
            if "RequestMapping" in c.annotations:
                base = _join(base, _first(c.annotations["RequestMapping"].get("value", "path", default="")))
            for m in c.methods:
                mapping = self._mapping(m.annotations)
                if mapping:
                    out.append(FeignMethod(c, service, mapping[0], _join(base, mapping[1]), m))
        return out

    def _endpoints(self) -> list[Endpoint]:
        out = []
        for c in self.classes:
            if not c.has_annotation("RestController", "Controller"):
                continue
            base = ""
            if "RequestMapping" in c.annotations:
                base = _first(c.annotations["RequestMapping"].get("value", "path", default=""))
            for m in c.methods:
                mapping = self._mapping(m.annotations)
                if not mapping:
                    continue
                inputs, body = [], None
                for p in m.params:
                    a = p.annotations
                    if "RequestBody" in a:
                        body = p
                        inputs.extend(self.expand_body(p.type, "", p.name))
                    elif "PathVariable" in a:
                        name = _first(a["PathVariable"].get("value", "name", default="")) or p.name
                        inputs.append(Input("path", name, p.type, ["required"], p.name))
                    elif "RequestParam" in a:
                        name = _first(a["RequestParam"].get("value", "name", default="")) or p.name
                        required = str(a["RequestParam"].get("required", default="true")) != "false"
                        inputs.append(Input("query", name, p.type, ["required"] if required else [], p.name))
                    elif "RequestHeader" in a:
                        name = _first(a["RequestHeader"].get("value", "name", default="")) or p.name
                        inputs.append(Input("header", name, p.type, ["required"], p.name))
                out.append(Endpoint(mapping[0], _join(base, mapping[1]), c, m, inputs, body))
        return out

    def expand_body(self, t: TypeRef, prefix: str, param: str, depth: int = 0) -> list[Input]:
        """Flatten a request DTO into leaf fields, e.g. items[].productId."""
        cls = self.by_name.get(t.name)
        if cls is None or depth > 5 or cls.kind == "enum":
            return [Input("body", prefix or param, t, [], param)]
        out = []
        for f in cls.payload_fields:
            path = f"{prefix}.{f.name}" if prefix else f.name
            elem = f.type.element if f.type.name in ("List", "Set", "Collection", "Array") else None
            if elem and elem.name in self.by_name and self.by_name[elem.name].kind != "enum":
                out.append(Input("body", path, f.type, _rules(f.annotations), param))
                out.extend(self.expand_body(elem, path + "[]", param, depth + 1))
            elif f.type.name in self.by_name and self.by_name[f.type.name].kind not in ("enum",):
                out.extend(self.expand_body(f.type, path, param, depth + 1))
            else:
                rules = _rules(f.annotations)
                enum = self.by_name.get(f.type.name)
                if enum is not None and enum.kind == "enum":
                    rules.append("one of " + "/".join(enum.enum_constants))
                out.append(Input("body", path, f.type, rules, param))
        return out

    # -- lookups -------------------------------------------------------------
    def config_value(self, placeholder: str):
        key = placeholder.strip("${}").split(":")[0]
        return key, self.config.get(key)

    def rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.root.parent).as_posix()
        except ValueError:
            return path.as_posix()
