#!/usr/bin/env python3
"""Convert local CSV, Markdown, or JSONL records into normalized viewer JSONL."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any


def split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in re.split(r"[,;]", value) if item.strip()]


def slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or hashlib.sha1(value.encode("utf-8")).hexdigest()[:10]


def parse_links(value: str | None) -> list[dict[str, Any]]:
    if not value:
        return []
    links: list[dict[str, Any]] = []
    for raw_link in value.split(";"):
        parts = [part.strip() for part in raw_link.split("|")]
        if not parts or not parts[0]:
            continue
        link: dict[str, Any] = {"target": parts[0]}
        if len(parts) > 1 and parts[1]:
            link["relation"] = parts[1]
        if len(parts) > 2 and parts[2]:
            link["evidence"] = parts[2]
        if len(parts) > 3 and parts[3]:
            try:
                link["weight"] = float(parts[3])
            except ValueError:
                link["weight"] = 1.0
        links.append(link)
    return links


def normalize_record(record: dict[str, Any], default_type: str) -> dict[str, Any]:
    if not record.get("id"):
        raise ValueError("record is missing id")
    title = str(record.get("title") or record["id"]).strip()
    normalized: dict[str, Any] = {
        "id": str(record["id"]).strip(),
        "type": str(record.get("type") or default_type).strip() or default_type,
        "title": title,
        "summary": str(record.get("summary") or "").strip(),
        "terms": split_list(record.get("terms")) if isinstance(record.get("terms"), str) else list(record.get("terms") or []),
        "aliases": split_list(record.get("aliases")) if isinstance(record.get("aliases"), str) else list(record.get("aliases") or []),
        "evidence": list(record.get("evidence") or []),
        "links": list(record.get("links") or []),
    }
    if not normalized["summary"]:
        normalized["summary"] = title
    return normalized


def from_csv(path: Path, default_type: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_no, row in enumerate(reader, start=2):
            if not row.get("id"):
                raise ValueError(f"{path}:{row_no}: missing id")
            evidence = []
            if row.get("evidence_label") or row.get("evidence_path"):
                evidence.append({"label": row.get("evidence_label") or "Source", "path": row.get("evidence_path") or ""})
            record = normalize_record(
                {
                    "id": row.get("id"),
                    "type": row.get("type") or default_type,
                    "title": row.get("title"),
                    "summary": row.get("summary"),
                    "terms": row.get("terms"),
                    "aliases": row.get("aliases"),
                    "evidence": evidence,
                    "links": parse_links(row.get("links")),
                },
                default_type,
            )
            records.append(record)
    return records


def from_jsonl(path: Path, default_type: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
        records.append(normalize_record(raw, default_type))
    return records


def parse_meta_line(line: str, key: str) -> list[str]:
    prefix = f"{key}:"
    if line.lower().startswith(prefix):
        return split_list(line[len(prefix) :])
    return []


def from_markdown(path: Path, default_type: str) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^#\s+", text)
    records: list[dict[str, Any]] = []
    for index, section in enumerate(sections):
        section = section.strip()
        if not section:
            continue
        lines = section.splitlines()
        title = lines[0].strip()
        body_lines = [line.strip() for line in lines[1:] if line.strip()]
        terms: list[str] = []
        aliases: list[str] = []
        paragraphs: list[str] = []
        for line in body_lines:
            parsed_terms = parse_meta_line(line, "terms")
            parsed_aliases = parse_meta_line(line, "aliases")
            if parsed_terms:
                terms.extend(parsed_terms)
            elif parsed_aliases:
                aliases.extend(parsed_aliases)
            else:
                paragraphs.append(line)
        summary = paragraphs[0] if paragraphs else title
        record_id = f"{default_type}:{slug(path.stem)}-{index + 1}"
        records.append(
            normalize_record(
                {
                    "id": record_id,
                    "type": default_type,
                    "title": title,
                    "summary": summary,
                    "terms": terms,
                    "aliases": aliases,
                    "evidence": [{"label": "Markdown heading", "path": f"{path.name}#{slug(title)}"}],
                    "links": [],
                },
                default_type,
            )
        )
    return records


def write_jsonl(records: list[dict[str, Any]], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Import local records into viewer JSONL.")
    parser.add_argument("--input", required=True, type=Path, help="CSV, Markdown, or JSONL input.")
    parser.add_argument("--out", required=True, type=Path, help="Output JSONL path.")
    parser.add_argument("--type", default="wiki", help="Default record type for inputs without a type column.")
    args = parser.parse_args()

    suffix = args.input.suffix.lower()
    if suffix == ".csv":
        records = from_csv(args.input, args.type)
    elif suffix in {".md", ".markdown"}:
        records = from_markdown(args.input, args.type)
    elif suffix == ".jsonl":
        records = from_jsonl(args.input, args.type)
    else:
        raise SystemExit(f"Unsupported input suffix: {suffix}")

    write_jsonl(records, args.out)
    print(f"Wrote {args.out}")
    print(f"records={len(records)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
