# Data Schema

Records are newline-delimited JSON. Each line is one knowledge record.

## Required Fields

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | Stable unique id such as `req:REQ-001`. |
| `type` | string | Record group, for example `wiki`, `requirement`, `interface_field`, `signal`, `test`, `decision`. |
| `title` | string | Human-readable label. |
| `summary` | string | Short local explanation shown in the detail panel. |

## Optional Fields

| Field | Type | Meaning |
| --- | --- | --- |
| `terms` | array of string | Primary concepts attached to the record. Term nodes are created from these values. |
| `aliases` | array of string | Alternative names that should match search without creating extra nodes. |
| `evidence` | array of object | Local source references with `label` and `path`. |
| `links` | array of object | Explicit relationships to other records. |
| `confidence` | number | Optional confidence value from `0.0` to `1.0`. |
| `review_status` | string | Optional starting status: `unreviewed`, `valid`, `needs-review`, `wrong`. |

## Evidence Object

```json
{
  "label": "Requirement table",
  "path": "requirements.csv#row-12"
}
```

Avoid putting private document text into public samples. Keep evidence references concise.

## Link Object

```json
{
  "target": "interface:FIELD-PHASE",
  "relation": "implemented by field",
  "evidence": "interface_contract.yaml#field-phase",
  "weight": 0.9
}
```

## Search Behavior

Search checks:

- record id
- title
- summary
- terms
- aliases
- evidence label and path
- explicit relation text

Exact matches rank highest. Alias and term matches are intended for vocabulary differences across local documents.

## Public Sample Rule

Public examples should use synthetic ids, synthetic paths, and generic summaries. Do not publish generated HTML built from private records.
