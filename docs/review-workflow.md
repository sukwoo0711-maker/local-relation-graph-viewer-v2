# Review Workflow

The viewer is designed for inspecting whether relationships are useful and trustworthy.

## Review States

Use these statuses consistently:

| Status | Meaning |
| --- | --- |
| `valid` | The node or relationship is useful and supported by evidence. |
| `needs-review` | The relation might be useful, but the evidence or wording is not strong enough. |
| `wrong` | The relation is misleading, stale, or should be removed. |

Review notes are stored in browser local storage. They do not modify the source JSONL file.

## Missing Links

When a selected node should connect to another record but no edge exists, add a missing-link suggestion in the detail panel.

The suggestion includes:

- source id
- target id
- relation label
- optional evidence reference
- timestamp

Export review notes and apply them to your source records after a separate human check.

## What To Look For

- Search for a concept and check whether all expected requirement, interface, signal, test, and decision records appear.
- Select a central node and inspect whether direct connections are too broad or too sparse.
- Inspect two-hop paths to find hidden dependencies.
- Mark weak links as `needs-review` instead of deleting them immediately.
- Use missing-link suggestions for relations that are absent but important.

## Limitations

The viewer does not prove correctness. It helps reviewers find suspicious gaps, overconnected terms, and unsupported relationships more quickly.
