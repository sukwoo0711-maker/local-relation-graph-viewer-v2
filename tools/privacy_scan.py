#!/usr/bin/env python3
"""Scan files for common accidental privacy leaks before publishing."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


DEFAULT_PATTERNS = {
    "private-key": re.compile(r"-----BEGIN (?:RSA |DSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "api-key-like": re.compile(r"\b(?:sk|pk|rk|ghp|github_pat)_[A-Za-z0-9_\-]{16,}\b"),
    "aws-access-key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "windows-user-path": re.compile(r"\b[A-Za-z]:\\Users\\[^\\\s]+", re.IGNORECASE),
    "unix-home-path": re.compile(r"/" + r"home/[^/\s]+|" + r"/" + r"Users/[^/\s]+"),
    "email-address": re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
}

TEXT_SUFFIXES = {
    ".csv",
    ".css",
    ".html",
    ".js",
    ".json",
    ".jsonl",
    ".md",
    ".py",
    ".txt",
    ".yaml",
    ".yml",
}


def iter_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
        if path.is_file():
            files.append(path)
            continue
        for child in path.rglob("*"):
            if child.is_file() and child.suffix.lower() in TEXT_SUFFIXES:
                if any(part in {"__pycache__", ".git", ".venv"} for part in child.parts):
                    continue
                files.append(child)
    return sorted(files)


def scan_file(path: Path, deny_patterns: list[re.Pattern[str]]) -> list[tuple[int, str, str]]:
    findings: list[tuple[int, str, str]] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    patterns = list(DEFAULT_PATTERNS.items()) + [(f"deny-{i + 1}", pat) for i, pat in enumerate(deny_patterns)]
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in patterns:
            if pattern.search(line):
                preview = line.strip()
                if len(preview) > 140:
                    preview = preview[:137] + "..."
                findings.append((line_no, label, preview))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan local files for common privacy leak patterns.")
    parser.add_argument("paths", nargs="+", type=Path, help="Files or directories to scan.")
    parser.add_argument(
        "--deny-pattern",
        action="append",
        default=[],
        help="Additional regular expression that must not appear in scanned files.",
    )
    args = parser.parse_args(argv)

    deny_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in args.deny_pattern]
    findings_total = 0

    try:
        files = iter_files(args.paths)
    except FileNotFoundError as exc:
        print(f"Missing path: {exc}", file=sys.stderr)
        return 2

    for path in files:
        findings = scan_file(path, deny_patterns)
        for line_no, label, preview in findings:
            findings_total += 1
            print(f"{path}:{line_no}: {label}: {preview}")

    if findings_total:
        print(f"Privacy scan failed: {findings_total} finding(s).", file=sys.stderr)
        return 1

    print(f"Privacy scan passed: {len(files)} file(s) scanned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
