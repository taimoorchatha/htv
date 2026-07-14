"""Content grep across session jsonl files.

Two-stage for speed: a raw chunked byte scan finds candidate files without any
JSON parsing (early-exits on first hit), then only the hits get parsed via the
adapter's tail_entries() to pull a human-readable snippet of the first
matching conversation line.
"""
from __future__ import annotations

_CHUNK = 1 << 20  # 1 MiB

# Snippet width shown in the TITLE column; the tail view has the full lines.
_SNIP_LEN = 160


def file_contains(path: str, needle: str) -> bool:
    """Case-insensitive raw substring scan. Chunked with overlap so matches
    spanning a chunk boundary are still found. ASCII-only case folding."""
    n = needle.lower().encode("utf-8", "ignore")
    if not n:
        return False
    keep = len(n) - 1
    tail = b""
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(_CHUNK)
                if not chunk:
                    return False
                buf = tail + chunk.lower()
                if n in buf:
                    return True
                tail = buf[-keep:] if keep else b""
    except OSError:
        return False


def snippet_for(adapter, row, needle: str) -> str:
    """First conversation line containing `needle`, trimmed around the match."""
    q = needle.lower()
    try:
        entries = adapter.tail_entries(row, n=10000)
    except Exception:
        entries = []
    for kind, preview in entries:
        idx = preview.lower().find(q)
        if idx < 0:
            continue
        start = max(0, idx - _SNIP_LEN // 4)
        return f"[{kind}] {'…' if start else ''}{preview[start:start + _SNIP_LEN]}"
    return "(match in tool output / metadata)"


def grep_sessions(rows, adapters, needle: str) -> dict[str, str]:
    """Map jsonl-path -> snippet for every session whose log contains `needle`."""
    hits: dict[str, str] = {}
    for r in rows:
        if not file_contains(r.jsonl, needle):
            continue
        adapter = adapters.get(r.harness)
        hits[r.jsonl] = snippet_for(adapter, r, needle) if adapter else "(match)"
    return hits


__all__ = ["file_contains", "snippet_for", "grep_sessions"]
