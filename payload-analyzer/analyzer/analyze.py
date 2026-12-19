"""Combine the target-service trace and the upstream traces into one report per endpoint."""
from __future__ import annotations

from pathlib import Path

from .java_model import TypeRef
from .spring_model import Endpoint, FeignMethod, Input, Repo, normalize_path
from .tracer import COLLECTIONS, Tracer, Value, union

LOCATION_WORDS = {"body": "request body field", "path": "path variable", "query": "query parameter",
                  "header": "request header"}


# ---------------------------------------------------------------------------
# Source descriptions
# ---------------------------------------------------------------------------

def describe(src: tuple, repo: Repo, endpoint_id: str | None = None) -> str:
    kind = src[0]
    if kind == "in":
        where = f" of {endpoint_id}" if endpoint_id else ""
        return f"{LOCATION_WORDS.get(src[1], src[1])} '{src[2]}'{where}"
    if kind == "col":
        return f"{src[1] + '.' if src[1] else ''}{src[2]}.{src[3]}"
    if kind == "cfg":
        return f"config {src[1]} = {repo.config.get(src[1])}"
    if kind == "down":
        return f"response of {src[1]} {src[2]}"
    return str(src)


def short_col(src: tuple) -> str:
    return f"{src[2]}.{src[3]}" if src[0] == "col" else src[1] if src[0] == "cfg" else f"{src[1]} {src[2]}"


def origin_category(v: Value) -> str:
    srcs = union(v) | v.key_srcs
    kinds = {s[0] for s in srcs}
    locs = {s[1] for s in srcs if s[0] == "in"}
    if v.computed and srcs:
        return "Computed by upstream"
    if "col" in kinds:
        return "Upstream database"
    if "header" in locs:
        return "Request header (caller/session)"
    if locs:
        return "UI input passed through"
    if "cfg" in kinds:
        return "Upstream config"
    if "down" in kinds:
        return "Another service's response"
    return "Constant or not traced"


# ---------------------------------------------------------------------------
# Upstream side
# ---------------------------------------------------------------------------

def flatten_arg(v: Value, prefix: str, tracer: Tracer, out: dict[str, Value], depth: int = 0) -> None:
    """Turn a request-body argument into {field path: value}."""
    if depth > 6:
        out[prefix] = v
        return
    if v.fields:
        for k, fv in v.fields.items():
            flatten_arg(fv, f"{prefix}.{k}" if prefix else k, tracer, out, depth + 1)
        return
    if v.kind == "coll" and v.elem is not None and (v.elem.fields or v.elem.req is not None):
        flatten_arg(v.elem, prefix + "[]", tracer, out, depth + 1)
        return
    if v.req is not None and v.type is not None:
        cls = tracer.repo.by_name.get(v.type.name)
        if cls is not None and cls.kind != "enum":
            for comp in cls.payload_fields:
                member = tracer.request_member(v, comp.name)
                if member is not None:
                    flatten_arg(member, f"{prefix}.{comp.name}" if prefix else comp.name, tracer, out, depth + 1)
            return
    out[prefix] = v


def map_feign_args(fm: FeignMethod, args: list[Value], tracer: Tracer) -> dict[str, Value]:
    """Map the arguments of a Feign call onto the target endpoint's inputs (location:name -> value)."""
    out: dict[str, Value] = {}
    for p, a in zip(fm.method.params, args):
        ann = p.annotations
        if "RequestBody" in ann:
            body: dict[str, Value] = {}
            flatten_arg(a, "", tracer, body)
            for k, v in body.items():
                out[f"body:{k}"] = v
        else:
            for name, loc in (("PathVariable", "path"), ("RequestParam", "query"), ("RequestHeader", "header")):
                if name in ann:
                    key = ann[name].get("value", "name", default="") or p.name
                    out[f"{loc}:{key}"] = a
    return out


def endpoint_matches(fm: FeignMethod, ep: Endpoint) -> bool:
    return fm.http == ep.http and normalize_path(fm.path) == normalize_path(ep.path)


# ---------------------------------------------------------------------------
# Main analysis
# ---------------------------------------------------------------------------

