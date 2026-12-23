"""Build a fake HOME full of made-up Claude Code, pi and Kiro sessions for the demo GIF.

Usage: python3 docs/demo/make_fixtures.py <fake-home>

Every project, title and message here is invented. Ages are relative to now,
so the list always reads "2m", "3h", "1d" whenever the GIF is re-recorded.
"""
from __future__ import annotations

import json
import os
import sys
import time
import uuid

MIN, HOUR, DAY = 60, 3600, 86400

# (harness, project under ~, age in seconds, first prompt, assistant reply)
SESSIONS = [
    ("claude", "code/api-server", 2 * MIN, "fix the flaky retry test in the payments client",
     "The backoff jitter is unseeded, so two retries can collide. Seeding it per client."),
    ("pi", "code/infra/terraform", 40 * MIN, "debug the staging vpc peering",
     "The route table on the staging side is missing the peering route."),
    ("kiro", "code/infra", 1 * HOUR, "rotate the staging TLS certs",
     "Renewed both certs and reloaded the load balancer."),
    ("claude", "code/web", 3 * HOUR, "ship the onboarding redesign behind a flag",
     "Added the `onboarding_v2` flag and wired the new steps behind it."),
    ("pi", "code/cli-tools", 6 * HOUR, "add a --json flag to the report command",
     "Done. `report --json` now prints one object per row."),
    ("claude", "code/mobile", 1 * DAY, "investigate the ios crash on cold start",
     "It's a force-unwrap on the cached user before the keychain loads."),
    ("claude", "code/web", 2 * DAY, "why does the checkout page re-render twice?",
     "The cart context creates a new object every render. Memoizing it."),
    ("pi", "notes", 3 * DAY, "summarize this week's design review notes",
     "Three decisions, two open questions. Summary below."),
    ("claude", "code/data-pipeline", 4 * DAY, "backfill last quarter's events into the warehouse",
     "Backfill finished: 41M rows, no duplicates on the event id."),
    ("pi", "code/api-server", 5 * DAY, "add rate limiting to the public endpoints",
     "Token bucket per API key, 100 req/min, with a 429 and Retry-After."),
    ("kiro", "code/docs-site", 8 * DAY, "migrate the docs site to the new theme",
     "All pages build on the new theme; two custom shortcodes needed ports."),
]

# Extra turns for the session the demo opens with `v`, so the view has a body.
RETRY_TURNS = [
    ("user", "run it 50 times and tell me how often it fails"),
    ("assistant", "6 of 50 runs failed, all on the second retry. Timing points at the jitter."),
    ("user", "ok, seed the jitter from the client id and rerun"),
    ("assistant", "0 of 50 failed after seeding the jitter. Committing the fix with a regression test."),
]

# User-given names and tags, as htv's sidecar files store them.
SIDECARS = {
    "ship the onboarding redesign behind a flag": ("onboarding v2", ["wip", "frontend"]),
    "debug the staging vpc peering": ("", ["oncall"]),
}


def write_jsonl(path: str, events: list[dict], mtime: float) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(json.dumps(e) for e in events) + "\n")
    os.utime(path, (mtime, mtime))


def write_claude(home: str, cwd: str, sid: str, turns: list[tuple[str, str]], mtime: float) -> str:
    events = [{"type": role, "cwd": cwd, "message": {"role": role, "content": text}} for role, text in turns]
    folder = cwd.replace("/", "-").replace(".", "-")
    path = os.path.join(home, ".claude/projects", folder, f"{sid}.jsonl")
    write_jsonl(path, events, mtime)
    return path


def write_pi(home: str, cwd: str, sid: str, turns: list[tuple[str, str]], mtime: float) -> str:
    events = [{"type": "session", "version": 3, "id": sid, "cwd": cwd}]
    for role, text in turns:
        events.append({"type": "message", "message": {"role": role, "content": [{"type": "text", "text": text}]}})
    stamp = time.strftime("%Y-%m-%dT%H-%M-%S-000Z", time.gmtime(mtime))
    folder = "--" + cwd.strip("/").replace("/", "-") + "--"
    path = os.path.join(home, ".pi/agent/sessions", folder, f"{stamp}_{sid}.jsonl")
    write_jsonl(path, events, mtime)
    return path


def write_kiro(home: str, cwd: str, sid: str, turns: list[tuple[str, str]], mtime: float) -> str:
    folder = os.path.join(home, ".kiro/sessions/cli")
    os.makedirs(folder, exist_ok=True)
    updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mtime))
    with open(os.path.join(folder, f"{sid}.json"), "w") as f:
        json.dump({"cwd": cwd, "title": turns[0][1], "updated_at": updated}, f)
    events = []
    for role, text in turns:
        if role == "user":
            events.append({"kind": "Prompt", "data": {"content": [{"kind": "text", "data": text}]}})
        else:
            events.append({"kind": "AssistantMessage", "data": {"content": [{"kind": "text", "data": text}]}})
    path = os.path.join(folder, f"{sid}.jsonl")
    write_jsonl(path, events, mtime)
    return path


WRITERS = {"claude": write_claude, "pi": write_pi, "kiro": write_kiro}


def main(home: str) -> None:
    now = time.time()
    for harness, project, age, prompt, reply in SESSIONS:
        cwd = os.path.join(home, project)
        os.makedirs(cwd, exist_ok=True)
        turns = [("user", prompt), ("assistant", reply)]
        if prompt.startswith("fix the flaky retry test"):
            turns += RETRY_TURNS
        jsonl = WRITERS[harness](home, cwd, str(uuid.uuid4()), turns, now - age)
        if prompt in SIDECARS:
            name, tags = SIDECARS[prompt]
            sidecar = jsonl[: -len(".jsonl")] + ".htv-meta.json"
            with open(sidecar, "w") as f:
                json.dump({"name": name, "tags": tags}, f)


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
