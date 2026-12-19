"""Render the analysis as a Markdown report organised around the three tasks."""
from __future__ import annotations


def _cell(items) -> str:
    if not items:
        return "-"
    if isinstance(items, str):
        return items.replace("|", "\\|")
    return "<br>".join(str(i).replace("|", "\\|") for i in items)


def render(result: dict) -> str:
    t = result["target"]
    eps = result["endpoints"]
    lines = [
        f"# Upstream and database analysis: {t['service']}",
        "",
        f"Target service: **{t['service']}** (database `{t['database'] or 'none'}`). "
        f"Other services scanned: {', '.join(result['services_scanned']) or 'none'}.",
        "",
        "## Summary",
        "",
        "| Endpoint | Upstream service | Payload fields | Checked against DB | DB columns that decide branches | Fields not used by logic |",
        "|---|---|---|---|---|---|",
    ]
    for ep in eps:
        s = ep["summary"]
        lines.append(f"| `{ep['endpoint']}` | {_cell(s['upstream_services']) if s['upstream_services'] else 'not found'} "
                     f"| {s['payload_fields']} | {s['fields_checked_against_db']} "
                     f"| {len(s['db_columns_deciding_branches'])} | {_cell(s['fields_not_used_by_logic'])} |")

    for ep in eps:
        s = ep["summary"]
        lines += ["", "---", "", f"## `{ep['endpoint']}`", "",
                  f"Handler: `{ep['handler']}` ({ep['evidence']})", ""]

        # Task 1
        lines += ["### 1. Upstream service", ""]
        if not ep["upstream"]:
            lines.append("No caller found in the scanned services. Add the repository that calls this endpoint.")
        for u in ep["upstream"]:
            caller = f", called from its `{u['called_from']}` endpoint ({u['called_from_evidence']})" \
                if u["called_from"] else " (no endpoint in that service reaches this call)"
            lines.append(f"- **{u['service']}** through `{u['client']}` ({u['evidence']}){caller}.")

        # Task 2
        lines += ["", "### 2. Payload fields and where the upstream gets them", "",
                  "| Field | Type | Rules | Where the upstream gets it | Checked against T5's DB | How T5 uses it |",
                  "|---|---|---|---|---|---|"]
        for f in ep["fields"]:
            origin = []
            for o in f["from_upstream"]:
                prefix = f"{o['service']}: " if len(ep["upstream"]) > 1 else ""
                origin.append(f"{prefix}**{o['category']}**: " + "; ".join(o["sources"]))
            u = f["t5_usage"]
            checks = [f"looked up in {x}" for x in u["looked_up_in"]] + \
                     [f"compared with {x}" for x in u["compared_with_db"]]
            uses = []
            if u["decides_branch"]:
                uses.append("decides a branch")
            uses += [f"compared with {x}" for x in u["compared_with_other"]]
            uses += [f"stored in {x}" for x in u["stored_in"]]
            uses += [f"updates {x}" for x in u["updates"]]
            uses += [f"sent to {x}" for x in u["sent_downstream"]]
            if not u["used"]:
                uses = ["**not used by T5's logic** (only validated)"]
            lines.append(f"| `{f['name']}` ({f['location']}) | `{f['type']}` | {_cell(f['rules'])} "
                         f"| {_cell(origin) if origin else 'unknown (no upstream found)'} "
                         f"| {_cell(checks) if checks else 'no'} | {_cell(uses)} |")

        # Task 3
        lines += ["", "### 3. Data T5 pulls from its own database", "",
                  "| Table.column | How it is used | Written |", "|---|---|---|"]
        for c in ep["database_columns"]:
            lines.append(f"| `{c['table']}.{c['column']}` | {_cell(c['uses'])} | {'yes' if c['written'] else ''} |")

        if ep["config"] or ep["downstream"]:
            lines += ["", "**Other data sources**", ""]
            for c in ep["config"]:
                lines.append(f"- Config `{c['key']}` = `{c['value']}`"
                             + (" (decides a branch)" if c["decides_branch"] else ""))
            for d in ep["downstream"]:
                lines.append(f"- Downstream **{d['service']}** `{d['endpoint']}`, sent {', '.join(d['fields_sent']) or 'nothing'}"
                             + ("; its response decides a branch" if d["response_decides_branch"] else "")
                             + f" ({d['evidence']})")

        lines += ["", "**Counts**", "",
                  f"- Payload fields: {s['payload_fields']}, all sent by "
                  f"{', '.join(s['upstream_services']) if s['upstream_services'] else 'an unknown upstream'}",
                  f"- Checked against T5's database: {s['fields_checked_against_db']}",
                  f"- Database columns that decide a branch: {len(s['db_columns_deciding_branches'])} "
                  f"({', '.join(s['db_columns_deciding_branches']) or 'none'})",
                  f"- Tables looked up: {', '.join(s['tables_looked_up']) or 'none'}; "
                  f"tables written: {', '.join(s['tables_written']) or 'none'}"]
        if s["fields_not_used_by_logic"]:
            lines.append(f"- Not used by T5's logic: {', '.join(s['fields_not_used_by_logic'])}")
        lines += ["", f"<sub>Code walked: {' → '.join(ep['code_walked'])}</sub>"]
    lines.append("")
    return "\n".join(lines)
