"""AI-powered session search — the `?` keybinding's backend.

Design (see issue #16): build a digest of all sessions, send it to an LLM
(Anthropic Claude Haiku by default), parse the ranked SIDs + per-session
reasons back out. Single API call. No two-stage retrieval, no embeddings,
no shell-out to a CLI.

Three responsibilities, kept separate for testability:
  - build_digest()  — turn SessionRows into a JSON-serializable list
  - call_anthropic() — POST to /v1/messages via urllib (stdlib only)
  - log_query()      — append a line to ~/.cache/htv/ask-log.jsonl

The UI layer (ui.py) orchestrates these; this module knows nothing about
curses, prompts, or rendering.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from .session import SessionRow

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


# Per-session digest cap. Trimmed prompts → keeps total digest under ~20k
# tokens at 200 sessions. Tuneable later.
_PROMPT_MAX_CHARS = 200
_PROMPTS_PER_SESSION = 3


@dataclass
class AskResult:
    """One ranked match returned by the LLM."""
    sid: str
    reason: str


@dataclass
class AskResponse:
    """Full outcome of an ask() call. Always populated; check `error` for failure."""
    matches: list[AskResult]
    tokens_in: int
    tokens_out: int
    latency_ms: int
    backend: str       # e.g. "claude-haiku-4-5"
    error: Optional[str] = None    # set on any failure; matches will be empty


# ---- Digest building -----------------------------------------------------

def _first_user_prompts(jsonl_path: str, n: int = _PROMPTS_PER_SESSION) -> list[str]:
    """Read up to `n` user prompts from a jsonl, truncated to _PROMPT_MAX_CHARS."""
    prompts: list[str] = []
    if not os.path.exists(jsonl_path):
        return prompts
    try:
        with open(jsonl_path) as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                text = _extract_user_text(obj)
                if text:
                    prompts.append(text[:_PROMPT_MAX_CHARS])
                    if len(prompts) >= n:
                        break
    except OSError:
        pass
    return prompts


def _extract_user_text(obj: dict) -> str:
    """Pull plain user-message text out of a jsonl event. Handles claude + pi
    formats. Skips tool-call / meta / internal-command markers."""
    if not isinstance(obj, dict):
        return ""
    # Claude format
    if obj.get("type") == "user" and not obj.get("isMeta") and not obj.get("isSidechain"):
        msg = obj.get("message", {})
        content = msg.get("content", "")
        if isinstance(content, list):
            parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
            content = " ".join(p for p in parts if p)
        if isinstance(content, str) and content.strip() and not content.startswith("<"):
            return content.strip()
    # pi format
    if obj.get("type") in ("turn", "message") and obj.get("role") == "user":
        text = obj.get("content") or obj.get("text") or ""
        if isinstance(text, str) and text.strip():
            return text.strip()
    return ""


def build_digest(rows: list[SessionRow]) -> list[dict]:
    """One JSON-serializable dict per session, in the order the LLM will see them."""
    out = []
    for r in rows:
        out.append({
            "sid": r.sid[:8],
            "harness": r.harness,
            "cwd": r.cwd,
            "age": r.updated[:10] if r.updated else "",
            "msgs": r.msgs,
            "name": r.name or "",
            "tags": list(r.tags or []),
            "prompts": _first_user_prompts(r.jsonl),
        })
    return out


# ---- Anthropic API call --------------------------------------------------

def _build_prompt(digest: list[dict], query: str) -> str:
    """Construct the user-message content sent to Claude."""
    return (
        f"You are helping a developer find a past coding-chat session.\n"
        f"They asked: {query!r}\n\n"
        f"Here are their {len(digest)} sessions, in JSON. Each has an 8-char sid,\n"
        f"the harness it was in, the working directory, age, message count, an\n"
        f"optional user-set name and tags, and the first few user prompts.\n\n"
        f"{json.dumps(digest, ensure_ascii=False)}\n\n"
        f"Return the top 5 most relevant sessions as a JSON array, ordered by\n"
        f"relevance. Each entry: {{\"sid\": \"<8-char>\", \"reason\": \"<one line>\"}}.\n"
        f"Return fewer entries (or an empty array) if nothing matches well.\n"
        f"Only return the JSON array, no other text."
    )


def call_anthropic(query: str, digest: list[dict], model: str, api_key: str,
                   timeout: int = 30) -> AskResponse:
    """POST to Anthropic Messages API; return parsed AskResponse.

    Soft-fails: any exception becomes an AskResponse with `error` set and
    `matches` empty. The UI layer can show `error` in the status line.
    """
    start = time.time()
    if not api_key:
        return AskResponse([], 0, 0, 0, model,
                          error="no api key — set ANTHROPIC_API_KEY in env or [ai] api_key in config")

    body = json.dumps({
        "model": model,
        "max_tokens": 2048,
        "messages": [{"role": "user", "content": _build_prompt(digest, query)}],
    }).encode()
    req = urllib.request.Request(
        ANTHROPIC_URL,
        data=body,
        headers={
            "x-api-key": api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8")
        data = json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            err_body = ""
        return AskResponse([], 0, 0, int((time.time() - start) * 1000), model,
                          error=f"http {e.code}: {err_body or e.reason}")
    except (urllib.error.URLError, OSError, ValueError) as e:
        return AskResponse([], 0, 0, int((time.time() - start) * 1000), model,
                          error=f"network: {type(e).__name__}: {str(e)[:100]}")

    text = ""
    try:
        text = data["content"][0]["text"]
    except (KeyError, IndexError, TypeError):
        pass
    usage = data.get("usage", {}) or {}
    tokens_in = int(usage.get("input_tokens", 0))
    tokens_out = int(usage.get("output_tokens", 0))
    latency_ms = int((time.time() - start) * 1000)

    matches = _parse_response(text)
    if not matches and text:
        return AskResponse([], tokens_in, tokens_out, latency_ms, model,
                          error=f"unparseable response: {text[:80]!r}")
    return AskResponse(matches, tokens_in, tokens_out, latency_ms, model)


def _parse_response(text: str) -> list[AskResult]:
    """Extract the JSON array from Claude's response. Tolerates leading/trailing
    text, code fences, etc. Returns [] on any failure."""
    if not text:
        return []
    # Try direct parse first
    candidates = [text.strip()]
    # Extract from ```json ... ``` block
    fence = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if fence:
        candidates.insert(0, fence.group(1))
    # Find any top-level [ ... ] block as fallback
    bracket = re.search(r"\[\s*\{.*?\}\s*\]", text, re.DOTALL)
    if bracket:
        candidates.append(bracket.group(0))

    for cand in candidates:
        try:
            arr = json.loads(cand)
        except Exception:
            continue
        if not isinstance(arr, list):
            continue
        results = []
        for item in arr:
            if isinstance(item, dict) and "sid" in item:
                results.append(AskResult(
                    sid=str(item["sid"])[:8],
                    reason=str(item.get("reason", ""))[:120],
                ))
        if results:
            return results
    return []


# ---- Telemetry log -------------------------------------------------------

def _log_path() -> str:
    cache_dir = os.path.expanduser("~/.cache/htv")
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, "ask-log.jsonl")


def log_query(query: str, response: AskResponse, candidate_count: int,
              user_picked: Optional[str] = None) -> None:
    """Append one structured line to the telemetry log. Best-effort, never raises."""
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "query": query,
        "backend": response.backend,
        "tokens_in": response.tokens_in,
        "tokens_out": response.tokens_out,
        "latency_ms": response.latency_ms,
        "candidates": candidate_count,
        "returned": len(response.matches),
        "user_picked": user_picked,
        "error": response.error,
    }
    try:
        with open(_log_path(), "a") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        pass


# ---- Top-level orchestration ---------------------------------------------

def ask(query: str, rows: list[SessionRow], model: str, api_key: str,
        timeout: int = 30) -> AskResponse:
    """Run a full ask cycle: digest + LLM call. Validates returned SIDs against
    the input row set (drops hallucinations silently)."""
    if not query.strip():
        return AskResponse([], 0, 0, 0, model, error="empty query")
    if not rows:
        return AskResponse([], 0, 0, 0, model, error="no sessions to search")

    digest = build_digest(rows)
    response = call_anthropic(query, digest, model, api_key, timeout=timeout)

    # Drop hallucinated SIDs (any not in the input set)
    if response.matches:
        valid_sids = {r.sid[:8] for r in rows}
        response.matches = [m for m in response.matches if m.sid in valid_sids]

    return response


def estimate_cost_usd(tokens_in: int, tokens_out: int, model: str) -> float:
    """Rough USD cost estimate. Prices as of 2025-11 (per million tokens).
    Returns 0 for unknown models — UI should just show tokens without $."""
    # Conservative: input/output prices per 1M tokens
    prices = {
        "claude-haiku-4-5":   (1.00, 5.00),
        "claude-sonnet-4-5":  (3.00, 15.00),
        "claude-opus-4-5":    (15.00, 75.00),
        "claude-3-5-haiku":   (1.00, 5.00),
        "claude-3-5-sonnet":  (3.00, 15.00),
    }
    if model not in prices:
        return 0.0
    p_in, p_out = prices[model]
    return (tokens_in * p_in + tokens_out * p_out) / 1_000_000


__all__ = ["AskResult", "AskResponse", "ask", "build_digest", "call_anthropic",
           "log_query", "estimate_cost_usd"]