def analyze(target_root: Path, other_roots: list[Path]) -> dict:
    target = Repo(target_root)
    others = [Repo(r) for r in other_roots if r.resolve() != target_root.resolve()]

    # 1. Upstream: Feign clients in other repos that call the target, and what they send.
    upstream_calls: dict[str, list[dict]] = {ep.id: [] for ep in target.endpoints}
    for repo in others:
        relevant = [fm for fm in repo.feign_clients
                    if fm.service == target.app_name or any(endpoint_matches(fm, ep) for ep in target.endpoints)]
        if not relevant:
            continue
        reached: set[int] = set()
        for up_ep in repo.endpoints:
            tracer = Tracer(repo)
            trace = tracer.trace_endpoint(up_ep)
            for fm, args in trace.feign_calls:
                if fm not in relevant:
                    continue
                for ep in target.endpoints:
                    if endpoint_matches(fm, ep):
                        reached.add(id(fm))
                        upstream_calls[ep.id].append({
                            "repo": repo, "fm": fm, "caller": up_ep,
                            "values": map_feign_args(fm, args, tracer)})
        for fm in relevant:
            if id(fm) in reached:
                continue
            for ep in target.endpoints:
                if endpoint_matches(fm, ep):
                    upstream_calls[ep.id].append({"repo": repo, "fm": fm, "caller": None, "values": {}})

    # 2. Target side, endpoint by endpoint.
    reports = [report_endpoint(target, ep, upstream_calls[ep.id]) for ep in target.endpoints]
    return {
        "target": {"service": target.app_name, "database": target.db_name, "path": str(target_root)},
        "services_scanned": [r.app_name for r in others],
        "endpoints": reports,
    }


def is_leaf(i: Input, repo: Repo) -> bool:
    if i.type.name in COLLECTIONS and i.type.element is not None:
        elem = repo.by_name.get(i.type.element.name)
        return elem is None or elem.kind == "enum"
    return True


