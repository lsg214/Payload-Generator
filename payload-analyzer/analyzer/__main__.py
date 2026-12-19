"""Command line entry point.

    python -m analyzer --target path/to/order-service --services path/to/other-services ...
    python -m analyzer --target path/to/order-service            # scans the target's sibling folders
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .analyze import analyze
from .report import render


def _looks_like_service(p: Path) -> bool:
    return p.is_dir() and any((p / f).exists() for f in ("pom.xml", "build.gradle", "build.gradle.kts"))


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="analyzer",
        description="For every endpoint of a Spring Boot service: find its upstream caller, the payload fields "
                    "that caller sends and where it gets them, and the data the service reads from its own database.")
    parser.add_argument("--target", required=True, type=Path, help="The Spring Boot service to analyze (T5)")
    parser.add_argument("--services", nargs="*", type=Path, default=None,
                        help="Other service repositories to search for upstream callers. "
                             "Default: every sibling folder of --target that has a pom.xml or build.gradle")
    parser.add_argument("--out", type=Path, default=Path("analysis-output"), help="Output folder")
    args = parser.parse_args()

    target = args.target.resolve()
    services = args.services
    if services is None:
        services = [p for p in sorted(target.parent.iterdir()) if p != target and _looks_like_service(p)]

    result = analyze(target, [s.resolve() for s in services])
    args.out.mkdir(parents=True, exist_ok=True)
    name = result["target"]["service"]
    (args.out / f"{name}-analysis.json").write_text(json.dumps(result, indent=2, default=str))
    (args.out / f"{name}-analysis.md").write_text(render(result))

    print(f"Analyzed {name}: {len(result['endpoints'])} endpoints, scanned {len(services)} other services")
    for ep in result["endpoints"]:
        s = ep["summary"]
        up = ", ".join(s["upstream_services"]) or "upstream not found"
        print(f"  {ep['endpoint']:<32} upstream: {up:<26} fields: {s['payload_fields']}  "
              f"checked against DB: {s['fields_checked_against_db']}  "
              f"deciding columns: {len(s['db_columns_deciding_branches'])}")
    print(f"Wrote {args.out / (name + '-analysis.md')} and .json")


if __name__ == "__main__":
    main()
