#!/usr/bin/env python3
"""Build a self-contained local relationship graph review viewer."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


REQUIRED_FIELDS = {"id", "type", "title", "summary"}


def slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]


def norm_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[,;]", value) if part.strip()]
    if isinstance(value, list):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def norm_evidence(value: Any) -> list[dict[str, str]]:
    evidence: list[dict[str, str]] = []
    if not isinstance(value, list):
        return evidence
    for item in value:
        if isinstance(item, dict):
            label = str(item.get("label") or "Source").strip()
            path = str(item.get("path") or "").strip()
            evidence.append({"label": label, "path": path})
    return evidence


def norm_links(value: Any) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    if not isinstance(value, list):
        return links
    for item in value:
        if not isinstance(item, dict) or not item.get("target"):
            continue
        link: dict[str, Any] = {
            "target": str(item.get("target")).strip(),
            "relation": str(item.get("relation") or "related to").strip(),
            "evidence": str(item.get("evidence") or "").strip(),
            "weight": 1.0,
        }
        try:
            link["weight"] = max(0.1, min(2.0, float(item.get("weight", 1.0))))
        except (TypeError, ValueError):
            link["weight"] = 1.0
        links.append(link)
    return links


def load_records(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
        missing = REQUIRED_FIELDS - set(raw)
        if missing:
            raise ValueError(f"{path}:{line_no}: missing required fields: {', '.join(sorted(missing))}")
        record_id = str(raw["id"]).strip()
        if not record_id:
            raise ValueError(f"{path}:{line_no}: empty id")
        if record_id in seen:
            raise ValueError(f"{path}:{line_no}: duplicate id: {record_id}")
        seen.add(record_id)
        records.append(
            {
                "id": record_id,
                "type": str(raw["type"]).strip(),
                "title": str(raw["title"]).strip(),
                "summary": str(raw["summary"]).strip(),
                "terms": norm_list(raw.get("terms")),
                "aliases": norm_list(raw.get("aliases")),
                "evidence": norm_evidence(raw.get("evidence")),
                "links": norm_links(raw.get("links")),
                "confidence": raw.get("confidence"),
                "review_status": str(raw.get("review_status") or "unreviewed").strip(),
            }
        )
    if not records:
        raise ValueError(f"{path}: no records found")
    return records


def build_graph(records: list[dict[str, Any]], dataset_label: str) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    term_to_node: dict[str, str] = {}

    for record in records:
        nodes[record["id"]] = {
            "id": record["id"],
            "type": record["type"],
            "title": record["title"],
            "summary": record["summary"],
            "terms": record["terms"],
            "aliases": record["aliases"],
            "evidence": record["evidence"],
            "confidence": record["confidence"],
            "review_status": record["review_status"],
            "kind": "record",
        }

    def add_term(term: str) -> str:
        key = term.strip().lower()
        if key in term_to_node:
            return term_to_node[key]
        node_id = f"term:{slug(term)}"
        suffix = 2
        base = node_id
        while node_id in nodes:
            suffix += 1
            node_id = f"{base}-{suffix}"
        term_to_node[key] = node_id
        nodes[node_id] = {
            "id": node_id,
            "type": "term",
            "title": term,
            "summary": f"Concept term shared by local records: {term}",
            "terms": [term],
            "aliases": [],
            "evidence": [],
            "confidence": None,
            "review_status": "unreviewed",
            "kind": "term",
        }
        return node_id

    edge_index = 0
    for record in records:
        for term in record["terms"]:
            term_id = add_term(term)
            edges.append(
                {
                    "id": f"edge:{edge_index}",
                    "source": record["id"],
                    "target": term_id,
                    "relation": "mentions term",
                    "evidence": "",
                    "weight": 0.35,
                    "kind": "term",
                }
            )
            edge_index += 1

    for record in records:
        for link in record["links"]:
            target = link["target"]
            if target not in nodes:
                nodes[target] = {
                    "id": target,
                    "type": "unresolved",
                    "title": target,
                    "summary": "Referenced target was not present in the input records.",
                    "terms": [],
                    "aliases": [],
                    "evidence": [],
                    "confidence": None,
                    "review_status": "needs-review",
                    "kind": "unresolved",
                }
            edges.append(
                {
                    "id": f"edge:{edge_index}",
                    "source": record["id"],
                    "target": target,
                    "relation": link["relation"],
                    "evidence": link["evidence"],
                    "weight": link["weight"],
                    "kind": "explicit",
                }
            )
            edge_index += 1

    degree: dict[str, int] = defaultdict(int)
    explicit_degree: dict[str, int] = defaultdict(int)
    relation_text: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        degree[edge["source"]] += 1
        degree[edge["target"]] += 1
        relation_text[edge["source"]].append(edge["relation"])
        relation_text[edge["target"]].append(edge["relation"])
        if edge["kind"] == "explicit":
            explicit_degree[edge["source"]] += 1
            explicit_degree[edge["target"]] += 1

    for node in nodes.values():
        node["degree"] = degree[node["id"]]
        node["explicit_degree"] = explicit_degree[node["id"]]
        node["search_text"] = " ".join(
            [
                node["id"],
                node["type"],
                node["title"],
                node["summary"],
                " ".join(node["terms"]),
                " ".join(node["aliases"]),
                " ".join(ev.get("label", "") + " " + ev.get("path", "") for ev in node["evidence"]),
                " ".join(relation_text[node["id"]]),
            ]
        )

    return {
        "datasetLabel": dataset_label,
        "datasetId": hashlib.sha1(json.dumps(records, sort_keys=True).encode("utf-8")).hexdigest()[:16],
        "nodes": sorted(nodes.values(), key=lambda item: item["id"]),
        "edges": edges,
        "recordCount": len(records),
        "termCount": sum(1 for node in nodes.values() if node["type"] == "term"),
    }


CSS = r"""
:root {
  color-scheme: light;
  --bg: #f7f8fb;
  --panel: #ffffff;
  --ink: #162033;
  --muted: #667085;
  --line: #d8dee9;
  --soft: #edf1f7;
  --blue: #2563eb;
  --green: #0f766e;
  --orange: #d97706;
  --red: #be123c;
  --violet: #7c3aed;
  --shadow: 0 16px 40px rgba(20, 30, 55, 0.12);
}
* { box-sizing: border-box; }
html, body { margin: 0; min-height: 100%; background: var(--bg); color: var(--ink); font-family: Segoe UI, Inter, Arial, sans-serif; }
body { overflow: hidden; }
button, input, select { font: inherit; }
.app { height: 100vh; display: grid; grid-template-rows: auto 1fr; }
.topbar { display: grid; grid-template-columns: 1fr auto; gap: 16px; align-items: center; padding: 14px 18px; border-bottom: 1px solid var(--line); background: rgba(255,255,255,0.94); }
.brand { display: flex; gap: 14px; align-items: baseline; min-width: 0; }
.brand h1 { margin: 0; font-size: 18px; line-height: 1.2; font-weight: 700; }
.brand span { color: var(--muted); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.toolbar { display: flex; gap: 8px; align-items: center; min-width: 420px; }
.search { width: 300px; border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; outline: none; background: #fff; color: var(--ink); }
.search:focus { border-color: var(--blue); box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14); }
.btn { border: 1px solid var(--line); border-radius: 8px; background: #fff; color: var(--ink); padding: 8px 10px; cursor: pointer; }
.btn:hover { background: var(--soft); }
.btn.primary { background: var(--ink); color: #fff; border-color: var(--ink); }
.workspace { min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) 420px; gap: 0; }
.graph-pane { position: relative; min-width: 0; background: linear-gradient(180deg, #fbfcff, #eef3f8); }
#graphCanvas { width: 100%; height: 100%; display: block; cursor: grab; }
#graphCanvas.dragging { cursor: grabbing; }
.hud { position: absolute; left: 16px; bottom: 16px; display: flex; flex-wrap: wrap; max-width: calc(100% - 32px); gap: 8px; pointer-events: none; }
.pill { background: rgba(255,255,255,0.86); border: 1px solid rgba(216,222,233,0.9); color: var(--muted); border-radius: 999px; padding: 6px 10px; font-size: 12px; box-shadow: 0 8px 24px rgba(20, 30, 55, 0.08); }
.side { min-height: 0; border-left: 1px solid var(--line); background: var(--panel); display: grid; grid-template-rows: auto 1fr; }
.side-head { padding: 14px 16px; border-bottom: 1px solid var(--line); display: grid; gap: 8px; }
.side-head h2 { margin: 0; font-size: 15px; }
.stats { display: flex; flex-wrap: wrap; gap: 6px; }
.stat { border: 1px solid var(--line); background: var(--soft); color: var(--muted); border-radius: 7px; padding: 4px 7px; font-size: 12px; }
.side-scroll { overflow: auto; padding: 14px 16px 24px; }
.section { margin: 0 0 18px; }
.section h3 { margin: 0 0 8px; font-size: 13px; color: #344054; }
.title { margin: 0 0 6px; font-size: 17px; line-height: 1.25; }
.summary { margin: 0 0 10px; color: var(--muted); line-height: 1.45; font-size: 13px; }
.meta { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }
.tag { display: inline-flex; align-items: center; border: 1px solid var(--line); background: #fff; border-radius: 999px; color: #475467; padding: 4px 8px; font-size: 12px; max-width: 100%; }
.tag.type { color: #fff; border-color: transparent; }
.list { display: grid; gap: 8px; }
.item { border: 1px solid var(--line); border-radius: 8px; padding: 9px; background: #fff; }
.item button.linkish { border: 0; padding: 0; background: transparent; color: var(--blue); cursor: pointer; text-align: left; font-weight: 600; }
.item .small { color: var(--muted); font-size: 12px; line-height: 1.4; margin-top: 4px; }
.review-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.chip-btn { border: 1px solid var(--line); background: #fff; border-radius: 999px; padding: 4px 8px; cursor: pointer; font-size: 12px; color: #344054; }
.chip-btn.active { background: #162033; border-color: #162033; color: #fff; }
.chip-btn[data-status="wrong"].active { background: var(--red); border-color: var(--red); }
.chip-btn[data-status="needs-review"].active { background: var(--orange); border-color: var(--orange); }
.chip-btn[data-status="valid"].active { background: var(--green); border-color: var(--green); }
.form-grid { display: grid; gap: 8px; }
.input { width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; outline: none; }
.input:focus { border-color: var(--blue); box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12); }
.empty { color: var(--muted); border: 1px dashed var(--line); border-radius: 8px; padding: 12px; font-size: 13px; background: #fbfcff; }
@media (max-width: 900px) {
  body { overflow: auto; }
  .app { height: auto; min-height: 100vh; }
  .topbar { grid-template-columns: 1fr; }
  .toolbar { min-width: 0; flex-wrap: wrap; }
  .search { width: min(100%, 360px); }
  .workspace { grid-template-columns: 1fr; grid-template-rows: 66vh auto; }
  .side { border-left: 0; border-top: 1px solid var(--line); }
}
"""


JS = r"""
const DATA = JSON.parse(document.getElementById("graph-data").textContent);
const canvas = document.getElementById("graphCanvas");
const ctx = canvas.getContext("2d");
const searchInput = document.getElementById("searchInput");
const sideTitle = document.getElementById("sideTitle");
const sideStats = document.getElementById("sideStats");
const sideContent = document.getElementById("sideContent");
const hud = document.getElementById("hud");
const reviewKey = `lrgv2:${DATA.datasetId}:reviews`;

const typeColors = {
  wiki: "#2563eb",
  requirement: "#0f766e",
  interface_field: "#7c3aed",
  signal: "#d97706",
  test: "#16a34a",
  decision: "#be123c",
  term: "#64748b",
  unresolved: "#71717a"
};

const nodes = DATA.nodes.map((node, index) => {
  const angle = index * 2.399963229728653;
  const radius = 80 + 12 * Math.sqrt(index + 1);
  return {
    ...node,
    x: Math.cos(angle) * radius,
    y: Math.sin(angle) * radius,
    vx: 0,
    vy: 0,
    r: node.type === "term" ? 8 : 12 + Math.min(8, Math.sqrt(node.degree || 0) * 1.7),
    score: 0
  };
});
const nodeById = new Map(nodes.map(node => [node.id, node]));
const edges = DATA.edges
  .filter(edge => nodeById.has(edge.source) && nodeById.has(edge.target))
  .map(edge => ({ ...edge, sourceNode: nodeById.get(edge.source), targetNode: nodeById.get(edge.target) }));
const adjacency = new Map(nodes.map(node => [node.id, []]));
for (const edge of edges) {
  adjacency.get(edge.source).push({ edge, other: edge.target });
  adjacency.get(edge.target).push({ edge, other: edge.source });
}

let reviews = loadReviews();
const state = {
  query: "phase",
  selectedId: null,
  matches: [],
  visibleIds: new Set(),
  scale: 1,
  offsetX: 0,
  offsetY: 0,
  pointer: null,
  moved: false,
  width: 1,
  height: 1
};

function loadReviews() {
  try {
    const raw = localStorage.getItem(reviewKey);
    if (raw) return JSON.parse(raw);
  } catch (error) {}
  return { nodes: {}, edges: {}, missingLinks: [] };
}

function saveReviews() {
  try {
    localStorage.setItem(reviewKey, JSON.stringify(reviews));
  } catch (error) {}
}

function normalize(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9:_\-]+/g, " ").trim();
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[char]));
}

function resize() {
  const rect = canvas.getBoundingClientRect();
  const dpr = Math.max(1, Math.min(2, window.devicePixelRatio || 1));
  canvas.width = Math.floor(rect.width * dpr);
  canvas.height = Math.floor(rect.height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  state.width = rect.width;
  state.height = rect.height;
  state.offsetX = state.offsetX || rect.width / 2;
  state.offsetY = state.offsetY || rect.height / 2;
}

function searchScore(node, query) {
  const q = normalize(query);
  if (!q) return 1;
  const tokens = q.split(/\s+/).filter(Boolean);
  const id = normalize(node.id);
  const title = normalize(node.title);
  const summary = normalize(node.summary);
  const terms = normalize((node.terms || []).join(" "));
  const aliases = normalize((node.aliases || []).join(" "));
  const evidence = normalize((node.evidence || []).map(item => `${item.label} ${item.path}`).join(" "));
  const text = normalize(node.search_text);
  let score = 0;
  for (const token of tokens) {
    if (id === token || title === token) score += 100;
    if (id.includes(token)) score += 35;
    if (title.includes(token)) score += 30;
    if (terms.split(/\s+/).includes(token)) score += 28;
    if (terms.includes(token)) score += 20;
    if (aliases.split(/\s+/).includes(token)) score += 24;
    if (aliases.includes(token)) score += 18;
    if (summary.includes(token)) score += 10;
    if (evidence.includes(token)) score += 8;
    if (text.includes(token)) score += 4;
  }
  if (score > 0) score += Math.min(12, node.degree || 0) * 0.25;
  return score;
}

function computeSearch() {
  const q = state.query;
  const scored = [];
  for (const node of nodes) {
    node.score = searchScore(node, q);
    if (!q || node.score > 0) scored.push(node);
  }
  scored.sort((a, b) => b.score - a.score || b.degree - a.degree || a.title.localeCompare(b.title));
  state.matches = q ? scored.slice(0, 60).map(node => node.id) : [];
  state.visibleIds = computeVisibleIds(scored);
}

function computeVisibleIds(scored) {
  const visible = new Set();
  if (!state.query) {
    for (const node of nodes) visible.add(node.id);
    return visible;
  }
  for (const node of scored.slice(0, 36)) {
    visible.add(node.id);
    for (const link of adjacency.get(node.id) || []) visible.add(link.other);
  }
  if (state.selectedId) {
    visible.add(state.selectedId);
    for (const link of adjacency.get(state.selectedId) || []) visible.add(link.other);
  }
  return visible;
}

function directIds(id) {
  return new Set((adjacency.get(id) || []).map(item => item.other).concat(id ? [id] : []));
}

function activeIds() {
  if (!state.selectedId) return new Set(state.visibleIds);
  return directIds(state.selectedId);
}

function worldFromScreen(clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  return {
    x: (clientX - rect.left - state.offsetX) / state.scale,
    y: (clientY - rect.top - state.offsetY) / state.scale
  };
}

function screenFromWorld(node) {
  return {
    x: node.x * state.scale + state.offsetX,
    y: node.y * state.scale + state.offsetY
  };
}

function hitTest(clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  const sx = clientX - rect.left;
  const sy = clientY - rect.top;
  const visibleNodes = nodes.filter(node => state.visibleIds.has(node.id));
  for (let i = visibleNodes.length - 1; i >= 0; i -= 1) {
    const node = visibleNodes[i];
    const p = screenFromWorld(node);
    const radius = Math.max(12, node.r * state.scale + 5);
    const dx = sx - p.x;
    const dy = sy - p.y;
    if (dx * dx + dy * dy <= radius * radius) return node;
  }
  return null;
}

function tick() {
  const visibleNodes = nodes.filter(node => state.visibleIds.has(node.id));
  const visibleSet = state.visibleIds;
  for (let i = 0; i < visibleNodes.length; i += 1) {
    const a = visibleNodes[i];
    for (let j = i + 1; j < visibleNodes.length; j += 1) {
      const b = visibleNodes[j];
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist2 = Math.max(40, dx * dx + dy * dy);
      const force = 110 / dist2;
      const fx = dx * force;
      const fy = dy * force;
      a.vx -= fx;
      a.vy -= fy;
      b.vx += fx;
      b.vy += fy;
    }
  }
  for (const edge of edges) {
    if (!visibleSet.has(edge.source) || !visibleSet.has(edge.target)) continue;
    const a = edge.sourceNode;
    const b = edge.targetNode;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dist = Math.max(1, Math.hypot(dx, dy));
    const target = edge.kind === "term" ? 82 : 132;
    const pull = (dist - target) * 0.0019 * (edge.weight || 1);
    const fx = dx * pull;
    const fy = dy * pull;
    a.vx += fx;
    a.vy += fy;
    b.vx -= fx;
    b.vy -= fy;
  }
  const now = performance.now() * 0.001;
  for (const node of visibleNodes) {
    if (state.pointer && state.pointer.node === node) continue;
    node.vx += -node.x * 0.0007 + Math.sin(now + node.id.length) * 0.003;
    node.vy += -node.y * 0.0007 + Math.cos(now * 0.8 + node.title.length) * 0.003;
    node.vx *= 0.86;
    node.vy *= 0.86;
    node.x += node.vx;
    node.y += node.vy;
  }
}

function edgeOpacity(edge, activeSet) {
  if (!state.visibleIds.has(edge.source) || !state.visibleIds.has(edge.target)) return 0;
  if (!state.selectedId) return 0.52;
  return activeSet.has(edge.source) && activeSet.has(edge.target) ? 0.9 : 0.08;
}

function draw() {
  ctx.clearRect(0, 0, state.width, state.height);
  drawGrid();
  const activeSet = activeIds();
  ctx.save();
  ctx.translate(state.offsetX, state.offsetY);
  ctx.scale(state.scale, state.scale);
  ctx.lineCap = "round";
  for (const edge of edges) {
    const alpha = edgeOpacity(edge, activeSet);
    if (!alpha) continue;
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = reviewColor(reviews.edges[edge.id]) || (edge.kind === "term" ? "#b9c2d0" : "#7b8aa0");
    ctx.lineWidth = (edge.kind === "term" ? 0.8 : 1.5 + (edge.weight || 1)) / state.scale;
    ctx.beginPath();
    ctx.moveTo(edge.sourceNode.x, edge.sourceNode.y);
    ctx.lineTo(edge.targetNode.x, edge.targetNode.y);
    ctx.stroke();
  }
  for (const node of nodes) {
    if (!state.visibleIds.has(node.id)) continue;
    const active = activeSet.has(node.id);
    const matched = state.matches.includes(node.id);
    ctx.globalAlpha = active ? 1 : 0.16;
    ctx.fillStyle = typeColors[node.type] || "#475467";
    ctx.beginPath();
    ctx.arc(node.x, node.y, node.r, 0, Math.PI * 2);
    ctx.fill();
    if (matched || node.id === state.selectedId) {
      ctx.globalAlpha = active ? 0.95 : 0.25;
      ctx.strokeStyle = node.id === state.selectedId ? "#111827" : "#2563eb";
      ctx.lineWidth = (node.id === state.selectedId ? 3 : 2) / state.scale;
      ctx.beginPath();
      ctx.arc(node.x, node.y, node.r + 5, 0, Math.PI * 2);
      ctx.stroke();
    }
    const status = reviews.nodes[node.id] || node.review_status;
    if (status && status !== "unreviewed") {
      ctx.globalAlpha = active ? 1 : 0.18;
      ctx.fillStyle = reviewColor(status);
      ctx.beginPath();
      ctx.arc(node.x + node.r * 0.65, node.y - node.r * 0.65, Math.max(3, node.r * 0.28), 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.globalAlpha = 1;
  for (const node of nodes) {
    if (!state.visibleIds.has(node.id)) continue;
    const active = activeSet.has(node.id);
    if (!active && state.selectedId) continue;
    ctx.fillStyle = active ? "#101828" : "#667085";
    ctx.font = `${Math.max(10, 12 / state.scale)}px Segoe UI, Arial`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const label = node.title.length > 28 ? `${node.title.slice(0, 25)}...` : node.title;
    ctx.fillText(label, node.x, node.y + node.r + 6);
  }
  ctx.restore();
}

function drawGrid() {
  ctx.save();
  ctx.strokeStyle = "rgba(120, 135, 160, 0.12)";
  ctx.lineWidth = 1;
  const step = 40 * state.scale;
  if (step >= 16) {
    const startX = ((state.offsetX % step) + step) % step;
    const startY = ((state.offsetY % step) + step) % step;
    for (let x = startX; x < state.width; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, state.height);
      ctx.stroke();
    }
    for (let y = startY; y < state.height; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(state.width, y);
      ctx.stroke();
    }
  }
  ctx.restore();
}

function reviewColor(status) {
  if (status === "valid") return "#0f766e";
  if (status === "needs-review") return "#d97706";
  if (status === "wrong") return "#be123c";
  return "";
}

function render() {
  computeSearch();
  updatePanel();
  updateHud();
}

function updateHud() {
  const reviewedNodes = Object.keys(reviews.nodes || {}).length;
  const reviewedEdges = Object.keys(reviews.edges || {}).length;
  hud.innerHTML = [
    `<span class="pill">${state.visibleIds.size} visible nodes</span>`,
    `<span class="pill">${state.matches.length} ranked matches</span>`,
    `<span class="pill">${reviewedNodes} node reviews</span>`,
    `<span class="pill">${reviewedEdges} edge reviews</span>`,
    `<span class="pill">${reviews.missingLinks.length} missing-link notes</span>`
  ].join("");
}

function typeTag(type) {
  return `<span class="tag type" style="background:${typeColors[type] || "#475467"}">${esc(type)}</span>`;
}

function reviewButtons(kind, id, current) {
  return `<div class="review-row">
    ${["valid", "needs-review", "wrong"].map(status => `<button class="chip-btn ${current === status ? "active" : ""}" data-action="review" data-kind="${kind}" data-id="${esc(id)}" data-status="${status}">${status}</button>`).join("")}
  </div>`;
}

function connectionItems(id) {
  const items = adjacency.get(id) || [];
  const explicitFirst = [...items].sort((a, b) => (a.edge.kind === "term") - (b.edge.kind === "term"));
  if (!explicitFirst.length) return `<div class="empty">No direct connections.</div>`;
  return `<div class="list">${explicitFirst.map(({ edge, other }) => {
    const node = nodeById.get(other);
    const status = reviews.edges[edge.id] || "unreviewed";
    return `<div class="item">
      <button class="linkish" data-action="select" data-id="${esc(other)}">${esc(node.title)}</button>
      <div class="small">${esc(edge.relation)} / ${esc(edge.kind)}${edge.evidence ? ` / ${esc(edge.evidence)}` : ""}</div>
      ${reviewButtons("edge", edge.id, status)}
    </div>`;
  }).join("")}</div>`;
}

function twoHopItems(id) {
  const paths = [];
  const seen = new Set();
  for (const first of adjacency.get(id) || []) {
    for (const second of adjacency.get(first.other) || []) {
      if (second.other === id) continue;
      const key = `${first.other}->${second.other}`;
      if (seen.has(key)) continue;
      seen.add(key);
      paths.push({ via: first.other, target: second.other, first: first.edge, second: second.edge });
    }
  }
  paths.sort((a, b) => (nodeById.get(b.target).degree || 0) - (nodeById.get(a.target).degree || 0));
  if (!paths.length) return `<div class="empty">No two-hop paths.</div>`;
  return `<div class="list">${paths.slice(0, 12).map(path => {
    const via = nodeById.get(path.via);
    const target = nodeById.get(path.target);
    return `<div class="item">
      <button class="linkish" data-action="select" data-id="${esc(path.target)}">${esc(target.title)}</button>
      <div class="small">${esc(nodeById.get(id).title)} -> ${esc(via.title)} -> ${esc(target.title)}</div>
      <div class="small">${esc(path.first.relation)} / ${esc(path.second.relation)}</div>
    </div>`;
  }).join("")}</div>`;
}

function evidenceItems(node) {
  if (!node.evidence || !node.evidence.length) return `<div class="empty">No evidence reference.</div>`;
  return `<div class="list">${node.evidence.map(item => `<div class="item"><strong>${esc(item.label)}</strong><div class="small">${esc(item.path)}</div></div>`).join("")}</div>`;
}

function searchResults() {
  const ids = state.query ? state.matches.slice(0, 18) : nodes.slice().sort((a, b) => b.degree - a.degree).slice(0, 18).map(node => node.id);
  if (!ids.length) return `<div class="empty">No ranked results.</div>`;
  return `<div class="list">${ids.map(id => {
    const node = nodeById.get(id);
    return `<div class="item">
      <button class="linkish" data-action="select" data-id="${esc(id)}">${esc(node.title)}</button>
      <div class="small">${esc(node.id)} / score ${node.score.toFixed(1)} / degree ${node.degree || 0}</div>
    </div>`;
  }).join("")}</div>`;
}

function connectorHints() {
  const ranked = nodes.filter(node => node.type !== "term").slice().sort((a, b) => b.explicit_degree - a.explicit_degree || b.degree - a.degree).slice(0, 8);
  return `<div class="list">${ranked.map(node => `<div class="item">
    <button class="linkish" data-action="select" data-id="${esc(node.id)}">${esc(node.title)}</button>
    <div class="small">explicit links ${node.explicit_degree || 0} / total degree ${node.degree || 0}</div>
  </div>`).join("")}</div>`;
}

function missingLinkForm(node) {
  if (!node || node.type === "term") return "";
  return `<div class="section">
    <h3>Missing Link</h3>
    <div class="form-grid">
      <input class="input" id="missingTarget" list="nodeIds" placeholder="target record id" />
      <input class="input" id="missingRelation" placeholder="relation label" />
      <input class="input" id="missingEvidence" placeholder="optional evidence reference" />
      <button class="btn" data-action="add-missing">Add Suggestion</button>
    </div>
  </div>`;
}

function updatePanel() {
  sideStats.innerHTML = [
    `<span class="stat">${DATA.recordCount} records</span>`,
    `<span class="stat">${DATA.termCount} terms</span>`,
    `<span class="stat">${edges.length} edges</span>`
  ].join("");
  const node = state.selectedId ? nodeById.get(state.selectedId) : null;
  if (!node) {
    sideTitle.textContent = "Search Review";
    sideContent.innerHTML = `
      <div class="section"><h3>Ranked Results</h3>${searchResults()}</div>
      <div class="section"><h3>Connector Hints</h3>${connectorHints()}</div>
      <div class="section"><h3>Review Export</h3><button class="btn primary" data-action="export-review">Export Review JSON</button></div>
    `;
    return;
  }
  sideTitle.textContent = "Node Detail";
  const status = reviews.nodes[node.id] || node.review_status || "unreviewed";
  sideContent.innerHTML = `
    <div class="section">
      <h3>Selected</h3>
      <p class="title">${esc(node.title)}</p>
      <p class="summary">${esc(node.summary)}</p>
      <div class="meta">${typeTag(node.type)}<span class="tag">${esc(node.id)}</span><span class="tag">degree ${node.degree || 0}</span><span class="tag">explicit ${node.explicit_degree || 0}</span></div>
      <div class="meta">${(node.terms || []).map(term => `<span class="tag">${esc(term)}</span>`).join("")}</div>
      ${(node.aliases || []).length ? `<div class="meta">${node.aliases.map(alias => `<span class="tag">alias: ${esc(alias)}</span>`).join("")}</div>` : ""}
      ${reviewButtons("node", node.id, status)}
    </div>
    <div class="section"><h3>Direct Connections</h3>${connectionItems(node.id)}</div>
    <div class="section"><h3>Two-Hop Paths</h3>${twoHopItems(node.id)}</div>
    <div class="section"><h3>Evidence</h3>${evidenceItems(node)}</div>
    ${missingLinkForm(node)}
    <div class="section"><h3>Review Export</h3><button class="btn primary" data-action="export-review">Export Review JSON</button></div>
  `;
}

function setSelected(id) {
  if (!nodeById.has(id)) return;
  state.selectedId = id;
  render();
}

function clearSelected() {
  state.selectedId = null;
  render();
}

function addMissingLink() {
  const source = state.selectedId;
  const target = document.getElementById("missingTarget")?.value.trim();
  const relation = document.getElementById("missingRelation")?.value.trim() || "related to";
  const evidence = document.getElementById("missingEvidence")?.value.trim() || "";
  if (!source || !target) return;
  reviews.missingLinks.push({ source, target, relation, evidence, createdAt: new Date().toISOString() });
  saveReviews();
  updatePanel();
  updateHud();
}

function exportReviews() {
  const payload = {
    datasetLabel: DATA.datasetLabel,
    datasetId: DATA.datasetId,
    exportedAt: new Date().toISOString(),
    reviews
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `relation-review-${DATA.datasetId}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

document.addEventListener("click", event => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "select") setSelected(button.dataset.id);
  if (action === "review") {
    const kind = button.dataset.kind;
    const id = button.dataset.id;
    const status = button.dataset.status;
    if (kind === "node") reviews.nodes[id] = status;
    if (kind === "edge") reviews.edges[id] = status;
    saveReviews();
    updatePanel();
    updateHud();
  }
  if (action === "add-missing") addMissingLink();
  if (action === "export-review") exportReviews();
});

searchInput.addEventListener("input", event => {
  state.query = event.target.value.trim();
  render();
});
document.getElementById("clearSearch").addEventListener("click", () => {
  searchInput.value = "";
  state.query = "";
  clearSelected();
});
document.getElementById("clearSelection").addEventListener("click", clearSelected);

canvas.addEventListener("pointerdown", event => {
  canvas.setPointerCapture(event.pointerId);
  const hit = hitTest(event.clientX, event.clientY);
  const world = worldFromScreen(event.clientX, event.clientY);
  state.moved = false;
  state.pointer = {
    id: event.pointerId,
    node: hit,
    startX: event.clientX,
    startY: event.clientY,
    lastX: event.clientX,
    lastY: event.clientY,
    worldOffsetX: hit ? hit.x - world.x : 0,
    worldOffsetY: hit ? hit.y - world.y : 0
  };
  if (hit) setSelected(hit.id);
  canvas.classList.add("dragging");
  event.preventDefault();
});

canvas.addEventListener("pointermove", event => {
  if (!state.pointer || state.pointer.id !== event.pointerId) return;
  const dx = event.clientX - state.pointer.lastX;
  const dy = event.clientY - state.pointer.lastY;
  if (Math.hypot(event.clientX - state.pointer.startX, event.clientY - state.pointer.startY) > 3) state.moved = true;
  if (state.pointer.node) {
    const world = worldFromScreen(event.clientX, event.clientY);
    state.pointer.node.x = world.x + state.pointer.worldOffsetX;
    state.pointer.node.y = world.y + state.pointer.worldOffsetY;
    state.pointer.node.vx = 0;
    state.pointer.node.vy = 0;
  } else {
    state.offsetX += dx;
    state.offsetY += dy;
  }
  state.pointer.lastX = event.clientX;
  state.pointer.lastY = event.clientY;
  event.preventDefault();
});

canvas.addEventListener("pointerup", event => {
  if (state.pointer && state.pointer.id === event.pointerId) {
    if (!state.pointer.node && !state.moved) clearSelected();
    state.pointer = null;
  }
  canvas.classList.remove("dragging");
});

canvas.addEventListener("wheel", event => {
  const before = worldFromScreen(event.clientX, event.clientY);
  const factor = event.deltaY < 0 ? 1.1 : 0.9;
  state.scale = Math.max(0.35, Math.min(2.7, state.scale * factor));
  const rect = canvas.getBoundingClientRect();
  state.offsetX = event.clientX - rect.left - before.x * state.scale;
  state.offsetY = event.clientY - rect.top - before.y * state.scale;
  event.preventDefault();
}, { passive: false });

function animate() {
  tick();
  draw();
  requestAnimationFrame(animate);
}

function init() {
  document.getElementById("datasetLabel").textContent = DATA.datasetLabel;
  document.getElementById("nodeIds").innerHTML = nodes
    .filter(node => node.kind === "record")
    .map(node => `<option value="${esc(node.id)}">${esc(node.title)}</option>`)
    .join("");
  searchInput.value = state.query;
  resize();
  render();
  animate();
}

window.addEventListener("resize", resize);
window.relationGraphApp = {
  getCurrent: () => ({
    datasetId: DATA.datasetId,
    query: state.query,
    selectedId: state.selectedId,
    visibleNodeCount: state.visibleIds.size,
    matchCount: state.matches.length,
    nodeCount: nodes.length,
    edgeCount: edges.length,
    reviewCounts: {
      nodes: Object.keys(reviews.nodes).length,
      edges: Object.keys(reviews.edges).length,
      missingLinks: reviews.missingLinks.length
    }
  }),
  search: query => {
    searchInput.value = query;
    state.query = String(query || "").trim();
    render();
  },
  selectNode: setSelected,
  clearSelection: clearSelected,
  setNodeReview: (id, status) => {
    reviews.nodes[id] = status;
    saveReviews();
    render();
  },
  addMissingLink: (source, target, relation, evidence = "") => {
    reviews.missingLinks.push({ source, target, relation, evidence, createdAt: new Date().toISOString() });
    saveReviews();
    render();
  },
  exportReviewObject: () => ({ datasetId: DATA.datasetId, reviews })
};
init();
"""


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Local Relation Graph Viewer v2</title>
  <style>__CSS__</style>
</head>
<body>
  <main class="app">
    <header class="topbar">
      <div class="brand">
        <h1>Local Relation Graph Viewer v2</h1>
        <span id="datasetLabel"></span>
      </div>
      <div class="toolbar">
        <input id="searchInput" class="search" aria-label="Search graph" placeholder="Search terms, ids, aliases, evidence" />
        <button id="clearSearch" class="btn">Clear</button>
        <button id="clearSelection" class="btn">Reset Selection</button>
      </div>
    </header>
    <section class="workspace">
      <section class="graph-pane">
        <canvas id="graphCanvas"></canvas>
        <div id="hud" class="hud"></div>
      </section>
      <aside class="side">
        <div class="side-head">
          <h2 id="sideTitle">Search Review</h2>
          <div id="sideStats" class="stats"></div>
        </div>
        <div id="sideContent" class="side-scroll"></div>
      </aside>
    </section>
  </main>
  <datalist id="nodeIds"></datalist>
  <script type="application/json" id="graph-data">__GRAPH_DATA__</script>
  <script>__JS__</script>
</body>
</html>
"""


def write_html(graph: dict[str, Any], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    graph_json = json.dumps(graph, ensure_ascii=False, separators=(",", ":"))
    page = (
        HTML_TEMPLATE.replace("__CSS__", CSS)
        .replace("__JS__", JS)
        .replace("__GRAPH_DATA__", html.escape(graph_json, quote=False))
    )
    out.write_text(page, encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a self-contained local graph review HTML file.")
    parser.add_argument("--records", required=True, type=Path, help="Input JSONL records.")
    parser.add_argument("--out", required=True, type=Path, help="Output HTML path.")
    parser.add_argument("--label", default="", help="Dataset label shown in the viewer.")
    args = parser.parse_args()

    records = load_records(args.records)
    label = args.label or args.records.stem
    graph = build_graph(records, label)
    write_html(graph, args.out)
    print(f"Wrote {args.out}")
    print(f"records={graph['recordCount']}")
    print(f"nodes={len(graph['nodes'])}")
    print(f"edges={len(graph['edges'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