def report_endpoint(target: Repo, ep: Endpoint, calls: list[dict]) -> dict:
    trace = Tracer(target).trace_endpoint(ep)

    # ---- downstream fields sent, keyed by input source
    sent: dict[tuple, list[str]] = {}
    downstream = []
    for fm, named, line in trace.downstream:
        fields_sent = []
        for pname, v in named.items():
            flat: dict[str, Value] = {}
            if v.fields:
                for k, fv in v.fields.items():
                    flat[k] = fv
            else:
                flat[pname] = v
            for k, fv in flat.items():
                if fv.computed:
                    continue
                for s in union(fv) | fv.key_srcs:
                    if s[0] == "in":
                        sent.setdefault(s, []).append(f"{fm.service} {fm.http} {fm.path} as '{k}'")
                fields_sent.append(k)
        downstream.append({
            "service": fm.service, "endpoint": f"{fm.http} {fm.path}",
            "client": f"{fm.client.name}.{fm.method.name}", "fields_sent": fields_sent,
            "response_decides_branch": ("down", fm.service, f"{fm.http} {fm.path}") in trace.cond,
            "evidence": f"{target.rel(fm.client.file)}:{fm.method.line}"})

    # ---- upstream (one level up)
    upstream = []
    origin_by_key: dict[str, list[tuple[Value, dict]]] = {}
    for c in calls:
        fm, repo = c["fm"], c["repo"]
        upstream.append({
            "service": repo.app_name,
            "database": repo.db_name,
            "client": f"{fm.client.name}.{fm.method.name}",
            "evidence": f"{repo.rel(fm.client.file)}:{fm.method.line}",
            "called_from": c["caller"].id if c["caller"] else None,
            "called_from_evidence": (f"{repo.rel(c['caller'].handler.owner.file)}:{c['caller'].handler.line}"
                                     if c["caller"] else None)})
        for key, v in c["values"].items():
            origin_by_key.setdefault(key, []).append((v, c))

    # ---- fields
    fields = []
    for i in ep.inputs:
        if not is_leaf(i, target):
            continue
        src = ("in", i.location, i.name)
        looked_up = sorted({f"{t} (by {col})" for t, col, keys, _ in trace.lookups if src in keys})
        compared_db = sorted({short_col(o) for s, o, _ in trace.compares if s == src and o[0] == "col"})
        compared_other = sorted({("config " if o[0] == "cfg" else "response of ") + short_col(o)
                                 for s, o, _ in trace.compares if s == src and o[0] != "col"})
        compared = compared_db + compared_other
        stored = sorted({f"{t}.{col}" for s, t, col, how in trace.stores if s == src and how.startswith("new ")})
        updates = sorted({f"{t}.{col} via {how}" for s, t, col, how in trace.stores
                          if s == src and not how.startswith("new ")})
        decides = src in trace.cond
        down = sorted(set(sent.get(src, [])))
        used = bool(looked_up or compared or stored or updates or decides or down)
        origins = []
        for v, c in origin_by_key.get(i.key, []):
            caller = c["caller"].id if c["caller"] else None
            srcs = sorted(union(v) | v.key_srcs)
            origins.append({
                "service": c["repo"].app_name,
                "category": origin_category(v),
                "sources": [describe(s, c["repo"], caller) for s in srcs] or ["constant / not traced"]})
        if calls and not origins:
            origins.append({"service": calls[0]["repo"].app_name, "category": "Not sent by upstream",
                            "sources": ["the upstream call does not set this field"]})
        fields.append({
            "input": i.key, "location": i.location, "name": i.name, "type": str(i.type), "rules": i.rules,
            "from_upstream": origins,
            "checked_against_db": bool(looked_up or compared_db),
            "t5_usage": {"looked_up_in": looked_up, "compared_with_db": compared_db,
                         "compared_with_other": compared_other, "decides_branch": decides,
                         "stored_in": stored, "updates": updates, "sent_downstream": down, "used": used}})

    # ---- database columns used by T5
    columns: dict[tuple, dict] = {}

    def col_entry(table: str, column: str) -> dict:
        return columns.setdefault((table, column), {"table": table, "column": column, "uses": [],
                                                    "decides_branch": False, "written": False})

    for table, col, keys, line in trace.lookups:
        by = ", ".join(sorted(k[2] for k in keys if k[0] == "in")) or "a value computed in code"
        col_entry(table, col)["uses"].append(f"lookup key, row must exist (from {by})")
    for s in trace.reads | {s for s in trace.cond if s[0] == "col"}:
        e = col_entry(s[2], s[3])
        if s in trace.cond:
            e["decides_branch"] = True
    for s, o, _ in trace.compares:
        if o[0] == "col":
            col_entry(o[2], o[3])["uses"].append(f"compared with {s[2]}")
    for table, col in trace.writes:
        col_entry(table, col)["written"] = True
    for e in columns.values():
        if e["decides_branch"]:
            e["uses"].append("decides a branch")
        if not e["uses"]:
            e["uses"].append("written" if e["written"] and not any(
                s[2:] == (e["table"], e["column"]) for s in trace.reads) else "read (calculation, storage or downstream)")
        e["uses"] = sorted(set(e["uses"]))

    config = [{"key": s[1], "value": target.config.get(s[1]), "decides_branch": s in trace.cond}
              for s in sorted({s for s in trace.cond | _all_srcs(trace) if s[0] == "cfg"})]

    leaf_fields = fields
    summary = {
        "upstream_services": sorted({u["service"] for u in upstream}),
        "payload_fields": len(leaf_fields),
        "fields_from_upstream": len(leaf_fields) if upstream else 0,
        "fields_checked_against_db": sum(1 for f in leaf_fields if f["checked_against_db"]),
        "fields_not_used_by_logic": [f["input"] for f in leaf_fields if not f["t5_usage"]["used"]],
        "db_columns_deciding_branches": sorted(f"{e['table']}.{e['column']}" for e in columns.values()
                                               if e["decides_branch"]),
        "tables_looked_up": sorted({t for t, *_ in trace.lookups}),
        "tables_written": sorted({t for t, _ in trace.writes} | trace.inserts),
    }
    return {
        "endpoint": ep.id,
        "handler": f"{ep.controller.name}.{ep.handler.name}",
        "evidence": f"{target.rel(ep.controller.file)}:{ep.handler.line}",
        "upstream": upstream,
        "fields": fields,
        "database_columns": sorted(columns.values(), key=lambda e: (e["table"], e["column"])),
        "config": config,
        "downstream": downstream,
        "code_walked": list(dict.fromkeys(trace.visited)),
        "summary": summary,
    }


def _all_srcs(trace) -> set:
    out = set(trace.cond)
    for s, o, _ in trace.compares:
        out.add(o)
    return out
