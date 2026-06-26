#!/usr/bin/env python3
"""Check that a generated viewer HTML contains graph data and no external runtime links."""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path


EXTERNAL_PATTERNS = [
    re.compile(r"<script\s+[^>]*src=", re.IGNORECASE),
    re.compile(r"<link\s+[^>]*stylesheet", re.IGNORECASE),
    re.compile(r"https://cdn\.", re.IGNORECASE),
    re.compile(r"unpkg\.com", re.IGNORECASE),
    re.compile(r"jsdelivr\.net", re.IGNORECASE),
    re.compile(r"\bfetch\s*\(", re.IGNORECASE),
    re.compile(r"\bXMLHttpRequest\b", re.IGNORECASE),
    re.compile(r"\bWebSocket\b", re.IGNORECASE),
    re.compile(r"sendBeacon", re.IGNORECASE),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-check a generated viewer HTML file.")
    parser.add_argument("html_file", type=Path)
    parser.add_argument("--min-nodes", type=int, default=1)
    parser.add_argument("--min-edges", type=int, default=0)
    args = parser.parse_args()

    text = args.html_file.read_text(encoding="utf-8")
    external_hits = [pattern.pattern for pattern in EXTERNAL_PATTERNS if pattern.search(text)]
    if external_hits:
        raise SystemExit(f"External runtime pattern(s) found: {external_hits}")

    match = re.search(r'<script type="application/json" id="graph-data">(.*?)</script>', text, re.DOTALL)
    if not match:
        raise SystemExit("Missing graph-data script block")

    graph = json.loads(html.unescape(match.group(1)))
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    if len(nodes) < args.min_nodes:
        raise SystemExit(f"Too few nodes: {len(nodes)} < {args.min_nodes}")
    if len(edges) < args.min_edges:
        raise SystemExit(f"Too few edges: {len(edges)} < {args.min_edges}")

    print(f"Smoke check passed: nodes={len(nodes)} edges={len(edges)} datasetId={graph.get('datasetId')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
