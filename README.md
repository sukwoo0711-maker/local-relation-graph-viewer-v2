# Local Relation Graph Viewer v2

Local Relation Graph Viewer v2 is a self-contained local viewer for inspecting, searching, and reviewing relationships across private knowledge records.

This repository is intentionally separate from the simpler viewer. Use the simple viewer when you only need a quick graph. Use v2 when you need safer local data import, better search, evidence tracing, and a review loop for correcting relationships.

## Design Goals

- No Docker requirement
- No server requirement
- No graph database requirement
- No external JavaScript, CSS, CDN, telemetry, or cloud API call
- Works from one generated HTML file
- Keeps private data local unless the generated HTML is deliberately shared
- Optimized for human review of relationships, not automatic LLM extraction

## What v2 Adds

- Alias-aware search for terms that have multiple names
- Ranked search results with exact, title, term, alias, evidence, and link scoring
- 1-hop and 2-hop relation paths from the selected node
- Degree and connector hints for finding overly central or missing nodes
- Review buttons for nodes and edges: `valid`, `needs-review`, `wrong`
- Missing-link suggestions stored locally in the browser
- Review export as JSON for later curation
- CSV, Markdown, and JSONL import helpers
- Privacy scanner for generated data and public samples

## Quick Start

```powershell
git clone https://github.com/<owner>/local-relation-graph-viewer-v2.git
cd local-relation-graph-viewer-v2

python .\tools\privacy_scan.py .\examples
python .\tools\build_viewer.py --records .\examples\sample_records.jsonl --out .\dist\local-relation-graph-viewer-v2.html
python .\tools\smoke_check.py .\dist\local-relation-graph-viewer-v2.html --min-nodes 20 --min-edges 40
start .\dist\local-relation-graph-viewer-v2.html
```

The generated HTML contains the input records. Keep generated files private when they are built from private documents.

## Data Flow

```text
local wiki chunks / requirement rows / interface fields / signals / tests / decisions
  -> JSONL records
  -> privacy scan
  -> self-contained HTML viewer
  -> local review notes in browser storage
  -> review JSON export
```

## Typical Workflow

1. Convert local records to JSONL with `tools/import_records.py`, or write JSONL directly.
2. Run `tools/privacy_scan.py` before generating or publishing anything.
3. Build the viewer with `tools/build_viewer.py`.
4. Search for a term, requirement id, signal name, field name, test id, or decision id.
5. Select nodes and inspect direct links, two-hop paths, evidence, and connector hints.
6. Mark nodes and edges as valid, wrong, or needs-review.
7. Add missing-link suggestions if the graph is incomplete.
8. Export review notes as JSON and use them to update the source records.

## Import Examples

CSV:

```powershell
python .\tools\import_records.py --input .\examples\sample_requirements.csv --out .\local-data\records.jsonl
```

Markdown:

```powershell
python .\tools\import_records.py --input .\examples\sample_notes.md --out .\local-data\notes.jsonl --type wiki
```

JSONL normalization:

```powershell
python .\tools\import_records.py --input .\examples\sample_records.jsonl --out .\local-data\normalized.jsonl
```

## Documentation

- [Data schema](docs/data-schema.md)
- [Importing local data](docs/import-local-data.md)
- [Review workflow](docs/review-workflow.md)
- [Security and privacy](docs/security.md)

## Scope

This project does not infer relationships with an LLM. That is deliberate. LLM extraction can be useful, but it introduces cost, model setup, data handling, and verification risk. v2 focuses on local, inspectable, low-cost review of records you already trust enough to load.
